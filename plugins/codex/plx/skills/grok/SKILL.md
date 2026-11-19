---
name: grok
description: Send a task directly to Grok. Questions and plans are read-only; explicit implementation requests allow edits.
argument-hint: "<question, coding task, or plan request>"
---

# $plx:grok

Run the request through Grok only, with the `ask` workflow. Return its answer without
redoing or reviewing the work. Do not launch other engines.

Resolve `<plugin-root>` from this loaded `SKILL.md` path by removing
`/skills/grok/SKILL.md`. Use its packaged helpers in `<plugin-root>/bin/`.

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
<plugin-root>/bin/plx-run run --host codex --repo <repo> --skill grok --name ask \
  --args '{"engine": "grok", "model": "<model>", "effort": "<effort>", "write": <true|false>}' \
  --text prompt=<tmp>/prompt.md
```

Run it as one shell call with narrowly scoped host approval, because the lane needs engine logins and network, and Claude lanes cannot read their keychain login from inside the Codex sandbox; the engine keeps its own sandbox. Run long tasks in the background and wait on the call itself, not on its files. The output prints the run ID, one line per lane (`✗ … → null (reason)` marks a failed lane; "not signed in" means the user must log in to that CLI), and ends with `--- result ---` and the workflow's result. A result over 20,000 characters is cut there; read the full `result` from the `result.json` the output names.

## Finish

On success, emit the result verbatim. If it changed files, append diff statistics for
this run only, not pre-existing edits. On failure, stop. Do not perform the task in the
host session, switch engines, or synthesize a substitute answer. Return
`[PLX:GROK FAILED]` with the diagnostic and any partial changes; if Grok is not signed
in, direct the user to `grok login`.

## Record

Save your final report as `<tmp>/report.md` and record it against the run ID:

```
<plugin-root>/bin/plx-run finish <run-id> --repo <repo> --outcome <pass|fail|partial|aborted> \
  --verification <pass|fail|not-run> --host-model <your model ID> \
  --report-file <tmp>/report.md
```

It does nothing when trace capture is off. If it fails, say so in one line and continue. Then delete `<tmp>`.

Request:

$ARGUMENTS
