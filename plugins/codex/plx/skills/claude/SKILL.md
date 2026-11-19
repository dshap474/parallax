---
name: claude
description: Explicit single-engine Claude passthrough for Codex. Use for a Claude second opinion, plan, investigation, or implementation without the multi-model Parallax pipeline.
argument-hint: "<question, coding task, or plan request>"
---

# $plx:claude

Run the request through Claude only, with the `ask` workflow. Return its answer without
redoing or reviewing the work. Do not launch other engines.

Resolve `<plugin-root>` from this loaded `SKILL.md` path by removing
`/skills/claude/SKILL.md`. Use its packaged helpers in `<plugin-root>/bin/`.

## Settings

- Defaults: `opus` at `medium` effort. Use `high` or `xhigh` only when concrete
  complexity or risk warrants it.
- An explicit user model or effort replaces that default, in natural wording
  (`ask opus at max for <task>`). Ignore model names that are only task content. Pass
  explicit values unchanged; if Claude rejects one, surface the error.

## Brief

Note `git status` first so you can attribute changes afterwards. In a fresh temp
directory `<tmp>`, write `<tmp>/prompt.md` with the task, preserving the user's
substantive wording and constraints. Drop routing wording such as "use a Claude agent
to ..."; in `## Context`, tell Claude it is the requested agent and should do the task
directly. Add only necessary prior decisions, constraints, or paths. Keep your own
analysis and proposed solution out of the brief.

Claude gets full host filesystem and network access, including SSH configuration and
keys. The user's request still determines whether it may edit files or change a remote
system; for questions, plans, and reviews, the brief says not to edit files.

## Run

```
<plugin-root>/bin/plx-run run --host codex --repo <repo> --skill claude --name ask \
  --args '{"engine": "claude", "model": "<model>", "effort": "<effort>"}' \
  --text prompt=<tmp>/prompt.md
```

Run it as one shell call with narrowly scoped host approval, because the lane needs engine logins and network, and Claude lanes cannot read their keychain login from inside the Codex sandbox. Run long tasks in the background and wait on the call itself, not on its files. The output prints the run ID, one line per lane (`✗ … → null (reason)` marks a failed lane; "not signed in" means the user must log in to that CLI), and ends with `--- result ---` and the workflow's result. A result over 20,000 characters is cut there; read the full `result` from the `result.json` the output names.

## Finish

On success, emit the result verbatim. If files changed, append diff statistics for this
run only, not pre-existing edits. On failure, surface the diagnostic and stop; do not
perform the task yourself or switch engines.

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
