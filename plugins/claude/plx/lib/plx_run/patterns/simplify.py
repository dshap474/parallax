meta = {"name": "simplify", "description": "Reuse, simplification, efficiency and altitude rubrics on one model; the host applies fixes",
        "whenToUse": "cleaning up changed code or a plan; not a bug hunt",
        "phases": [{"title": "Simplify"}]}
# simplify: all four rubrics on the opposite engine at medium. An engine, model or effort
# override applies to all four lanes.
DEFAULT = {"claude": {"engine": "codex", "model": "sol", "effort": "medium"},
           "codex": {"engine": "claude", "model": "opus", "effort": "medium"},
           "antigravity": {"engine": "codex", "model": "sol", "effort": "medium"}}[host]
RUBRICS = ["reuse", "simplification", "efficiency", "altitude"]
lane = {k: args.get(k) or v for k, v in DEFAULT.items()}
if args.get("model") and not args.get("engine"):
    lane.pop("engine")  # infer the engine from the overriding model
if args.get("engine") and not args.get("model"):
    lane.pop("model")  # use the new engine's default model (and effort, unless given)
    if not args.get("effort"):
        lane.pop("effort")
brief = args["brief"] if args["brief"].startswith("## Simplify brief") else "## Simplify brief\n" + args["brief"]
found = parallel(RUBRICS, lambda r: agent(brief, label=f"simplify:{r}", phase="Simplify",
                                          rubric=f"simplify-{r}", **lane))
return dict(zip(RUBRICS, found))
