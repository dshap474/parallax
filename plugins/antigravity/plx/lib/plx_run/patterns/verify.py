meta = {"name": "verify", "description": "Independent refuters per item on alternating models; keep survivors",
        "whenToUse": "claims or findings that must be right before you act on them",
        "phases": [{"title": "Verify"}]}
# adversarial-verification: split verifiers between Sonnet high and sol low, each item's on different models.
MIX = [{"model": "sonnet", "effort": "high"}, {"model": "sol", "effort": "low"}]
if host == "codex":
    MIX = MIX[::-1]
VERDICT = {"type": "object", "required": ["refuted", "evidence"], "properties": {
    "refuted": {"type": "boolean"}, "evidence": {"type": "string"},
    "confidence": {"type": "string", "enum": ["low", "medium", "high"]}}}
lenses = args.get("lenses") or ["correctness", "evidence and sources"]
# Caller-named lanes choose only engine, model and effort.
mix = [{k: m[k] for k in ("engine", "model", "effort") if k in m} for m in args["models"]] if args.get("models") else MIX
votes = max(2, args.get("votes", 2))


def judge(item, _, i):
    def one(j):
        return agent(f"## Item\n{item['claim']}\n\n## Stated evidence\n{item.get('evidence', 'none')}\n\n"
                     f"## Lens\n{lenses[j % len(lenses)]}\n\nTry to prove this item wrong. Check it "
                     "directly; do not trust the stated evidence. Return refuted, the concrete "
                     "evidence, and your confidence. If you cannot decide, return refuted=true.",
                     label=f"verify:{i}:{j}", phase="Verify", schema=VERDICT,
                     web=bool(args.get("web")), **mix[(i + j) % len(mix)])
    found = [v for v in parallel(range(votes), one) if v]
    if len(found) < votes:
        log(f"item {i}: {votes - len(found)} verifier(s) returned null (counted against survival)")
    upheld = sum(1 for v in found if not v["refuted"])
    return {"item": item, "survived": upheld * 2 > votes, "votes": found}


return pipeline(args["items"], judge)
