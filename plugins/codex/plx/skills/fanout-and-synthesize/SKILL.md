---
name: fanout-and-synthesize
description: Split a task into independent lenses or shards, run parallel worker lanes, then synthesize one evidence-weighted answer. Use only when the user invokes Fanout-and-Synthesize.
argument-hint: "[model] <task to split across independent lanes>"
---

# Fanout-and-Synthesize

Fan the task out to independent lanes with the `fanout` workflow, then synthesize one
answer. You lead: you choose the split, write the task and lenses, and own the final
answer. Works for research, investigation, review, or analysis that divides cleanly.

Resolve `<plugin-root>` from this loaded `SKILL.md` path by removing
`/skills/fanout-and-synthesize/SKILL.md`. Use its packaged helpers in `<plugin-root>/bin/`.

## Goal
One evidence-weighted answer: consensus, meaningful disagreements, primary
recommendation, remaining uncertainty.

## Lanes
Every lane runs on one model. Do not mix models.

- **Default:** `luna` at max effort.
- **First argument:** if the first word names a model, every lane uses it instead and
  the rest is the task (`$plx:fanout-and-synthesize terra <task>`). Pass a user-named
  `"model"` or `"effort"` with `"reason": "user-named"`; a named model keeps its own
  engine's default effort unless an effort is named too. A class such as `haiku`, `sonnet`, `opus`,
  `luna`, `sol`, `neon`, or `grok` resolves to the newest model in that family; a full
  model ID passes through unchanged.
- Effort stays at the default unless the user names one. If the model is unavailable,
  say so and stop; do not substitute.
- Set `"web": true` for research, live facts, and source checking.
- Lanes are read-only and have no MCP connectors. Gather connector data yourself and
  put it in the task; make any file changes yourself after synthesis.

## Sizing
Use at least two lanes, 8 lanes max; you decide how many. Split by lens (independent
angles on the same question) or by shard (non-overlapping pieces of the same work).
Merge lanes that would do substantially the same work; never add lanes just to collect
votes. For shards, give every lane the same objective and a disjoint shard.

## Run
Note `git status`. In a fresh temp directory `<tmp>`, write `<tmp>/task.md` with the
core task, constraints, and evidence (the same for every lane), and `<tmp>/args.json`
with `{"lenses": ["<one distinct lens, or the exact shard>", ...]}` plus any `model`,
`effort`, `reason`, and `web`.

```
<plugin-root>/bin/plx-run run --host codex --repo <repo> --skill fanout-and-synthesize --name fanout \
  --args @<tmp>/args.json --text task=<tmp>/task.md
```

Launch it as one background shell call with narrowly scoped host approval, because lanes need engine logins and network, and Claude lanes cannot read their keychain login from inside the Codex sandbox; each engine keeps its own sandbox. Wait on the call itself, not on its files. The output prints the run ID, one line per lane (`✗ … → null (reason)` marks a failed lane; "not signed in" means the user must log in to that CLI), and ends with `--- result ---` and the workflow's result. A result over 20,000 characters is cut there; read the full `result` from the `result.json` the output names. The result lists each lane's lens and answer, and the lenses that
failed.

## Invariants
- Lanes are independent: never put an expected conclusion in the task or a lens.
- Synthesize only after the run exits.
- Weight conclusions by evidence, not vote count; verify critical claims directly.

## Stop rules
If a lane fails or returns nothing useful, sharpen its lens in `<tmp>/args.json` and rerun
the same command once with `--resume <run-id>`: the other lanes replay from the journal.
Otherwise proceed without it and say so.

## Record

Save your final report as `<tmp>/report.md` and record it against the run ID:

```
<plugin-root>/bin/plx-run finish <run-id> --repo <repo> --outcome <pass|fail|partial|aborted> \
  --verification <pass|fail|not-run> --host-model <your model ID> \
  --report-file <tmp>/report.md
```

It does nothing when trace capture is off. If it fails, say so in one line and continue. Then delete `<tmp>`.
