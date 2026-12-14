"""Model classes: resolve a class name (sol, opus, neon, ...) to the newest exact model ID.

Defaults and skills name classes, so a CLI update that lists a newer model in a class
moves every lane to it without a Parallax release. Each engine's own CLI is the
source: Claude resolves its aliases natively; Codex, Gemini (agy), Grok and Devin are
asked for their model lists and the highest version in the class wins. Exact IDs
pass through unchanged.

USAGE:
    from plx_engine import models
    models.engine_for("sol")             # "codex" (None for an exact ID)
    models.resolve("codex", "sol")       # "gpt-6.2-sol"; raises Unresolved on failure
    models.resolve("codex", "gpt-6-sol") # unchanged
"""

from __future__ import annotations

import json
import re
import subprocess
from typing import List, Optional

# --------------------------------------------------------------------------- #
# Classes
# --------------------------------------------------------------------------- #

# class -> engine. Claude classes are the claude CLI's own aliases.
CLASSES = {
    "opus": "claude", "sonnet": "claude", "haiku": "claude", "fable": "claude",
    "sol": "codex", "astra": "codex", "terra": "codex", "luna": "codex",
    "neon": "gemini", "argon": "gemini", "hydrogen": "gemini", "flash": "gemini",
    "grok": "grok",
    "swe-medium": "devin", "swe-high": "devin", "swe-max": "devin",
}

VERSION = r"(\d+(?:\.\d+)*)"
# engine -> (model-list argv, exact-ID pattern for a class; group 1 is the version)
LISTS = {
    "codex": (["codex", "debug", "models"], lambda c: rf"gpt-{VERSION}-{c}"),
    "gemini": (["agy", "models"], lambda c: rf"gemini-{VERSION}-{c}"),
    "grok": (["grok", "models"], lambda c: rf"grok-{VERSION}"),
    "devin": (["devin", "models"], lambda c: rf"swe-{VERSION}-{c.split('-', 1)[1]}"),
}
AGY_EFFORT = re.compile(r"-(low|medium|high|xhigh|max)$")
AUTH = re.compile(r"sign in|not logged in|not authenticated|authentication required", re.I)


class Unresolved(Exception):
    """A class could not be resolved; `auth` marks a missing sign-in."""

    def __init__(self, message: str, auth: bool = False):
        super().__init__(message)
        self.auth = auth


def engine_for(model: str) -> Optional[str]:
    return CLASSES.get(model)


# --------------------------------------------------------------------------- #
# Resolution
# --------------------------------------------------------------------------- #


def resolve(engine: str, model: str) -> str:
    if CLASSES.get(model) != engine or engine == "claude":
        return model
    argv, pattern = LISTS[engine]
    try:
        result = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, timeout=120)
    except FileNotFoundError:
        return model  # the adapter reports the missing CLI
    except subprocess.TimeoutExpired:
        raise Unresolved(f"`{' '.join(argv)}` timed out while resolving model class {model!r}")
    text = result.stdout.decode("utf-8", "replace")
    regex = re.compile(pattern(model))
    found = [(version(m.group(1)), m.group(0))
             for m in (regex.fullmatch(i) for i in listed(engine, text)) if m]
    # Signed out, some CLIs exit nonzero and grok exits 0 with a list that has no models.
    if AUTH.search(text) and (result.returncode != 0 or not found):
        raise Unresolved(f"`{' '.join(argv)}` needs sign-in to resolve model class {model!r}",
                         auth=True)
    if not found:
        raise Unresolved(f"no {model!r} model in `{' '.join(argv)}`; pass an exact model ID")
    return max(found)[1]


def listed(engine: str, text: str) -> List[str]:
    """Model IDs from a CLI's model list."""
    if engine == "codex":
        try:
            return [m["slug"] for m in json.loads(text)["models"]
                    if m.get("visibility") == "list" and isinstance(m.get("slug"), str)]
        except (ValueError, KeyError, TypeError):
            return []
    ids = re.findall(r"[A-Za-z0-9._-]+", text)
    if engine == "gemini":
        ids = [AGY_EFFORT.sub("", i) for i in ids]
    return ids


def version(text: str) -> tuple:
    return tuple(int(part) for part in text.split("."))
