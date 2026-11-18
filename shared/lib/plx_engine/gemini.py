"""Gemini adapter: one headless Antigravity CLI (`agy`) stream-json turn under pinned permissions.

Session-only settings deny shell commands, sandbox escapes, MCP tools, browser
actuation and (without --web) URL reads; `ro` also denies every file write and
`rw` allows writes only inside the repo. Deny rules beat any user or project
allow rule. Headless agy auto-denies anything that would prompt, and waits
forever for a browser sign-in when logged out, so the log is watched for that.
`search_web` has no deny rule and stays available even without --web.

USAGE:
    from plx_engine import gemini
    gemini.run(lane)             # raises SystemExit(1|3) on failure
    gemini.usage(raw_jsonl_path) # normalized usage fields from the stream-json events
"""

from __future__ import annotations

import json
import os
import shutil
import traceback
from pathlib import Path

from .lane import (Lane, append, emit_stderr, encode, events, grep, read_bytes, run_owned, say,
                   show_tail, truncate)

# --------------------------------------------------------------------------- #
# Settings and patterns
# --------------------------------------------------------------------------- #

AUTH_PATTERN = "Authentication required|Please visit the URL to log in|Waiting for authentication"
DENY_ALWAYS = ["command(*)", "unsandboxed(*)", "mcp(*)", "execute_url(*)"]


def settings(mode: str, repo: str, web: bool) -> str:
    deny = list(DENY_ALWAYS)
    allow = []
    if mode == "ro":
        deny.append("write_file(*)")
    else:
        allow.append(f"write_file({os.path.realpath(repo)})")
    if web:
        allow.append("read_url(*)")
    else:
        deny.append("read_url(*)")
    return json.dumps({"agentMode": "", "permissions": {"allow": allow, "deny": deny}})


def stdin_message(prompt: str) -> bytes:
    text = Path(prompt).read_bytes().decode("utf-8", "replace")
    message = {"event": "user", "message": {"role": "user", "content": text}}
    return encode(json.dumps(message) + "\n")


# --------------------------------------------------------------------------- #
# Transport
# --------------------------------------------------------------------------- #


def run(lane: Lane) -> None:
    truncate(lane.out)
    if shutil.which("agy") is None:
        say("plx-engine: Antigravity CLI (agy) not found; install it and sign in by running agy")
        raise SystemExit(1)
    raw = lane.tmp("agy-events.jsonl")
    message = lane.tmp("agy-input.jsonl")
    try:
        Path(message).write_bytes(stdin_message(lane.exec_prompt))
    except Exception:
        emit_stderr(encode(traceback.format_exc()))
        raise SystemExit(1)

    argv = ["agy", "--print=", "--input-format", "stream-json", "--output-format", "stream-json",
            "--settings", settings(lane.mode, lane.repo, lane.web), "--sandbox",
            "--disable-slash-commands", "--model", lane.model]
    if lane.effort:
        argv += ["--effort", lane.effort]
    if lane.mode == "rw":
        argv += ["--mode", "accept-edits"]
    lane.begin(raw)
    with open(message, "rb") as stdin, open(raw, "wb") as out, open(lane.log, "wb") as log:
        rc = run_owned(lane.engine, argv, stdin=stdin, stdout=out, stderr=log, cwd=lane.repo,
                       stop_when=lambda: grep(AUTH_PATTERN, lane.log))
    append(lane.log, read_bytes(raw))
    if grep(AUTH_PATTERN, lane.log):
        say("plx-engine: Antigravity authentication unavailable; run agy to sign in")
        raise SystemExit(3)
    if rc != 0:
        say(f"plx-engine: Antigravity invocation failed (exit {rc}); see log: {lane.log}")
        show_tail(lane.log, 20)
        raise SystemExit(1)
    if not write_response(raw, lane.out):
        show_tail(lane.log, 20)
        raise SystemExit(1)


def result(src: str) -> dict:
    found = {}
    for event in events(src):
        if event.get("event") == "result" and isinstance(event.get("result"), dict):
            found = event["result"]
    return found


def write_response(raw: str, out: str) -> bool:
    try:
        data = result(raw)
        if not data:
            raise ValueError("no result event")
        if data.get("status") != "SUCCESS":
            raise ValueError(data.get("error") or f"status {data.get('status')}")
        response = data.get("response")
        if not isinstance(response, str) or not response.strip():
            denied = ", ".join(sorted({d.get("action", "?") for d in data.get("denied_actions") or []}))
            raise ValueError("no final response" + (f"; denied actions: {denied}" if denied else ""))
        Path(out).write_text(response.rstrip() + "\n")
    except (ValueError, OSError) as error:
        say(f"plx-engine: invalid Antigravity response: {error}")
        return False
    except Exception:
        emit_stderr(encode(traceback.format_exc()))
        return False
    return True


# --------------------------------------------------------------------------- #
# Usage
# --------------------------------------------------------------------------- #


def usage(src: str) -> dict:
    served = [e["init"]["model"] for e in events(src)
              if e.get("event") == "init" and isinstance(e.get("init"), dict) and e["init"].get("model")]
    final = result(src)
    tokens = final.get("usage") or {}
    # output_tokens already includes thinking_tokens.
    return dict(served=served, prompt=tokens.get("input_tokens"),
                cached=tokens.get("cache_read_tokens"), cache_write=None,
                completion=tokens.get("output_tokens"), reasoning=tokens.get("thinking_tokens"),
                cost=None, turns=final.get("num_turns"), source="agy stream-json")
