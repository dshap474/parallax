# Command surface

Both packages expose the same core capabilities with platform-native invocation syntax.

| Capability | Claude Code | Codex | Behavior |
| --- | --- | --- | --- |
| Review | `/plx:review` | `$plx:review` | One correctness rubric on two Medium models (opposite engine and host engine) for corroboration, optional security lane, synthesis, and one host-applied fix round |
| Simplify | `/plx:simplify` | `$plx:simplify` | Four opposite-engine Medium lanes simplify a plan or code; the host applies safe improvements |
| KISS | `/plx:kiss` | `$plx:kiss` | Load the user-authored KISS principles into the current context |
| Other host | `/plx:codex` | `$plx:claude` | Opposite-engine passthrough with full host access; default model/effort can be overridden |
| Grok | `/plx:grok` | `$plx:grok` | One isolated Grok passthrough; Grok at medium by default; explicit Grok 4.6 always uses medium |
| Gemini | `/plx:gemini` | `$plx:gemini` | One permission-confined Gemini passthrough via the Antigravity CLI (`agy`); `neon` at high by default; no shell |
| Devin | `/plx:devin` | `$plx:devin` | One full-access Devin passthrough; SWE High by default; no generic effort flag |
| Help | `/plx:help` | `$plx:help` | Load the Parallax skill map and research defaults into context |
| Unknowns | `/plx:unknown-unknowns` | `$plx:unknown-unknowns` | Host-only blindspot and comprehension work |
| Fanout | `/plx:fanout-and-synthesize` | `$plx:fanout-and-synthesize` | Single-model lanes (Haiku medium in Claude Code, Luna max in Codex; an optional first-argument model replaces it) by lens or shard, then one evidence-weighted synthesis by the host |
| Verify | `/plx:adversarial-verification` | `$plx:adversarial-verification` | Verifier lanes on two models try to refute claims; the host keeps survivors |
| Generate | `/plx:generate-and-filter` | `$plx:generate-and-filter` | Generator lanes, a host rubric filter, pairwise judge lanes on finalists, one recommendation |
| Ultracode | `/plx:ultracode` | `$plx:ultracode` | The host picks a shipped workflow or writes its own script; `plx-run` runs it deterministically as multi-engine lanes with per-lane web, journaled and resumable |

Every skill that launches models runs one shipped `plx-run` workflow: the passthroughs
run `ask`, and Review, Simplify, Fanout, Verify, and Generate run `review`, `simplify`,
`fanout`, `verify`, and `generate` then `judge`. The skill holds the host's judgment
(scope, briefs, synthesis, fixes); the workflow holds lanes, defaults, and access.

All skills are explicit-only so an expensive pipeline never starts merely because a
prompt resembles its description. Codex uses `allow_implicit_invocation: false`; Claude
uses `disable-model-invocation: true` with `user-invocable: true`.

## Model defaults and overrides

| Skill | Claude Code host | Codex host |
| --- | --- | --- |
| Review | Codex `sol` and Claude `opus` Medium | Claude `opus` and Codex `sol` Medium |
| Simplify | Codex `sol` Medium | Claude `opus` Medium |
| Opposite-host passthrough | `/plx:codex`: `sol` Medium | `$plx:claude`: `opus` Medium |

Codex, Claude, and Grok passthroughs accept explicit model and effort requests in natural
language (for example, `$plx:claude ask fable medium for <task>`); omitted settings keep
their defaults. Grok 4.6 is always normalized to medium. Devin takes a tier class
(`swe-medium`, `swe-high`, `swe-max`) or an exact model ID and rejects a separate effort value;
an explicitly retryable Devin protocol failure allows up to two fresh retries after
partial work is reconciled. Review and Simplify accept a current-message instruction
that replaces the engine for the whole round; Review also accepts two named models for its
pair. The selected CLI must have access to the
requested model.

Safety, full-access, and Git rules are in [Architecture](ARCHITECTURE.md#runtime-and-safety).

## Runtime tools (package-local `bin/`)

| Tool | Role |
| --- | --- |
| `plx-run` | The engine every skill runs on: shipped workflows (`run --name`), Ultracode scripts, `finish`, `show`, `stop`, `list` |
| `plx-engine` | Internal one-lane headless wrapper that `plx-run` spawns (safety pinned); `--resolve <class>` prints a class's current model |
| `plx-eval` | Optional local SQLite trace capture (`PLX_TRACE_DB`): `doctor` |
| `plx-skill` | Print a pipeline skill or reference |
