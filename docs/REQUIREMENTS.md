# Requirements and setup

Parallax orchestrates local engine CLIs; it does not host or proxy models.

| Host package | Required host | Required pipeline engines | Optional |
| --- | --- | --- | --- |
| Claude Code | authenticated `claude` | authenticated `codex` | `grok`, `agy` (Gemini), `devin` |
| Codex | authenticated `codex` | authenticated `claude` | `grok`, `agy` (Gemini), `devin` |

The Codex CLI and Claude Code CLI must be available on `PATH`, as must `python3`
(3.9 or newer): `bin/plx-run` and `bin/plx-engine` are stdlib-only Python programs. Review runs its
correctness rubric on both Codex and Claude, and Simplify uses the opposite engine, by default. Grok overrides and the Grok passthrough use
Grok 4.6 and require a current CLI and `grok login` or `XAI_API_KEY`. The Gemini
passthrough requires the Antigravity CLI (`agy`) signed in by running `agy`. The
Devin passthrough requires the Devin CLI and `devin auth login`. No pipeline requires
Grok, Gemini, or Devin.

## Engine contract

Skills run `bin/plx-run`, which launches every lane as one `bin/plx-engine` process:

```text
plx-engine --engine codex|claude|grok|gemini --mode ro|rw --repo <absolute-path> \
  --prompt-file <file> [--rubric <name>] [--model <model>] [--effort <level>] \
  [--web] [--usage <file>] (--stdout | --out <file> --log <file>)
```

Devin uses the same wrapper with its explicit transport contract:

```text
plx-engine --engine devin --mode full-access --repo <absolute-path> \
  --prompt-file <file> [--model <exact-model-id>] [--usage <file>] \
  (--stdout | --out <file> --log <file>)
```

Exit codes are `0` success, `1` engine failure, `2` usage error, `3` authentication
required, `4` a retryable Devin protocol failure, and `130`/`143` when SIGINT/SIGTERM
stopped the engine. Long engine calls should run in a retained or background shell.

Any model ID passes through to the engine CLI unchanged; there is no model registry.
When the engine reports which model it served and none matches `--model`, the wrapper
warns on stderr and the lane still succeeds (Codex reports no served model). Each lane
with `--out` (or an explicit `--usage`) writes a JSON usage record, on failure and
interruption too: requested and served models, wall time, tokens, and vendor-reported
cost (`null` when the engine does not report it; Codex and Gemini report no cost). Per-engine sandbox and permission settings are described
in [Architecture](ARCHITECTURE.md#runtime-and-safety).

## Optional trace capture

Set `PLX_TRACE_DB` to an absolute SQLite path, or put a literal `PLX_TRACE_DB=<path>`
line in `~/.config/parallax/env`. Then `plx-engine` records every launched lane,
`plx-run` records each run, and `plx-run finish` attaches the host's outcome and report. With neither set, capture is disabled and every
call is a no-op. Recording is best-effort and never changes an engine's exit code. See
[Architecture](ARCHITECTURE.md#optional-trace-capture) for grouping, the schema, and
privacy.

## Local development install

From the repository root:

```text
claude plugin marketplace add .
claude plugin install plx@parallax-marketplace

codex plugin marketplace add .
codex plugin add plx@parallax-marketplace
```

Start a new host session after installing or updating so new skills and tools are loaded.
