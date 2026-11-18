---
name: ultracode
description: Choose and run a deterministic multi-engine workflow for the task (fanout, verify, tournament, review, loop-until-dry, or a custom script), then synthesize. Use only when the user invokes Ultracode.
argument-hint: "<task> [+500k]"
---

# $plx:ultracode

Parallax's automatic mode. The user names the task; you choose how to orchestrate it.
Write a short Python script, and `plx-run`, the engine every Parallax skill runs on, executes it deterministically: each
`agent()` call is a headless engine lane on Claude, Codex, Grok or Gemini, each call is
journaled, and finished lanes replay on resume. Pick a built-in pattern, combine
patterns, or write the shape the task needs.

## Opt-in

Invoking Ultracode is a standing opt-in for this thread. Run a workflow for every
substantive task; work solo only on conversational turns and trivial edits. "Ultracode
off" ends it. Aim for the most exhaustive, correct answer, but the user's instructions
win, and scale fits the request: "find any bugs" needs a few lanes, "audit this
thoroughly" needs a larger pool, more verifiers and a synthesis stage.

Work in a hybrid way. Scout inline first (list files, scope the diff, do any web
research you need yourself) to build the work list, then launch the workflow over it.
For multi-phase work (understand → design → implement → review), run one workflow per
phase and read each result before deciding the next.

## Launch

Note `git status`. Resolve `<plugin-root>` from this loaded `SKILL.md` path by removing
`/skills/ultracode/SKILL.md`. Then use one background shell call with the script in a
quoted heredoc. Never write the script into the repository:

```
<plugin-root>/bin/plx-run run --host codex --repo "$PWD" [--budget 500k] [--args '<json>'] - <<'PY'
meta = {"name": "review-changes", "description": "Review changed files, verify findings"}
...
PY
```

Request narrowly scoped host approval for this one call, because lanes need engine
logins and network, and Claude lanes cannot read their keychain login from inside the
Codex sandbox. Each engine keeps its own sandbox. Wait for the exit notification. Only read
the progress output if the user asks for status. To run a pattern directly:
`<plugin-root>/bin/plx-run run --host codex --name verify --args '<json>'`.

Map "+500k" in the request to `--budget 500k`.

## Script basics

- The first statement is `meta = {...}`: a pure literal with `name` (lowercase,
  dashes), a one-line `description`, and optional `whenToUse` and
  `phases: [{"title": ...}]`.
- The script body is restricted Python. Calls are synchronous, and a top-level
  `return` gives the result.
- Not allowed: imports, files, clock, randomness, `print`, classes, `with`, `global`
  (`nonlocal` is fine). `json.loads`/`json.dumps` and `dedent` are provided.
- In a comprehension, don't build lambdas that read the loop variable. Use
  `parallel(items, fn)` instead.
- `<plugin-root>/bin/plx-run check -` validates a script without spending anything.

## API

| Call | Meaning |
| --- | --- |
| `agent(prompt, *, label, phase, schema, engine, model, effort, mode="ro", rubric, web=False)` | One lane. Returns its final text, or a validated dict when `schema` is set. Returns **None** if the lane failed after one respawn, the engine is not signed in, or schema repair failed. |
| `parallel(thunks)` or `parallel(items, fn)` | Barrier. Results come back in input order. A raising item becomes None. `fn` gets `(item, index)` according to its arity. |
| `pipeline(items, *stages)` | No barrier between stages. Each stage gets `(prev, item, index)`. A stage that raises or returns None ends that item as None. |
| `phase(title)`, `log(msg)` | Progress groups and narrator lines. Inside stages, pass `phase=` to `agent()`. |
| `workflow(name or {"script_path": p}, args)` | Run a pattern or script inline, sharing this run's caps and budget. One level only. |
| `args`, `budget.total/spent()/remaining()`, `host` | Inputs, the output-token budget, and `"claude"` or `"codex"`. |

**Lane options:**
- **`model`** is an exact ID or a class (`opus`, `sonnet`, `haiku`, `fable`, `sol`, `astra`,
  `terra`, `luna`, `neon`, `argon`, `hydrogen`, `flash`, `grok`) that resolves to the newest
  model in that family when the lane starts.
- **`engine`** is inferred from the class or the model prefix (`claude-*`, `gpt-*`, `grok-*`,
  `gemini-*`). With no model, the host default is used: `sol` at medium.
- **`effort`** defaults per engine (Gemini: `high`).
- **`mode`** is `ro` or `rw`. rw lanes run one at a time. Keep `ro` unless the lane owns
  the files it writes. Full host access (`mode="full"`, and so Devin) is reserved for the
  shipped `ask` workflow; use the passthrough skills for it.
- **`rubric`** is a Parallax rubric name, such as `reviewer-correctness`.
- **`web=True`** gives the lane the engine's own web search and fetch tools. Set it for
  research, live facts and source checking; leave it off for code work. Lanes never have
  MCP tools, so use connectors yourself.

**Schemas:**
- The root must be `{"type":"object","properties":{...}}`, and `required` may only list
  declared properties.
- Supported keywords: `type`, `properties`, `required`, `additionalProperties`, `items`,
  `enum`, `const`, `minItems`, `maxItems`, `minimum`, `maximum`.
- Engines return free text. The runtime extracts the JSON, validates it, and runs one
  repair lane before returning None.

**Errors:**
- Script bugs abort the run with a line number and are resumable after a fix: a bad
  option, a bad schema, more than 4096 items, or nested `workflow()`.
- `BudgetExceeded` and `AgentCapReached` become None inside `parallel`/`pipeline`.
- Filter out Nones before using results.

## Pipeline vs barrier

Default to `pipeline()`. Use a barrier only when the next step needs all of the previous
results together: deduplicating across all findings, exiting early on zero results, or
comparing results against each other. Flattening, mapping or filtering a single item
belongs inside a stage. Smell test: `a = parallel(...)`, then a transform with no
dependency between items, then `parallel(...)` again should be a pipeline.

## Patterns

`<plugin-root>/bin/plx-run list` shows the patterns, and `<plugin-root>/bin/plx-run list <name>` prints a
pattern's source. Pattern sources are also worked examples of the dialect. Prefer a
pattern when it fits.

| Pattern | Use | Default lanes |
| --- | --- | --- |
| `fanout` | 2–8 independent lenses or shards | one model for every lane: `luna` max. Pass `web: true` for research |
| `verify` | refute claims or findings before acting | alternates `sol` low and `sonnet` high, so each item's verifiers are on different models. Undecided counts as refuted |
| `generate` | candidates from distinct angles | same Sonnet/sol mix. You filter the results |
| `judge` | rank finalists pairwise | same mix. A/B position alternates. You break ties |
| `multi` | the same brief on user-named models | the user's models. Missing effort means medium |
| `review` | correctness on two models, optional security | `reviewer-correctness` on Claude `opus` and Codex `sol` medium; security on the first |
| `dry` | loop-until-dry discovery | host default worker. Each issue is verified by a 2-of-3 lens vote |
| `simplify` | the four cleanup rubrics on one model | the opposite engine at medium; you apply the fixes |

**Overrides:** change a pattern's `engine`, `model`, `models` or `effort` only for a real
reason, and pass it as `"reason"` in the args: the user's words, or a concrete cause
such as a model being unavailable. The runtime refuses an override without a reason and
records every override in the journal. `multi` is exempt because the user names its
models.

Patterns return raw lane results. Synthesis, filtering and the final judgment are
yours.

## Quality patterns

- **Adversarial verify:** independent refuters for each finding. Kill the finding if a
  majority refute it.
- **Perspective-diverse verify:** give each verifier a distinct lens.
- **Judge panel:** several independent attempts, scored by judges, with the winner
  improved by the best ideas from the rest.
- **Loop-until-dry:** keep finding until K rounds in a row produce nothing new.
  Deduplicate against everything seen, not just what was confirmed.
- **Multi-modal sweep:** search the same space in different ways.
- **Completeness critic:** a final lane asks what is missing.
- **No silent caps:** `log()` anything you drop or truncate.

Parallax adds a rule here: put an item's verifiers on different vendors.

## Parallax invariants

- Briefs are neutral. Never put your suspected verdict or another lane's output into a
  verifier's brief.
- Lanes are read-only by default. Rubrics are referenced by name only.
- Lanes never commit or publish.
- Never substitute a model silently. If an engine is not signed in, its lanes return
  None and the run reports it. Tell the user to log in.
- After a read-only run, confirm `git status` is unchanged.

## Limits

- Concurrency is capped at min(16, CPUs − 2), and `--concurrency` can lower it.
- At most 1000 agents per run, 4096 items per call, and one level of nested workflows.
- `--budget` is a hard ceiling on output tokens, checked when each lane launches, so
  lanes already running can overshoot it.
- Cost is reported but never capped. Codex and Gemini report no cost.

## Resume and debug

- Every run prints its script path, journal and run ID.
- To iterate: `<plugin-root>/bin/plx-run stop <id>` if it is still running, edit the printed script,
  then `<plugin-root>/bin/plx-run run --host codex --script-path <p> --resume <id>`.
  Unchanged calls replay instantly. Resume reuses the earlier run's `--args` unless you
  pass new ones, and chained resumes keep every earlier result. Edited calls, and everything that depends on them, run live.
- A cached rw result replays without redoing its edits. If an rw lane was interrupted,
  resume refuses until you inspect the tree and pass `--rerun-interrupted-rw`.
- Before diagnosing an empty or unexpected result, read the journal, or run
  `<plugin-root>/bin/plx-run show <id> --journal`. Each lane's brief, output, log and usage are in
  the run's `lanes/` folder.

## Report

Lead with the answer, then cover:
- verification status, null lanes and failures, and unavailable engines;
- overrides and their reasons, and which lanes had web;
- output tokens and cost, including how many lanes reported no cost;
- the run ID.

Verify critical claims yourself before presenting them.
