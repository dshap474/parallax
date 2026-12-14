"""Opt-in local SQLite trace capture: every launched lane, plus each skill run's outcome.

Capture is on only when PLX_TRACE_DB, or one literal `PLX_TRACE_DB=<abs-path>` line in
~/.config/parallax/env, names an absolute database path; otherwise every call is a
no-op. Capture never changes a lane's exit code. Rows hold full prompts, logs and
outputs: sensitive local data, never committed or published.

A lane joins a run by, in order: PLX_TRACE_RUN (set by plx-run), a
`plx-<skill>.<suffix>` prompt directory, or the fresh temp directory holding its
prompt. Any other lane is a standalone run. `plx-eval finish` closes a run with its
skill, outcome, report, and per-finding evaluation.

USAGE:
    from plx_engine import trace
    trace.record_lane(lane, rc, usage)     # plx-engine exit path
    trace.finish_run(run_id=..., skill="ultracode", host="claude", outcome="pass", ...)
    plx-eval finish --skill review --run-dir /tmp/plx-review.Ab12Cd --host claude \\
      --outcome pass --verification pass --report-file /tmp/plx-review.Ab12Cd/report.md
    plx-eval doctor
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from typing import List, Optional, Tuple

# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #

SCHEMA_VERSION = 3
RUN_DIR_RE = re.compile(r"^plx-([a-z0-9][a-z0-9-]{0,63})\.([A-Za-z0-9]{6,})$")
OUTCOMES = ("pass", "fail", "partial", "aborted")
VERIFICATIONS = ("pass", "fail", "not-run")
LOG_TAIL = 65536
# Checked against the log tail of a failed lane, first match wins. Plain "402"/"429"
# would match timestamps, so only phrases count.
FAILURES = (
    ("quota", r"spend limit|usage limit|credit balance|balance (?:is )?exhausted|"
              r"insufficient[_ ]quota|payment required|out of credits"),
    ("model", r"model\b[^\n]{0,80}(?:not found|not supported|not available|does not exist|"
              r"may not exist|is not recognized)|unknown model|invalid model|model_not_found|"
              r"unrecognized_model"),
    ("auth", r"not logged in|unauthorized|invalid api key|login required"),
    ("timeout", r"timed out|timeout exceeded|deadline exceeded"),
)


def database() -> Optional[str]:
    path = os.environ.get("PLX_TRACE_DB", "")
    if not path:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
        try:
            with open(os.path.join(base, "parallax", "env"), encoding="utf-8") as handle:
                for line in handle:
                    if line.startswith("PLX_TRACE_DB="):
                        path = line.rstrip("\r\n")[len("PLX_TRACE_DB="):]
                        break
        except OSError:
            return None
    if path and not os.path.isabs(path):
        raise RuntimeError(f"PLX_TRACE_DB must be an absolute path: {path}")
    return path or None


# --------------------------------------------------------------------------- #
# Schema and connection
# --------------------------------------------------------------------------- #

SCHEMA_V2 = (
    """CREATE TABLE runs (
    id TEXT PRIMARY KEY,
    skill TEXT NOT NULL,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    host TEXT NOT NULL,
    host_model TEXT,
    task TEXT,
    routing_summary TEXT,
    outcome TEXT CHECK (outcome IS NULL OR outcome IN ('pass', 'fail', 'partial', 'aborted')),
    verification TEXT CHECK (verification IS NULL OR verification IN ('pass', 'fail', 'not-run')),
    final_report TEXT,
    host_trace TEXT
)""",
    """CREATE TABLE lanes (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    engine TEXT NOT NULL,
    model TEXT NOT NULL,
    effort TEXT NOT NULL,
    mode TEXT NOT NULL CHECK (mode IN ('ro', 'rw', 'full-access')),
    routing_reason TEXT,
    candidates_json TEXT CHECK (candidates_json IS NULL OR json_valid(candidates_json)),
    started_at TEXT NOT NULL,
    ended_at TEXT,
    duration_ms INTEGER CHECK (duration_ms IS NULL OR duration_ms >= 0),
    exit_code INTEGER,
    prompt TEXT,
    trace TEXT,
    final_output TEXT,
    evaluation_json TEXT CHECK (evaluation_json IS NULL OR json_valid(evaluation_json)),
    trace_sha256 TEXT CHECK (trace_sha256 IS NULL OR length(trace_sha256) = 64)
)""",
    "CREATE INDEX lanes_run_id_idx ON lanes(run_id)",
)
# v3 only adds nullable columns, so every v2 row is preserved as is.
V3_COLUMNS = (
    ("runs", "repo", "TEXT"),
    ("runs", "caller", "TEXT"),
    ("runs", "plugin_version", "TEXT"),
    ("runs", "outcome_detail", "TEXT"),
    ("runs", "evaluation_json",
     "TEXT CHECK (evaluation_json IS NULL OR json_valid(evaluation_json))"),
    ("lanes", "label", "TEXT"),
    ("lanes", "attempt", "INTEGER"),
    ("lanes", "web", "INTEGER"),
    ("lanes", "failure_class", "TEXT"),
    ("lanes", "served_models", "TEXT"),
    ("lanes", "prompt_tokens", "INTEGER"),
    ("lanes", "cached_tokens", "INTEGER"),
    ("lanes", "completion_tokens", "INTEGER"),
    ("lanes", "reasoning_tokens", "INTEGER"),
    ("lanes", "cost_usd", "REAL"),
    ("lanes", "num_turns", "INTEGER"),
)


def connect(path: str) -> sqlite3.Connection:
    if not os.path.isdir(os.path.dirname(path)):
        raise RuntimeError(f"database directory does not exist: {os.path.dirname(path)}")
    existed = os.path.exists(path)
    connection = sqlite3.connect(path, timeout=5.0, isolation_level=None)
    try:
        connection.execute("PRAGMA busy_timeout = 5000")
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        if connection.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
            upgrade(connection)
    except Exception:
        connection.close()
        raise
    if not existed:
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    return connection


def upgrade(connection: sqlite3.Connection) -> None:
    """Create or migrate under one write lock, so concurrent first lanes agree."""
    connection.execute("BEGIN IMMEDIATE")
    try:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            tables = connection.execute("SELECT COUNT(*) FROM sqlite_schema "
                                        "WHERE type='table' AND name NOT LIKE 'sqlite_%'")
            if tables.fetchone()[0]:
                raise RuntimeError("database has tables but no schema version")
            for statement in SCHEMA_V2:
                connection.execute(statement)
            version = 2
        if version == 2:
            for table, column, kind in V3_COLUMNS:
                connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")
            connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        elif version != SCHEMA_VERSION:
            raise RuntimeError(f"unsupported schema user_version={version}; "
                               f"expected {SCHEMA_VERSION}")
        connection.execute("COMMIT")
    except Exception:
        connection.execute("ROLLBACK")
        raise


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def iso(seconds: Optional[float] = None) -> str:
    moment = datetime.fromtimestamp(time.time() if seconds is None else seconds, timezone.utc)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def read_text(path: str) -> Optional[str]:
    if not path:
        return None
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return None


def read_bytes(path: str) -> Optional[bytes]:
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except OSError:
        return None


def temp_roots() -> set:
    roots = {tempfile.gettempdir(), "/tmp", os.environ.get("TMPDIR", "")}
    return {os.path.realpath(root) for root in roots if root}


def group(directory: str, use_env: bool = True) -> Optional[Tuple[str, str]]:
    """(run id, skill) for the run a lane or finish belongs to; None for standalone."""
    if use_env and os.environ.get("PLX_TRACE_RUN"):
        return os.environ["PLX_TRACE_RUN"], os.environ.get("PLX_TRACE_SKILL") or "unattributed"
    real = os.path.realpath(directory)
    name = os.path.basename(real)
    match = RUN_DIR_RE.fullmatch(name)
    if match:
        return name, match.group(1)
    if os.path.dirname(real) in temp_roots():
        # A fresh temp dir per skill run groups its lanes; `finish` names the skill.
        return f"tmp-{name}-{hashlib.sha256(real.encode()).hexdigest()[:8]}", "unattributed"
    return None


def plugin_version(root: str) -> Optional[str]:
    for manifest in (".claude-plugin/plugin.json", ".codex-plugin/plugin.json", "plugin.json"):
        try:
            with open(os.path.join(root, manifest), encoding="utf-8") as handle:
                return json.load(handle).get("version")
        except (OSError, ValueError):
            continue
    return None


def failure_class(rc: int, log: Optional[str]) -> Optional[str]:
    if rc == 0:
        return None
    fixed = {2: "usage", 3: "auth", 4: "protocol", 130: "interrupted", 143: "interrupted"}
    if rc in fixed:
        return fixed[rc]
    tail = (log or "")[-LOG_TAIL:]
    for name, pattern in FAILURES:
        if re.search(pattern, tail, re.IGNORECASE):
            return name
    return "engine"


def open_run(connection, run_id: str, skill: str, started_at: str, repo: Optional[str],
             version: Optional[str]) -> None:
    connection.execute(
        """INSERT INTO runs (id, skill, started_at, host, repo, caller, plugin_version)
        VALUES (?, ?, ?, 'unknown', ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            started_at = MIN(runs.started_at, excluded.started_at),
            skill = CASE WHEN runs.skill = 'unattributed' THEN excluded.skill ELSE runs.skill END,
            repo = COALESCE(runs.repo, excluded.repo),
            plugin_version = COALESCE(runs.plugin_version, excluded.plugin_version)""",
        (run_id, skill, started_at, repo, os.environ.get("PLX_TRACE_CALLER") or "user", version))


# --------------------------------------------------------------------------- #
# Recording
# --------------------------------------------------------------------------- #


def record_lane(lane, rc: int, usage: Optional[dict]) -> None:
    """Best effort: a recording failure prints one line and never changes rc."""
    if usage is None:  # never launched
        return
    try:
        path = database()
        if path:
            _record_lane(path, lane, rc, usage)
    except Exception as exc:
        print(f"plx-engine: trace capture failed (non-fatal): {exc}", file=sys.stderr)


def _record_lane(path: str, lane, rc: int, usage: dict) -> None:
    grouped = group(os.path.dirname(lane.prompt))
    run_id, skill = grouped or (f"{iso()[:19].replace('-', '').replace(':', '')}Z-"
                                f"standalone-{uuid.uuid4().hex}", "standalone-lane")
    started_at, ended_at = iso(lane.start_time), iso()
    prompt = read_text(lane.sent_prompt or lane.exec_prompt)
    if lane.engine == "claude" and lane.rubric_file:
        # Claude takes the rubric as a system-prompt append; store both halves.
        prompt = (f"## Parallax system rubric\n{read_text(lane.rubric_file) or ''}\n\n"
                  f"## Parallax user prompt\n{prompt or ''}")
    raw = read_bytes(lane.log)
    trace = raw.decode("utf-8", "replace") if raw is not None else None
    trace_sha = hashlib.sha256(raw).hexdigest() if raw is not None else None
    output = read_text(lane.out)
    label = os.environ.get("PLX_TRACE_LABEL")
    if not label and not lane.stdout and lane.out:
        label = re.sub(r"(\.out)?\.md$", "", os.path.basename(lane.out))
    role = lane.rubric or "adhoc"
    served = usage.get("served_models")
    connection = connect(path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        open_run(connection, run_id, skill, started_at, lane.repo,
                 plugin_version(lane.plugin_root))
        connection.execute(
            """INSERT INTO lanes (id, run_id, role, engine, model, effort, mode, routing_reason,
                started_at, ended_at, duration_ms, exit_code, prompt, trace, final_output,
                trace_sha256, label, attempt, web, failure_class, served_models,
                prompt_tokens, cached_tokens, completion_tokens, reasoning_tokens, cost_usd,
                num_turns)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (f"{time.time_ns()}-{role}-{os.getpid()}-{uuid.uuid4().hex}", run_id, role,
             lane.engine, lane.model, lane.effort or "", lane.mode,
             f"rubric:{lane.rubric}" if lane.rubric else f"role:{role}", started_at, ended_at,
             max(0, int((time.time() - lane.start_time) * 1000)), rc, prompt, trace,
             output, trace_sha, label,
             int(os.environ.get("PLX_TRACE_ATTEMPT") or 1), int(lane.web),
             failure_class(rc, trace), json.dumps(served) if served else None,
             usage.get("prompt_tokens"), usage.get("cached_tokens"),
             usage.get("completion_tokens"), usage.get("reasoning_tokens"),
             usage.get("cost_usd"), usage.get("num_turns")))
        if grouped is None:
            connection.execute("UPDATE runs SET ended_at = ?, outcome = ?, "
                               "verification = 'not-run' WHERE id = ?",
                               (ended_at, "pass" if rc == 0 else "fail", run_id))
        connection.execute("COMMIT")
    except Exception:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise
    finally:
        connection.close()


def finish_run(*, skill: str, host: str, outcome: str, verification: str,
               run_id: Optional[str] = None, run_dir: str = "", repo: str = "",
               host_model: str = "", task: Optional[str] = None,
               routing_summary: Optional[str] = None, report: Optional[str] = None,
               evaluation: Optional[str] = None, outcome_detail: Optional[str] = None,
               host_trace: Optional[str] = None, plugin_root: str = "") -> bool:
    """Close (or create) a run. Returns False when capture is off."""
    path = database()
    if not path:
        return False
    if evaluation is not None:
        json.loads(evaluation)  # reject invalid JSON before touching the database
    if not run_id:
        grouped = group(run_dir, use_env=False) if run_dir else None
        if run_dir and grouped is None:
            raise RuntimeError(f"--run-dir is not a plx-<skill>.<suffix> or fresh temp "
                               f"directory: {run_dir}")
        run_id = grouped[0] if grouped else (
            f"{iso()[:19].replace('-', '').replace(':', '')}Z-{skill}-{uuid.uuid4().hex}")
    ended_at = iso()
    connection = connect(path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        open_run(connection, run_id, skill, ended_at, repo or None,
                 plugin_version(plugin_root) if plugin_root else None)
        connection.execute(
            """UPDATE runs SET skill = ?, ended_at = ?, host = ?, host_model = ?,
                task = COALESCE(?, task), routing_summary = COALESCE(?, routing_summary),
                outcome = ?, verification = ?, final_report = COALESCE(?, final_report),
                evaluation_json = COALESCE(?, evaluation_json),
                outcome_detail = COALESCE(?, outcome_detail),
                host_trace = COALESCE(?, host_trace)
            WHERE id = ?""",
            (skill, ended_at, host, host_model or None, task, routing_summary, outcome,
             verification, report, evaluation, outcome_detail, host_trace, run_id))
        connection.execute("COMMIT")
    except Exception:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise
    finally:
        connection.close()
    return True


# --------------------------------------------------------------------------- #
# plx-eval command
# --------------------------------------------------------------------------- #


def parser(prog: str) -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(prog=prog, description=(
        "Opt-in local trace capture for Parallax. Lanes record themselves; skills call "
        "`finish` once at the end. A no-op when PLX_TRACE_DB is unset."))
    commands = top.add_subparsers(dest="command", required=True)
    finish = commands.add_parser("finish", help="close a skill run with its outcome")
    finish.add_argument("--skill", required=True)
    finish.add_argument("--host", required=True,
                        choices=("claude", "codex", "antigravity", "grok", "unknown"))
    finish.add_argument("--outcome", required=True, choices=OUTCOMES)
    finish.add_argument("--verification", required=True, choices=VERIFICATIONS)
    finish.add_argument("--run-dir", default="", help="the skill's temp dir holding lane prompts")
    finish.add_argument("--repo", default="")
    finish.add_argument("--host-model", default="")
    finish.add_argument("--outcome-detail", help="e.g. research-negative, deferred, baseline-red")
    for name in ("task", "shape", "report", "evaluation"):
        finish.add_argument(f"--{name}-file", default="")
    commands.add_parser("doctor", help="show where capture writes and check the database")
    return top


def main(argv: List[str], prog: str = "plx-eval") -> int:
    opts = parser(prog).parse_args(argv)
    if opts.command == "finish" and not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", opts.skill):
        print(f"{prog}: --skill must be lowercase letters, digits or dashes", file=sys.stderr)
        return 2
    try:
        if opts.command == "doctor":
            return doctor()
        files = {name: getattr(opts, f"{name}_file") for name in ("task", "shape", "report",
                                                                  "evaluation")}
        for name, value in files.items():
            if value and not os.path.isfile(value):
                print(f"{prog}: --{name}-file not found: {value}", file=sys.stderr)
                return 2
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
        finish_run(skill=opts.skill, host=opts.host, outcome=opts.outcome,
                   verification=opts.verification, run_dir=opts.run_dir,
                   repo=os.path.abspath(opts.repo) if opts.repo else "",
                   host_model=opts.host_model, task=read_text(files["task"]),
                   routing_summary=read_text(files["shape"]), report=read_text(files["report"]),
                   evaluation=read_text(files["evaluation"]),
                   outcome_detail=opts.outcome_detail, plugin_root=root)
    except Exception as exc:
        print(f"{prog}: recording failed: {exc}", file=sys.stderr)
        return 1
    return 0


def doctor() -> int:
    path = database()
    if not path:
        print("plx-eval doctor: disabled (PLX_TRACE_DB unset)")
        return 0
    connection = connect(path)
    try:
        integrity = connection.execute("PRAGMA quick_check").fetchone()[0]
        runs = connection.execute("SELECT COUNT(*) FROM runs").fetchone()[0]
        lanes = connection.execute("SELECT COUNT(*) FROM lanes").fetchone()[0]
        last = connection.execute("SELECT MAX(started_at) FROM lanes").fetchone()[0]
    finally:
        connection.close()
    print(f"plx-eval doctor: {integrity} — destination={path} schema=v{SCHEMA_VERSION} "
          f"runs={runs} lanes={lanes} last_lane={last}")
    return 0 if integrity == "ok" else 1
