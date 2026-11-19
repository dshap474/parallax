# {{INV}}simplify

`{{INV}}simplify → the simplify workflow (4 cleanup lanes in parallel) → apply the fixes`

You are improving the quality of the changed code, not hunting for bugs. Review it for
reuse, simplification, efficiency, and altitude issues, then fix what you find. Do not
look for correctness bugs — that is what `{{INV}}review` is for. If the target is a plan
instead of code, review the plan and revise it the same way.

{{RESOLVE}}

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
`simplify-efficiency`, `simplify-altitude`. The default is four {{SM}} lanes at
`medium`, matching `{{PT}}`. `with all Codex|Claude|Grok lanes`, or an explicit model or
effort, replaces it for all four: pass `"engine"`, `"model"`, or `"effort"` with the
user's words as `"reason"`.

```
{{RUN}} run --host {{HOST}} --repo <repo> --skill simplify --name simplify \
  --args '{}' --text brief=<tmp>/brief.md
```

{{CALL}} {{OUTPUT}} The result maps each rubric to its findings (`file`, `line`, a
one-line `summary`, and the concrete cost), or null if the lane failed.

## Phase 2 — Apply the fixes

After the run exits, dedup findings that point at the same line or mechanism, and fix
each remaining one directly. Skip any finding whose fix would change intended behavior,
require changes well outside the reviewed diff, or that you judge to be a false
positive — note the skip rather than arguing with it. With `report only`, list the
findings instead of fixing them. Finish with a brief summary of what was fixed and what
was skipped (or confirm the code was already clean).

{{RECORD_EVAL}}

Request:

$ARGUMENTS
