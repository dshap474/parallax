---
name: gemini
description: Single-engine Gemini passthrough via the Antigravity CLI (agy) for questions, reviews, plans, and explicit file edits. Supports model and effort selection; no shell execution or multi-model pipeline.
argument-hint: "<request> [model=<model>]"
---

# $plx:gemini

Run the request through Gemini (the Antigravity CLI, `agy`) only. Do not launch another engine or redo its answer.
Resolve `<plugin-root>` from this file by removing `/skills/gemini/SKILL.md`.

## Execute

Note `git status` first so you can attribute changes afterwards. In a fresh temp
directory `<tmp>`, write `<tmp>/prompt.md` with the task, preserving the user's
substantive wording and constraints. Drop routing wording such as "use a Gemini agent
to ..."; tell Gemini it is the requested agent and should do the task directly. Add
only necessary prior context, not your proposed solution.

Use `ro` for questions, reviews, and plans; use `rw` only for explicit editing requests.
The default model is `gemini-4-neon` at `high` effort; pass an explicit user model or
effort (`low|medium|high|xhigh`) unchanged. Run it in the background for long calls:

```text
<plugin-root>/bin/plx-engine --engine gemini --mode <ro|rw> --repo <repo> \
  --prompt-file <tmp>/prompt.md [--model <model>] [--effort <effort>] --stdout
```

Gemini cannot run shell commands, including tests, or fetch URLs; disclose any unrun
validation. It can still use Google web search. Never bypass a denied permission.

On failure, return `[PLX:GEMINI FAILED]` with the diagnostic and any partial changes.
For exit 3, direct the user to sign in by running `agy`.
Do not retry with another engine or substitute a host answer.

## Finish

On success, return Gemini's final output verbatim, then diff statistics for this run
only and any validation limitation. Record the run (Trace), then delete `<tmp>`.

## Trace

Before deleting `<tmp>`, save your final report as `<tmp>/report.md` and record the run:

```
<plugin-root>/bin/plx-eval finish --skill gemini --host codex --host-model <your model ID> \
  --repo <repo> --run-dir <tmp> --outcome <pass|fail|partial|aborted> \
  --verification <pass|fail|not-run> --report-file <tmp>/report.md
```

It does nothing when trace capture is off. If it fails, say so in one line and continue.

Request:

$ARGUMENTS
