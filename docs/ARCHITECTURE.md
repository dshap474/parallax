# Architecture

Parallax ships two host-native plugins over one runtime contract.

```text
Claude Code host                         Codex host
/plx:* skills                            $plx:<skill> skills
      │                                        │
      └────────── package-local plx-run ───────┘
                    │  one plx-engine process per lane
        Codex · Claude · Grok · Gemini · Devin
```

## Host responsibilities

The current host synthesizes Review and Simplify findings, applies confirmed fixes, and performs the final gate. Each headless lane is
one isolated `plx-engine` process. Skills never launch lanes themselves: each runs a
shipped `plx-run` workflow (`ask` for the passthroughs; `review`, `simplify`, `fanout`,
`verify`, `generate`, `judge`) or, for Ultracode, a host-written script. The workflow
holds lane shape, model defaults, and access; the skill holds scope, briefs, synthesis,
and fixes. Model defaults per skill are listed in [Commands](COMMANDS.md).

## Package boundaries

Each package contains its own manifest, skills, `bin/`, `prompts/`, and license.
Both plugin systems copy installed plugins into caches, so runtime paths never
traverse to repository-level shared files.

`shared/bin/`, `shared/lib/` and `shared/prompts/` are canonical. `scripts/sync-shared.sh` copies them
into both packages and `--check` verifies byte-for-byte agreement. Skills stay
platform-specific because invocation syntax, host tools, and review polarity differ.

## Pipeline

Review lanes are read-only. Review runs one correctness rubric on two models (the
opposite engine and the host's own engine) so findings can corroborate each other, plus
an optional security lane. It verifies lane findings and
the host fixes confirmed ones; behavior-changing or ambiguous findings go back to the
user. Simplify runs four read-only dimensions (reuse, simplification, efficiency,
altitude) and the host applies the smallest safe changes; it complements correctness
review. `kiss` and `help` load context only and launch no lanes.

## Runtime and safety

`plx-engine` is a stdlib-only Python 3.9+ launcher in `bin/` over the `lib/plx_engine/`
package (one adapter module per engine). It pins transport settings per engine; callers choose
only engine, mode, rubric, model, effort, and whether the lane gets web (`--web`).

Defaults and skills name model classes, not versions: `opus`, `sonnet`, `haiku`, `fable`
(Claude), `sol`, `astra`, `terra`, `luna` (Codex), `neon`, `argon`, `hydrogen`, `flash`
(Gemini), `grok`, and `swe-medium`, `swe-high`, `swe-max` (Devin). `lib/plx_engine/models.py`
resolves a class once per lane to the highest version the engine's own CLI lists
(`codex debug models`, `agy models`, `grok models`, `devin models`); the Claude CLI
resolves its aliases itself. Updating a CLI therefore moves its lanes to a newer model
without a Parallax release. Exact IDs pass through unchanged, which is how a caller holds
a class back. The usage record keeps the class as `model_class` and the exact ID as
`model`; `plx-engine --resolve <class>` prints the current ID.

Lanes have no web unless the caller passes `--web`, which grants only the engine's own
vendor-side search and fetch: Claude `WebSearch`/`WebFetch`, Codex live `web_search`,
Gemini `read_url_content` (its `search_web` is always on), and Grok's built-in search.
The sandbox network stays off. `--web` is refused for Devin and for full-access transports. Grok's read-only
sandbox still allows shell network, so a Grok lane without `--web` can reach the network.

- Codex: user config, bundled skills, and the apps connector ignored, web search
  disabled without `--web`, approval policy `never`, ephemeral
  session, JSONL event log, explicit read-only or workspace-write sandbox. Never the approvals-and-sandbox bypass or `--yolo`.
- Claude: safe mode, no session persistence, strict MCP/network isolation, read-only
  tools or repo-confined sandboxed Bash. Dynamic system-prompt sections are excluded
  so parallel lanes share one cached prefix; the stream-json result must not report
  `is_error`. Safe mode disables guidance discovery, so the
  wrapper lists physical `AGENTS.md`, `CLAUDE.md`, `CLAUDE.local.md`, and
  `.claude/rules/*.md` files in the prompt, including ignored and untracked ones but
  skipping dependency, cache, and worktree folders.
- Grok: `grok` at medium by default (`grok-4.6` always at medium), unattended tool
  approval, no planning, subagent, or memory features, Claude/Cursor/Codex
  customization imports disabled (repository guidance is listed in the prompt
  instead), and an explicit read-only or workspace kernel sandbox. The signed-in
  account's MCP connectors (X posting, payments) are switched off and the tools that call
  them removed; a run that still lists those tools fails with `PLX_GROK_MCP_EXPOSED`.
  Account user rules and Claude-plugin skills cannot be switched off, so the prompt tells
  the lane to ignore them. Both sandboxes can write to the system temp dirs. A sandbox startup
  failure prints `PLX_GROK_SANDBOX_UNAVAILABLE` and never authorizes host-session
  substitution.
- Gemini: runs through the Antigravity CLI (`agy`), `neon` at high by default,
  stream-json print mode with session-only permission rules: shell commands, sandbox
  escapes, MCP tools, and browser actuation denied; `ro` denies every file write and
  `rw` allows writes only inside the repo. Deny rules override user and project allow
  rules, and anything that would prompt is auto-denied headlessly. `search_web` has no
  deny rule, so a Gemini lane can use Google search even without `--web`. A logged-out
  `agy` waits for browser sign-in; the wrapper detects that and exits 3.
- Devin: one-shot print mode, generated config with imports, updates, and subagents
  disabled, workspace-trust prompt skipped, dangerous permission mode, no OS sandbox. Repository-native Devin hooks,
  MCP servers, rules, and skills may still load. The wrapper lists repository guidance,
  requires a terminal ATIF response and exit 0, and stops its process group on
  interruption.

Every engine runs as an owned child: SIGTERM/SIGINT to the wrapper stops the engine
and still writes the lane's usage record (see [Requirements](REQUIREMENTS.md#engine-contract)).

Full host access exists on exactly two paths: the explicit rubric-free opposite-host
passthroughs (`/plx:codex`, `$plx:claude`) and the Devin passthrough. Full access is a
transport setting. It never expands the user request, and never authorizes publication or external mutations.
Questions and reviews sent to full-access engines carry a no-edit instruction that no
sandbox enforces.

No skill pushes,
opens a pull request, merges, tags, releases, deploys, or publishes without separate
authority. A skill's own briefs and reports live in a `plx-`-prefixed temp directory it
deletes when done. Parallax adds no hooks, telemetry, MCP, or target-repo `.parallax/`
state. The one persistent exception is the run home,
`~/.local/state/parallax/runs/<repo>-<hash>/`, which holds each run's script, arguments
(including briefs), journal, and lane briefs, logs, and outputs so runs can resume;
`plx-run` keeps the newest 50 runs per repo and refuses a home inside the repository.
Full-access lanes (`mode="full"`) run only from the unmodified shipped `ask` workflow,
and other shipped workflows accept only engine, model, and effort from caller-named
lanes, so neither a host-written script nor workflow arguments can reach full access.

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
1. `PLX_TRACE_RUN`, which `plx-run` sets for its lanes;
2. a `plx-<skill>.<suffix>` prompt directory;
3. the fresh temp directory holding its prompt.

Any other lane is a standalone run. `plx-run` records each run itself, tagged with the
skill (`--skill`) and with its script as the host trace. Each skill then calls
`plx-run finish <run-id>` once, before deleting its temp directory, to record the
outcome and the final report. Review and Simplify also record a disposition for every
finding (`evaluation_json`). `PLX_TRACE_CALLER` tags runs that tests or other tools start, so they
can be excluded from usage analysis.

Connections enable WAL and a five-second busy timeout. Schema version 2 databases migrate
in place to version 3, which only adds nullable columns. `plx-eval doctor` checks
integrity and counts. In a sandboxed host shell, the database directory must be
writable for capture to succeed. If it is not, each lane prints one non-fatal warning.
