---
name: gemini
description: Single-engine Gemini passthrough via the Antigravity CLI (agy) for questions, reviews, plans, and explicit file edits. Supports model and effort selection; no shell execution or multi-model pipeline.
argument-hint: "<request> [model=<model>]"
---

# $plx:gemini

Run the request through Gemini (the Antigravity CLI, `agy`) only, with the `ask`
workflow. Return its answer without redoing or reviewing the work. Do not launch other
engines.

Resolve `<plugin-root>` from this loaded `SKILL.md` path by removing
`/skills/gemini/SKILL.md`. Use its packaged helpers in `<plugin-root>/bin/`.

## Settings

- Defaults: `neon` at `high` effort. Pass an explicit user model or effort
  (`low|medium|high|xhigh`) unchanged. Ignore model names that are only task content.
- Set `write` to `true` only for explicit editing requests; questions, reviews, and
  plans stay read-only.

## Brief

Note `git status` first so you can attribute changes afterwards. In a fresh temp
directory `<tmp>`, write `<tmp>/prompt.md` with the task, preserving the user's
substantive wording and constraints. Drop routing wording such as "use a Gemini agent
to ..."; tell Gemini it is the requested agent and should do the task directly. Add
only necessary prior context, not your proposed solution.

Gemini cannot run shell commands, including tests, or fetch URLs; disclose any unrun
validation. It can still use Google web search. Never bypass a denied permission.

## Run

```
<plugin-root>/bin/plx-run run --host codex --repo <repo> --skill gemini --name ask \
  --args '{"engine": "gemini", "model": "<model>", "effort": "<effort>", "write": <true|false>}' \
  --text prompt=<tmp>/prompt.md
```

Run it as one shell call with narrowly scoped host approval, because the lane needs engine logins and network, and Claude lanes cannot read their keychain login from inside the Codex sandbox; the engine keeps its own sandbox. Run long tasks in the background and wait on the call itself, not on its files. The output prints the run ID, one line per lane (`✗ … → null (reason)` marks a failed lane; "not signed in" means the user must log in to that CLI), and ends with `--- result ---` and the workflow's result. A result over 20,000 characters is cut there; read the full `result` from the `result.json` the output names.

## Finish

On success, return the result verbatim, then diff statistics for this run only and any
validation limitation. On failure, return `[PLX:GEMINI FAILED]` with the diagnostic and
any partial changes; if Gemini is not signed in, direct the user to run `agy`. Do not
retry with another engine or substitute a host answer.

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
