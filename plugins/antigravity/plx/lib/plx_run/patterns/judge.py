meta = {"name": "judge", "description": "Pairwise judges on every finalist pair, A/B alternated, models alternated",
        "whenToUse": "ranking 2+ finalists against a rubric; the host breaks ties",
        "phases": [{"title": "Judge"}]}
# generate-and-filter: judge every pair, alternate position and model across judges.
MIX = [{"model": "sonnet", "effort": "high"}, {"model": "sol", "effort": "low"}]
if host == "codex":
    MIX = MIX[::-1]
CALL = {"type": "object", "required": ["winner", "reasons"], "properties": {
    "winner": {"type": "string", "enum": ["A", "B"]}, "reasons": {"type": "string"}}}
# Caller-named lanes choose only engine, model and effort.
mix = [{k: m[k] for k in ("engine", "model", "effort") if k in m} for m in args["models"]] if args.get("models") else MIX
finalists = args["finalists"]
if len(finalists) < 2:
    raise ValueError("judge takes at least 2 finalists")
pairs = [(a, b) for a in range(len(finalists)) for b in range(a + 1, len(finalists))]


def compare(pair, k):
    a, b = pair if k % 2 == 0 else pair[::-1]
    out = agent(f"## Rubric\n{args['rubric']}\n\n## Candidate A\n{json.dumps(finalists[a])}\n\n"
                f"## Candidate B\n{json.dumps(finalists[b])}\n\nJudge which candidate better meets "
                "the rubric. Return the winner (A or B) and your reasons.",
                label=f"judge:{pair[0]}v{pair[1]}", phase="Judge", schema=CALL, **mix[k % len(mix)])
    return out and {"a": pair[0], "b": pair[1], "winner": a if out["winner"] == "A" else b,
                    "reasons": out["reasons"]}


calls = parallel(pairs, compare)
wins = {i: 0 for i in range(len(finalists))}
for c in calls:
    if c:
        wins[c["winner"]] += 1
return {"pairs": [c for c in calls if c], "wins": wins, "failed": sum(1 for c in calls if not c)}
