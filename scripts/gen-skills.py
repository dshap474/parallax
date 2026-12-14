#!/usr/bin/env python3
"""Render both plugins' lane-launching skills from one template each.

Templates live in `shared/skills/<skill>.md` (body only; each plugin keeps its own
frontmatter). `{{NAME}}` placeholders take host values from HOSTS and per-skill values
from SKILLS, so the Claude Code and Codex copies differ only where the hosts do.

USAGE:
    python3 scripts/gen-skills.py           # rewrite plugins/*/plx/skills/*/SKILL.md
    python3 scripts/gen-skills.py --check   # exit 1 and list drift without writing
"""

from __future__ import annotations

import pathlib
import re
import sys

# --------------------------------------------------------------------------- #
# Host values
# --------------------------------------------------------------------------- #

ROOT = pathlib.Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "shared" / "skills"

HOSTS = {
    "claude": dict(
        INV="/plx:", RUN="plx-run", HOST="claude",
        CALL="Launch it as one background Bash call (`run_in_background: true`) with the Bash "
             "sandbox disabled (`dangerouslyDisableSandbox: true`), because lanes need engine "
             "logins and network; each engine keeps its own sandbox. Wait for the exit "
             "notification; never poll or sleep.",
        CALL_ASK="Run it as one Bash call with the Bash sandbox disabled "
                 "(`dangerouslyDisableSandbox: true`), because the lane needs engine logins and "
                 "network; the engine keeps its own sandbox. Run long tasks in the background "
                 "(`run_in_background: true`) and wait for the exit notification; never poll or sleep.",
    ),
    "codex": dict(
        INV="$plx:", RUN="<plugin-root>/bin/plx-run", HOST="codex",
        CALL="Launch it as one background shell call with narrowly scoped host approval, "
             "because lanes need engine logins and network, and Claude lanes cannot read their "
             "keychain login from inside the Codex sandbox; each engine keeps its own sandbox. "
             "Wait on the call itself, not on its files.",
        CALL_ASK="Run it as one shell call with narrowly scoped host approval, because the lane "
                 "needs engine logins and network, and Claude lanes cannot read their keychain "
                 "login from inside the Codex sandbox; the engine keeps its own sandbox. Run long "
                 "tasks in the background and wait on the call itself, not on its files.",
    ),
    "antigravity": dict(
        INV="$plx:", RUN="<plugin-root>/bin/plx-run", HOST="antigravity",
        CALL="Launch it as one background shell call (`run_command` with `WaitMsBeforeAsync: 500`), "
             "because lanes need engine logins and network; each engine keeps its own sandbox. "
             "Wait for the completion notification; never poll or sleep.",
        CALL_ASK="Run it as one shell call (`run_command`), because the lane needs engine logins "
                 "and network; the engine keeps its own sandbox. Run long tasks in the background "
                 "(`WaitMsBeforeAsync: 500`) and wait for the completion notification; never poll "
                 "or sleep.",
    ),
}
OUTPUT = ("The output prints the run ID, one line per lane (`✗ … → null (reason)` marks a "
          "failed lane; \"not signed in\" means the user must log in to that CLI), and ends "
          "with `--- result ---` and the workflow's result. A result over 20,000 characters is "
          "cut there; read the full `result` from the `result.json` the output names.")
MIX = {"claude": "`sonnet` at high effort and `sol` at low effort",
       "codex": "`sol` at low effort and `sonnet` at high effort",
       "antigravity": "`sonnet` at high effort and `sol` at low effort"}

# --------------------------------------------------------------------------- #
# Skills: template -> {host: (skill directory, values) | [(skill directory, values), ...]}
# --------------------------------------------------------------------------- #

FULL_ASK = dict(
    claude=[("codex", dict(E="codex", EN="Codex", M="sol", EX="luna low"))],
    codex=[("claude", dict(E="claude", EN="Claude", M="opus", EX="opus at max"))],
    antigravity=[
        ("codex", dict(E="codex", EN="Codex", M="sol", EX="luna low")),
        ("claude", dict(E="claude", EN="Claude", M="opus", EX="opus at max")),
    ],
)
SKILLS = {
    "ask-full": FULL_ASK,
    "gemini": {h: ("gemini", {}) for h in ("claude", "codex")},
    "grok": {h: ("grok", {}) for h in HOSTS},
    "devin": {h: ("devin", {}) for h in HOSTS},
    "review": {
        "claude": ("review", dict(PAIR="Codex `sol` at `medium`, matching `/plx:codex`, and "
                                       "Claude `opus` at `medium`")),
        "codex": ("review", dict(PAIR="Claude `opus` at `medium`, matching `$plx:claude`, and "
                                      "Codex `sol` at `medium`")),
        "antigravity": ("review", dict(PAIR="Codex `sol` at `medium`, matching `$plx:codex`, and "
                                            "Claude `opus` at `medium`, matching `$plx:claude`"))},
    "simplify": {"claude": ("simplify", dict(SM="Codex `sol`", PT="/plx:codex")),
                 "codex": ("simplify", dict(SM="Claude `opus`", PT="$plx:claude")),
                 "antigravity": ("simplify", dict(SM="Codex `sol`", PT="$plx:codex"))},
    "fanout-and-synthesize": {
        "claude": ("fanout-and-synthesize", dict(FD="`haiku` at medium effort", FEX="sonnet")),
        "codex": ("fanout-and-synthesize", dict(FD="`luna` at max effort", FEX="terra")),
        "antigravity": ("fanout-and-synthesize", dict(FD="`flash` at medium effort", FEX="neon"))},
    "adversarial-verification": {h: ("adversarial-verification", dict(MIX=MIX[h])) for h in HOSTS},
    "generate-and-filter": {h: ("generate-and-filter", dict(MIX=MIX[h])) for h in HOSTS},
}
FULL_ACCESS = {"codex", "claude", "devin"}  # these lanes have no engine sandbox


def record(evaluation):
    extra = " \\\n  --evaluation-file <tmp>/evaluation.json" if evaluation else ""
    text = ("## Record\n\nSave your final report as `<tmp>/report.md` and record it against "
            "the run ID:\n\n```\n{{RUN}} finish <run-id> --repo <repo> --outcome "
            "<pass|fail|partial|aborted> \\\n  --verification <pass|fail|not-run> "
            "--host-model <your model ID> \\\n  --report-file <tmp>/report.md" + extra + "\n```\n\n")
    if evaluation:
        text += ("`<tmp>/evaluation.json` lists every finding the lanes raised, kept or not, "
                 "with the lanes that raised it (the result keys):\n\n```\n"
                 '{"findings": [{"title": "...", "severity": "...", "lanes": ["..."],\n'
                 '  "disposition": "accepted|rejected|deferred|not-addressed", "reason": "..."}]}\n```\n\n')
    return text + ("It does nothing when trace capture is off. If it fails, say so in one line "
                   "and continue. Then delete `<tmp>`.")


def resolve_line(host, name):
    if host == "claude":
        return "Use the packaged helpers on PATH."
    return (f"Resolve `<plugin-root>` from this loaded `SKILL.md` path by removing\n"
            f"`/skills/{name}/SKILL.md`. Use its packaged helpers in `<plugin-root>/bin/`.")


# --------------------------------------------------------------------------- #
# Rendering
# --------------------------------------------------------------------------- #


def render(template, host, name, values):
    v = dict(HOSTS[host], OUTPUT=OUTPUT, RESOLVE=resolve_line(host, name), **values)
    if "--name ask" in template:
        v["CALL"] = v["CALL_ASK"]
        if name in FULL_ACCESS:
            v["CALL"] = v["CALL"].replace("; the engine keeps its own sandbox", "").replace(
                "the engine keeps its own sandbox. ", "")
    text = template.replace("{{RECORD_EVAL}}", record(True)).replace("{{RECORD}}", record(False))
    for key, value in v.items():
        text = text.replace("{{" + key + "}}", value)
    for key, value in v.items():  # values may themselves hold placeholders
        text = text.replace("{{" + key + "}}", value)
    left = re.findall(r"\{\{\w+\}\}", text)
    if left:
        raise SystemExit(f"gen-skills: {name} ({host}) has unfilled {', '.join(sorted(set(left)))}")
    return text


def targets():
    for template_name, hosts in SKILLS.items():
        template = (TEMPLATES / f"{template_name}.md").read_text()
        for host, entry in hosts.items():
            entries = entry if isinstance(entry, list) else [entry]
            for name, values in entries:
                path = ROOT / "plugins" / host / "plx" / "skills" / name / "SKILL.md"
                front = path.read_text().split("---", 2)[1]
                yield path, "---" + front + "---\n\n" + render(template, host, name, values)


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #


def main(argv):
    check = argv == ["--check"]
    if argv and not check:
        print("usage: scripts/gen-skills.py [--check]", file=sys.stderr)
        return 2
    drift = 0
    for path, text in targets():
        if path.read_text() != text:
            drift += 1
            if check:
                print(f"drift: {path.relative_to(ROOT)}", file=sys.stderr)
            else:
                path.write_text(text)
    if check and drift:
        print("run scripts/gen-skills.py after editing shared/skills/", file=sys.stderr)
    return 1 if check and drift else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
