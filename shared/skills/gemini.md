# {{INV}}gemini

Run the request through Gemini (the Antigravity CLI, `agy`) only, with the `ask`
workflow. Return its answer without redoing or reviewing the work. Do not launch other
engines.

{{RESOLVE}}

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
{{RUN}} run --host {{HOST}} --repo <repo> --skill gemini --name ask \
  --args '{"engine": "gemini", "model": "<model>", "effort": "<effort>", "write": <true|false>}' \
  --text prompt=<tmp>/prompt.md
```

{{CALL}} {{OUTPUT}}

## Finish

On success, return the result verbatim, then diff statistics for this run only and any
validation limitation. On failure, return `[PLX:GEMINI FAILED]` with the diagnostic and
any partial changes; if Gemini is not signed in, direct the user to run `agy`. Do not
retry with another engine or substitute a host answer.

{{RECORD}}

Request:

$ARGUMENTS
