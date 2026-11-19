meta = {"name": "generate", "description": "Generators on distinct angles across two models; the host filters",
        "whenToUse": "open design or naming problems with a wide solution space, before judge",
        "phases": [{"title": "Generate"}]}
# generate-and-filter: Sonnet high and sol low, similar angles on different models.
MIX = [{"model": "sonnet", "effort": "high"}, {"model": "sol", "effort": "low"}]
if host == "codex":
    MIX = MIX[::-1]
IDEAS = {"type": "object", "required": ["ideas"], "properties": {"ideas": {"type": "array", "items": {
    "type": "object", "required": ["title", "description"],
    "properties": {"title": {"type": "string"}, "description": {"type": "string"}}}}}}
# Caller-named lanes choose only engine, model and effort.
mix = [{k: m[k] for k in ("engine", "model", "effort") if k in m} for m in args["models"]] if args.get("models") else MIX
angles, per = args["angles"], args.get("per_lane", 5)
if len(angles) < 2:
    raise ValueError("generate takes at least 2 angles")


def gen(angle, i):
    lane = mix[i % len(mix)]
    out = agent(f"## Goal\n{args['goal']}\n\n## Rubric\n{args['rubric']}\n\n## Your angle\n{angle}\n\n"
                f"Propose {per} distinct candidates from this angle. Make each concrete enough to "
                "judge against the rubric.",
                label=f"generate:{i}", phase="Generate", schema=IDEAS, web=bool(args.get("web")), **lane)
    return [dict(idea, angle=angle, model=lane["model"]) for idea in out["ideas"]] if out else []


return {"ideas": [idea for ideas in parallel(angles, gen) for idea in ideas]}
