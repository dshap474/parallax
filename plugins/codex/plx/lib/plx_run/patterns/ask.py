meta = {"name": "ask", "description": "One lane on one named engine; the host relays its answer",
        "whenToUse": "the single-engine passthroughs: codex, claude, gemini, grok, devin",
        "phases": [{"title": "Ask"}]}
# Codex, Claude and Devin get full host access; Gemini and Grok stay in their sandboxes and
# write inside the repo only when `write` is set for an explicit implementation request.
FULL = ["codex", "claude", "devin"]
engine = args["engine"]
if engine not in FULL + ["gemini", "grok"]:
    raise ValueError(f"ask: unknown engine {engine!r}")
mode = "full" if engine in FULL else ("rw" if args.get("write") else "ro")
lane = {k: args[k] for k in ("model", "effort") if args.get(k)}
return agent(args["prompt"], label=f"ask:{engine}", phase="Ask", engine=engine, mode=mode, **lane)
