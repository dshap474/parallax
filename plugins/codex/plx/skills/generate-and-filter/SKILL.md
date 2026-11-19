---
name: generate-and-filter
description: Generate ideas from independent angles, dedupe and filter them against a task rubric, compare distinct finalists pairwise, and recommend one. Use only when the user invokes Generate-and-Filter.
argument-hint: "<what to generate ideas for, and how many options you want>"
---

# Generate-and-Filter

Generate many ideas, filter them to a few distinct finalists, and judge those finalists
head to head, with the `generate` and `judge` workflows. You lead: you choose the
angles, write the rubric, filter, and make the recommendation. Works for any choice
among ideas: designs, names, approaches, architectures, strategies. This judges ideas;
it does not build them.

Resolve `<plugin-root>` from this loaded `SKILL.md` path by removing
`/skills/generate-and-filter/SKILL.md`. Use its packaged helpers in `<plugin-root>/bin/`.

## Goal
The requested number of genuinely different options (default three), each with its
case and risks, plus one recommendation and why it beat the others.

## Lanes
Both workflows alternate two models: `sol` at low effort and `sonnet` at high effort. Generators with neighbouring angles land
on different models, and judges alternate models and A/B position. An explicit user
model or effort replaces this mix: pass `"models": [{"model": "<model>", "effort":
"<effort>"}, ...]` with the user's words as `"reason"`. If one model is unavailable, say
so and rerun with the other for every lane (`"reason": "<model> unavailable"`). Set
`"web": true` on `generate` when ideas need web research. Lanes are read-only.

## Rubric
Before generating, write a short rubric from the user's goal and constraints: what a
strong option must do, what disqualifies one. If the goal is too vague to judge against,
ask the user before spending lanes.

## Flow
In a fresh temp directory `<tmp>`:

1. **Generate.** Write `<tmp>/generate.json`: `{"goal": "<goal and constraints>",
   "rubric": "<rubric>", "angles": ["<distinct angle>", ...], "per_lane": <n>}`. Use at
   least two angles (for example conventional, contrarian, user-first,
   constraint-first, borrowed from another domain); you decide how many.

   ```
   <plugin-root>/bin/plx-run run --host codex --repo <repo> --skill generate-and-filter --name generate \
     --args @<tmp>/generate.json
   ```

2. **Filter.** From the result's `ideas`, merge duplicates and near-duplicates, cut
   ideas that fail the rubric, and pick finalists that differ meaningfully from each
   other, not just the top scorers.
3. **Judge.** Write `<tmp>/judge.json`: `{"rubric": "<rubric>", "finalists": [<finalist
   briefs, in neutral order>]}`, then run it the same way with `--name judge`. Every
   pair of finalists gets an independent judge.
4. **Recommend.** Rank by pairwise `wins` and the strength of the judges' reasons; break
   ties yourself.

Launch it as one background shell call with narrowly scoped host approval, because lanes need engine logins and network, and Claude lanes cannot read their keychain login from inside the Codex sandbox; each engine keeps its own sandbox. Wait on the call itself, not on its files. The output prints the run ID, one line per lane (`✗ … → null (reason)` marks a failed lane; "not signed in" means the user must log in to that CLI), and ends with `--- result ---` and the workflow's result. A result over 20,000 characters is cut there; read the full `result` from the `result.json` the output names. Record the judge run.

## Invariants
- Generators and judges are independent; never reveal your favourite in the goal,
  rubric, or finalist briefs.
- Judge with the rubric and reasons, not vote count alone.
- Read-only. Do not build, prototype, or edit files.

## Report
Report how many ideas were generated, merged, and cut, the finalists with their case and
risks, and the recommendation.

## Record

Save your final report as `<tmp>/report.md` and record it against the run ID:

```
<plugin-root>/bin/plx-run finish <run-id> --repo <repo> --outcome <pass|fail|partial|aborted> \
  --verification <pass|fail|not-run> --host-model <your model ID> \
  --report-file <tmp>/report.md
```

It does nothing when trace capture is off. If it fails, say so in one line and continue. Then delete `<tmp>`.
