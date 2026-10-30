# Architecture

Parallax ships two host-native plugins over one runtime contract.

```text
Claude Code host                         Codex host
/plx:* skills                            $plx:<skill> skills
      │                                        │
      └────────── package-local plx-engine ────┘
                    │
        Codex · Claude · Grok · Gemini · Devin
```

## Host responsibilities

The current host authors plans, delegates Build, synthesizes Review and Simplify
findings, applies confirmed fixes, and performs the final gate. Each headless lane is
one isolated `plx-engine` process. Model defaults per skill are listed in
[Commands](COMMANDS.md).

## Package boundaries

Each package contains its own manifest, skills, `bin/`, `prompts/`, and license.
Both plugin systems copy installed plugins into caches, so runtime paths never
traverse to repository-level shared files.

`shared/bin/`, `shared/lib/` and `shared/prompts/` are canonical. `scripts/sync-shared.sh` copies them
into both packages and `--check` verifies byte-for-byte agreement. Skills stay
platform-specific because invocation syntax, host tools, and review polarity differ.

## Pipeline

`plan`, `build`, and `review` are separate workflows; `dev` runs them in sequence.
Plan and Review lanes are read-only. Build requires an accepted spec and delegates it to
one fresh same-host worker with no fallback writer. Review verifies lane findings and
the host fixes confirmed ones; behavior-changing or ambiguous findings go back to the
user. Simplify runs four read-only dimensions (reuse, simplification, efficiency,
altitude) and the host applies the smallest safe changes; it complements correctness
review. `kiss`, `orchestrate`, and `init` load context only and launch no lanes.

## Runtime and safety

`plx-engine` is a stdlib-only Python 3.9+ launcher in `bin/` over the `lib/plx_engine/`
package (one adapter module per engine). It pins transport settings per engine; callers choose
only engine, mode, rubric, model, effort, and whether the lane gets web (`--web`).

Lanes have no web unless the caller passes `--web`, which grants only the engine's own
vendor-side search and fetch: Claude `WebSearch`/`WebFetch`, Codex live `web_search`,
Gemini `google_web_search`/`web_fetch`, and Grok's built-in search. The sandbox network
stays off. `--web` is refused for Devin and for full-access transports. Grok's read-only
sandbox still allows shell network, so a Grok lane without `--web` can reach the network.

- Codex: user config, bundled skills, and the apps connector ignored, web search
  disabled without `--web`, approval policy `never`, ephemeral
  session, JSONL event log, explicit read-only or workspace-write sandbox. Never the approvals-and-sandbox bypass or `--yolo`.
- Claude: safe mode, no session persistence, strict MCP/network isolation, read-only
  tools or repo-confined sandboxed Bash. Dynamic system-prompt sections are excluded
  so parallel lanes share one cached prefix; the stream-json result must not report
  `is_error`. Safe mode disables guidance discovery, so the
  wrapper lists physical `AGENTS.md`, `CLAUDE.md`, `CLAUDE.local.md`, and
  `.claude/rules/*.md` files in the prompt, including ignored and untracked ones.
- Grok: `grok-4.7` at medium by default (`grok-4.6` always at medium), unattended tool
  approval, no planning, subagent, or memory features, Claude/Cursor/Codex
  customization imports disabled (repository guidance is listed in the prompt
  instead), and an explicit read-only or workspace kernel sandbox. A sandbox startup
  failure prints `PLX_GROK_SANDBOX_UNAVAILABLE` and never authorizes host-session
  substitution.
- Gemini: `auto` routing by default, sandbox required (macOS Seatbelt), read tools in
  `ro` and file-edit tools in `rw`; shell, extensions, MCP, and hooks disabled.
- Devin: one-shot print mode, generated config with imports, updates, and subagents
  disabled, workspace-trust prompt skipped, dangerous permission mode, no OS sandbox. Repository-native Devin hooks,
  MCP servers, rules, and skills may still load. The wrapper lists repository guidance,
  requires a terminal ATIF response and exit 0, and stops its process group on
  interruption.

Every engine runs as an owned child: SIGTERM/SIGINT to the wrapper stops the engine
and still writes the lane's usage record (see [Requirements](REQUIREMENTS.md#engine-contract)).

Full host access exists on exactly three paths: the single standalone Build worker
(`rw` `build-worker` lane, so it can write Git metadata and launch review lanes), the
explicit rubric-free opposite-host passthroughs (`/plx:codex`, `$plx:claude`), and the
Devin passthrough. Full access is a transport setting. It never expands the accepted
spec or user request, and never authorizes publication or external mutations.
Questions and reviews sent to full-access engines carry a no-edit instruction that no
sandbox enforces.

Standalone Build may create local commits that its accepted spec or the target
repository's instructions require, staging only Build-owned work. No skill pushes,
opens a pull request, merges, tags, releases, deploys, or publishes without separate
authority. Runtime briefs, logs, and outputs live in `plx-`-prefixed temp directories
removed by the engine's confined, non-recursive cleanup. Parallax adds no hooks, telemetry,
MCP, or target-repo `.parallax/` state. The one persistent exception is Ultracode's run
home, `~/.local/state/parallax/ultracode/<repo>-<hash>/`, which holds each run's script,
journal, and lane outputs so runs can resume; `plx-ultracode` refuses a home inside
the repository.

### Optional trace capture

When `PLX_TRACE_DB` names an absolute SQLite path, Parallax records skill runs and engine
lanes so routing, model defaults, and reviewer quality can be analyzed later. Capture is
local and opt-in. Records include the complete task, prompt, trace, and final-output
text, so treat the database as sensitive. If the variable is unset, the recorder reads a
literal `PLX_TRACE_DB=` line from `~/.config/parallax/env` (or
`$XDG_CONFIG_HOME/parallax/env`). That file is parsed, never sourced, and an explicit
process value wins.

`plx-engine` records each launched lane on its exit path and never changes the exit
code. A lane row holds:
- engine, model, effort, mode, rubric, and label;
- whether it had web, and its attempt number;
- the exit code and a failure class: quota, model, auth, timeout, interrupted, usage,
  protocol, or engine;
- served models, tokens, cost, and turns from the usage record.

A lane joins a run by, in order:
1. `PLX_TRACE_RUN`, which `plx-ultracode` sets for its lanes;
2. a `plx-<skill>.<suffix>` prompt directory;
3. the fresh temp directory holding its prompt.

Any other lane is a standalone run. Each lane-launching skill calls `plx-eval finish`
once, before deleting its temp directory. That call names the skill and records the
outcome and the final report. Review and Simplify also record a disposition for every
finding (`evaluation_json`). `plx-ultracode` records each run itself, with its script
as the host trace. `PLX_TRACE_CALLER` tags runs that tests or other tools start, so they
can be excluded from usage analysis.

Connections enable WAL and a five-second busy timeout. Schema version 2 databases migrate
in place to version 3, which only adds nullable columns. `plx-eval doctor` checks
integrity and counts. In a sandboxed host shell, the database directory must be
writable for capture to succeed. If it is not, each lane prints one non-fatal warning.
