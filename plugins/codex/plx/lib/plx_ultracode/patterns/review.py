meta = {"name": "review", "description": "Rubric review lanes on the engine opposite the host; the host verifies and fixes",
        "whenToUse": "reviewing a diff or scope for correctness, cleanup, structure, and optionally security",
        "phases": [{"title": "Review"}]}
# review: opposite-engine lanes; one override applies to the whole round.
DEFAULT = {"claude": {"engine": "codex", "model": "gpt-6.1-sol", "effort": "medium"},
           "codex": {"engine": "claude", "model": "claude-opus-5-5", "effort": "medium"}}[host]
lane = {k: args.get(k) or v for k, v in DEFAULT.items()}
if args.get("model") and not args.get("engine"):
    lane.pop("engine")  # infer the engine from the overriding model
if args.get("engine") and not args.get("model"):
    lane.pop("model")  # use the new engine's default model (and effort, unless given)
    if not args.get("effort"):
        lane.pop("effort")
brief = args["brief"] if args["brief"].startswith("## Review brief") else "## Review brief\n" + args["brief"]
dims = ["correctness", "cleanup", "structural"] + (["security"] if args.get("security") else [])
found = parallel(dims, lambda d: agent(brief, label=f"review:{d}", phase="Review",
                                       rubric=f"reviewer-{d}", **lane))
return dict(zip(dims, found))
