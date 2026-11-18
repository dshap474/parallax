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
| `$plx:review` | Opus and Sol Medium lanes each review correctness; security when relevant. The host verifies findings and fixes confirmed issues. |
| `$plx:simplify` | Four Opus Medium lanes suggest simplifications; the host applies confirmed improvements. |
| `$plx:kiss` | Loads KISS principles into context. |
| `$plx:unknown-unknowns` | Explores blind spots with the host. |
| `$plx:fanout-and-synthesize` | Luna max lanes by lens or shard, then one synthesis by the host. |
| `$plx:adversarial-verification` | Mixed Sol Low and Sonnet High verifiers try to refute claims; the host keeps survivors. |
| `$plx:generate-and-filter` | Mixed Sol Low and Sonnet High lanes generate ideas and judge finalists pairwise; the host recommends one. |
| `$plx:ultracode` | Auto mode: the host picks or writes a deterministic multi-engine workflow, runs it, then synthesizes. |
| `$plx:claude`, `$plx:grok`, `$plx:gemini`, `$plx:devin` | Direct requests to another engine. |

Every skill that launches models runs through one engine, `plx-run`: the skill says what to
do, and a shipped workflow (`ask`, `review`, `simplify`, `fanout`, `verify`, `generate`,
`judge`, ...) or an Ultracode script holds the lanes, models, and safety settings.

For web research and documentation lookup, use Luna at max reasoning (`luna`, `max`) in a read-only lane.
Follow explicit user model choices. Recommend relevant skills; invoke them only when the
user asks. Briefly acknowledge that Parallax context is loaded.

## Keeping engines current

Parallax defaults are model classes (`sol`, `opus`, `haiku`, `neon`, `grok`, `swe-high`)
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
| Parallax | `codex plugin marketplace upgrade parallax-marketplace && codex plugin add plx@parallax-marketplace` | — |

Missing optional engines (Grok, Gemini, Devin) are fine; skip them. Pass an exact model ID
to a passthrough or override to hold a class back from a newer model.
