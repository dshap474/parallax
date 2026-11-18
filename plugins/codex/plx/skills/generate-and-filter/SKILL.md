---
name: generate-and-filter
description: Generate ideas from independent angles, dedupe and filter them against a task rubric, compare distinct finalists pairwise, and recommend one. Use only when the user invokes Generate-and-Filter.
argument-hint: "<what to generate ideas for, and how many options you want>"
---

# Generate-and-Filter

Generate many ideas, filter them to a few distinct finalists, and judge those finalists
head to head. You lead: you choose the angles, write the rubric, and make the
recommendation. Works for any choice among ideas: designs, names, approaches,
architectures, strategies. This judges ideas; it does not build them.

## Goal
The requested number of genuinely different options (default three), each with its
case and risks, plus one recommendation and why it beat the others.

## Workers
Mix two models for coverage: split generators and judges roughly evenly between
`sol` subagents at low reasoning and `sonnet` engine lanes at high
effort. Put generators with similar angles on different models, and alternate judges
between models. Engine lanes are read-only; keep work that writes files or needs web
research on subagents. An explicit user model or effort replaces this mix. If one worker
is unavailable, say so and use the other for every lane.
Model classes (`sol`, `luna`, `terra`, `astra`) name the newest model in that
family. Before launching native subagents, get the exact ID once with
`<plugin-root>/bin/plx-engine --resolve <class>`, resolving `<plugin-root>` from this
`SKILL.md` path by removing `/skills/generate-and-filter/SKILL.md`.

Resolve `<plugin-root>` from this loaded `SKILL.md` path by removing
`/skills/generate-and-filter/SKILL.md`. Launch each engine lane in the background with
its brief in a fresh temp directory `<tmp>`:

```
<plugin-root>/bin/plx-engine --engine claude --mode ro --repo <repo> \
  --prompt-file <tmp>/<lane>-brief.md --model sonnet --effort high \
  --out <tmp>/<lane>.md --log <tmp>/<lane>.log
```

Launch each lane as its own background shell call running exactly one `plx-engine`
command: no `&`, `nohup`, loops, or output redirection, so a lane that cannot start fails
visibly. Wait on the calls themselves, not on their files. Read a lane's `--out` file only
after its call exits; if it exits non-zero, read the call's output and its `--log`.

If the host sandbox blocks the engine's network or keychain access, request narrowly
scoped host approval for the wrapper call; keep its sandbox active. Record the run (Trace), then delete `<tmp>` when
done.

## Rubric
Before generating, write a short rubric from the user's goal and constraints: what a
strong option must do, what disqualifies one. If the goal is too vague to judge
against, ask the user before spending lanes.

## Flow
1. Generate: at least two generator lanes, each with a distinct angle (for example
   conventional, contrarian, user-first, constraint-first, borrowed from another
   domain); you decide how many. Each returns several concise idea briefs.
2. Filter: merge duplicates and near-duplicates, cut ideas that fail the rubric, and
   pick finalists that differ meaningfully from each other, not just the top scorers.
3. Judge: compare every pair of finalists with independent judge lanes. Each judge
   sees two briefs and the rubric and returns which is stronger and why.
4. Recommend: rank by pairwise wins and the strength of the reasons; break ties
   yourself.

## Invariants
- Generators and judges are independent; never reveal your favourite or another
  lane's output.
- Present finalists in neutral order and alternate A/B position across judges.
- Judge with the rubric and reasons, not vote count alone.
- Read-only. Do not build, prototype, or edit files.

## Stop rules
If a lane fails or returns nothing useful, respawn it once or proceed without it and
say so. Report how many ideas were generated, merged, and cut. Stop any remaining
lanes before finishing.

## Trace

Before deleting `<tmp>`, save your final report as `<tmp>/report.md` and record the run:

```
<plugin-root>/bin/plx-eval finish --skill generate-and-filter --host codex --host-model <your model ID> \
  --repo <repo> --run-dir <tmp> --outcome <pass|fail|partial|aborted> \
  --verification <pass|fail|not-run> --report-file <tmp>/report.md
```

It does nothing when trace capture is off. If it fails, say so in one line and continue.

## Per-generator brief
Goal and constraints: <same for every generator>
Rubric: <the rubric>
Your angle: <one distinct angle>
Work independently. Return several distinct idea briefs: the idea, why it fits, key
references or evidence, and risks.

## Per-judge brief
Goal and rubric: <same for every judge>
Option A: <brief>
Option B: <brief>
Compare these two against the rubric. Return the stronger option, the decisive
reasons, and the main weakness of each.
