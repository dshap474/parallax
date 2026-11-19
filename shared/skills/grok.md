# {{INV}}grok

Run the request through Grok only, with the `ask` workflow. Return its answer without
redoing or reviewing the work. Do not launch other engines.

{{RESOLVE}}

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
{{RUN}} run --host {{HOST}} --repo <repo> --skill grok --name ask \
  --args '{"engine": "grok", "model": "<model>", "effort": "<effort>", "write": <true|false>}' \
  --text prompt=<tmp>/prompt.md
```

{{CALL}} {{OUTPUT}}

## Finish

On success, emit the result verbatim. If it changed files, append diff statistics for
this run only, not pre-existing edits. On failure, stop. Do not perform the task in the
host session, switch engines, or synthesize a substitute answer. Return
`[PLX:GROK FAILED]` with the diagnostic and any partial changes; if Grok is not signed
in, direct the user to `grok login`.

{{RECORD}}

Request:

$ARGUMENTS
