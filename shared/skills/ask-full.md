# {{INV}}{{E}}

Run the request through {{EN}} only, with the `ask` workflow. Return its answer without
redoing or reviewing the work. Do not launch other engines.

{{RESOLVE}}

## Settings

- Defaults: `{{M}}` at `medium` effort. Use `high` or `xhigh` only when concrete
  complexity or risk warrants it.
- An explicit user model or effort replaces that default, in natural wording
  (`ask {{EX}} for <task>`). Ignore model names that are only task content. Pass
  explicit values unchanged; if {{EN}} rejects one, surface the error.

## Brief

Note `git status` first so you can attribute changes afterwards. In a fresh temp
directory `<tmp>`, write `<tmp>/prompt.md` with the task, preserving the user's
substantive wording and constraints. Drop routing wording such as "use a {{EN}} agent
to ..."; in `## Context`, tell {{EN}} it is the requested agent and should do the task
directly. Add only necessary prior decisions, constraints, or paths. Keep your own
analysis and proposed solution out of the brief.

{{EN}} gets full host filesystem and network access, including SSH configuration and
keys. The user's request still determines whether it may edit files or change a remote
system; for questions, plans, and reviews, the brief says not to edit files.

## Run

```
{{RUN}} run --host {{HOST}} --repo <repo> --skill {{E}} --name ask \
  --args '{"engine": "{{E}}", "model": "<model>", "effort": "<effort>"}' \
  --text prompt=<tmp>/prompt.md
```

{{CALL}} {{OUTPUT}}

## Finish

On success, emit the result verbatim. If files changed, append diff statistics for this
run only, not pre-existing edits. On failure, surface the diagnostic and stop; do not
perform the task yourself or switch engines.

{{RECORD}}

Request:

$ARGUMENTS
