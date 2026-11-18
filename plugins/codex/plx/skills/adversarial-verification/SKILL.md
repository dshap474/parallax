---
name: adversarial-verification
description: Send claims, findings, or outputs to independent verifier lanes prompted to refute them; keep only what survives. Use only when the user invokes Adversarial-Verification.
argument-hint: "<claims, findings, or output to verify>"
---

# Adversarial Verification

Put claims, findings, or outputs in front of independent verifiers whose job is to
refute them. You lead: you pick what to verify, choose the lenses, and decide what
survives. Works for any claim: a plan, a diagnosis, review findings, research
conclusions, a factual draft, or your own earlier answer.

## Goal
A verdict per item: survived, refuted, or uncertain, with the deciding evidence.

## Workers
Mix two models for coverage: split verifiers roughly evenly between `sol`
subagents at low reasoning and `sonnet` engine lanes at high effort. Put each
item's verifiers on different models. Engine lanes are read-only; keep work that writes
files or needs web research on subagents. An explicit user model or effort replaces this
mix. If one worker is unavailable, say so and use the other for every lane.
Model classes (`sol`, `luna`, `terra`, `astra`) name the newest model in that
family. Before launching native subagents, get the exact ID once with
`<plugin-root>/bin/plx-engine --resolve <class>`, resolving `<plugin-root>` from this
`SKILL.md` path by removing `/skills/adversarial-verification/SKILL.md`.

Resolve `<plugin-root>` from this loaded `SKILL.md` path by removing
`/skills/adversarial-verification/SKILL.md`. Launch each engine lane in the background
with its brief in a fresh temp directory `<tmp>`:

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

## Sizing
List the items first; split compound claims into separately checkable ones. Give each
item at least two verifiers, each with a distinct lens that matches how it could fail
(correctness, evidence/sources, reproduction, edge cases, security, feasibility). Scale
verifiers to how costly a wrong item would be; you decide how many.

## Invariants
- Verifiers are independent and see only the item, its stated evidence, and their
  lens; never share your expected verdict or another verifier's answer.
- Verifiers try to refute. When they cannot decide, the default is refuted.
- An item survives only if a majority of its verifiers fail to refute it.
- Weight by evidence, not vote count: one concrete counterexample beats several
  unsupported passes. Verify critical claims yourself before relying on them.
- Read-only. Verifiers do not fix what they find.

## Stop rules
If a verifier fails or returns nothing useful, respawn it once or proceed without it
and say so. Stop any remaining lanes before finishing.

## Report
Survivors first, then refuted items with the refuting evidence, then uncertain items
and what would settle them.

## Trace

Before deleting `<tmp>`, save your final report as `<tmp>/report.md` and record the run:

```
<plugin-root>/bin/plx-eval finish --skill adversarial-verification --host codex --host-model <your model ID> \
  --repo <repo> --run-dir <tmp> --outcome <pass|fail|partial|aborted> \
  --verification <pass|fail|not-run> --report-file <tmp>/report.md
```

It does nothing when trace capture is off. If it fails, say so in one line and continue.

## Per-verifier brief
Item to refute: <one claim, finding, or output>
Its stated evidence: <what supports it>
Your lens: <one distinct way it could be wrong>
Try to prove this wrong. Return refuted (true/false), the concrete evidence, and your
confidence. If you cannot decide, return refuted.
