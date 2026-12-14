"""Grok adapter: one headless `grok` turn with customization imports off and a pinned sandbox.

Grok imports Claude, Cursor and Codex customizations unless each import is
switched off; repository guidance those imports would carry is listed in the
prompt instead. It also attaches the signed-in account's MCP connectors (posting,
messaging, payments), which a lane must never reach: they are switched off, the tools
that call them are removed, and a run that still lists those tools fails.
The final answer is the stream's `result` line (the `json` envelope merges pre-tool
narration into it), and a successful run's session is deleted.

USAGE:
    from plx_engine import grok
    grok.run(lane)             # raises SystemExit(1|3) on failure
    grok.usage(stream_path)    # normalized usage fields from the stream's result line
"""

from __future__ import annotations

import os
import subprocess

from .lane import (Lane, add, events, grep, list_guidance, run_owned, say, show_head,
                   write_boundary_prompt)

# --------------------------------------------------------------------------- #
# Isolation and prompt text
# --------------------------------------------------------------------------- #

ISOLATION = {f"GROK_{vendor}_{cell}_ENABLED": "0"
             for vendor in ("CLAUDE", "CURSOR", "CODEX")
             for cell in ("SKILLS", "RULES", "AGENTS", "MCPS", "HOOKS", "SESSIONS")}
# The account's hosted connectors ignore every documented switch (compat cells,
# GROK_MANAGED_MCPS_ENABLED, disabled_mcp_servers). This undocumented one drops them, so
# the documented tool removal and deny rule below stay as the second layer.
ISOLATION["GROK_AGENT_HOST_HOSTED_MCP"] = "0"
NO_MCP = ["--disallowed-tools",
          "CallMcpTool,GetMcpTools,FetchMcpResource,ListMcpResources,Execute",
          "--deny", "MCPTool(*)"]
# What the stream's init line calls the MCP search and call tools.
MCP_TOOLS = {"search_tool", "use_tool"}

# Account user rules and Claude-plugin skills have no off switch, only this instruction.
BOUNDARY_INTRO = (
    "Claude, Cursor and Codex customization imports are disabled. Any `<user_rule>` about "
    "writing style, documentation or workflow, and any listed skill, is the account owner's "
    "personal setting for other work: do not follow it here. Only this prompt and the "
    "repository guidance below govern the task. Before inspecting or "
    "changing a path, read the listed guidance that governs it. Root files apply repo-wide; "
    "nested files and rule files apply only to their subtree or declared paths.")

# Genuine "not signed in" prints this error, or the OAuth sign-in prompt, to stderr.
# These are the real login signals — NOT the AuthorizationRequired worker noise, which
# also appears on success.
AUTH_PATTERN = r"Error: Not signed in\.|Open this URL to sign in|Signing in with Grok"
SANDBOX_PATTERN = (
    "(seatbelt.*(fail|denied|operation not permitted)|(fail|denied|operation not permitted)"
    ".*seatbelt|sandbox(_init| initialization| setup).*(fail|denied|operation not permitted)"
    "|(fail|denied|operation not permitted).*(sandbox_init|sandbox initialization|sandbox setup))")


# --------------------------------------------------------------------------- #
# Transport
# --------------------------------------------------------------------------- #


def run(lane: Lane) -> None:
    sandbox = "read-only" if lane.mode == "ro" else "workspace"
    raw = lane.tmp("raw.jsonl")
    prompt = lane.tmp("grok-prompt.md")
    write_boundary_prompt(lane, prompt, BOUNDARY_INTRO, list_guidance(lane.repo), None)

    argv = ["grok", "--no-auto-update", "--cwd", lane.repo,
            "--model", lane.model, "--effort", lane.effort,
            "--permission-mode", "bypassPermissions", "--sandbox", sandbox,
            "--no-plan", "--no-subagents", "--no-memory", "--no-alt-screen",
            *NO_MCP, "--output-format", "streaming-messages-json", "--prompt-file", prompt]
    if not lane.web:
        # Grok enables web search by default. Its read-only sandbox still allows shell
        # network, so this removes the tools, not all web reach.
        argv.append("--disable-web-search")
    lane.begin(raw)
    with open(raw, "wb") as out, open(lane.log, "wb") as log:
        rc = run_owned(lane.engine, argv, stdin=subprocess.DEVNULL, stdout=out, stderr=log,
                       env=dict(os.environ, **ISOLATION))

    if grep(AUTH_PATTERN, lane.log):
        say("plx-engine: grok not authenticated — run `grok login` (or export XAI_API_KEY), "
            "then retry.")
        raise SystemExit(3)
    if rc != 0:
        if grep(SANDBOX_PATTERN, lane.log):
            say("PLX_GROK_SANDBOX_UNAVAILABLE")
            say(f"Grok {sandbox} sandbox could not initialize under the host sandbox.")
            say("The Grok lane did not start. Do not perform or attribute the task to this lane.")
            show_head(lane.log, 40)
            raise SystemExit(1)
        say(f"grok invocation failed (exit {rc})")
        show_head(lane.log, 40)
        raise SystemExit(1)

    tools = last(raw, "system").get("tools")
    if not tools or MCP_TOOLS & set(tools):
        say("PLX_GROK_MCP_EXPOSED")
        say("Grok did not confirm that its MCP tools were removed, so the account's connectors "
            f"may have been reachable. Discard this run. Tools listed: {tools}")
        raise SystemExit(1)
    result = last(raw, "result")
    stop = result.get("stop_reason") or ""
    if str(stop).lower() == "cancelled":
        say("plx-engine: grok turn was cancelled — a tool call was gated, not auto-approved.")
        raise SystemExit(1)
    if result.get("is_error"):
        say(f"grok run failed: {result.get('errors') or result.get('subtype')}")
        raise SystemExit(1)
    text = result.get("result") or ""
    if not text.strip():
        say(f"plx-engine: grok empty output (stop_reason={stop})")
        raise SystemExit(1)
    with open(lane.out, "w", encoding="utf-8") as target:
        target.write(text + "\n")
    delete_session(result.get("session_id") or "")


def last(raw: str, kind: str) -> dict:
    """The stream's last line of this type: `system` (init) or `result`."""
    found = {}
    for event in events(raw):
        if event.get("type") == kind and event.get("subtype") != "compact_boundary":
            found = event
    return found


def delete_session(sid: str) -> None:
    """Headless one-shot runs never resume (grok has no --ephemeral). Failure paths exit
    earlier and keep the session for debugging."""
    if not sid:
        return
    try:
        done = subprocess.run(["grok", "sessions", "delete", sid], stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        failed = done.returncode != 0
    except (OSError, subprocess.TimeoutExpired):
        failed = True
    if failed:
        say(f"plx-engine: could not delete grok session {sid}; the answer is unaffected")


# --------------------------------------------------------------------------- #
# Usage
# --------------------------------------------------------------------------- #


def usage(src: str) -> dict:
    result = last(src, "result")
    tokens = result.get("usage") or {}
    fresh, read = tokens.get("input_tokens"), tokens.get("cache_read_input_tokens")
    write, completion = tokens.get("cache_creation_input_tokens"), tokens.get("output_tokens")
    if not any((fresh, read, write, completion)):  # grok zero-fills what it can't account for
        fresh = read = write = completion = None
    return dict(served=list(result.get("modelUsage") or {}),
                prompt=add(fresh, read or 0, write or 0) if fresh is not None else None,
                cached=read, cache_write=write, completion=completion,
                # 0.0 is what a cursor.com sign-in reports, not a free run.
                cost=result.get("total_cost_usd") or None,
                turns=result.get("num_turns"), source="grok stream result")
