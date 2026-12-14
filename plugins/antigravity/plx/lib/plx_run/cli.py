"""plx-run command line: run, check, show, stop, list and finish deterministic workflows.

Run state lives outside the repository under the run home, one folder per repo:
scripts/<name>-<runId>.py plus <runId>/{run.json,journal.jsonl,result.json,lanes/}.

USAGE:
    from plx_run.cli import main
    sys.exit(main(["run", "--host", "claude", "--name", "fanout", "--args", "{...}"]))
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import time
import traceback

from plx_engine import trace
from plx_engine.lane import document

from .check import CheckError, load
from .runtime import (CAP, PATTERNS, ROOT, Cancelled, Run, ScriptError, WorkflowError, override,
                      load_ref)

# --------------------------------------------------------------------------- #
# Paths
# --------------------------------------------------------------------------- #


KEEP_RUNS = 50
RUN_ID = re.compile(r"wf_[0-9a-f]{10}")


def git_root():
    try:
        out = subprocess.run(["git", "rev-parse", "--show-toplevel"], stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, check=True)
        return out.stdout.decode().strip()
    except (OSError, subprocess.CalledProcessError):
        return os.getcwd()


def home_for(repo):
    base = os.environ.get("PLX_RUN_HOME") or os.path.join(
        os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"),
        "parallax", "runs")
    real = os.path.realpath(repo)
    home = os.path.join(os.path.realpath(base), f"{os.path.basename(real)}-"
                        f"{hashlib.sha256(real.encode()).hexdigest()[:8]}")
    if (home + os.sep).startswith(real + os.sep):
        raise SystemExit(fail(f"run home {home} is inside the repo; set PLX_RUN_HOME"))
    return home


def fail(message, code=2):
    print(f"plx-run: {message}", file=sys.stderr)
    return code


# --------------------------------------------------------------------------- #
# run
# --------------------------------------------------------------------------- #


def parse_args_value(raw):
    if raw is None:
        return None
    if raw.startswith("@"):
        with open(raw[1:], encoding="utf-8") as handle:
            raw = handle.read()
    value = json.loads(raw)
    if isinstance(value, str) and value.strip()[:1] in "[{":
        print("warn: --args decoded to a string that looks like JSON; pass the value itself")
    return value


def with_texts(args, texts):
    """Merge each --text KEY=PATH file's contents into the args object."""
    if not texts:
        return args
    if args is None:
        args = {}
    if not isinstance(args, dict):
        raise ValueError("--text needs --args to be a JSON object")
    for item in texts:
        key, sep, path = item.partition("=")
        if not sep or not key:
            raise ValueError(f"--text takes KEY=PATH, got {item!r}")
        with open(path, encoding="utf-8") as handle:
            args[key] = handle.read()
    return args


def parse_budget(raw):
    if raw is None:
        return None
    scale = {"k": 1000, "m": 1000000}.get(raw[-1:].lower(), 1)
    return int(float(raw[:-1] if scale > 1 else raw) * scale)


def read_source(opts):
    if opts.script_path or opts.name:
        try:
            _, path, source = load_ref({"script_path": opts.script_path} if opts.script_path
                                       else opts.name)
        except (OSError, ValueError) as exc:
            raise SystemExit(fail(f"{exc} (see plx-run list)"))
        return path, source, bool(opts.script_path)
    return "<stdin>", sys.stdin.read(), False


def resume_cache(home, run_id, rerun_rw):
    """Merge results along the resumedFrom chain (oldest first), so a resume of a resume
    that failed early still replays every lane any earlier run finished."""
    state = document(os.path.join(home, run_id, "run.json"))
    if not state:
        raise SystemExit(fail(f"no run {run_id} for this repo under {home}"))
    if state.get("status") == "running" and alive(state.get("pid")):
        raise SystemExit(fail(f"{run_id} is still running: plx-run stop {run_id} first"))
    chain, link = [], run_id
    while link and link not in chain:
        chain.append(link)
        link = document(os.path.join(home, link, "run.json")).get("resumedFrom")
    cache, started, done = {}, {}, set()
    for link in reversed(chain):
        for entry in journal(os.path.join(home, link)):
            if entry.get("type") == "result":
                cache[entry["key"]] = entry["result"]
                done.add(entry["key"])
            elif entry.get("type") == "failed":
                done.add(entry["key"])
            elif entry.get("type") == "started":
                started[entry["key"]] = dict(entry, run=link)
    torn = [e for k, e in started.items() if k not in done and e.get("mode") in ("rw", "full")]
    if torn and not rerun_rw:
        lanes = ", ".join(f"{e['label']} ({home}/{e['run']}/lanes/{e['agentId']}.log)" for e in torn)
        raise SystemExit(fail(f"interrupted writing lanes may have left partial edits: {lanes}. "
                              "Inspect the tree, then pass --rerun-interrupted-rw"))
    return cache, state


def journal(run_dir):
    """Journal entries; a torn last line (killed mid-write) is skipped, not fatal."""
    entries = []
    try:
        with open(os.path.join(run_dir, "journal.jsonl"), encoding="utf-8") as handle:
            for line in handle:
                try:
                    entries.append(json.loads(line))
                except ValueError:
                    print(f"warn: skipped unreadable journal line in {run_dir}", file=sys.stderr)
    except OSError:
        pass
    return entries


def alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, TypeError, ValueError):
        return False


def cmd_run(opts):
    repo = os.path.realpath(opts.repo or git_root())
    home = home_for(repo)
    path, source, in_place = read_source(opts)
    record = None
    try:
        meta, code = load(source, path)
        args = with_texts(parse_args_value(opts.args), opts.text)
        if opts.name:
            record = override(meta["name"], args)
    except CheckError as exc:
        return fail("script rejected, nothing launched:\n" + "\n".join(exc.problems))
    except (ValueError, OSError, WorkflowError) as exc:
        return fail(str(exc))
    cache = {}
    if opts.resume:
        cache, old = resume_cache(home, opts.resume, opts.rerun_interrupted_rw)
        if opts.args is None:  # resume replays the same inputs unless told otherwise
            args = with_texts(dict(old.get("args") or {}) if opts.text else old.get("args"),
                              opts.text)
            try:
                record = override(meta["name"], args) if opts.name else record
            except WorkflowError as exc:
                return fail(str(exc))

    run_id = "wf_" + secrets.token_hex(5)
    run_dir = os.path.join(home, run_id)
    if not in_place:
        os.makedirs(os.path.join(home, "scripts"), exist_ok=True)
        path_saved = os.path.join(home, "scripts", f"{meta['name']}-{run_id}.py")
        with open(path_saved, "w", encoding="utf-8") as handle:
            handle.write(source)
        meta, code = load(source, path_saved)
        path = path_saved
    skill = opts.skill or (old.get("skill") if opts.resume else None) or (
        meta["name"] if opts.name else "ultracode")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", skill):
        return fail("--skill must be lowercase letters, digits or dashes")
    prune(home, keep=KEEP_RUNS)
    run = Run(run_dir, repo, opts.host, args, parse_budget(opts.budget), cache, opts.concurrency,
              skill=skill, trusted=meta["name"] == "ask" and shipped("ask", source))
    if record:
        run.overrides.append(record)
        run.event("override", **record)
    start = time.time()
    state = dict(runId=run_id, skill=skill, workflowName=meta["name"], summary=meta["description"],
                 status="running", pid=os.getpid(), host=opts.host, repo=repo, scriptPath=path,
                 args=args, phases=meta.get("phases", []), resumedFrom=opts.resume,
                 startTime=time.strftime("%Y-%m-%dT%H:%M:%S%z"))
    write_state(run_dir, state)
    run.event("launched", runId=run_id, name=meta["name"], scriptPath=path, host=opts.host,
              pid=os.getpid(), resumedFrom=opts.resume,
              scriptSha=hashlib.sha256(source.encode()).hexdigest())
    run.say(f"plx-run {run_id} {meta['name']} · {len(meta.get('phases', []))} phases · "
            f"cap {run.cap} · budget {opts.budget or 'none'} · host {opts.host}")
    run.say(f"script:  {path}\njournal: {run_dir}/journal.jsonl")

    stopped = []
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda n, _f: (stopped.append(n), run.stop()))
    result, rc = None, 0
    try:
        result = run.execute(meta, code)
        if run.cancel.is_set():  # the script swallowed the stop; it is still a stop
            raise Cancelled()
        state["status"] = "completed"
    except Cancelled:
        state["status"], rc = "stopped", 128 + (stopped[0] if stopped else signal.SIGTERM)
    except (Exception, ScriptError) as exc:  # script bug or uncaught exception: resumable
        run.stop()
        state["status"], rc = "failed", 1
        frames = [f for f in traceback.extract_tb(exc.__traceback__)
                  if f.filename == path or f.filename.startswith(PATTERNS)]
        trace = "".join(traceback.format_list(frames)) + f"{type(exc).__name__}: {exc}"
        state["error"] = trace
        print(trace, file=sys.stderr)
    state.update(result=result, agentCount=run.count, cachedCount=run.cached,
                 nullCount=len(run.failures), failures=run.failures,
                 unavailableEngines=sorted(run.unavailable), overrides=run.overrides,
                 logs=run.logs, webLanes=run.web_lanes, durationMs=int((time.time() - start) * 1000),
                 outputTokens=run.budget.tokens, tokensUnknownLanes=run.budget.unknown_tokens,
                 costUsdKnown=round(run.budget.cost, 4), costUnknownLanes=run.budget.unknown_cost)
    write_state(run_dir, state)
    write_json(os.path.join(run_dir, "result.json"), state)
    record_trace(state, source)
    run.journal.close()
    print(f"{'✓' if rc == 0 else '✗'} {state['status']} {state['durationMs'] // 1000}s · "
          f"{run.count} agents ({run.cached} cached, {len(run.failures)} null) · out "
          f"{run.budget.tokens} tok (+{run.budget.unknown_tokens} unknown) · "
          f"${run.budget.cost:.2f} known (+{run.budget.unknown_cost} lanes cost unknown)")
    print(f"result: {run_dir}/result.json")
    print(f"resume: plx-run run --host {opts.host} --repo {repo} --script-path {path} "
          f"--resume {run_id}")
    if rc == 0:
        text = result if isinstance(result, str) else json.dumps(
            result, indent=2, ensure_ascii=False, default=str)
        print("--- result ---\n" + (text if len(text) <= 20000 else
                                     text[:20000] + f"\n… truncated; read `result` in {run_dir}/result.json"))
    return rc


def record_trace(state, source):
    """Opt-in trace capture of the run itself; plx-engine already filed each live lane."""
    status = state["status"]
    outcome = {"completed": "partial" if state["nullCount"] else "pass",
               "stopped": "aborted"}.get(status, "fail")
    try:
        trace.finish_run(run_id=state["runId"], skill=state["skill"], host=state["host"],
                         outcome=outcome, verification="not-run", repo=state["repo"],
                         task=json.dumps(state.get("args"), default=str),
                         routing_summary=f"{state['workflowName']}: {state['summary']}",
                         report=json.dumps(state, indent=1, default=str), outcome_detail=status,
                         host_trace=source, plugin_root=ROOT)
    except Exception as exc:
        print(f"plx-run: trace capture failed (non-fatal): {exc}", file=sys.stderr)


def write_state(run_dir, state):
    write_json(os.path.join(run_dir, "run.json"), state)


def write_json(path, value):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, ensure_ascii=False, default=str)
    os.replace(path + ".tmp", path)


# --------------------------------------------------------------------------- #
# check, show, stop, list
# --------------------------------------------------------------------------- #


def cmd_finish(opts):
    """Attach the host's verdict and final report to a run (trace capture only)."""
    state = document(os.path.join(home_for(os.path.realpath(opts.repo or git_root())),
                                  opts.run_id, "run.json"))
    if not state:
        return fail(f"no run {opts.run_id} for this repo")
    files = {}
    for name in ("report", "evaluation"):
        path = getattr(opts, f"{name}_file")
        if path and not os.path.isfile(path):
            return fail(f"--{name}-file not found: {path}")
        files[name] = trace.read_text(path) if path else None
    try:
        trace.finish_run(run_id=opts.run_id, skill=state.get("skill") or "ultracode",
                         host=state.get("host") or "unknown", outcome=opts.outcome,
                         verification=opts.verification, repo=state.get("repo") or "",
                         host_model=opts.host_model, report=files["report"],
                         evaluation=files["evaluation"], plugin_root=ROOT)
    except Exception as exc:
        return fail(f"recording failed: {exc}", 1)
    return 0


def shipped(name, source):
    """True when `source` is the unmodified shipped workflow `name`."""
    try:
        with open(os.path.join(PATTERNS, name + ".py"), encoding="utf-8") as handle:
            return handle.read() == source
    except OSError:
        return False


def prune(home, keep):
    """Keep the newest `keep` finished runs (and their saved scripts) for this repo."""
    if not os.path.isdir(home):
        return
    def mtime(run_id):
        try:
            return os.path.getmtime(os.path.join(home, run_id))
        except OSError:  # a concurrent start already pruned it
            return 0
    runs = sorted((d for d in os.listdir(home) if RUN_ID.fullmatch(d)), key=mtime, reverse=True)
    for run_id in runs[keep:]:
        run_dir = os.path.join(home, run_id)
        state = document(os.path.join(run_dir, "run.json"))
        if state.get("status") == "running" and alive(state.get("pid")):
            continue
        shutil.rmtree(run_dir, ignore_errors=True)
        scripts = os.path.join(home, "scripts")
        for name in (os.listdir(scripts) if os.path.isdir(scripts) else []):
            if name.endswith(f"-{run_id}.py"):
                with contextlib.suppress(OSError):
                    os.remove(os.path.join(scripts, name))


def cmd_check(opts):
    path, source, _ = read_source(opts)
    try:
        meta, _ = load(source, path)
    except CheckError as exc:
        return fail("script rejected:\n" + "\n".join(exc.problems))
    print(json.dumps(meta, indent=2))
    return 0


def cmd_show(opts):
    run_dir = os.path.join(home_for(os.path.realpath(opts.repo or git_root())), opts.run_id)
    state = document(os.path.join(run_dir, "run.json"))
    if not state:
        return fail(f"no run {opts.run_id} for this repo")
    counts, entries = {}, journal(run_dir)
    for entry in entries:
        kind = "cached" if entry.get("cached") else entry.get("type")
        counts[kind] = counts.get(kind, 0) + 1
    print(f"{opts.run_id} {state.get('workflowName')} · {state.get('status')} · "
          f"started {counts.get('started', 0)} · done {counts.get('result', 0)} · "
          f"cached {counts.get('cached', 0)} · null {counts.get('failed', 0)}")
    if opts.journal:
        print("\n".join(json.dumps(e, ensure_ascii=False) for e in entries[-30:]))
    return 0


def cmd_stop(opts):
    state = document(os.path.join(home_for(os.path.realpath(opts.repo or git_root())),
                                   opts.run_id, "run.json"))
    if state.get("status") != "running" or not alive(state.get("pid")):
        return fail(f"{opts.run_id} is not running")
    os.kill(int(state["pid"]), signal.SIGTERM)
    print(f"sent SIGTERM to {opts.run_id} (pid {state['pid']})")
    return 0


def cmd_list(opts):
    if opts.pattern:
        path = os.path.join(PATTERNS, opts.pattern + ".py")
        if not os.path.isfile(path):
            return fail(f"no such pattern: {opts.pattern}")
        with open(path, encoding="utf-8") as handle:
            print(handle.read(), end="")
        return 0
    for name in sorted(os.listdir(PATTERNS)):
        if name.endswith(".py"):
            with open(os.path.join(PATTERNS, name), encoding="utf-8") as handle:
                meta, _ = load(handle.read(), name)
            print(f"{meta['name']:<10} {meta['description']}"
                  + (f"\n{'':<10} use: {meta['whenToUse']}" if meta.get("whenToUse") else ""))
    home = home_for(os.path.realpath(opts.repo or git_root()))
    runs = sorted((d for d in (os.listdir(home) if os.path.isdir(home) else [])
                   if d.startswith("wf_")),
                  key=lambda d: os.path.getmtime(os.path.join(home, d)))[-10:]
    if runs:
        print("\nrecent runs:")
    for run_id in runs:
        state = document(os.path.join(home, run_id, "run.json"))
        print(f"  {run_id} {state.get('workflowName')} {state.get('status')}")
    return 0


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #


def parser():
    top = argparse.ArgumentParser(prog="plx-run",
                                  description="Deterministic multi-engine workflows (the Parallax engine)")
    sub = top.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run", help="run a script (stdin, --script-path or --name)")
    run.add_argument("--host", choices=["claude", "codex", "antigravity"], required=True)
    run.add_argument("--repo")
    run.add_argument("--script-path")
    run.add_argument("--name", help="a shipped workflow from plx-run list")
    run.add_argument("--skill", help="the skill this run serves, for traces (default: the workflow)")
    run.add_argument("--args", help="JSON value, or @file.json")
    run.add_argument("--text", action="append", metavar="KEY=PATH",
                     help="set args[KEY] to a file's text (repeatable), e.g. prompt=brief.md")
    run.add_argument("--budget", help="output-token ceiling, e.g. 500k")
    run.add_argument("--resume", metavar="RUN_ID")
    run.add_argument("--rerun-interrupted-rw", action="store_true")
    run.add_argument("--concurrency", type=int, default=CAP)
    run.add_argument("stdin", nargs="?", choices=["-"], help="read the script from stdin")
    check = sub.add_parser("check", help="validate a script; spends nothing")
    check.add_argument("--script-path")
    check.add_argument("--name")
    check.add_argument("stdin", nargs="?", choices=["-"])
    for name in ("show", "stop"):
        cmd = sub.add_parser(name)
        cmd.add_argument("run_id")
        cmd.add_argument("--repo")
        if name == "show":
            cmd.add_argument("--journal", action="store_true")
    finish = sub.add_parser("finish", help="record the host's outcome and report for a run")
    finish.add_argument("run_id")
    finish.add_argument("--repo")
    finish.add_argument("--outcome", required=True, choices=trace.OUTCOMES)
    finish.add_argument("--verification", required=True, choices=trace.VERIFICATIONS)
    finish.add_argument("--host-model", default="")
    finish.add_argument("--report-file", default="")
    finish.add_argument("--evaluation-file", default="")
    listing = sub.add_parser("list", help="patterns and recent runs; a name prints its source")
    listing.add_argument("pattern", nargs="?")
    listing.add_argument("--repo")
    return top


def main(argv):
    opts = parser().parse_args(argv)
    try:
        return {"run": cmd_run, "check": cmd_check, "show": cmd_show, "stop": cmd_stop,
                "list": cmd_list, "finish": cmd_finish}[opts.cmd](opts)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 1
