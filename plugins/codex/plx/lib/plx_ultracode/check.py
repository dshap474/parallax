"""Ultracode script checks: meta literal, restricted-dialect lint, compile, JSON schema.

Pure functions: no I/O, no threads. The restriction keeps scripts deterministic and
resumable; it is not a security boundary (the host that writes them has a shell).

USAGE:
    from plx_ultracode.check import CheckError, load, check_schema, extract
    meta, code = load(source, "/path/script.py")   # raises CheckError (all violations)
    check_schema({"type": "object", "properties": {"ok": {"type": "boolean"}}})
    value, errors = extract(final_text, schema)
"""

from __future__ import annotations

import ast
import json
import re

# --------------------------------------------------------------------------- #
# Dialect
# --------------------------------------------------------------------------- #

BANNED = (ast.Import, ast.ImportFrom, ast.Global, ast.ClassDef, ast.AsyncFunctionDef,
          ast.Await, ast.AsyncFor, ast.AsyncWith, ast.With, ast.Yield, ast.YieldFrom)
SAFE_NAMES = ("abs all any bool callable dict divmod enumerate filter float frozenset int "
              "isinstance iter len list map max min next range repr reversed round set slice "
              "sorted str sum tuple zip Exception ValueError KeyError IndexError TypeError "
              "RuntimeError").split()
API = ("agent parallel pipeline phase log workflow args budget host json dedent "
       "WorkflowError BudgetExceeded AgentCapReached").split()
HINT = {"open": "no filesystem in scripts: pass data via args", "print": "use log()",
        "time": "the clock breaks resume: pass timestamps via args",
        "datetime": "the clock breaks resume: pass timestamps via args",
        "random": "randomness breaks resume: vary the prompt or label by index",
        "hash": "str hash differs per process", "id": "nondeterministic",
        "input": "scripts are non-interactive", "eval": "not available", "exec": "not available"}
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


class CheckError(Exception):
    """All violations, one "path:line:col: message" per entry."""

    def __init__(self, problems):
        super().__init__("\n".join(problems))
        self.problems = problems


# --------------------------------------------------------------------------- #
# Load: meta + lint + compile
# --------------------------------------------------------------------------- #


def load(source: str, path: str):
    """Validate a script and return (meta, code). The code defines __ultracode__()."""
    try:
        tree = ast.parse(source, filename=path)
    except SyntaxError as exc:
        raise CheckError([f"{path}:{exc.lineno or 0}:{exc.offset or 0}: {exc.msg}"])
    problems = []
    meta = read_meta(tree, path, problems)
    problems += [f"{path}:{getattr(n, 'lineno', 0)}:{getattr(n, 'col_offset', 0) + 1}: {m}"
                 for n, m in lint(tree)]
    if problems:
        raise CheckError(sorted(set(problems), key=_line_order))
    # A top-level `return` parses fine; wrapping the body makes it legal to compile.
    wrapper = ast.FunctionDef(name="__ultracode__", args=ast.arguments(
        posonlyargs=[], args=[], vararg=None, kwonlyargs=[], kw_defaults=[], kwarg=None,
        defaults=[]), body=tree.body or [ast.Pass()], decorator_list=[], returns=None,
        type_comment=None, lineno=1, col_offset=0)
    module = ast.fix_missing_locations(ast.Module(body=[wrapper], type_ignores=[]))
    try:
        return meta, compile(module, path, "exec")
    except SyntaxError as exc:
        raise CheckError([f"{path}:{exc.lineno or 0}:{exc.offset or 0}: {exc.msg}"])


def read_meta(tree, path, problems):
    first = tree.body[0] if tree.body else None
    if not (isinstance(first, ast.Assign) and len(first.targets) == 1
            and isinstance(first.targets[0], ast.Name) and first.targets[0].id == "meta"):
        problems.append(f"{path}:1:1: the first statement must be `meta = {{...}}`")
        return {}
    try:
        meta = ast.literal_eval(first.value)
    except ValueError:
        problems.append(f"{path}:{first.lineno}:1: meta must be a pure literal "
                        "(no names, calls, f-strings or spreads)")
        return {}
    where = f"{path}:{first.lineno}:1: meta"
    if not isinstance(meta, dict):
        problems.append(f"{where} must be a dict")
        return {}
    if not NAME_RE.match(str(meta.get("name", ""))):
        problems.append(f"{where}.name must match {NAME_RE.pattern}")
    if not isinstance(meta.get("description"), str) or not meta["description"].strip() \
            or "\n" in meta["description"]:
        problems.append(f"{where}.description must be one non-empty line")
    phases = meta.get("phases", [])
    if not (isinstance(phases, list) and all(isinstance(p, dict)
                                             and isinstance(p.get("title"), str) for p in phases)):
        problems.append(f"{where}.phases must be a list of {{'title': str, 'detail'?: str}}")
    return meta


def lint(tree):
    defined = defined_names(tree)
    for node in ast.walk(tree):
        if isinstance(node, BANNED):
            yield node, f"{type(node).__name__} is not allowed in ultracode scripts"
        elif isinstance(node, ast.ExceptHandler) and node.type is None:
            yield node, "bare `except:` would swallow stop and script errors: use `except Exception:`"
        elif isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            yield node, f"'.{node.attr}': private attributes are not allowed"
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) \
                and node.id not in defined and node.id not in SAFE_NAMES and node.id not in API:
            yield node, f"'{node.id}': {HINT.get(node.id, 'not available in ultracode scripts')}"
        elif isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            yield from late_bound_lambdas(node)


def defined_names(tree):
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            names.add(node.id)
        elif isinstance(node, ast.FunctionDef):
            names.add(node.name)
        elif isinstance(node, ast.arg):
            names.add(node.arg)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            names.add(node.name)
    return names


def late_bound_lambdas(comp):
    """[lambda: agent(p) for p in ps] calls every lambda with the last p. Only lambdas the
    comprehension collects are deferred; one passed to a call inside it runs right away."""
    loop_vars = {n.id for g in comp.generators for n in ast.walk(g.target)
                 if isinstance(n, ast.Name)}
    elements = [comp.key, comp.value] if isinstance(comp, ast.DictComp) else [comp.elt]
    for element in list(elements):
        if isinstance(element, (ast.Tuple, ast.List)):
            elements += element.elts
        elif isinstance(element, ast.Dict):
            elements += element.values
    for node in elements:
        if isinstance(node, ast.Lambda):
            params = {a.arg for a in node.args.args + node.args.kwonlyargs}
            used = {n.id for n in ast.walk(node.body) if isinstance(n, ast.Name)}
            late = sorted((used & loop_vars) - params)
            if late:
                yield node, (f"lambda reads loop variable {', '.join(late)} late: use "
                             f"parallel(items, fn) or lambda {late[0]}={late[0]}: ...")


def _line_order(problem):
    match = re.search(r":(\d+):(\d+): ", problem)
    return (int(match.group(1)), int(match.group(2))) if match else (0, 0)


# --------------------------------------------------------------------------- #
# JSON schema (mini validator)
# --------------------------------------------------------------------------- #

KEYWORDS = {"type", "properties", "required", "additionalProperties", "items", "enum", "const",
            "minItems", "maxItems", "minimum", "maximum", "description", "title", "default",
            "$schema"}
TYPES = {"object", "array", "string", "number", "integer", "boolean", "null"}


def check_schema(schema, root=True, path="$"):
    """Raise ValueError when a schema uses unsupported keywords or is unsatisfiable."""
    if not isinstance(schema, dict):
        raise ValueError(f"schema {path} must be an object")
    if root and (schema.get("type") != "object" or not isinstance(schema.get("properties"), dict)):
        raise ValueError("schema root must be {'type': 'object', 'properties': {...}}")
    unknown = set(schema) - KEYWORDS
    shapes = {"properties": dict, "required": list, "items": dict, "enum": list}
    for key, kind in shapes.items():
        if key in schema and not isinstance(schema[key], kind):
            raise ValueError(f"schema {path}.{key} must be a {kind.__name__}")
    if not isinstance(schema.get("additionalProperties", True), (bool, dict)):
        raise ValueError(f"schema {path}.additionalProperties must be a bool or schema")
    if not all(isinstance(k, str) for k in schema.get("required", [])):
        raise ValueError(f"schema {path}.required must list property names")
    for key in ("minItems", "maxItems", "minimum", "maximum"):
        if key in schema and not _is(schema[key], "number"):
            raise ValueError(f"schema {path}.{key} must be a number")
    if unknown:
        raise ValueError(f"schema {path} uses unsupported keywords: {', '.join(sorted(unknown))}")
    kinds = schema.get("type", [])
    for kind in [kinds] if isinstance(kinds, str) else kinds:
        if kind not in TYPES:
            raise ValueError(f"schema {path} has unknown type {kind!r}")
    missing = set(schema.get("required", [])) - set(schema.get("properties", {}))
    if missing:
        raise ValueError(f"schema {path} requires undeclared properties: {', '.join(sorted(missing))}")
    for key, sub in schema.get("properties", {}).items():
        check_schema(sub, False, f"{path}.{key}")
    if isinstance(schema.get("items"), dict):
        check_schema(schema["items"], False, f"{path}[]")
    if isinstance(schema.get("additionalProperties"), dict):
        check_schema(schema["additionalProperties"], False, f"{path}.*")


def _is(value, kind):
    if kind == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if kind == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, {"object": dict, "array": list, "string": str, "boolean": bool,
                              "null": type(None)}[kind])


def _same(a, b):
    """JSON equality: true is not 1 and false is not 0."""
    return a == b and isinstance(a, bool) == isinstance(b, bool)


def validate(value, schema, path="$"):
    """Path-addressed errors; [] means valid."""
    kind = schema.get("type")
    if kind and not any(_is(value, k) for k in ([kind] if isinstance(kind, str) else kind)):
        return [f"{path}: expected {kind}, got {type(value).__name__}"]
    errors = []
    if "enum" in schema and not any(_same(value, e) for e in schema["enum"]):
        errors.append(f"{path}: not one of {schema['enum']}")
    if "const" in schema and not _same(value, schema["const"]):
        errors.append(f"{path}: must be {schema['const']!r}")
    if isinstance(value, dict):
        errors += [f"{path}: missing '{k}'" for k in schema.get("required", []) if k not in value]
        props, extra = schema.get("properties", {}), schema.get("additionalProperties", True)
        for key, item in value.items():
            if key in props:
                errors += validate(item, props[key], f"{path}.{key}")
            elif extra is False:
                errors.append(f"{path}: unexpected '{key}'")
            elif isinstance(extra, dict):
                errors += validate(item, extra, f"{path}.{key}")
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            errors.append(f"{path}: fewer than {schema['minItems']} items")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append(f"{path}: more than {schema['maxItems']} items")
        if isinstance(schema.get("items"), dict):
            for i, item in enumerate(value):
                errors += validate(item, schema["items"], f"{path}[{i}]")
    if _is(value, "number"):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: below {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: above {schema['maximum']}")
    return errors


# --------------------------------------------------------------------------- #
# JSON extraction from free text
# --------------------------------------------------------------------------- #

FENCE = re.compile(r"```(?:json)?\s*\n(.*?)```", re.S)


def extract(text, schema):
    """The last candidate that validates wins: engines often think out loud first."""
    decoder, candidates = json.JSONDecoder(), []
    for chunk in [text.strip()] + FENCE.findall(text)[::-1]:
        try:
            candidates.append(json.loads(chunk))
        except ValueError:
            pass
    spans = []
    for start in [m.start() for m in re.finditer(r"\{", text)][-200:]:
        try:
            value, end = decoder.raw_decode(text, start)
            spans.append((start, end, value))
        except ValueError:
            pass
    # Outermost objects first (last one first), then nested ones as a fallback.
    outer = [v for s, e, v in spans if not any(s2 < s and e <= e2 for s2, e2, _ in spans)]
    inner = [v for s, e, v in spans if any(s2 < s and e <= e2 for s2, e2, _ in spans)]
    candidates += outer[::-1] + inner[::-1]
    first_errors = None
    for value in candidates:
        errors = validate(value, schema)
        if not errors:
            return value, []
        first_errors = first_errors or errors
    return None, first_errors or ["no JSON object in the final message"]
