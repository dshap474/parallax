meta = {"name": "fanout", "description": "Independent lanes on one model, one per lens or shard; the host synthesizes",
        "whenToUse": "broad questions, research sweeps, or sharded reads that split into 2-8 independent angles",
        "phases": [{"title": "Fanout"}]}
# fanout-and-synthesize: one model for every lane, never mixed; effort stays unless named.
DEFAULT = {"claude": {"model": "haiku", "effort": "medium"},
           "codex": {"model": "luna", "effort": "max"},
           "antigravity": {"model": "flash", "effort": "medium"}}[host]
lenses = args["lenses"]
if not 2 <= len(lenses) <= 8:
    raise ValueError("fanout takes 2-8 lenses")
# A user-named model keeps its own engine's default effort unless an effort is named too.
lane = {"model": args.get("model") or DEFAULT["model"],
        "effort": args.get("effort") or (None if args.get("model") else DEFAULT["effort"])}


def run(lens, i):
    return agent(f"## Task\n{args['task']}\n\n## Your lens\n{lens}\n\nWork independently and stay "
                 "inside your lens. Return your findings, the evidence for each, your remaining "
                 "uncertainty, and a recommendation.",
                 label=f"fanout:{i}", phase="Fanout", schema=args.get("schema"),
                 web=bool(args.get("web")), **lane)


answers = parallel(lenses, run)
return {"lanes": [{"lens": l, "answer": a} for l, a in zip(lenses, answers) if a is not None],
        "failed": [l for l, a in zip(lenses, answers) if a is None]}
