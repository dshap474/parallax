meta = {"name": "review", "description": "Correctness on two models for corroboration, optional security; the host verifies and fixes",
        "whenToUse": "reviewing a diff or scope for correctness, and optionally security",
        "phases": [{"title": "Review"}]}
# review: correctness on the opposite engine and the host engine; security on the first.
# `models` replaces the pair (an `effort` override fills entries without one); any other
# override applies to every default lane.
SOL = {"engine": "codex", "model": "sol", "effort": "medium"}
OPUS = {"engine": "claude", "model": "opus", "effort": "medium"}
PAIR = {"claude": [SOL, OPUS], "codex": [OPUS, SOL], "antigravity": [SOL, OPUS]}[host]


def lane_for(default):
    lane = {k: args.get(k) or v for k, v in default.items()}
    if args.get("model") and not args.get("engine"):
        lane.pop("engine")  # infer the engine from the overriding model
    if args.get("engine") and not args.get("model"):
        lane.pop("model")  # use the new engine's default model (and effort, unless given)
        if not args.get("effort"):
            lane.pop("effort")
    return lane


if args.get("models"):
    pair = [dict({"effort": args["effort"]} if args.get("effort") else {},
                 **{k: m[k] for k in ("engine", "model", "effort") if k in m}) for m in args["models"]]
else:
    pair = [lane_for(d) for d in PAIR]
brief = args["brief"] if args["brief"].startswith("## Review brief") else "## Review brief\n" + args["brief"]
lanes = [(f"correctness-{i + 1}", "correctness", m) for i, m in enumerate(pair)]
if args.get("security"):
    lanes.append(("security", "security", pair[0]))
found = parallel(lanes, lambda l: agent(brief, label=f"review:{l[0]}", phase="Review",
                                        rubric=f"reviewer-{l[1]}", **l[2]))
return dict(zip([l[0] for l in lanes], found))
