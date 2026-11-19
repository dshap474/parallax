# Fanout-and-Synthesize

Fan the task out to independent lanes with the `fanout` workflow, then synthesize one
answer. You lead: you choose the split, write the task and lenses, and own the final
answer. Works for research, investigation, review, or analysis that divides cleanly.

{{RESOLVE}}

## Goal
One evidence-weighted answer: consensus, meaningful disagreements, primary
recommendation, remaining uncertainty.

## Lanes
Every lane runs on one model. Do not mix models.

- **Default:** {{FD}}.
- **First argument:** if the first word names a model, every lane uses it instead and
  the rest is the task (`{{INV}}fanout-and-synthesize {{FEX}} <task>`). Pass a user-named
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
{{RUN}} run --host {{HOST}} --repo <repo> --skill fanout-and-synthesize --name fanout \
  --args @<tmp>/args.json --text task=<tmp>/task.md
```

{{CALL}} {{OUTPUT}} The result lists each lane's lens and answer, and the lenses that
failed.

## Invariants
- Lanes are independent: never put an expected conclusion in the task or a lens.
- Synthesize only after the run exits.
- Weight conclusions by evidence, not vote count; verify critical claims directly.

## Stop rules
If a lane fails or returns nothing useful, sharpen its lens in `<tmp>/args.json` and rerun
the same command once with `--resume <run-id>`: the other lanes replay from the journal.
Otherwise proceed without it and say so.

{{RECORD}}
