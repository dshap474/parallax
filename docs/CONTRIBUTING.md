# Contributing

Parallax is a dual-plugin monorepo. Keep changes narrow and preserve each installable
package as a complete cache-safe unit.

## Where changes belong

- Edit shared engine execution in `shared/bin/` (commands) and `shared/lib/` (the
  `plx_engine` package).
- Edit shared lane judgment in `shared/prompts/`.
- Run `scripts/sync-shared.sh` after either change; never hand-edit generated copies.
- Edit lane-launching skills (passthroughs, review, simplify, fanout, verify,
  generate) in `shared/skills/<skill>.md`, then run `scripts/gen-skills.py`; it renders
  both plugins' `SKILL.md` bodies with host values and keeps each plugin's frontmatter.
  Edit the remaining host-native skills and configs under `plugins/claude/plx/` or
  `plugins/codex/plx/`.
- Keep the Claude marketplace in `.claude-plugin/marketplace.json` and the Codex
  marketplace in `.agents/plugins/marketplace.json`.

Skills carry their complete pipeline inline. Rubric text shared across runs stays in
`prompts/` and is injected by bare rubric name. External engine execution belongs only
in `plx-engine`, and every skill reaches it through `plx-run`: a skill runs a shipped
workflow from `lib/plx_run/patterns/` (or, for `ultracode`, a host-written script) and
never names `plx-engine` or starts subagents. Lane shape and model defaults live in the
workflow; the skill keeps the host's judgment. Full host access (`mode="full"`) is
available only to the unmodified shipped `ask` workflow. Optional
trace capture belongs in `plx_engine/trace.py` (`plx-eval`, opt-in via `PLX_TRACE_DB`).
Do not add plugin-root traversal, repo-local runtime state, hooks, telemetry services, or
publishing behavior.

Codex skills use bare capability names (such as `review`) and `agents/openai.yaml` with implicit invocation
disabled. Claude skills use `/plx:*` namespaced commands and explicit-only frontmatter
(`disable-model-invocation: true`, `user-invocable: true`). Equivalent capability does
not mean identical prose: preserve host-native tools and review polarity.
Each shipped workflow defines its lanes' model defaults. Keep full host access to the paths
listed in [Architecture](ARCHITECTURE.md#runtime-and-safety), and keep Codex's combined
approvals-and-sandbox bypass and `--yolo` prohibited.

## Verification

```bash
scripts/sync-shared.sh --check
bash tests/run.sh
claude plugin validate .
claude plugin validate plugins/claude/plx
```

`tests/run.sh` is model-free. The behavioral suite under `tests/smoke/`
spends more tokens and is opt-in.
The local release skill validates the Codex package by installing it with the Codex CLI
inside a temporary `CODEX_HOME` and comparing the cache byte-for-byte with source.

Do not push, tag, open PRs, or publish unless the current user explicitly requests it.
