"""The GitHub half: a manifest → the control repository's files and settings. Pure: no I/O.

    render(doc, site=None)     {"files": {"business.yml": text, "policy.yml": text},
                                "variables": {NAME: value}, "environments": [name],
                                "unmanaged": {"variables": [...], "environments": [...]}}
    normalize_business(data)   a parsed business.yml with the engine's defaults filled in,
                               so a file and its render compare by meaning, not by layout

The control repository is the fleet's own repository (docs/lab.md, "Tasks"): its workflows
run the agents, and `business.yml` is the one file that makes it a particular business's.
Its reader is strict (unknown keys are errors) and takes a subset of YAML, so business.yml
and policy.yml are written in that subset (yamltext.dump(subset=True)).

A business whose engine is someone else's (`engine.form: external`) has no control
repository of ours: render() returns nothing for it.

What the manifest doesn't carry, the file leaves to the engine's own defaults: the limits
other than max_parallel_work and tick_minutes, the merge method, the labels' names. The
defaults below are the engine's, for comparing a live file that spells them out.
"""
import copy

from . import routing, yamltext
from .manifest import lane_name

__all__ = ["render", "normalize_business", "tickets_data", "TRACKERS", "TRACKER_STATES", "LABELS", "LIMIT_DEFAULTS", "DEFAULT_HIGH_RISK", "MANAGED_VARIABLES",
           "UNMANAGED_VARIABLES", "UNMANAGED_ENVIRONMENTS", "DEFAULT_BROKER_URL", "NO_LAB_RUNNER"]

# The engine's labels: the manifest doesn't rename them.
LABELS = {"ready": "agent-ready", "filed": "agent-filed", "pr": "agent", "working": "agent-working",
          "stuck": "agent-stuck", "blocked": "agent-blocked", "digest": "digest", "state": "agent-state"}
LIMIT_DEFAULTS = {
    "max_parallel_work": 2, "max_new_work_per_tick": 4, "max_turns": 150, "timeout_minutes": 90,
    "max_fix_attempts": 2, "max_review_rounds": 2, "max_changed_lines": 1000, "no_checks_grace_minutes": 10,
    "account_cooldown_hours": 5, "review_tries": 3, "review_retry_minutes": 30, "max_diff_bytes": 400000,
    "schedule_max_turns": 60, "schedule_timeout_minutes": 30, "schedule_tries_per_day": 2,
    "schedule_window_hours": 3, "clone_depth": 200, "max_artifact_megabytes": 1500, "max_push_megabytes": 50,
    "max_push_files": 2000, "tick_minutes": 10,
}
# Paths whose changes need a second reviewer, unless a business says otherwise. Globs: `**` is
# any number of path segments, `*` stays inside one, a pattern with no slash is tried against
# every segment.
DEFAULT_HIGH_RISK = (
    "*auth*", "*session*", "*login*", "*oauth*", "*payment*", "*billing*", "*stripe*", "*migrations*", "*terraform*",
    "*Dockerfile*", "**/helm/**", "**/gitops/**", "**/ansible/**", ".github/**", "**/permissions/**", "**/*acl*",
    "**/*.rules", "infra/**", "**/roles/**", "**/policies/**", "**/iam/**", "**/secrets/**", "**/*.tf", "**/k8s/**",
    "**/manifests/**", "deploy/**", "**/deploy*", "functions/**", "**/firebase.json", "**/cloudbuild*",
    "**/Dockerfile*", "**/compose*.y*ml", "**/charts/**",
)
# The runner label of a business without a lab: GitHub's own.
NO_LAB_RUNNER = "ubuntu-latest"
# The account broker's address inside a lab's cluster (its chart's Service), when the lab
# repository doesn't say otherwise.
DEFAULT_BROKER_URL = "http://agent-broker.agent-broker.svc.cluster.local:8080"
MANAGED_VARIABLES = ("AGENT_APP", "AGENT_BOT_USER_ID", "AGENT_LANE", "AGENT_TIMER", "AGENT_SHELL", "AGENT_BROKER_URL")
# A business with no App (github.agent_app left out): its jobs act with the workflow's own token,
# as GitHub's Actions bot, in the control repository alone.
NO_APP_BOT = "github-actions[bot]"
# Switches and counts that are run-time state, not settings: the kill switch, and how many
# account environments exist (the accounts slice manages those).
UNMANAGED_VARIABLES = ("AGENTS_ENABLED", "AGENT_ACCOUNT_COUNT")
UNMANAGED_ENVIRONMENTS = ("agent-account-*",)

# The trackers the control repository reads under `tickets` (its docs/tickets.md), what holds
# their items, and what it assumes for a key a file leaves out.
TRACKERS = (("plane", "projects"), ("linear", "teams"))
TRACKER_STATES = {"working": "group:started", "review": "", "done": "group:completed", "needs": "", "closed": ""}
TRACKER_DEFAULTS = {"url": "", "ready_label": "ghost-ready", "open_at_once": 4, "per_tick": 2}

HEADER = [
    "The control repository's settings for {name}. Rendered from its business manifest",
    "(schema bromigos.business/v1) by `bromigos business render`: change the manifest, not",
    "this file.",
]
NOTES = {
    ("allowed_actors",): ["People whose `agent-ready` label starts work."],
    ("runners",): ["Where agent jobs run: the lab lane's runner label (both kinds of repository)."],
    ("exclude_repos",): ["Repositories the agents never touch. Names or globs."],
    ("review",): ["The reviewers, behind the model gateway. The gate model's verdict decides."],
    ("accounts",): ["Where a model's job gets its sign-in: the lab's account broker, or GitHub secrets."],
    ("tickets",): ["Trackers a founder hands work to ghosts from (the label ghost-ready). The tracker's",
                   "token is with the lab's account broker, never here."],
}


def _high_risk(doc):
    hr = doc["review"]["high_risk_paths"]
    base = list(DEFAULT_HIGH_RISK) if hr["use_default"] else []
    return base + [g for g in hr["add"] if g not in base]


def tickets_data(doc):
    """The control repository's `tickets` for a manifest: per tracker, its keys as the engine
    reads them (the token's place and what to provision are the lab's, not written here); a
    project's states only where they differ from the engine's."""
    out = {}
    for kind, holds in TRACKERS:
        t = (doc.get("tickets") or {}).get(kind)
        if not t:
            continue
        block = {"workspace": t["workspace"]}
        if t["url"]:
            block["url"] = t["url"]
        block.update({"ready_label": t["ready_label"], "open_at_once": t["open_at_once"], "per_tick": t["per_tick"]})
        places = {}
        for key, place in t[holds].items():
            entry = {"default_repo": place["default_repo"]}
            states = {k: v for k, v in place["states"].items() if TRACKER_STATES[k] != v}
            if states:
                entry["states"] = states
            places[key] = entry
        block[holds] = places
        out[kind] = block
    return out


def business_data(doc, site=None):
    """The business.yml mapping for a manifest (engine form), in the file's order."""
    lab = doc.get("lab")
    lane = lane_name(doc) if lab else NO_LAB_RUNNER
    models = doc["models"]
    review = {"gateway_url": models["gateway"].rstrip("/")}
    if models["prefilter"]:
        review["prefilter_model"] = models["prefilter"]
    review["gate_model"] = models["gate"][0]
    if models["gate"][1:]:
        review["gate_fallback_models"] = list(models["gate"][1:])
    if models["second_reviewer"]:
        review["second_reviewer"] = models["second_reviewer"]
    for key in ("second_models", "model_families"):
        if models.get(key):
            review[key] = copy.deepcopy(models[key])
    hr = doc["review"]["high_risk_paths"]
    if not (hr["use_default"] and not hr["add"]):
        review["high_risk_paths"] = _high_risk(doc)
    data = {
        "business": doc["name"],
        "org": doc["github"]["org"],
        "control_repo": doc["github"]["control_repo"]["name"],
        "bot_login": f"{doc['github']['agent_app']['slug']}[bot]" if doc["github"].get("agent_app") else NO_APP_BOT,
        "allowed_actors": list(doc["people"]["start_work"]),
        "runners": {"lane": lane, "public": lane},
        "exclude_repos": list(doc["repos"]["exclude"]),
        "skip_archived": doc["repos"]["skip_archived"],
        "skip_forks": doc["repos"]["skip_forks"],
        "scope": {"include_public": doc["repos"]["include_public"]},
        "labels": dict(LABELS),
        "limits": {"max_parallel_work": doc["limits"]["max_parallel_work"], "tick_minutes": doc["limits"]["tick_minutes"]},
        "review": review,
        "accounts": {"source": "broker" if lab and lab["broker"] else "github-secrets"},
    }
    tickets = tickets_data(doc)
    if tickets:
        data["tickets"] = tickets
    data["agent_model"] = models["agent_model"]
    data.update(routing.render(doc))
    data["timezone"] = doc["timezone"]
    return data


def variables(doc, site=None):
    """The repository variables a manifest implies: {NAME: value}."""
    lab = doc.get("lab")
    app = doc["github"].get("agent_app")
    out = {"AGENT_BOT_USER_ID": str(app["bot_user_id"])} if app else {"AGENT_APP": "none"}
    if lab:
        out["AGENT_LANE"] = lane_name(doc)
        out["AGENT_SHELL"] = lane_name(doc) + "-shell"
        if lab["timer"]:
            out["AGENT_TIMER"] = lane_name(doc) + "-timer"
        if lab["broker"]:
            out["AGENT_BROKER_URL"] = lab.get("broker_url") or (site.broker_url if site else DEFAULT_BROKER_URL)
    return out


def render(doc, site=None):
    """Everything the GitHub half of a manifest renders. `site` (render_lab.LabSite) only
    supplies the account broker's address; without it, the chart's default."""
    if doc["engine"]["form"] != "engine":
        return {"files": {}, "variables": {}, "environments": [], "unmanaged": {"variables": [], "environments": []},
                "skipped": "engine.form is external: the business's own engine keeps its settings"}
    files = {"business.yml": yamltext.dump(business_data(doc, site), header=[h.format(name=doc["name"]) for h in HEADER],
                                           notes=NOTES, subset=True)}
    if doc["policy"]:
        files["policy.yml"] = yamltext.dump(doc["policy"], header=[h.format(name=doc["name"]) for h in HEADER], subset=True)
    return {"files": files, "variables": variables(doc, site), "environments": ["agents", "agents-write"],
            "unmanaged": {"variables": list(UNMANAGED_VARIABLES), "environments": list(UNMANAGED_ENVIRONMENTS)}}


def normalize_business(data):
    """A parsed business.yml with what the engine assumes for a missing key filled in."""
    if not isinstance(data, dict):
        return data
    out = copy.deepcopy(data)
    out.setdefault("exclude_repos", [])
    out.setdefault("skip_archived", True)
    out.setdefault("skip_forks", True)
    scope = out.setdefault("scope", {})
    if isinstance(scope, dict):
        scope.setdefault("include_public", False)
    limits = out.get("limits", {})
    if isinstance(limits, dict):
        out["limits"] = {**LIMIT_DEFAULTS, **limits}
    review = out.get("review")
    if isinstance(review, dict):
        review.setdefault("prefilter_model", "")
        review.setdefault("gate_fallback_models", [])
        review.setdefault("second_reviewer", "")
        review.setdefault("high_risk_paths", list(DEFAULT_HIGH_RISK))
        if isinstance(review.get("gateway_url"), str):
            review["gateway_url"] = review["gateway_url"].rstrip("/")
    out.setdefault("agent_model", "")
    out.setdefault("merge_method", "squash")
    accounts = out.setdefault("accounts", {})
    if isinstance(accounts, dict):
        accounts.setdefault("source", "broker")
    tickets = out.get("tickets")
    if isinstance(tickets, dict):
        for kind, holds in TRACKERS:
            t = tickets.get(kind)
            if not isinstance(t, dict):
                continue
            for key, value in TRACKER_DEFAULTS.items():
                t.setdefault(key, value)
            for place in (t.get(holds) or {}).values() if isinstance(t.get(holds), dict) else ():
                if isinstance(place, dict):
                    place.setdefault("default_repo", "")
                    states = place.get("states")
                    place["states"] = {**TRACKER_STATES, **(states if isinstance(states, dict) else {})}
    return out
