"""Render a manifest and compare it with what's live: proof that rendering changes nothing.

    compare(doc, live, targets)   [Item]: one per file or setting, each with a unified diff
    equal(items)                  True when every item matches

Files are compared by meaning, not by layout: both sides are parsed, the engine's defaults
are filled into business.yml on both sides, and each is written out the same way (sorted
keys, no comments) before the unified diff. A hand-written file with comments and a rendered
one without them are equal when they say the same thing.

The broker's values file holds every business, so only this business's `businesses:` entry
is compared. Repository variables are compared one per line, NAME=value; the run-time ones
(the kill switch, the account count) are listed but never count as a difference.
"""
import difflib
from dataclasses import dataclass, field

from . import render_github, render_lab, yamltext
from .render_github import normalize_business

__all__ = ["Item", "compare", "equal"]


@dataclass
class Item:
    target: str               # github or lab
    name: str                 # business.yml, variables, helm/business/businesses/x.yaml, …
    equal: bool
    diff: str = ""
    note: str = ""
    extra: dict = field(default_factory=dict)

    def as_dict(self):
        return {"target": self.target, "name": self.name, "equal": self.equal, "diff": self.diff, "note": self.note,
                **({"extra": self.extra} if self.extra else {})}


def _udiff(live_text, rendered_text, name):
    return "".join(difflib.unified_diff(live_text.splitlines(True), rendered_text.splitlines(True),
                                        f"live/{name}", f"rendered/{name}"))


def _item(target, name, live_value, rendered_value, note=""):
    a, b = yamltext.canonical(live_value), yamltext.canonical(rendered_value)
    return Item(target, name, a == b, "" if a == b else _udiff(a, b, name), note)


def _parsed(text, name):
    if text is None:
        return None
    try:
        value, _ = yamltext.load(text)
        return value
    except yamltext.YamlError as e:
        raise ValueError(f"the live {name} isn't YAML this can read: {e}") from None


def _github(doc, live, site):
    out = []
    r = render_github.render(doc, site)
    if r.get("skipped"):
        return [Item("github", "(all)", True, note=r["skipped"])]
    rendered_biz = normalize_business(_parsed(r["files"]["business.yml"], "business.yml"))
    live_biz = normalize_business(_parsed(live.business_yml, "business.yml")) if live.business_yml is not None else None
    out.append(_item("github", "business.yml", live_biz, rendered_biz,
                     "" if live.business_yml is not None else "the control repository has no business.yml"))
    rendered_policy = _parsed(r["files"].get("policy.yml"), "policy.yml") or {}
    live_policy = _parsed(live.policy_yml, "policy.yml") or {}
    out.append(_item("github", "policy.yml", live_policy, rendered_policy,
                     "" if live.policy_yml is not None or rendered_policy else "neither side has one"))

    managed = r["variables"]
    lines_live = [f"{k}={v}" for k, v in sorted(live.variables.items())
                  if k in managed or k in render_github.MANAGED_VARIABLES]
    lines_rendered = [f"{k}={v}" for k, v in sorted(managed.items())]
    a, b = "".join(x + "\n" for x in lines_live), "".join(x + "\n" for x in lines_rendered)
    unmanaged = {k: v for k, v in live.variables.items() if k in render_github.UNMANAGED_VARIABLES}
    others = sorted(k for k in live.variables if k not in render_github.MANAGED_VARIABLES and k not in unmanaged)
    note = "run-time, not compared: " + ", ".join(f"{k}={v}" for k, v in sorted(unmanaged.items())) if unmanaged else ""
    if others:
        note += ("; " if note else "") + "not from the manifest: " + ", ".join(others)
    out.append(Item("github", "variables", a == b, "" if a == b else _udiff(a, b, "variables"), note,
                    {"unmanaged": unmanaged, "others": others}))

    want = sorted(r["environments"])
    have = sorted(e for e in live.environments if e in want)
    missing = [e for e in want if e not in have]
    extra = [e for e in live.environments if e not in want]
    a, b = "".join(f"{e}\n" for e in have), "".join(f"{e}\n" for e in want)
    out.append(Item("github", "environments", not missing, "" if not missing else _udiff(a, b, "environments"),
                    ("also there, managed elsewhere: " + ", ".join(extra)) if extra else ""))
    return out


def _lab(doc, live, site):
    r = render_lab.render(doc, site)
    paths = r["paths"]
    if r.get("skipped"):
        there = [p for p, text in ((paths["lane"], live.lane_text), (paths["app"], live.app_text)) if text is not None]
        if there:
            return [Item("lab", p, False, note=f"{r['skipped']}, but the lab has this file") for p in there]
        return [Item("lab", "(all)", True, note=r["skipped"])]
    out = []
    for key, text in (("lane", live.lane_text), ("app", live.app_text)):
        path = paths[key]
        rendered = _parsed(r["files"][path], path)
        out.append(_item("lab", path, _parsed(text, path), rendered,
                         "" if text is not None else "the lab repository has no such file"))
    name = f"{getattr(live, 'broker_file', None) or paths['broker']} businesses.{doc['id']}"
    out.append(_item("lab", name, live.broker_entry, r["broker_entry"],
                     "" if live.broker_entry is not None or r["broker_entry"] is not None else "no broker entry on either side"))
    return out


def compare(doc, live, targets=("github", "lab")):
    """Every comparison for the chosen targets. `live` is adopt.Live, already read."""
    site = live.site or render_lab.LabSite()
    out = []
    if "github" in targets:
        out += _github(doc, live, site)
    if "lab" in targets:
        out += _lab(doc, live, site)
    return out


def equal(items):
    return all(i.equal for i in items)
