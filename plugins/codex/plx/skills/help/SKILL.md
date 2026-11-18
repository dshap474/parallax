---
name: help
description: Load a concise Parallax skill map and model defaults into the current context. No workflow is started.
argument-hint: ""
---

# Parallax

Parallax provides these explicit skills. Help only loads this map; it runs nothing and
changes no files.

| Skill | Purpose |
| --- | --- |
| `$plx:review` | Opus 5.5 and GPT-6.2 Sol Medium lanes each review correctness; security when relevant. The host verifies findings and fixes confirmed issues. |
| `$plx:simplify` | Four Opus 5.5 Medium lanes suggest simplifications; the host applies confirmed improvements. |
| `$plx:kiss` | Loads KISS principles into context. |
| `$plx:unknown-unknowns` | Explores blind spots with the host. |
| `$plx:fanout-and-synthesize` | Host-led GPT-6 Luna max subagent lanes by lens or shard, then one synthesis. |
| `$plx:adversarial-verification` | Mixed GPT-6.2 Sol Low and Sonnet 5.5 High verifiers try to refute claims; the host keeps survivors. |
| `$plx:generate-and-filter` | Mixed GPT-6.2 Sol Low and Sonnet 5.5 High lanes generate ideas and judge finalists pairwise; the host recommends one. |
| `$plx:ultracode` | Auto mode: the host picks or writes a deterministic multi-engine workflow, runs it with `plx-ultracode`, then synthesizes. |
| `$plx:claude`, `$plx:grok`, `$plx:gemini`, `$plx:devin` | Direct requests to another engine. |

For web research and documentation lookup, use GPT-6 Luna at max reasoning (`gpt-6-luna`, `max`) in a read-only lane.
Follow explicit user model choices. Recommend relevant skills; invoke them only when the
user asks. Briefly acknowledge that Parallax context is loaded.

## Keeping engines current

Parallax pins exact model IDs; newer models reach its defaults through Parallax
releases. When the user asks to update or check what is available, run these
(help itself runs none of them):

| Engine | Update | List models |
| --- | --- | --- |
| Claude Code | `claude update` | aliases `opus`, `sonnet`, `haiku`, `fable` track the latest |
| Codex | `codex update` | `codex debug models` |
| Gemini (Antigravity) | `agy update` | `agy models` |
| Grok | `grok update` | `grok models` |
| Devin | `devin update` | `devin models` |
| Parallax | `codex plugin marketplace upgrade parallax-marketplace && codex plugin add plx@parallax-marketplace` | — |

Missing optional engines (Grok, Gemini, Devin) are fine; skip them. Any listed model ID
can be passed explicitly to a passthrough or override without waiting for a release.
