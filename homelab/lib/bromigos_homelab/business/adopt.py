"""Read a business that was set up by hand, and write the manifest that describes it.

    read_live(bid, control_repo, lab_root)   Live: what's there now, read-only
    adopt(bid, live)                         (manifest, notes): the manifest, and what to check by hand
    check_secrets(refs, mode)                each reference's metadata in the secret store, never a value

Where each fact comes from:

  the control repository     through `gh api` and the person's own gh login, GET requests only:
                             the repository (its ids and default branch), business.yml and
                             policy.yml at that branch, the repository variables, the
                             environments' names, and the org's App installations (to find
                             the agents' App id; an org owner's login can list them)
  the lab repository         a local checkout, read from disk: the lane's values, its Argo CD
                             application, the account broker's `businesses:` entry
  the secret store           metadata only (secretstore.ref_metadata): does the path exist,
                             its version, when it changed. Never a value, never a data/ path

Nothing here writes anywhere except the manifest file the person names.

Some facts a hand-made business never wrote down. adopt() fills those with the manifest's
defaults and says so in `notes`: read them before trusting the manifest.
"""
import json
import os
import re
import textwrap
from dataclasses import dataclass, field

from . import yamltext
from .manifest import SCHEMA_ID
from .render_github import (DEFAULT_HIGH_RISK, LABELS, LIMIT_DEFAULTS, TRACKER_STATES, TRACKERS, UNMANAGED_VARIABLES,
                            normalize_business)
from .render_lab import LabSite, app_path, lane_path, memory_mi, format_memory, read_site
from .. import fleet, secretstore

__all__ = ["Live", "ReadError", "GitHub", "read_live", "adopt", "check_secrets", "dump_manifest"]

ReadError = fleet.ReadError
_REPO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,38}/(?![.]{1,2}$)[A-Za-z0-9._-]{1,100}$")
_WRITE_FLAGS = ("-X", "--method", "-f", "-F", "--field", "--raw-field", "--input")


class GitHub:
    """Read-only GitHub, through `gh api` and the person's own login. `run(args, what=…)`
    returns gh's standard output (fleet._gh by default; tests pass a stand-in)."""

    def __init__(self, run=None):
        self._run = run or (lambda args, what: fleet._gh(args, what=what))
        self.calls = []

    def api(self, path, what, raw=False, paginate=False):
        args = ["api"]
        if paginate:
            args.append("--paginate")
        if raw:
            args += ["-H", "Accept: application/vnd.github.raw+json"]
        args.append(path)
        assert not any(a in _WRITE_FLAGS for a in args), "adopt only reads"
        self.calls.append(args)
        return self._run(args, what)

    def json(self, path, what, paginate=False):
        out = self.api(path, what, paginate=paginate)
        pages, at, dec = [], 0, json.JSONDecoder()
        try:
            while at < len(out):
                if out[at].isspace():
                    at += 1
                    continue
                page, at = dec.raw_decode(out, at)
                pages.append(page)
        except ValueError:
            raise ReadError("failed", f"gh didn't answer with JSON for {what}") from None
        if not pages:
            raise ReadError("failed", f"gh answered nothing for {what}")
        return pages if paginate else pages[0]


@dataclass
class Live:
    bid: str
    control_repo: str = ""
    repo: dict = field(default_factory=dict)
    business_yml: str | None = None
    policy_yml: str | None = None
    variables: dict = field(default_factory=dict)
    environments: list = field(default_factory=list)
    installations: list | None = None
    bot_user_id: int | None = None
    site: LabSite | None = None
    lane: dict | None = None
    lane_text: str | None = None
    app: dict | None = None
    app_text: str | None = None
    broker_entry: dict | None = None
    # where the entry was read: the chart's values, or an instance's file beside them (instances/)
    broker_file: str | None = None
    notes: list = field(default_factory=list)


def _read_text(root, rel):
    try:
        with open(os.path.join(root, rel), encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return None


def _yaml(text, where):
    try:
        value, _ = yamltext.load(text)
        return value
    except yamltext.YamlError as e:
        raise ReadError("failed", f"{where} isn't YAML this can read: {e}") from None


def read_github(live, gh, installations=True):
    repo = live.control_repo
    if not _REPO.match(repo or ""):
        raise ReadError("failed", "the control repository must be written owner/name, like my-org/agents")
    live.repo = gh.json(f"repos/{repo}", repo)
    branch = live.repo.get("default_branch") or "main"
    live.business_yml = gh.api(f"repos/{repo}/contents/business.yml?ref={branch}", f"{repo}'s business.yml", raw=True)
    try:
        live.policy_yml = gh.api(f"repos/{repo}/contents/policy.yml?ref={branch}", f"{repo}'s policy.yml", raw=True)
    except ReadError as e:
        if e.kind != "no-access":          # the repository answered a moment ago: a 404 here is "no file"
            raise
        live.policy_yml = None
    for page in gh.json(f"repos/{repo}/actions/variables?per_page=30", f"{repo}'s variables", paginate=True):
        for v in page.get("variables") or []:
            live.variables[v["name"]] = v.get("value", "")
    envs = gh.json(f"repos/{repo}/environments", f"{repo}'s environments")
    live.environments = sorted(e["name"] for e in envs.get("environments") or [])
    if installations:
        read_installations(live, gh, repo.split("/")[0])


def read_lab(live, root):
    if not os.path.isdir(root):
        raise ReadError("failed", f"{root} isn't a directory: give the lab repository's checkout")
    live.site = read_site(root)
    live.lane_text = _read_text(root, lane_path(live.site, live.bid))
    live.lane = _yaml(live.lane_text, lane_path(live.site, live.bid)) if live.lane_text is not None else None
    live.app_text = _read_text(root, app_path(live.site, live.bid))
    live.app = _yaml(live.app_text, app_path(live.site, live.bid)) if live.app_text is not None else None
    broker_text = _read_text(root, live.site.broker_values)
    broker = _yaml(broker_text, live.site.broker_values) if broker_text is not None else None
    entry = ((broker or {}).get("businesses") or {}).get(live.bid) if isinstance(broker, dict) else None
    entry = entry if isinstance(entry, dict) else None
    live.broker_file = live.site.broker_values if entry is not None else None
    # A business with an account broker of its own is a second instance of the chart: its values
    # file in instances/ beside the chart's values, laid over them by Helm (the Argo CD app's
    # valueFiles). Its entry is the chart's (if any) with the instance's merged in.
    found = broker_instances(root, live.site.broker_values, live.bid)
    if len(found) > 1:
        raise ReadError("failed", f"{live.bid} has a broker entry in more than one instance ({', '.join(p for p, _ in found)}): "
                                  "say which by removing the others")
    if found:
        path, over = found[0]
        entry = helm_merge(entry or {}, over)
        live.broker_file = path
    live.broker_entry = entry


def helm_merge(base, over):
    """Helm's values layering: a mapping merges key by key, null removes a key, anything else
    replaces."""
    out = dict(base)
    for k, v in over.items():
        if v is None:
            out.pop(k, None)
        elif isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = helm_merge(out[k], v)
        else:
            out[k] = v
    return out


def broker_instances(root, values_rel, bid):
    """[(path, entry)] for each instance values file (`instances/*.yaml` beside the chart's
    values) whose `businesses` has a mapping for `bid`."""
    rel_dir = os.path.join(os.path.dirname(values_rel), "instances")
    folder = os.path.join(root, rel_dir)
    out = []
    try:
        names = sorted(n for n in os.listdir(folder) if n.endswith((".yaml", ".yml")))
    except OSError:
        return out
    for name in names:
        rel = os.path.join(rel_dir, name)
        doc = _yaml(_read_text(root, rel) or "", rel)
        entry = ((doc or {}).get("businesses") or {}).get(bid) if isinstance(doc, dict) else None
        if isinstance(entry, dict):
            out.append((rel, entry))
    return out


def read_installations(live, gh, org):
    try:
        doc = gh.json(f"orgs/{org}/installations", f"{org}'s App installations")
        live.installations = doc.get("installations") or []
    except ReadError:
        live.installations = None
        live.notes.append(f"github App ids: your gh login can't list {org}'s App installations (an org owner's "
                          "can). Fill them in from the App's settings page.")


def read_live(bid, control_repo=None, lab_root=None, gh=None, installations=True):
    """installations=False skips the org's App installations (a diff renders nothing from them)."""
    live = Live(bid=bid, control_repo=control_repo or "")
    gh = gh or GitHub()
    if control_repo:
        read_github(live, gh, installations)
    if lab_root:
        read_lab(live, lab_root)
        org = str(_get(live.lane, "runners", "githubConfigUrl", default="")).rstrip("/").rsplit("/", 1)[-1]
        if installations and not control_repo and re.match(r"^[A-Za-z0-9][A-Za-z0-9-]{0,38}$", org):
            read_installations(live, gh, org)      # the runners App's ids, when the lane has its own
    return live


# ------------------------------------------------------------------ live → manifest
def _get(d, *keys, default=None):
    for k in keys:
        if not isinstance(d, dict) or k not in d:
            return default
        d = d[k]
    return d


def _installation(live, slug=None, runners=False):
    for inst in live.installations or []:
        perms = inst.get("permissions") or {}
        if slug and inst.get("app_slug") == slug:
            return inst
        if runners and not slug and perms.get("organization_self_hosted_runners") == "write":
            return inst
    return None


def _github_part(live, notes):
    biz = normalize_business(_yaml(live.business_yml, "business.yml") or {})
    if not isinstance(biz, dict):
        raise ReadError("failed", "business.yml isn't a mapping")
    org = biz.get("org") or live.control_repo.split("/")[0]
    slug = str(biz.get("bot_login") or "").removesuffix("[bot]")
    inst = _installation(live, slug=slug)
    bot_id = live.variables.get("AGENT_BOT_USER_ID", "")
    app = {"slug": slug, "app_id": int(inst["app_id"]) if inst else 0,
           "installation_id": int(inst["id"]) if inst else 0,
           "bot_user_id": int(bot_id) if str(bot_id).isdigit() else 0, "permissions": "default"}
    if inst is None and live.installations is not None:
        notes.append(f"github.agent_app: no installation of an App named {slug!r} on {org}; app_id and installation_id are 0")
    if not app["bot_user_id"]:
        notes.append("github.agent_app.bot_user_id: the AGENT_BOT_USER_ID variable isn't set; it is 0")
    gh = {
        "org": org,
        "org_id": str(_get(live.repo, "owner", "id", default="")),
        "control_repo": {"name": live.repo.get("name") or live.control_repo.split("/")[1],
                         "id": str(live.repo.get("id", "")), "default_branch": live.repo.get("default_branch") or "main"},
        "agent_app": app,
    }
    review = biz.get("review") or {}
    hr = list(review.get("high_risk_paths") or [])
    default = list(DEFAULT_HIGH_RISK)
    if hr[: len(default)] == default:
        high = {"use_default": True, "add": hr[len(default):]}
    else:
        high = {"use_default": False, "add": hr}
        if set(default) <= set(hr):
            notes.append("review.high_risk_paths: the live list holds every default path, in another order; "
                         "the manifest keeps its order (use_default: false)")
    actors = list(biz.get("allowed_actors") or [])
    people = {"owners": actors[:] or ["unknown"], "start_work": actors, "lead_owner": (actors or ["unknown"])[0]}
    notes.append("people.owners and lead_owner: copied from allowed_actors (business.yml has no owners); check them")
    models = {"gateway": review.get("gateway_url", ""), "prefilter": review.get("prefilter_model", ""),
              "gate": [review.get("gate_model", "")] + list(review.get("gate_fallback_models") or []),
              "second_reviewer": review.get("second_reviewer", ""), "author": ["claude"],
              "agent_model": biz.get("agent_model", "")}
    limits = biz.get("limits") or {}
    others = {k: v for k, v in limits.items() if k not in ("max_parallel_work", "tick_minutes") and LIMIT_DEFAULTS.get(k) != v}
    if others:
        notes.append("limits: these differ from the engine's defaults and the manifest has no place for them yet: "
                     + ", ".join(f"{k}={v}" for k, v in sorted(others.items())) + " (render --diff shows them)")
    if (biz.get("labels") or LABELS) != LABELS:
        notes.append("labels: the live labels aren't the engine's defaults; the manifest can't rename them yet")
    if biz.get("merge_method", "squash") != "squash":
        notes.append(f"merge_method: the live file says {biz['merge_method']}; the manifest renders squash")
    for name in UNMANAGED_VARIABLES:
        if name in live.variables:
            notes.append(f"{name}={live.variables[name]} is run-time state, not in the manifest")
    return biz, people, gh, models, high, limits


def _lab_part(live, notes, bid):
    lane = live.lane
    if not isinstance(lane, dict):
        return None, None
    runners = _get(lane, "runners", "maxRunners", default=1)
    pods = _get(lane, "business", "quota", "pods", default=runners) or 1
    try:
        per = format_memory(memory_mi(_get(lane, "business", "quota", "limitsMemory", default="")) // pods)
    except ValueError:
        per = live.site.runner_memory
        notes.append(f"lab.lane.memory_per_runner: the lane's quota isn't readable; {per} is the chart's runner size")
    vault = _get(lane, "business", "githubApp", "vaultPath", default="")
    secret = f"vault:{live.site.secret_mount}/{vault}"
    if vault.rstrip("/").split("/")[-1] == bid:
        inst = _installation(live, runners=True) if live.installations else None
        ra = {"slug": inst.get("app_slug") if inst else bid + "-runners",
              "app_id": int(inst["app_id"]) if inst else 0, "installation_id": int(inst["id"]) if inst else 0,
              "secret": secret}
        if not inst:
            notes.append("github.runner_app: the lane's App is its own, but its installation wasn't found; "
                         "slug, app_id and installation_id need filling in")
    else:
        ra = {"shared_lab_app": True, "secret": secret}
        notes.append("github.runner_app: the lane's App path doesn't end in the business's id, so it is taken as the "
                     "lab's shared runners App")
    lab = {"profile": "lab", "lane": {"runners": runners, "memory_per_runner": per},
           "timer": bool(_get(lane, "timer", "enabled", default=False)), "broker": live.broker_entry is not None,
           "lead": False, "readers": []}
    notes.append("lab.lead and lab.readers: not read in this version; left at their defaults")
    if live.app is None:
        notes.append(f"the lab has no Argo CD application at {app_path(live.site, bid)}")
    return lab, ra


def _tickets_part(biz, live, bid, notes):
    """The manifest's `tickets` from business.yml's (the engine's keys) and, for Plane, the
    broker entry's token field. What the control repository doesn't record (where Linear's key
    is, what to provision) is guessed and noted."""
    out = {}
    mount = live.site.secret_mount if live.site else "secret"
    for kind, holds in TRACKERS:
        t = (biz.get("tickets") or {}).get(kind)
        if not isinstance(t, dict):
            continue
        block = {k: t[k] for k in ("workspace", "url", "ready_label", "open_at_once", "per_tick") if k in t}
        places = {}
        for key, place in (t.get(holds) or {}).items():
            place = place if isinstance(place, dict) else {}
            entry = {"default_repo": place.get("default_repo", "")}
            states = {k: v for k, v in (place.get("states") or {}).items() if TRACKER_STATES.get(k) != v}
            if states:
                entry["states"] = states
            places[key] = entry
        block[holds] = places
        broker = (live.broker_entry or {}).get(kind) if kind == "plane" else None
        if isinstance(broker, dict) and broker.get("vaultPath") and broker.get("property"):
            block["token"] = f"vault:{mount}/{broker['vaultPath']}#{broker['property']}"
        else:
            block["token"] = f"vault:{mount}/lab/{kind}/{bid}#api_token"
            notes.append(f"tickets.{kind}.token: the lab doesn't say where the broker reads it; "
                         f"{block['token']} is a guess")
        out[kind] = block
    if "plane" in out:
        notes.append("tickets.plane.provision: not read in this version (the lab's Plane chart has it); "
                     "the bot is `ghosts` and no repo: labels until you fill them in")
    return out


def adopt(bid, live, engine_version="0.0.0"):
    """(manifest, notes). The manifest follows the schema's order; notes say what was guessed."""
    notes = list(live.notes)
    m = {"schema": SCHEMA_ID, "id": bid}
    lab, runner_app = _lab_part(live, notes, bid) if live.site else (None, None)
    if live.business_yml is not None:
        biz, people, gh, models, high, limits = _github_part(live, notes)
        m["name"] = biz.get("business", bid)
        m["timezone"] = biz.get("timezone", "UTC")
        m["people"] = people
        if runner_app:
            gh["runner_app"] = runner_app
        m["github"] = gh
        m["repos"] = {"exclude": list(biz.get("exclude_repos") or []),
                      "include_public": bool(_get(biz, "scope", "include_public", default=False)),
                      "skip_archived": biz.get("skip_archived", True), "skip_forks": biz.get("skip_forks", True)}
        m["engine"] = {"version": engine_version, "channel": "stable", "form": "engine"}
        notes.append(f"engine.version: the control repository doesn't record one; {engine_version} until it does")
        if lab:
            m["lab"] = lab
        m["models"] = models
        m["review"] = {"high_risk_paths": high, "ai_approvals": "allowed", "external_gates": []}
        m["limits"] = {"max_parallel_work": limits.get("max_parallel_work", 2), "tick_minutes": limits.get("tick_minutes", 10)}
        tickets = _tickets_part(biz, live, bid, notes)
        if tickets:
            m["tickets"] = tickets
        policy = _yaml(live.policy_yml, "policy.yml") if live.policy_yml else {}
        m["policy"] = policy if isinstance(policy, dict) else {}
        if lab is None and _get(biz, "accounts", "source") == "broker":
            notes.append("accounts.source is broker, but no lab lane was read: give --lab-repo")
    else:
        if not lab:
            raise ReadError("failed", f"nothing to adopt: no control repository given, and the lab has no lane for {bid}")
        org = str(_get(live.lane, "runners", "githubConfigUrl", default="")).rstrip("/").rsplit("/", 1)[-1]
        m["name"] = bid
        m["timezone"] = "UTC"
        m["people"] = {"owners": ["unknown"]}
        m["github"] = {"org": org, "runner_app": runner_app}
        m["engine"] = {"version": engine_version, "channel": "stable", "form": "external"}
        lab["broker"] = False
        m["lab"] = lab
        notes.append("no control repository: adopted as engine.form external (the lab half only); "
                     "name, timezone and people.owners need filling in")
    return m, notes


def secret_refs(manifest, live):
    refs = []
    ra = _get(manifest, "github", "runner_app", "secret")
    if ra:
        refs.append(("github.runner_app.secret", ra))
    if live.broker_entry and live.site:
        vp = live.broker_entry.get("vaultPath")
        if isinstance(vp, str):
            refs.append(("the account broker's sign-ins", f"vault:{live.site.secret_mount}/{vp}"))
    for kind, block in sorted((manifest.get("tickets") or {}).items()):
        if isinstance(block, dict) and isinstance(block.get("token"), str):
            # The path's metadata; the field is inside the value, which is never read.
            refs.append((f"tickets.{kind}.token", block["token"].split("#", 1)[0]))
    return refs


def check_secrets(refs, mode="auto", run=None, store=None):
    """[{"what", "ref", "checked", "exists", "version", "updated", "reason"}]. mode: auto (this
    server's Vault connection if it has one, else the vault command), cli, store, or off."""
    if mode == "off":
        return [{"what": w, "ref": r, "checked": False, "reason": "--secrets off"} for w, r in refs]
    if mode in ("auto", "store") and store is None:
        try:
            s = secretstore.open_store()
            store = s if isinstance(s, secretstore.VaultStore) else None
        except (secretstore.SecretError, OSError, KeyError):
            store = None
        if mode == "store" and store is None:
            return [{"what": w, "ref": r, "checked": False, "reason": "this machine's secret store isn't a Vault"} for w, r in refs]
    out = []
    for what, ref in refs:
        row = secretstore.ref_metadata(ref, store=store if mode != "cli" else None, run=run)
        out.append({"what": what, **row})
    return out


def dump_manifest(m, notes=()):
    header = ["A business manifest (docs/business.md), written by `bromigos business adopt`."]
    if notes:
        header += ["", "Check these by hand before trusting it:"]
        for n in notes:
            header += textwrap.wrap(n, 86, initial_indent="- ", subsequent_indent="  ")
    return yamltext.dump(m, header=header)
