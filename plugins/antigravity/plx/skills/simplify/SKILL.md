---
name: simplify
description: Review changed code or a plan for reuse, simplification, efficiency, and altitude with four parallel engine lanes, then apply the fixes. Use "report only" to skip edits. Use only when the user explicitly asks to invoke plx:simplify.
---

# $plx:simplify

`$plx:simplify → the simplify workflow (4 cleanup lanes in parallel) → apply the fixes`

You are improving the quality of the changed code, not hunting for bugs. Review it for
reuse, simplification, efficiency, and altitude issues, then fix what you find. Do not
look for correctness bugs — that is what `$plx:review` is for. If the target is a plan
instead of code, review the plan and revise it the same way.

Resolve `<plugin-root>` from this loaded `SKILL.md` path by removing
`/skills/simplify/SKILL.md`. Use its packaged helpers in `<plugin-root>/bin/`.

## Phase 0 — Gather the diff

Run `git diff @{upstream}...HEAD` (or `git diff main...HEAD` / `git diff HEAD~1` if
there's no upstream) to get the unified diff under review. If there are uncommitted
changes, or the range diff is empty, also run `git diff HEAD` and include the
working-tree changes in scope. If a PR number, branch name, file path, or plan was
passed as an argument, review that target instead.

In a fresh temp directory `<tmp>`, write the target and any user constraints to
`<tmp>/brief.md` under `## Simplify brief`.

## Phase 1 — Review (4 cleanup lanes in parallel)

The workflow runs one lane per rubric: `simplify-reuse`, `simplify-simplification`,
`simplify-efficiency`, `simplify-altitude`. The default is four Codex `sol` lanes at
`medium`, matching `$plx:codex`. `with all Codex|Claude|Grok lanes`, or an explicit model or
effort, replaces it for all four: pass `"engine"`, `"model"`, or `"effort"` with the
user's words as `"reason"`.

```
<plugin-root>/bin/plx-run run --host antigravity --repo <repo> --skill simplify --name simplify \
  --args '{}' --text brief=<tmp>/brief.md
```

Launch it as one background shell call (`run_command` with `WaitMsBeforeAsync: 500`), because lanes need engine logins and network; each engine keeps its own sandbox. Wait for the completion notification; never poll or sleep. The output prints the run ID, one line per lane (`✗ … → null (reason)` marks a failed lane; "not signed in" means the user must log in to that CLI), and ends with `--- result ---` and the workflow's result. A result over 20,000 characters is cut there; read the full `result` from the `result.json` the output names. The result maps each rubric to its findings (`file`, `line`, a
one-line `summary`, and the concrete cost), or null if the lane failed.

## Phase 2 — Apply the fixes

After the run exits, dedup findings that point at the same line or mechanism, and fix
each remaining one directly. Skip any finding whose fix would change intended behavior,
require changes well outside the reviewed diff, or that you judge to be a false
positive — note the skip rather than arguing with it. With `report only`, list the
findings instead of fixing them. Finish with a brief summary of what was fixed and what
was skipped (or confirm the code was already clean).

## Record

Save your final report as `<tmp>/report.md` and record it against the run ID:

```
<plugin-root>/bin/plx-run finish <run-id> --repo <repo> --outcome <pass|fail|partial|aborted> \
  --verification <pass|fail|not-run> --host-model <your model ID> \
  --report-file <tmp>/report.md \
  --evaluation-file <tmp>/evaluation.json
```

`<tmp>/evaluation.json` lists every finding the lanes raised, kept or not, with the lanes that raised it (the result keys):

```
{"findings": [{"title": "...", "severity": "...", "lanes": ["..."],
  "disposition": "accepted|rejected|deferred|not-addressed", "reason": "..."}]}
```

It does nothing when trace capture is off. If it fails, say so in one line and continue. Then delete `<tmp>`.

Request:

$ARGUMENTS
