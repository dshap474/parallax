meta = {"name": "dry", "description": "Loop-until-dry discovery: finders each round, 2-of-3 lens verification",
        "whenToUse": "unknown-size discovery (bugs, issues, edge cases) where one pass misses the tail",
        "phases": [{"title": "Find"}, {"title": "Verify"}]}
ISSUES = {"type": "object", "required": ["issues"], "properties": {"issues": {"type": "array", "items": {
    "type": "object", "required": ["title", "detail"],
    "properties": {"title": {"type": "string"}, "detail": {"type": "string"}}}}}}
VOTE = {"type": "object", "required": ["real", "why"], "properties": {
    "real": {"type": "boolean"}, "why": {"type": "string"}}}
LENSES = ["correctness", "reproducibility", "impact"][:args.get("lenses", 3)]
lane = {k: args[k] for k in ("model", "effort") if args.get(k)}  # host default worker otherwise
seen, confirmed, dry, rounds = set(), [], 0, 0

while dry < args.get("dry", 2) and rounds < args.get("max_rounds", 8):
    rounds += 1
    found = parallel(args["finders"], lambda f, i: agent(
        f + "\n\nReturn every distinct issue you find, each with a short title and the evidence.",
        label=f"find:{rounds}:{i}", phase="Find", schema=ISSUES, **lane))
    fresh = []
    for out in found:
        for issue in (out or {}).get("issues", []):
            key = issue["title"].strip().lower()
            if key not in seen:
                seen.add(key)
                fresh.append(issue)
    if not fresh:
        dry += 1
        continue
    dry = 0

    def judge(issue, i):
        votes = parallel(LENSES, lambda lens: agent(
            f"## Claimed issue\n{issue['title']}\n{issue['detail']}\n\nJudge it through the {lens} "
            "lens. Check directly. Is it real?", label=f"verify:{rounds}:{i}:{lens}",
            phase="Verify", schema=VOTE, **lane))
        return issue if sum(1 for v in votes if v and v["real"]) * 2 > len(LENSES) else None

    confirmed += [c for c in parallel(fresh, judge) if c]
    log(f"round {rounds}: {len(fresh)} new, {len(confirmed)} confirmed so far")

stopped = "dry" if dry >= args.get("dry", 2) else "max_rounds"
if stopped == "max_rounds":
    log(f"stopped at max_rounds={rounds}; discovery may not be exhausted")
return {"confirmed": confirmed, "rounds": rounds, "stopped": stopped}
