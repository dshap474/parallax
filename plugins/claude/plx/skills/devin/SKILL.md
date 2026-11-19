---
name: devin
description: Send a task directly to Devin with full host access. The request determines which actions are authorized.
argument-hint: "<question, coding task, or plan request>"
disable-model-invocation: true
user-invocable: true
---

# /plx:devin

Run the request through Devin only, with the `ask` workflow. Return its answer without
redoing or reviewing the work. Do not launch other engines.

Use the packaged helpers on PATH.

## Model

- Default: `swe-high`. The classes `swe-medium`, `swe-high`, and `swe-max` resolve to
  the newest SWE model at that tier; pass any other explicit model ID unchanged. Ignore
  model names that are only task content.
- Devin has no effort setting. If the user asks for one apart from a model variant,
  ask them to choose an exact variant instead.

## Full-access boundary

This passthrough deliberately gives Devin full host access. Full access does not expand
the user's request or authorize publication, deployment, credential changes, or
external-system mutations the user did not explicitly authorize.

Repository-native Devin hooks, MCP servers, rules, and skills can still load.

## Brief

Note `git status` first so you can attribute changes afterwards. In a fresh temp
directory `<tmp>`, write `<tmp>/prompt.md` with the task, preserving its wording and
constraints. Drop routing wording such as "use a Devin agent to ..."; in `## Context`,
tell Devin it is the requested agent and should do the task directly. Include only
necessary prior decisions, paths, and the boundary above, not your proposed solution.
For questions, plans, reviews, and explanations, explicitly prohibit file edits and
external mutations.

## Run

```
plx-run run --host claude --repo <repo> --skill devin --name ask \
  --args '{"engine": "devin", "model": "<model>"}' --text prompt=<tmp>/prompt.md
```

Run it as one Bash call with the Bash sandbox disabled (`dangerouslyDisableSandbox: true`), because the lane needs engine logins and network. Run long tasks in the background (`run_in_background: true`) and wait for the exit notification; never poll or sleep. The output prints the run ID, one line per lane (`✗ … → null (reason)` marks a failed lane; "not signed in" means the user must log in to that CLI), and ends with `--- result ---` and the workflow's result. A result over 20,000 characters is cut there; read the full `result` from the `result.json` the output names.

## Recovery

Only a `transient` lane failure (Devin exit 4) allows automatic recovery: at most two
new runs after the first. Before each, follow [the recovery procedure](references/recovery.md)
and append its continuation note to `<tmp>/prompt.md`. Record the last run. A failed reconciliation command
stops recovery. If a side effect is ambiguous or replay could duplicate an action, stop
and report what needs reconciliation.

On any other failure, or after the retries run out, stop. Do not perform the task in
the host session, switch engines, or synthesize a substitute answer. Return
`[PLX:DEVIN FAILED]` with the attempt count, diagnostic, and any partial changes; if
Devin is not signed in, direct the user to `devin auth login`.

## Finish

On success, emit the result verbatim. If it changed files, append diff statistics for
this run only, not pre-existing edits.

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
