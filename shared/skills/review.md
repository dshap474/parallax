# {{INV}}review

Run independent read-only review lanes with the `review` workflow, verify their
findings, and fix confirmed issues with small targeted edits. A report-only request
stops after synthesis.

{{RESOLVE}}

## Prepare the round

Establish the requested files, scope mode (change review or whole-file audit), and any
change range and baseline from the user and Git. Read enough code to make the scope
accurate, and note existing uncommitted work so fixes preserve it.

The workflow runs the core `reviewer-correctness` role on two models so their findings
can corroborate each other: {{PAIR}} in its own fresh headless lane. Two named models
replace the pair. Any other explicit engine, model, or effort (for example
`with all Grok lanes`) applies to every lane; engine-only overrides use that engine's
default model.

Add the `reviewer-security` lane, on the first correctness model, when requested or
when scope touches auth, permissions, secrets/config, shell/subprocess execution,
sandboxing, network clients, dependencies, lockfiles, CI, deserialization, or another
trust boundary. Otherwise report `Security: not run`.

## Launch

In a fresh temp directory `<tmp>`, write one neutral `<tmp>/brief.md`; every lane gets
the same brief:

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

```
{{RUN}} run --host {{HOST}} --repo <repo> --skill review --name review \
  --args '{"security": <true|false>}' --text brief=<tmp>/brief.md
```

Overrides go in `--args` with the user's words as `"reason"`: two named models as
`"models": [{"model": "<model>", "effort": "<effort>"}, ...]`, any other explicit
choice as `"engine"`, `"model"`, or `"effort"`.

{{CALL}} {{OUTPUT}} The result maps each lane (`correctness-1`, `correctness-2`,
`security`) to its findings, or null if it failed. Proceed with the lanes that returned
and disclose any that failed; a missing correctness lane makes the round partial and
leaves the remaining lane's findings uncorroborated.

## Synthesize and fix

Deduplicate by root cause and mark findings both correctness lanes raised as
corroborated. Try to disprove each material finding against the code; a finding only one
lane raised still counts when the code confirms it. Reject false positives with a reason.
For change reviews, filter pre-existing issues and untouched code without a causal link
to the change. Whole-file audits may report existing defects within the named target. In
either mode, filter out-of-scope issues, linter-only style, generic test/doc wishes,
speculative unreachable cases, and optimizations without material cost. Read further
where the reports reveal a gap.

If a correctness lane finds a concrete security risk, run the workflow again with
security on if possible, or retain the risk as a named residual. Rank confirmed findings
by severity. Ask about remedies only when intent, behavior, scope, or an interface needs
a user decision; batch those questions. For report-only requests, deliver findings and a
repair plan.

After the run exits, apply confirmed, unambiguous remedies in one bounded fix round,
including approved answers. Fix failures your edits introduce and rerun affected checks
until they pass or a concrete blocker remains. Preserve unrelated edits. Leave
build-sized remedies and unrelated issues as named residuals. Re-read your diff and run
the relevant repository checks. Never `uv run` inside a sandbox. Follow repository
instructions for local commits; never publish.

## Finish

Report scope and lane coverage, confirmed and rejected findings (marking corroborated
ones), security status, fixes, open decisions, residuals, and verification commands and
results. Omit empty sections.

{{RECORD_EVAL}}

Request:

$ARGUMENTS
