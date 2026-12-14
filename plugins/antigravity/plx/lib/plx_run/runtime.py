"""plx-run runtime: run one checked script, every agent() a plx-engine lane.

Threads wait on blocking plx-engine subprocesses; only the leaf subprocess holds the
concurrency semaphore, so nested parallel()/pipeline() can never starve a pool.
Every call is journaled by a content key, so a resumed run replays finished lanes.

USAGE:
    from plx_run.runtime import Run
    run = Run(run_dir, repo="/abs/repo", host="claude", args={}, budget=None,
              cache={}, concurrency=12)
    result = run.execute(meta, code)        # the script's return value
"""

from __future__ import annotations

import builtins
import collections
import contextlib
import functools
import hashlib
import inspect
import json
import os
import signal
import subprocess
import sys
import textwrap
import threading
import types

from plx_engine.cli import DEFAULTS
from plx_engine.lane import document
from plx_engine.models import engine_for
from plx_engine.trace import failure_class, read_text

from .check import SAFE_NAMES, CheckError, check_schema, extract, load

# --------------------------------------------------------------------------- #
# Limits, paths and prompt text
# --------------------------------------------------------------------------- #

CAP = max(1, min(16, (os.cpu_count() or 4) - 2))
MAX_AGENTS, MAX_ITEMS = 1000, 4096
ENGINES = ("claude", "codex", "grok", "gemini", "devin")
PREFIXES = (("claude-", "claude"), ("gpt-", "codex"), ("grok-", "grok"), ("gemini-", "gemini"),
            ("swe-", "devin"))
# Full host access: only shipped workflows run by name, and only on these transports.
FULL_ARGS = {"codex": ["--mode", "rw", "--codex-passthrough-full-access"],
             "claude": ["--mode", "rw", "--claude-passthrough-full-access"],
             "devin": ["--mode", "full-access"]}
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
PLX_ENGINE = os.path.join(ROOT, "bin", "plx-engine")
PATTERNS = os.path.join(os.path.dirname(os.path.realpath(__file__)), "patterns")
OVERRIDE_KEYS = ("engine", "model", "models", "effort")

CONTRACT = ("\n\n## Return contract\nYour final message is returned verbatim to a program, "
            "not shown to a person. Return the result itself, with no preamble.")
SCHEMA_TAIL = ("\nReturn ONLY one JSON object (no prose, no code fence) that is valid against "
               "this JSON Schema:\n{schema}")
REPAIR = ("Reformat the answer below as ONE JSON object valid against the schema. Add no new "
          "facts; keep every value the answer supports.\n\n## Schema\n{schema}\n\n"
          "## Validation errors\n{errors}\n\n## Answer\n{text}")

Spec = collections.namedtuple("Spec", "engine model effort mode rubric web")


class ScriptError(BaseException):
    """A script bug (bad option, bad schema, caps): aborts the run, never becomes None."""


class Cancelled(BaseException):
    """The run is stopping."""


class BudgetExceeded(Exception):
    pass


class AgentCapReached(Exception):
    pass


class WorkflowError(Exception):
    pass


class LaneFailed(Exception):
    def __init__(self, reason, detail):
        super().__init__(detail)
        self.reason = reason


# --------------------------------------------------------------------------- #
# Budget
# --------------------------------------------------------------------------- #


class Budget:
    """Output tokens across vendors; cached replays cost nothing."""

    def __init__(self, total):
        self.total = total
        self.tokens = self.unknown_tokens = self.unknown_cost = 0
        self.cost = 0.0

    def spent(self):
        return self.tokens

    def remaining(self):
        return float("inf") if self.total is None else max(0, self.total - self.tokens)

    def charge(self, engine, usage):
        out = usage.get("completion_tokens")
        if out is None:
            self.unknown_tokens += 1
        else:
            self.tokens += out
        if usage.get("cost_usd") is None:
            self.unknown_cost += 1
        else:
            self.cost += usage["cost_usd"]


# --------------------------------------------------------------------------- #
# Run
# --------------------------------------------------------------------------- #


class Run:
    def __init__(self, run_dir, repo, host, args, budget, cache, concurrency=CAP,
                 skill="ultracode", trusted=False):
        self.dir, self.repo, self.host, self.args = run_dir, repo, host, args
        self.skill, self.trusted = skill, trusted
        self.run_id = os.path.basename(run_dir)
        self.budget, self.cache = Budget(budget), cache
        self.cap = max(1, min(concurrency, CAP))
        self.sem = threading.BoundedSemaphore(self.cap)
        self.lock, self.rw_lock = threading.Lock(), threading.Lock()
        self.cancel = threading.Event()
        self.live, self.unavailable = set(), set()
        self.seen = collections.Counter()
        self.count = self.cached = 0
        self.failures, self.overrides, self.logs, self.web_lanes = [], [], [], 0
        self.phase_title = None
        os.makedirs(os.path.join(run_dir, "lanes"), exist_ok=True)
        self.journal = open(os.path.join(run_dir, "journal.jsonl"), "a", encoding="utf-8")
        threading.Thread(target=self.reap, daemon=True).start()

    # ---- journal and progress ------------------------------------------------

    def event(self, kind, **fields):
        with self.lock:
            self.journal.write(json.dumps(dict(type=kind, **fields), ensure_ascii=False) + "\n")
            self.journal.flush()

    def say(self, line):
        with self.lock:
            print(line, flush=True)

    # ---- script API ------------------------------------------------------------

    def api(self, prefix="", args=None, nested=False):
        """Script globals. A child workflow gets its own key prefix and no workflow()."""
        budget = types.SimpleNamespace(total=self.budget.total, spent=self.budget.spent,
                                       remaining=self.budget.remaining)

        def agent(prompt, **opts):
            return self.agent(prompt, prefix, **opts)

        def workflow(ref, args=None):
            if nested:
                raise ScriptError("workflow() nests one level only")
            return self.workflow(ref, args)

        return dict(agent=agent, parallel=self.parallel, pipeline=self.pipeline,
                    phase=self.phase, log=self.log, workflow=workflow,
                    args=self.args if not nested else args,
                    budget=budget, host=self.host, dedent=textwrap.dedent,
                    json=types.SimpleNamespace(loads=json.loads, dumps=json.dumps),
                    WorkflowError=WorkflowError, BudgetExceeded=BudgetExceeded,
                    AgentCapReached=AgentCapReached)

    def execute(self, meta, code, api=None):
        scope = {"__builtins__": {n: getattr(builtins, n) for n in SAFE_NAMES}}
        scope.update(api or self.api())
        exec(code, scope)
        return scope["__plx_script__"]()

    def phase(self, title):
        if self.cancel.is_set():
            raise Cancelled()
        self.phase_title = str(title)
        self.event("phase", title=self.phase_title)
        self.say(f"▸ {self.phase_title}")

    def log(self, message):
        if self.cancel.is_set():
            raise Cancelled()
        message = str(message)
        self.logs.append(message)
        self.event("log", message=message)
        self.say(f"· {message}")

    def agent(self, prompt, prefix="", *, label=None, phase=None, schema=None, engine=None,
              model=None, effort=None, mode="ro", rubric=None, web=False):
        if self.cancel.is_set():
            raise Cancelled()
        spec = self.resolve(engine, model, effort, mode, rubric, web)
        if schema is not None:
            try:
                check_schema(schema)
            except ValueError as exc:
                raise ScriptError(str(exc))
        prompt = str(prompt)
        with self.lock:
            base = digest(prefix, prompt, spec, schema)
            key = f"v1:{base}#{self.seen[base]}"
            self.seen[base] += 1
            hit = key in self.cache
            if not hit:  # cached replays are free: caps and budget gate live lanes only
                if self.count >= MAX_AGENTS:
                    raise AgentCapReached(f"{MAX_AGENTS}-agent cap reached")
                if self.budget.total is not None and self.budget.spent() >= self.budget.total:
                    raise BudgetExceeded(f"budget of {self.budget.total} output tokens spent")
            self.count += 1
            self.cached += hit
            aid = f"a{self.count:03d}"
        label = str(label) if label else (prompt.strip().splitlines() or [aid])[0][:40]
        phase = phase or self.phase_title
        if hit:
            self.event("result", key=key, agentId=aid, label=label, phase=phase,
                       result=self.cache[key], cached=True)
            self.say(f"  = {aid} {label:<28} cached")
            return self.cache[key]
        if spec.engine in self.unavailable:
            return self.fail(key, aid, label, "unavailable", f"{spec.engine} not signed in")
        self.event("started", key=key, agentId=aid, label=label, phase=phase, **spec._asdict())
        self.say(f"  + {aid} {label:<28} {spec.engine} {spec.model} {spec.effort or '-'} "
                 f"{spec.mode}{' web' if spec.web else ''}")
        if spec.web:
            with self.lock:
                self.web_lanes += 1
        brief = prompt + CONTRACT
        if schema is not None:
            brief += SCHEMA_TAIL.format(schema=json.dumps(schema, indent=1))
        try:
            text = self.lane(aid, brief, spec, label=label)
            result = text if schema is None else self.structured(aid, text, schema, spec)
        except LaneFailed as exc:
            return self.fail(key, aid, label, exc.reason, str(exc))
        self.event("result", key=key, agentId=aid, label=label, result=result)
        self.say(f"  ✓ {aid} {label}")
        return result

    def fail(self, key, aid, label, reason, detail):
        with self.lock:
            self.failures.append(dict(agentId=aid, label=label, reason=reason, detail=detail))
        self.event("failed", key=key, agentId=aid, label=label, reason=reason, detail=detail)
        self.say(f"  ✗ {aid} {label} → null ({detail})")
        return None

    def resolve(self, engine, model, effort, mode, rubric, web):
        if engine is None:
            engine = engine_for(model) or next(
                (e for p, e in PREFIXES if model and model.startswith(p)), None)
            if engine is None and model:
                raise ScriptError(f"can't infer the engine for model {model!r}: pass engine=")
            engine = engine or {"claude": "claude", "codex": "codex",
                                "antigravity": "gemini"}.get(self.host, "claude")
        if engine not in ENGINES:
            raise ScriptError(f"engine must be one of {', '.join(ENGINES)}, got {engine!r}")
        if mode not in ("ro", "rw", "full"):
            raise ScriptError(f"mode must be 'ro', 'rw' or 'full', got {mode!r}")
        if mode == "full":
            if not self.trusted:
                raise ScriptError("mode='full' is reserved for shipped workflows run by --name")
            if engine not in FULL_ARGS or rubric or web:
                raise ScriptError("mode='full' needs a rubric-free, web-free codex, claude or "
                                  "devin lane")
        elif engine == "devin":
            raise ScriptError("devin lanes run only with mode='full'")
        if rubric and not os.path.isfile(os.path.join(ROOT, "prompts", f"{rubric}.md")):
            raise ScriptError(f"no such rubric: {rubric}")
        default_model, default_effort = DEFAULTS[engine]
        effort = (effort or default_effort) if default_effort else ""
        return Spec(engine, model or default_model, effort, mode, rubric or "", bool(web))

    # ---- lanes -----------------------------------------------------------------

    def lane(self, aid, brief, spec, retry=True, label=""):
        path = os.path.join(self.dir, "lanes", aid)
        with open(path + ".brief.md", "w", encoding="utf-8") as handle:
            handle.write(brief)
        argv = [sys.executable, PLX_ENGINE, "--engine", spec.engine]
        argv += FULL_ARGS[spec.engine] if spec.mode == "full" else ["--mode", spec.mode]
        argv += ["--repo", self.repo, "--prompt-file", path + ".brief.md", "--model", spec.model,
                "--out", path + ".out.md", "--log", path + ".log"]
        argv += ["--effort", spec.effort] if spec.effort else []
        argv += ["--rubric", spec.rubric] if spec.rubric else []
        argv += ["--web"] if spec.web else []
        writer = self.rw_lock if spec.mode != "ro" else contextlib.nullcontext()
        with writer, self.sem:  # a queued writer must not hold a concurrency slot
            if self.cancel.is_set():
                raise Cancelled()
            # Opt-in trace capture files this lane under the run, by label and attempt.
            env = dict(os.environ, PLX_TRACE_RUN=self.run_id, PLX_TRACE_SKILL=self.skill,
                       PLX_TRACE_LABEL=label or aid, PLX_TRACE_ATTEMPT="2" if not retry else "1")
            with open(path + ".err", "wb") as err:
                proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, env=env,
                                        stdout=subprocess.DEVNULL, stderr=err)
            with self.lock:
                self.live.add(proc)
            if self.cancel.is_set():  # stop() may have snapshotted live just before the add
                proc.send_signal(signal.SIGTERM)
            rc = proc.wait()
            with self.lock:
                self.live.discard(proc)
        usage = document(path + ".usage.json")
        with self.lock:
            self.budget.charge(spec.engine, usage)
        if rc == 0:
            with open(path + ".out.md", encoding="utf-8", errors="replace") as handle:
                return handle.read()
        if rc in (130, 143) or self.cancel.is_set():
            raise Cancelled()
        if rc == 4:  # Devin transient failure: the host reconciles before any rerun
            raise LaneFailed("transient", f"{spec.engine} transient failure (exit 4), log {path}.log")
        if rc == 1 and retry and spec.mode != "full":  # a full-access replay could repeat side effects
            # A bad model ID or exhausted credit fails the same way twice: don't respawn.
            cause = failure_class(rc, (read_text(path + ".log") or "") + (read_text(path + ".err") or ""))
            if cause in ("model", "quota"):
                raise LaneFailed(cause, f"{spec.engine} {cause} failure, not retried: {tail(path + '.err')}")
            self.say(f"  ↻ {aid} exit 1, respawning once")
            return self.lane(aid + "r", brief, spec, retry=False, label=label)
        if rc == 2:
            raise ScriptError(f"plx-engine usage error: {tail(path + '.err')}")
        if rc == 3:
            with self.lock:
                self.unavailable.add(spec.engine)
            self.say(f"warn: {spec.engine} not signed in; further {spec.engine} lanes return null")
            raise LaneFailed("auth", f"{spec.engine} not signed in")
        raise LaneFailed("exit", f"plx-engine exit {rc}: {tail(path + '.err')} (log {path}.log)")

    def structured(self, aid, text, schema, spec):
        value, errors = extract(text, schema)
        if not errors:
            return value
        self.say(f"  ↻ {aid} output not valid JSON for the schema, one repair lane")
        fix = spec._replace(effort="low" if spec.effort else "", mode="ro", rubric="", web=False)
        brief = REPAIR.format(schema=json.dumps(schema, indent=1), errors="\n".join(errors[:20]),
                              text=text[-60000:]) + CONTRACT
        value, errors = extract(self.lane(aid + "f", brief, fix, label=f"{aid}:repair"), schema)
        if errors:
            raise LaneFailed("schema", f"schema repair failed: {errors[0]}")
        return value

    def stop(self, *_):
        """Safe in a signal handler: takes no lock. The reaper thread stops the engines."""
        self.cancel.set()

    def reap(self):
        """Once cancelled, SIGTERM every live engine; plx-engine records usage on the way out."""
        self.cancel.wait()
        with self.lock:
            procs = list(self.live)
        for proc in procs:
            with contextlib.suppress(OSError):
                proc.send_signal(signal.SIGTERM)

    # ---- fan-out ---------------------------------------------------------------

    def spawn(self, thunks):
        if len(thunks) > MAX_ITEMS:
            raise ScriptError(f"{len(thunks)} items exceeds the {MAX_ITEMS}-item cap")
        out, fatal = [None] * len(thunks), []

        def go(index, thunk):
            try:
                out[index] = thunk()
            except Exception as exc:
                self.event("error", message=f"item {index}: {type(exc).__name__}: {exc}")
                self.say(f"  ! item {index}: {type(exc).__name__}: {exc} → null")
            except BaseException as exc:
                fatal.append(exc)
                self.cancel.set()

        threads = [threading.Thread(target=go, args=(i, t), daemon=True)
                   for i, t in enumerate(thunks)]
        for thread in threads:
            thread.start()
        for thread in threads:
            while thread.is_alive():
                thread.join(0.25)  # the main thread stays responsive to signals
        if fatal:
            raise next((e for e in fatal if isinstance(e, ScriptError)), fatal[0])
        return out

    def parallel(self, items, fn=None):
        items = list(items)
        if fn is None:
            return self.spawn(items)
        return self.spawn([functools.partial(call, fn, x, i) for i, x in enumerate(items)])

    def pipeline(self, items, *stages):
        def chain(index, item):
            value = item
            for stage in stages:
                value = call(stage, value, item, index)
                if value is None:
                    return None  # a None stage result ends this item
            return value
        return self.spawn([functools.partial(chain, i, x) for i, x in enumerate(list(items))])

    # ---- nested workflows ------------------------------------------------------

    def workflow(self, ref, args=None):
        try:
            name, path, source = load_ref(ref)
            meta, code = load(source, path)
        except (OSError, CheckError, ValueError) as exc:
            raise WorkflowError(str(exc))
        self.check_override(meta["name"], args)
        self.say(f"▸ {meta['name']}")
        return self.execute(meta, code, self.api(prefix=meta["name"], args=args, nested=True))

    def check_override(self, name, args):
        record = override(name, args)
        if record:
            self.overrides.append(record)
            self.event("override", **record)
            self.say(f"· override {name}: {record['chosen']} ({record['reason']})")


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def override(name, args):
    """Pattern defaults change only with a stated reason; returns the record to keep."""
    if not isinstance(args, dict) or not os.path.isfile(os.path.join(PATTERNS, name + ".py")):
        return None
    chosen = {k: args[k] for k in OVERRIDE_KEYS if k in args}
    if not chosen:
        return None
    reason = "user-named" if name in ("multi", "ask") else str(args.get("reason") or "").strip()
    if not reason:
        raise WorkflowError(f"pattern {name}: overriding {', '.join(chosen)} needs a 'reason'")
    return dict(workflow=name, chosen=chosen, reason=reason)


def digest(prefix, prompt, spec, schema):
    """Content key: prompt and resolved lane options; label/phase stay cosmetic."""
    blob = json.dumps(dict(w=prefix, p=prompt, s=schema, **spec._asdict()), sort_keys=True,
                      separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def call(fn, *args):
    """Pass as many positional arguments (prev, item, index) as fn requires; defaulted
    parameters keep their defaults, so `lambda x, p=p:` still sees its captured p."""
    try:
        params = list(inspect.signature(fn).parameters.values())
    except (TypeError, ValueError):
        return fn(*args)
    if any(p.kind == p.VAR_POSITIONAL for p in params):
        return fn(*args)
    needed = sum(1 for p in params if p.default is p.empty
                 and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD))
    return fn(*args[:needed])


def load_ref(ref):
    if isinstance(ref, dict) and "script_path" in ref:
        path = os.path.abspath(os.path.expanduser(ref["script_path"]))
    elif isinstance(ref, str) and ref.replace("-", "").isalnum():
        path = os.path.join(PATTERNS, ref + ".py")
    else:
        raise ValueError(f"workflow ref must be a pattern name or {{'script_path': p}}: {ref!r}")
    if not os.path.isfile(path):
        raise ValueError(f"no such workflow: {ref!r} (looked at {path})")
    with open(path, encoding="utf-8") as handle:
        return os.path.basename(path)[:-3], path, handle.read()


def tail(path, lines=5):
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return " | ".join(handle.read().strip().splitlines()[-lines:])
    except OSError:
        return ""
