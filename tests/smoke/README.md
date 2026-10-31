# Parallax behavioral smoke suite

This is the **end-to-end audit** the deterministic harness (`tests/run.sh`) deliberately
skips. It runs the selected host skills and the real engine wrapper against throwaway 1-file
fixtures with **real (small) model calls**, then asserts on what actually happened and
captures the host log and final answer. Use it to confirm the live system works, not
just that it's wired correctly.

> `tests/run.sh` / `tests/smoke-scripts.sh` are static and free. **This suite spends
> tokens** and edits via real models (inside throwaway repos only).

## Two layers

| Layer | What it exercises | How | Cost |
|---|---|---|---|
| **L1 — engines** | `bin/plx-engine` actually drives each CLI (codex, claude; grok opt-in); `--mode ro` stays read-only and `--rubric` injection lands (the reviewer finds the seeded bug); `--mode rw` edits land in-repo and are correct | pure shell drives the wrapper | tiny (2 calls/engine) |
| **L2 — skills** | each `/plx:*` skill runs start→finish (review lanes → verification → fixes → gate, etc.) | selected headless host per skill | real (a full pipeline per skill) |

L2 defaults to `plugins/claude/plx` via `--plugin-dir`. Set `PLX_PACKAGE=codex` to
run the Codex host through packaged `plx-engine`, with an explicit instruction to read
this checkout's exact `SKILL.md`. This exercises workflow behavior from source; it does
not verify installed Codex plugin discovery or desktop approval UI. That host runs
sandboxed with approvals off and ignores the user's Codex config, so any Claude lane it
launches cannot reach Claude's keychain login and fails as "not logged in". Codex-host
skills then fall back to Codex-only lanes. That failure is an artifact of the harness, not a
bug: to check Codex→Claude lanes, run `codex exec` with your normal config instead. Both hosts test
uncommitted changes. Claude skills launch their engine lanes as background shell calls inside that
headless session, so the runner sets `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=0` — without
it, headless `claude -p` stops waiting on background work after 10 minutes and long lanes
get orphaned.

## Run it

For a focused check of prompt routing, report-only decisions, and Devin retry decisions:

```bash
python3 tests/smoke/decisions.py --host codex
python3 tests/smoke/decisions.py --host claude
```

These four cases use real host model calls with the current skill text and simulated
downstream results. They check the proposed prompt or action, including refusal to
replay an ambiguous remote mutation. They do not execute downstream engines or prove
end-to-end skill behavior. `--dry-run` writes prompts without model calls. Prompts,
answers, and logs are retained in the printed temporary directory. Failures exit nonzero.

For a cheap live check after any change, ping everything:

```bash
bash tests/smoke/run-smoke.sh --ping                  # every engine and skill
python3 tests/smoke/ping.py review simplify           # selected skills
```

`ping.py` asks each engine for `PONG` through `plx-engine`, then runs each skill on a
headless Claude Code host against a throwaway calc fixture. Lane-launching skills are
stopped as soon as they launch the expected work (Review's two correctness lanes,
Simplify's four lanes, subagents, or `plx-ultracode run`). Context-only skills and
passthroughs run to their short answer. Any fixture edit fails the ping. Engines that
are not signed in are skipped along with their passthrough. A full ping takes about a
minute and a few cents. It covers the Claude Code host only and does not prove a
pipeline completes; use `--skill` for that.

```bash
bash tests/smoke/run-smoke.sh                 # L1 only (cheap default)
bash tests/smoke/run-smoke.sh --skills        # L1 + every skill end to end (full audit)
bash tests/smoke/run-smoke.sh --skill review  # one skill end to end
bash tests/smoke/run-smoke.sh --with-grok ... # add grok lanes (off by default)
bash tests/smoke/run-smoke.sh --dry-run --skills   # prep fixtures + print commands, run nothing
PLX_PACKAGE=codex bash tests/smoke/run-smoke.sh --dry-run --skills
PLX_PACKAGE=codex bash tests/smoke/run-smoke.sh --skill help # real Codex host
```

`--with-grok` adds the L1 Grok probes and the Grok passthrough scenario only. Review
and Simplify require the opposite engine; they skip when its authentication is
unavailable.

Engines that aren't installed/authed are **skipped** (via a one-line probe), never failed.
Even a bare run spends model tokens for L1; use `--dry-run` for a model-free preview.
A full `--skills` run can take a long wall-clock time (each pipeline runs multiple
engine turns) — run it from a terminal, or via background Bash from an agent session.

## What each skill must do (pass criteria)

| Skill | Tiny task | Passes when |
|---|---|---|
| `review` | review the buggy calc.py | exit 0 · a finding names the empty-list / `ZeroDivisionError` bug · **the fix is applied** (`average([]) == 0.0`) |
| `codex` | guard `average([])` | exit 0 · calc.py edited · `average([]) == 0.0` |
| `grok` | same (with `--with-grok`) | same |
| `gemini` | guard `average([])` using file tools | same functional checks; missing Gemini authentication fails the scenario |
| `help` | load the skill map | exit 0 · no tracked or untracked changes · final answer mentions Parallax |
| `kiss` | load principles | exit 0 · no tracked or untracked changes |
| `unknown-unknowns` | chat-only calculator blindspot pass | exit 0 · no changes · final answer identifies empty-input failure |
| `simplify` | remove redundant collections | exit 0 · code changes · empty, negative, fractional and generator cases retain results |
| `claude` | guard `average([])` (Codex host only) | same functional checks as `codex` |

Scenarios live in `scenarios/<skill>.txt` — edit the `TASK:` / `EXPECT_*:` lines there;
no code change needed to retune a check.

## The audit artifact

Every run writes a unique directory outside the repository under the system temp directory
(or explicit `PLX_SMOKE_RUNDIR`). DRY and SKIP rows are not behavioral verification:

```text
<run-dir>/
  summary.md                             # the cross-layer PASS/FAIL/SKIP table (printed at the end)
  engines/<engine>-{ro,rw}.{out,log,rc,diff}  # L1: each lane's answer, full log, exit code, diff
  skills/<skill>/
    cmd.txt           # the exact host invocation (reproducible by hand)
    answer.txt        # final host response; output assertions exclude echoed prompts
    host.log          # Claude host JSONL copy or Codex packaged wrapper log
    transcript.jsonl  # Claude only: stream-json host events
    diff.patch        # what the skill changed vs the pristine fixture
    repo-status.txt   # git status --short
    check.txt         # the functional check's output
    stderr.log        # claude stderr
```

The host log records what the host exposes about launches and synthesis. Nested lane
outputs can be cleaned up by skills and are not guaranteed to be captured in full. Artifact-name transcript assertions are structural evidence; they do not independently prove a nested lane completed or that its review was correct.

The lanes' own outputs land in the run's temp dir, which the skill
cleans up — the transcript is the durable record.

## Fixtures

- `tests/fixture/` (shared) — `calc.py` with the seeded empty-list bug; used by review/codex/grok/gemini and the L1 engine lanes.
- `tests/smoke/fixtures/redundant/` — sums of squares with redundant collections; used by simplify.

Each is copied to a fresh `mktemp` + `git init` per run; the templates are never edited.
