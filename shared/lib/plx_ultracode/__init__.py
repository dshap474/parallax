"""Parallax Ultracode: deterministic multi-engine workflows over plx-engine lanes.

The host writes a restricted-Python script (agent/parallel/pipeline/phase/log/workflow);
plx-ultracode checks it, runs every agent() as a plx-engine lane, journals each call,
and replays finished lanes on resume.

USAGE:
    plx-ultracode run --host claude --repo "$PWD" - <<'PY'
    meta = {"name": "demo", "description": "One lane"}
    return agent("Summarize README.md in one sentence.", model="claude-haiku-5-5")
    PY
"""
