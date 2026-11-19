---
name: codex
description: Single-engine Codex passthrough with full host access for a question, plan, investigation, or implementation. No multi-model review pipeline.
argument-hint: "<question, coding task, or plan request>"
disable-model-invocation: true
user-invocable: true
---

# /plx:codex

Run the request through Codex only, with the `ask` workflow. Return its answer without
redoing or reviewing the work. Do not launch other engines.

Use the packaged helpers on PATH.

## Settings

- Defaults: `sol` at `medium` effort. Use `high` or `xhigh` only when concrete
  complexity or risk warrants it.
- An explicit user model or effort replaces that default, in natural wording
  (`ask luna low for <task>`). Ignore model names that are only task content. Pass
  explicit values unchanged; if Codex rejects one, surface the error.

## Brief

Note `git status` first so you can attribute changes afterwards. In a fresh temp
directory `<tmp>`, write `<tmp>/prompt.md` with the task, preserving the user's
substantive wording and constraints. Drop routing wording such as "use a Codex agent
to ..."; in `## Context`, tell Codex it is the requested agent and should do the task
directly. Add only necessary prior decisions, constraints, or paths. Keep your own
analysis and proposed solution out of the brief.

Codex gets full host filesystem and network access, including SSH configuration and
keys. The user's request still determines whether it may edit files or change a remote
system; for questions, plans, and reviews, the brief says not to edit files.

## Run

```
plx-run run --host claude --repo <repo> --skill codex --name ask \
  --args '{"engine": "codex", "model": "<model>", "effort": "<effort>"}' \
  --text prompt=<tmp>/prompt.md
```

Run it as one Bash call with the Bash sandbox disabled (`dangerouslyDisableSandbox: true`), because the lane needs engine logins and network. Run long tasks in the background (`run_in_background: true`) and wait for the exit notification; never poll or sleep. The output prints the run ID, one line per lane (`✗ … → null (reason)` marks a failed lane; "not signed in" means the user must log in to that CLI), and ends with `--- result ---` and the workflow's result. A result over 20,000 characters is cut there; read the full `result` from the `result.json` the output names.

## Finish

On success, emit the result verbatim. If files changed, append diff statistics for this
run only, not pre-existing edits. On failure, surface the diagnostic and stop; do not
perform the task yourself or switch engines.

## Record

Save your final report as `<tmp>/report.md` and record it against the run ID:

```
plx-run finish <run-id> --repo <repo> --outcome <pass|fail|partial|aborted> \
  --verification <pass|fail|not-run> --host-model <your model ID> \
  --report-file <tmp>/report.md
```

It does nothing when trace capture is off. If it fails, say so in one line and continue. Then delete `<tmp>`.

Request:

$ARGUMENTS
