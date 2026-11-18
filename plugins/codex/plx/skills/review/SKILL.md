---
name: review
description: Review code through independent model lanes and apply confirmed fixes. Use "report only" for findings without edits.
argument-hint: "<scope> [with all Codex|Claude|Grok lanes] [at <effort> effort] [report only]"
---

# $plx:review

Run independent read-only review lanes, verify their findings, and fix confirmed issues
with small targeted edits. A report-only request stops after synthesis.

Resolve `<plugin-root>` from this loaded `SKILL.md` path by removing
`/skills/review/SKILL.md`. Use the packaged helpers in `<plugin-root>/bin/`.

## Prepare the round

Establish the requested files, scope mode (change review or whole-file audit), and any
change range and baseline from the user and Git. Read enough code to make the scope
accurate, and note existing uncommitted work so fixes preserve it.

Run the core `reviewer-correctness` role on two models so their findings can
corroborate each other: Claude `claude-opus-5-5` at `medium`, matching `$plx:claude`, and
Codex `gpt-6.2-sol` at `medium` in its own fresh headless lane. Two named models
replace the pair. Any other explicit engine, model, or effort (for example
`with all Grok lanes`) applies to every lane; engine-only overrides use `claude-opus-5-5`, `gpt-6.2-sol`,
or `grok-4.7` at `medium`.

Add one `reviewer-security` lane, on the first correctness model, when requested or when scope touches auth, permissions,
secrets/config, shell/subprocess execution, sandboxing, network clients, dependencies,
lockfiles, CI, deserialization, or another trust boundary. Otherwise report
`Security: not run`.

If the host sandbox blocks Claude or Grok network/keychain access, request narrowly scoped host approval for that call; keep the engine sandbox active.

## Launch

In a fresh temp directory `<tmp>`, write one neutral `<tmp>/brief.md`, identical for
every lane:

```
## Review brief
- Repo: <repo>
- Scope mode: <change review | whole-file audit>
- Target files: <exact files in scope>
- Intended behavior and review focus: <task requirements and review scope>
- Diff basis: <exact baseline or commit range; optional for whole-file audits>
- Spec source: <task, plan, or doc; otherwise derive from code and tests>
```

Keep your suspicions, proposed verdicts, and report-only or fix mode out of the brief.
Launch all selected lanes in parallel in the background. `<name>` is the lane's engine
and role (`codex-correctness`), numbered when repeated (`grok-correctness-2`):

```
<plugin-root>/bin/plx-engine --engine <e> --mode ro --repo <repo> --prompt-file <tmp>/brief.md \
  --rubric reviewer-<dimension> --model <model> --effort <effort> \
  --out <tmp>/<name>.md --log <tmp>/<name>.log
```

Launch each lane as its own background shell call running exactly one `plx-engine`
command: no `&`, `nohup`, loops, or output redirection, so a lane that cannot start fails
visibly. Wait on the calls themselves, not on their files. Read a lane's `--out` file only
after its call exits; if it exits non-zero, read the call's output and its `--log`.

If a lane fails, proceed with the others and disclose it; a missing correctness lane
makes the round partial and leaves the remaining lane's findings uncorroborated.

## Synthesize and fix

Deduplicate by root cause and mark findings both correctness lanes raised as
corroborated. Try to disprove each material finding against the code; a finding only one
lane raised still counts when the code confirms it. Reject false positives with a reason. For change reviews, filter pre-existing
issues and untouched code without a causal link to the change. Whole-file audits may
report existing defects within the named target. In either mode, filter out-of-scope
issues, linter-only style, generic test/doc wishes, speculative unreachable cases, and
optimizations without material cost. Read further where the reports reveal a gap.

If a correctness lane finds a concrete security risk, run the security lane if possible or
retain the risk as a named residual. Rank confirmed findings by severity. Ask about
remedies only when intent, behavior, scope, or an interface needs a user decision;
batch those questions. For report-only requests, deliver findings and a repair plan.

After every lane has returned, apply confirmed, unambiguous remedies in one bounded fix
round, including approved answers. Fix failures your edits introduce and rerun affected
checks until they pass or a concrete blocker remains. Preserve unrelated edits. Leave
build-sized remedies and unrelated issues as named residuals.
Re-read your diff and run the relevant repository checks. Never `uv run` inside a
sandbox. Follow repository instructions for local commits; never publish.

## Finish

Report scope and lane coverage, confirmed and rejected findings (marking corroborated
ones), security status, fixes,
open decisions, residuals, and verification commands and results. Omit empty sections.
Record the run (Trace), then delete `<tmp>` when done.

## Trace

Before deleting `<tmp>`, save your final report as `<tmp>/report.md` and record the run:

```
<plugin-root>/bin/plx-eval finish --skill review --host codex --host-model <your model ID> \
  --repo <repo> --run-dir <tmp> --outcome <pass|fail|partial|aborted> \
  --verification <pass|fail|not-run> --report-file <tmp>/report.md \
  --evaluation-file <tmp>/evaluation.json
```

`<tmp>/evaluation.json` lists every finding the lanes raised, kept or not, with the lanes
that raised it (output names without `.md`):

```
{"findings": [{"title": "...", "severity": "...", "lanes": ["..."],
  "disposition": "accepted|rejected|deferred|not-addressed", "reason": "..."}]}
```

It does nothing when trace capture is off. If it fails, say so in one line and continue.

Request:

$ARGUMENTS
