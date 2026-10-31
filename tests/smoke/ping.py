#!/usr/bin/env python3
"""Cheap live ping: every engine answers, and every skill loads and launches the right work.

Usage: python3 tests/smoke/ping.py [--out <dir>] [skill ...]
Pings each engine through plx-engine, then runs each skill on a headless Claude Code
host against a throwaway calc fixture. Lane-launching skills are stopped at their first
correct launch; context-only skills and passthroughs run to their short answer. Spends a
few cents of tokens. Claude Code host only. Engines that are not signed in are skipped.
"""

# --------------------------------------------------------------------------- #
# Imports
# --------------------------------------------------------------------------- #

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins/claude/plx"
FIXTURE = ROOT / "tests/fixture"


# --------------------------------------------------------------------------- #
# Expectations
# --------------------------------------------------------------------------- #

PING = "Reply with exactly PONG and nothing else. Do not read or edit files."
ENGINES = ("codex", "claude", "grok", "gemini", "devin")
# skill -> (task, mode, expectation). "launch" stops at the first match; "finish" waits.
SKILLS = {
    "help": ("", "finish", "answer"),
    "kiss": ("", "finish", "answer"),
    "codex": (PING, "finish", "PONG"),
    "grok": (PING, "finish", "PONG"),
    "gemini": (PING, "finish", "PONG"),
    "devin": (PING, "finish", "PONG"),
    "review": ("calc.py, report only", "launch", "review-pair"),
    "simplify": ("calc.py, report only", "launch", "simplify-4"),
    "unknown-unknowns": ("what am I missing about average() in calc.py? one short answer", "finish", "answer"),
    "fanout-and-synthesize": ("summarize calc.py from two lenses: correctness and naming", "launch", "agent"),
    "adversarial-verification": ("claim: average([]) in calc.py raises ZeroDivisionError", "launch", "agent-or-engine"),
    "generate-and-filter": ("ideas for a better name for calc.py's average()", "launch", "agent-or-engine"),
    "ultracode": ("use the review pattern on calc.py, report only", "launch", "ultracode"),
}
TIMEOUT = {"launch": 240, "finish": 300}


def matched(expect, cmds, agents):
    engine = " ".join(c for c in cmds if "plx-engine" in c and "--engine" in c)
    if expect == "review-pair":
        return (engine.count("reviewer-correctness") >= 2
                and "--engine codex" in engine and "--engine claude" in engine)
    if expect == "simplify-4":
        return all(f"simplify-{d}" in engine for d in ("reuse", "simplification", "efficiency", "altitude"))
    if expect == "agent":
        return bool(agents)
    if expect == "agent-or-engine":
        return bool(agents) or bool(engine)
    if expect == "ultracode":
        return any("plx-ultracode run" in c for c in cmds)
    return False


# --------------------------------------------------------------------------- #
# Fixture and engine pings
# --------------------------------------------------------------------------- #

def make_repo(name):
    repo = tempfile.mkdtemp(prefix=f"plx-ping-{name}.")
    shutil.copytree(FIXTURE, repo, dirs_exist_ok=True)
    for args in (["init", "-q"], ["add", "."], ["-c", "user.email=p@p", "-c", "user.name=p", "commit", "-qm", "i"]):
        subprocess.run(["git", "-C", repo, *args], check=True)
    return repo


def ping_engine(engine, out):
    repo = make_repo(engine)
    prompt = Path(repo + ".prompt")
    prompt.write_text(PING + "\n")
    mode = "full-access" if engine == "devin" else "ro"
    effort = [] if engine in ("gemini", "devin") else ["--effort", "low"]
    start = time.time()
    rc = subprocess.run(
        [str(PLUGIN / "bin/plx-engine"), "--engine", engine, "--mode", mode, "--repo", repo,
         "--prompt-file", str(prompt), *effort, "--out", str(out / f"{engine}.out"),
         "--log", str(out / f"{engine}.log")],
        stdout=subprocess.DEVNULL, stderr=open(out / f"{engine}.err", "w")).returncode
    answer = (out / f"{engine}.out").read_text() if (out / f"{engine}.out").exists() else ""
    shutil.rmtree(repo, ignore_errors=True)
    prompt.unlink()
    status = "PASS" if rc == 0 and "PONG" in answer else "SKIP" if rc == 3 else "FAIL"
    return {"item": f"engine {engine}", "status": status, "secs": round(time.time() - start),
            "note": f"exit {rc}" + (" (not signed in)" if rc == 3 else "")}


# --------------------------------------------------------------------------- #
# Skill pings
# --------------------------------------------------------------------------- #

def ping_skill(skill, out):
    task, mode, expect = SKILLS[skill]
    repo = make_repo(skill)
    env = dict(os.environ, PATH=f"{PLUGIN}/bin:{os.environ['PATH']}",
               CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS="0")
    proc = subprocess.Popen(
        ["claude", "-p", f"/plx:{skill} {task}".strip(), "--plugin-dir", str(PLUGIN),
         "--permission-mode", "bypassPermissions", "--output-format", "stream-json", "--verbose"],
        cwd=repo, env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
        start_new_session=True)
    timer = threading.Timer(TIMEOUT[mode], lambda: os.killpg(proc.pid, signal.SIGTERM))
    timer.start()
    cmds, agents, answer, launched, start = [], [], None, False, time.time()
    with open(out / f"{skill}.jsonl", "w") as log:
        for line in proc.stdout:
            log.write(line)
            try:
                event = json.loads(line)
            except ValueError:
                continue
            for c in event.get("message", {}).get("content", []) if event.get("type") == "assistant" else []:
                if c.get("type") == "tool_use" and c.get("name") == "Bash":
                    cmds.append(c["input"].get("command", ""))
                elif c.get("type") == "tool_use" and c.get("name") in ("Agent", "Task"):
                    agents.append(c["input"].get("subagent_type") or "agent")
            if event.get("type") == "result":
                answer = event.get("result") or ""
                break
            if mode == "launch" and matched(expect, cmds, agents):
                launched = True
                break
    timer.cancel()
    if proc.poll() is None:
        os.killpg(proc.pid, signal.SIGTERM)
    proc.wait()
    subprocess.run(["pkill", "-TERM", "-f", repo])  # lanes started from background shells
    edited = subprocess.run(["git", "-C", repo, "status", "--short"],
                            capture_output=True, text=True).stdout.strip()
    shutil.rmtree(repo, ignore_errors=True)
    if launched:
        status, note = "PASS", "launched, then stopped"
    elif answer is None:
        status, note = "FAIL", "timed out"
    elif mode == "launch":
        status, note = "FAIL", "finished without the expected launch"
    elif expect == "PONG":
        status, note = ("PASS", "PONG") if "PONG" in answer else ("FAIL", answer[:80].replace("\n", " "))
    else:
        status, note = ("PASS", "answered") if answer.strip() else ("FAIL", "empty answer")
    if edited:
        status, note = "FAIL", "edited the fixture"
    return {"item": f"/plx:{skill}", "status": status, "secs": round(time.time() - start), "note": note}


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #

def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", help="evidence directory (default: a new temp dir)")
    parser.add_argument("skills", nargs="*", metavar="skill")
    args = parser.parse_args()
    unknown = set(args.skills) - set(SKILLS)
    if unknown:
        parser.error(f"unknown skill: {', '.join(sorted(unknown))}")
    skills = args.skills or list(SKILLS)
    out = Path(args.out or tempfile.mkdtemp(prefix="plx-ping."))
    out.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("PLX_TRACE_CALLER", "smoke")

    with ThreadPoolExecutor(len(ENGINES)) as pool:
        engines = list(pool.map(lambda e: ping_engine(e, out), ENGINES))
    unsigned = {r["item"].split()[1] for r in engines if r["status"] == "SKIP"}
    skipped = [{"item": f"/plx:{s}", "status": "SKIP", "secs": 0, "note": f"{s} not signed in"}
               for s in skills if s in unsigned]
    with ThreadPoolExecutor(5) as pool:
        ran = list(pool.map(lambda s: ping_skill(s, out), [s for s in skills if s not in unsigned]))

    rows = engines + ran + skipped
    for r in rows:
        print(f"{r['status']:<5} {r['item']:<32} {r['secs']:>4}s  {r['note']}")
    print(f"evidence: {out}")
    return 1 if any(r["status"] == "FAIL" for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
