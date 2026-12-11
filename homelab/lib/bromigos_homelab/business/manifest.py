"""The business manifest: one file per company, schema `bromigos.business/v1` (docs/business.md).

    load(path) / loads(text)   the manifest, checked and with its defaults filled in
    check(doc, lines)          [Problem]: every problem at once, each with its path and line
    SCHEMA                     the JSON Schema (manifest.schema.json, beside this file)

Checking has two layers. The JSON Schema holds the shape: which keys exist (any other is an
error), their types, patterns and ranges. The checks here hold what a schema says badly:
the time zone exists, the lead owner is an owner, a business whose engine is ours names its
control repository and its App, a lab names the App its runners use, and so on.

A missing key with a `default` in the schema means that default. load() fills them in, so
renderers never guess. Optional sections without a default (`lab`, `brodec`, and the GitHub
App and control repository of an external engine) stay absent: absent means "none".
"""
import copy
import json
import os
import re
from dataclasses import dataclass
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import jsonschema

from . import routing, yamltext

__all__ = ["SCHEMA", "SCHEMA_ID", "Problem", "ManifestError", "load", "loads", "check", "with_defaults", "lane_name"]

SCHEMA_ID = "bromigos.business/v1"
SCHEMA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "manifest.schema.json")
with open(SCHEMA_PATH, encoding="utf-8") as _f:
    SCHEMA = json.load(_f)
_VALIDATOR = jsonschema.Draft202012Validator(SCHEMA)


@dataclass(frozen=True)
class Problem:
    path: tuple
    message: str
    line: int | None = None

    def text(self):
        where = yamltext.path_text(self.path)
        return f"{where}: {self.message}" + (f" (line {self.line})" if self.line else "")

    def as_dict(self):
        return {"path": yamltext.path_text(self.path), "line": self.line, "message": self.message}


class ManifestError(ValueError):
    def __init__(self, problems, source=""):
        self.problems = list(problems)
        lead = f"{source}: " if source else ""
        super().__init__(lead + "; ".join(p.text() for p in self.problems))


def lane_name(doc):
    """The runner label of a business's lab lane: <id>-agents (the lane's scale set, and the
    control repository's runners.lane)."""
    return f"{doc['id']}-agents"


# ------------------------------------------------------------------ the schema's words, made plain
def _schema_problem(error):
    path = tuple(error.absolute_path)
    v = error.validator
    if v == "additionalProperties":
        extra = sorted(set(error.instance) - set(error.schema.get("properties", {})))
        return [Problem(path + (k,), "unknown key") for k in extra]
    if v == "required":
        missing = error.message.split("'")[1] if "'" in error.message else "?"
        return [Problem(path + (missing,), "missing")]
    if v == "type":
        want = error.validator_value
        words = {"string": "text", "integer": "a whole number", "number": "a number", "boolean": "true or false",
                 "object": "a mapping", "array": "a list"}
        want = " or ".join(words.get(w, w) for w in (want if isinstance(want, list) else [want]))
        hint = " (put it in quotes)" if want == "text" and not isinstance(error.instance, (dict, list)) else ""
        return [Problem(path, f"must be {want}{hint}")]
    if v == "enum":
        return [Problem(path, "must be one of " + ", ".join(repr(x) if x == "" else str(x) for x in error.validator_value))]
    if v == "const":
        return [Problem(path, f"must be {error.validator_value}")]
    if v == "pattern":
        return [Problem(path, f"has an unexpected shape: {error.instance!r}")]
    if v in ("minimum", "maximum"):
        return [Problem(path, f"must be {'at least' if v == 'minimum' else 'at most'} {error.validator_value}")]
    if v == "minItems":
        return [Problem(path, f"needs at least {error.validator_value} item" + ("s" if error.validator_value != 1 else ""))]
    if v == "maxItems":
        return [Problem(path, f"may hold at most {error.validator_value} items")]
    if v == "uniqueItems":
        return [Problem(path, "names something twice")]
    if v == "allOf":
        out = []
        for sub in error.context:
            out += _schema_problem(sub)
        return out
    return [Problem(path, error.message)]


def _line(lines, path):
    """The line of the deepest part of `path` the file has."""
    for n in range(len(path), -1, -1):
        if path[:n] in lines:
            return lines[path[:n]]
    return None


# ------------------------------------------------------------------ defaults
def _fill(schema, value):
    schema = _resolve(schema)
    if isinstance(value, dict) and schema.get("type") == "object":
        for key, sub in schema.get("properties", {}).items():
            sub_r = _resolve(sub)
            if key not in value and "default" in sub_r:
                value[key] = copy.deepcopy(sub_r["default"])
            if key in value:
                _fill(sub_r, value[key])
        rest = schema.get("additionalProperties")
        if isinstance(rest, dict):
            # A mapping of names the schema doesn't list (a tracker's projects): each value
            # takes the defaults of the one shape they share.
            for key in value:
                if key not in schema.get("properties", {}):
                    _fill(_resolve(rest), value[key])
    elif isinstance(value, list) and "items" in schema:
        for item in value:
            _fill(schema["items"], item)
    return value


def _resolve(schema):
    while isinstance(schema, dict) and "$ref" in schema and len(schema) <= 2:
        ref = schema["$ref"].split("/")[-1]
        merged = dict(SCHEMA["$defs"][ref])
        merged.update({k: v for k, v in schema.items() if k != "$ref"})
        schema = merged
    return schema


def with_defaults(doc):
    """A copy of a valid manifest with every default filled in, and the few derived ones:
    `people.lead_owner` is the first owner when unset."""
    out = _fill(SCHEMA, copy.deepcopy(doc))
    people = out.get("people") or {}
    if people.get("owners") and not people.get("lead_owner"):
        people["lead_owner"] = people["owners"][0]
    return out


# ------------------------------------------------------------------ the checks beyond the schema
def _semantic(doc):
    out = [Problem(path, message) for path, message in routing.problems(doc)]
    p = Problem
    try:
        ZoneInfo(doc["timezone"])
    except (ZoneInfoNotFoundError, ValueError, OSError):
        out.append(p(("timezone",), f"{doc['timezone']!r} isn't a time zone this machine knows (like America/Los_Angeles)"))

    people = doc["people"]
    if people.get("lead_owner") and people["lead_owner"] not in people["owners"]:
        out.append(p(("people", "lead_owner"), f"{people['lead_owner']} isn't one of people.owners"))

    gh = doc["github"]
    form = doc["engine"]["form"]
    if form == "engine":
        # agent_app left out: no App (the repository variable AGENT_APP=none). The control
        # repository's own workflow token then reaches that repository alone, which is all a
        # space without code of its own needs (the personal space).
        for key in ("org_id", "control_repo"):
            if key not in gh:
                out.append(p(("github", key), "missing: engine.form is `engine`, so the control repository's files need it"))
        if "models" not in doc:
            out.append(p(("models",), "missing: engine.form is `engine`, so its reviewers need a gateway and a gate model"))
        if not people.get("start_work"):
            out.append(p(("people", "start_work"), "needs at least one login: only these people's label starts work"))

    ra = gh.get("runner_app")
    if ra is not None:
        own = [k for k in ("slug", "app_id", "installation_id") if k in ra]
        if ra.get("shared_lab_app"):
            for k in own:
                out.append(p(("github", "runner_app", k), "leave it out: shared_lab_app uses the lab's own App"))
        elif len(own) != 3:
            missing = [k for k in ("slug", "app_id", "installation_id") if k not in ra]
            for k in missing:
                out.append(p(("github", "runner_app", k), "missing: give the App's slug, app_id and installation_id, "
                                                          "or set shared_lab_app: true"))

    lab = doc.get("lab")
    tickets = doc.get("tickets") or {}
    for kind in sorted(tickets):
        if form != "engine":
            out.append(p(("tickets", kind), "leave it out: engine.form is external, and only our engine reads tickets"))
        elif not (lab and lab.get("broker")):
            out.append(p(("tickets", kind), "needs lab.broker: true. The tracker's token is with the lab's account broker, "
                                            "and without one the control repository reads no tickets"))
        ref = tickets[kind]["token"]
        if not re.match(r"^vault:[^/#\s]+/[^#\s]+#[A-Za-z0-9_.-]+$", ref):
            out.append(p(("tickets", kind, "token"), "write vault:<mount>/<path>#<field>: the broker reads one field of one "
                                                     "Vault path"))
        holds = "projects" if kind == "plane" else "teams"
        excluded = set(doc["repos"]["exclude"])
        for key, place in tickets[kind][holds].items():
            if place.get("default_repo") and place["default_repo"] in excluded:
                out.append(p(("tickets", kind, holds, key, "default_repo"), f"{place['default_repo']} is in repos.exclude: "
                                                                            "the agents never work there"))
    if lab is not None and lab["profile"] == "lab" and ra is None:
        out.append(p(("github", "runner_app"), "missing: a lab lane's runners register with this GitHub App"))

    ids = set()
    for i, conn in enumerate(doc.get("connections") or []):
        if conn["id"] in ids:
            out.append(p(("connections", i, "id"), f"{conn['id']} is used twice"))
        ids.add(conn["id"])
    names = set()
    for i, m in enumerate((doc.get("brodec") or {}).get("machines") or []):
        if m["name"] in names:
            out.append(p(("brodec", "machines", i, "name"), f"{m['name']} is used twice"))
        names.add(m["name"])
    return out


def check(doc, lines=None):
    """Every problem with a parsed manifest, in file order. [] when it is valid."""
    lines = lines or {}
    if not isinstance(doc, dict):
        return [Problem((), "the manifest must be a mapping of keys, starting with `schema: bromigos.business/v1`", 1)]
    if doc.get("schema") != SCHEMA_ID:
        got = doc.get("schema")
        msg = "missing: the first key is `schema: bromigos.business/v1`" if got is None else \
            f"is {got!r}: this version reads {SCHEMA_ID} only"
        return [Problem(("schema",), msg, _line(lines, ("schema",)))]
    found = []
    for error in _VALIDATOR.iter_errors(doc):
        found += _schema_problem(error)
    if not found:
        found = _semantic(with_defaults(doc))
    unique, seen = [], set()
    for prob in found:
        key = (prob.path, prob.message)
        if key not in seen:
            seen.add(key)
            unique.append(Problem(prob.path, prob.message, _line(lines, prob.path)))
    unique.sort(key=lambda pr: (pr.line or 0, yamltext.path_text(pr.path)))
    return unique


def loads(text, source=""):
    """A valid manifest with its defaults filled in. ManifestError lists every problem."""
    try:
        doc, lines = yamltext.load(text)
    except yamltext.YamlError as e:
        raise ManifestError([Problem(e.path or (), e.problem, e.line)], source) from None
    problems = check(doc, lines)
    if problems:
        raise ManifestError(problems, source)
    return with_defaults(doc)


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        raise ManifestError([Problem((), f"can't read it: {e.strerror or e}")], str(path)) from None
    return loads(text, str(path))
