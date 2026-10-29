meta = {"name": "multi", "description": "The same brief, unchanged, on every user-named model",
        "whenToUse": "the user names models to compare; the host synthesizes agreement and disagreement",
        "phases": [{"title": "Multi"}]}
# multi: user-named models, missing effort means medium, read-only, no substitution.
task = args["task"] + "\n\nReturn your answer, the supporting evidence, and your uncertainty."


def ask(m, i):
    return agent(task, label=f"multi:{m['model']}", phase="Multi", model=m["model"],
                 effort=m.get("effort", "medium"), web=bool(args.get("web")))


answers = parallel(args["models"], ask)
return {f"{m['model']}/{m.get('effort', 'medium')}": a for m, a in zip(args["models"], answers)}
