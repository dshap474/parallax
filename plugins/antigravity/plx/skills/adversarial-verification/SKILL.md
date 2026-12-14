---
name: adversarial-verification
description: Send claims, findings, or outputs to independent verifier lanes prompted to refute them; keep only what survives. Use only when the user explicitly invokes plx:adversarial-verification.
---

# Adversarial Verification

Put claims, findings, or outputs in front of independent verifiers whose job is to
refute them, with the `verify` workflow. You lead: you pick what to verify, choose the
lenses, and decide what survives. Works for any claim: a plan, a diagnosis, review
findings, research conclusions, a factual draft, or your own earlier answer.

Resolve `<plugin-root>` from this loaded `SKILL.md` path by removing
`/skills/adversarial-verification/SKILL.md`. Use its packaged helpers in `<plugin-root>/bin/`.

## Goal
A verdict per item: survived, refuted, or uncertain, with the deciding evidence.

## Lanes
The workflow splits each item's verifiers across two models: `sonnet` at high effort and `sol` at low effort. An explicit user
model or effort replaces this mix: pass `"models": [{"model": "<model>", "effort":
"<effort>"}, ...]` with the user's words as `"reason"`. If one model is unavailable, say
so and rerun with the other for every lane (`"reason": "<model> unavailable"`). Set
`"web": true` when items need web research. Lanes are read-only.

## Sizing
List the items first; split compound claims into separately checkable ones. Each item
gets `votes` verifiers (at least two, the default). Pass `lenses` that match how the
items could fail (correctness, evidence/sources, reproduction, edge cases, security,
feasibility); an item's verifiers take them in turn. Scale votes to how costly a wrong
item would be.

## Run
In a fresh temp directory `<tmp>`, write `<tmp>/args.json`:
`{"items": [{"claim": "<one claim>", "evidence": "<what supports it>"}, ...],
"lenses": [...], "votes": <n>}` plus any `models`, `reason`, and `web`.

```
<plugin-root>/bin/plx-run run --host antigravity --repo <repo> --skill adversarial-verification --name verify \
  --args @<tmp>/args.json
```

Launch it as one background shell call (`run_command` with `WaitMsBeforeAsync: 500`), because lanes need engine logins and network; each engine keeps its own sandbox. Wait for the completion notification; never poll or sleep. The output prints the run ID, one line per lane (`✗ … → null (reason)` marks a failed lane; "not signed in" means the user must log in to that CLI), and ends with `--- result ---` and the workflow's result. A result over 20,000 characters is cut there; read the full `result` from the `result.json` the output names. The result lists each item with `survived` (a majority failed to
refute it) and every verifier's verdict, evidence, and confidence. Null verifiers count
against survival.

## Invariants
- Verifiers are independent and see only the item, its stated evidence, and their lens;
  never put your expected verdict in an item.
- Verifiers try to refute. When they cannot decide, the default is refuted.
- Weight by evidence, not vote count: one concrete counterexample beats several
  unsupported passes, so overrule `survived` when the evidence demands it and say so.
  Verify critical claims yourself before relying on them.
- Read-only. Verifiers do not fix what they find.

## Report
Survivors first, then refuted items with the refuting evidence, then uncertain items and
what would settle them.

## Record

Save your final report as `<tmp>/report.md` and record it against the run ID:

```
<plugin-root>/bin/plx-run finish <run-id> --repo <repo> --outcome <pass|fail|partial|aborted> \
  --verification <pass|fail|not-run> --host-model <your model ID> \
  --report-file <tmp>/report.md
```

It does nothing when trace capture is off. If it fails, say so in one line and continue. Then delete `<tmp>`.
