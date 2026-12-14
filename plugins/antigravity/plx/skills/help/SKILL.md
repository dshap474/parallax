---
name: help
description: Load a concise Parallax skill map and model defaults into the current context. No workflow is started. Use only when the user explicitly asks for plx:help.
---

# Parallax

Parallax provides these explicit skills. Help only loads this map; it runs nothing and
changes no files.

| Skill | Purpose |
| --- | --- |
| `$plx:review` | Sol and Opus Medium lanes each review correctness; security when relevant. The host verifies findings and fixes confirmed issues. |
| `$plx:simplify` | Four Sol Medium lanes suggest simplifications; the host applies confirmed improvements. |
| `$plx:kiss` | Loads KISS principles into context. |
| `$plx:unknown-unknowns` | Explores blind spots with the host. |
| `$plx:fanout-and-synthesize` | Flash medium lanes by lens or shard, then one synthesis by the host. |
| `$plx:adversarial-verification` | Mixed Sonnet High and Sol Low verifiers try to refute claims; the host keeps survivors. |
| `$plx:generate-and-filter` | Mixed Sonnet High and Sol Low lanes generate ideas and judge finalists pairwise; the host recommends one. |
| `$plx:ultracode` | Auto mode: the host picks or writes a deterministic multi-engine workflow, runs it, then synthesizes. |
| `$plx:codex`, `$plx:claude`, `$plx:grok`, `$plx:devin` | Direct requests to another engine. |

Every skill that launches models runs through one engine, `plx-run`: the skill says what to
do, and a shipped workflow (`ask`, `review`, `simplify`, `fanout`, `verify`, `generate`,
`judge`, ...) or an Ultracode script holds the lanes, models, and safety settings.

For web research and documentation lookup, use Flash at medium reasoning (`flash`, `medium`) in a read-only lane.
Follow explicit user model choices. Recommend relevant skills; invoke them only when the
user asks. Briefly acknowledge that Parallax context is loaded.

## Keeping engines current

Parallax defaults are model classes (`sol`, `opus`, `haiku`, `neon`, `flash`, `grok`, `swe-high`)
that resolve to the newest model each engine's CLI lists, so updating a CLI updates the
defaults. When the user asks to update or check what is available, run these (help itself
runs none of them):

| Engine | Update | List models |
| --- | --- | --- |
| Claude Code | `claude update` | aliases `opus`, `sonnet`, `haiku`, `fable` track the latest |
| Codex | `codex update` | `codex debug models` |
| Gemini (Antigravity) | `agy update` | `agy models` |
| Grok | `grok update` | `grok models` |
| Devin | `devin update` | `devin models` |
| Parallax | `agy plugin install <parallax-repo>/plugins/antigravity/plx` | — |

Missing optional engines (Grok, Devin) are fine; skip them. Pass an exact model ID
to a passthrough or override to hold a class back from a newer model.
