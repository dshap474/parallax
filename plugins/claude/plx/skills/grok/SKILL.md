---
name: grok
description: Send a task directly to Grok. Questions and plans are read-only; explicit implementation requests allow edits.
argument-hint: "<question, coding task, or plan request>"
disable-model-invocation: true
user-invocable: true
---

# /plx:grok

Run the request through Grok only, with the `ask` workflow. Return its answer without
redoing or reviewing the work. Do not launch other engines.

Use the packaged helpers on PATH.

## Settings

- Defaults: `grok` at `medium` effort.
- An explicit user model always replaces the default. An explicit effort replaces the
  default for models other than `grok-4.6`, which always runs at `medium`. Natural
  wording is enough (`ask grok-4.7-build-fast low for <task>`). Ignore model names that
  are only task content. If Grok rejects a value, surface the error.
- Set `write` to `true` only for explicit implementation or editing. Questions, audits,
  investigations, reviews, plans, and "don't code yet" requests stay read-only.

## Brief

Note `git status` first so you can attribute changes afterwards. In a fresh temp
directory `<tmp>`, write `<tmp>/prompt.md` with the task, preserving the user's
substantive wording and constraints. Drop routing wording such as "use a Grok agent
to ..."; in `## Context`, tell Grok it is the requested agent and should do the task
directly. Add only necessary prior decisions, constraints, or paths. Keep your own
analysis and proposed solution out of the brief.

## Run

```
plx-run run --host claude --repo <repo> --skill grok --name ask \
  --args '{"engine": "grok", "model": "<model>", "effort": "<effort>", "write": <true|false>}' \
  --text prompt=<tmp>/prompt.md
```

Run it as one Bash call with the Bash sandbox disabled (`dangerouslyDisableSandbox: true`), because the lane needs engine logins and network; the engine keeps its own sandbox. Run long tasks in the background (`run_in_background: true`) and wait for the exit notification; never poll or sleep. The output prints the run ID, one line per lane (`✗ … → null (reason)` marks a failed lane; "not signed in" means the user must log in to that CLI), and ends with `--- result ---` and the workflow's result. A result over 20,000 characters is cut there; read the full `result` from the `result.json` the output names.

## Finish

On success, emit the result verbatim. If it changed files, append diff statistics for
this run only, not pre-existing edits. On failure, stop. Do not perform the task in the
host session, switch engines, or synthesize a substitute answer. Return
`[PLX:GROK FAILED]` with the diagnostic and any partial changes; if Grok is not signed
in, direct the user to `grok login`.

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
