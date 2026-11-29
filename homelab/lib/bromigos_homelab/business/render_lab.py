"""The lab half: a manifest → the lab repository's files for its business lane. Pure: no I/O,
except read_site(), which reads a lab repository's own conventions once.

    render(doc, site)      {"files": {path: text}, "broker_entry": {...} or None, "paths": {...}}
    read_site(path)        LabSite: how this lab repository names and places things
    LabSite()              the same, with placeholders, for a render without a lab repository

A *business lane* is a pool of throwaway runner machines in the lab, one pool per business,
that only that business's agent jobs use. A lab repository is a GitOps repository: Argo CD
applies what's in it. A lane is three things there:

  helm/business/businesses/<id>.yaml       the lane's values: its GitHub org, App, size, timer
  gitops/argocd-apps/business-<id>.yaml    the Argo CD application that deploys it
  helm/agent-broker/values.yaml            one entry under `businesses:` when the business's
                                           agents get their sign-in from the lab's account broker

The broker's values file holds every business, so the broker entry is returned as data, and
written to a file of its own by `render --out`; the diff compares that one entry.

A LabSite holds the facts that belong to the lab, not to a business: the lab repository's
URL and Argo CD project, the label that marks a lane's namespace, where the broker's account
sign-ins live in the secret store, the chart's runner size. read_site() takes them from the
lab repository's existing files, so nothing about one person's lab is written here.
"""
import os
import re
import subprocess
import textwrap
from dataclasses import dataclass, field

from . import yamltext
from .manifest import lane_name
from .render_github import DEFAULT_BROKER_URL
from .. import secretstore

__all__ = ["LabSite", "RenderError", "read_site", "render", "lane_path", "app_path", "vault_path", "vault_field", "memory_mi",
           "format_memory", "BROKER_WORKFLOWS"]

RenderError = yamltext.RenderError

# The control repository's workflow files whose ticket jobs the broker answers, and what for:
# one purpose per job in that file that runs a model.
BROKER_WORKFLOWS = (
    (".github/workflows/work.yml", ("author", "second-review")),
    (".github/workflows/review.yml", ("review",)),
    (".github/workflows/schedule.yml", ("schedule",)),
)


@dataclass
class LabSite:
    repo_url: str = "https://git.example.org/you/lab"
    project: str = "default"
    lane_label: tuple = ("bromigos.org/business-lane", "true")
    accounts_prefix: str = "lab/accounts"
    secret_mount: str = "secret"
    broker_url: str = DEFAULT_BROKER_URL
    runner_memory: str = "12Gi"
    lane_dir: str = "helm/business/businesses"
    apps_dir: str = "gitops/argocd-apps"
    chart_path: str = "helm/business"
    broker_values: str = "helm/agent-broker/values.yaml"
    plane_values: str = "helm/plane/values.yaml"
    root: str = ""
    found: dict = field(default_factory=dict)       # fact → the file it came from

    def as_dict(self):
        return {"repo_url": self.repo_url, "project": self.project, "lane_label": list(self.lane_label),
                "accounts_prefix": self.accounts_prefix, "secret_mount": self.secret_mount,
                "broker_url": self.broker_url, "runner_memory": self.runner_memory, "root": self.root,
                "found": dict(self.found)}


def lane_path(site, bid):
    return f"{site.lane_dir}/{bid}.yaml"


def app_path(site, bid):
    return f"{site.apps_dir}/business-{bid}.yaml"


# ------------------------------------------------------------------ memory sizes
_MEM = re.compile(r"^([1-9][0-9]*)(Mi|Gi)$")


def memory_mi(text):
    m = _MEM.match(str(text or ""))
    if not m:
        raise RenderError(f"{text!r} isn't a memory size like 12Gi or 512Mi")
    return int(m.group(1)) * (1024 if m.group(2) == "Gi" else 1)


def format_memory(mi):
    return f"{mi // 1024}Gi" if mi % 1024 == 0 else f"{mi}Mi"


# ------------------------------------------------------------------ secret references
def vault_path(ref, site):
    """`vault:<mount>/<path>` → <path>, the form the lane chart takes (it reads the App's three
    properties at that path itself, so no #field)."""
    m = secretstore.REF.match(ref or "")
    if not m or m.group(1) != "vault":
        raise RenderError(f"github.runner_app.secret: a lab lane reads its App from Vault: write vault:{site.secret_mount}/<path>")
    mount, _, path = m.group(2).partition("/")
    if mount != site.secret_mount or not path or "#" in path:
        raise RenderError(f"github.runner_app.secret: write vault:{site.secret_mount}/<path>, with no #field "
                          f"(this lab's lane chart reads mount `{site.secret_mount}`)")
    return path


def vault_field(ref, site, where):
    """`vault:<mount>/<path>#<field>` → (path, field), the form the account broker's chart
    takes for a tracker's token (one field of one path)."""
    m = secretstore.REF.match(ref or "")
    if not m or m.group(1) != "vault":
        raise RenderError(f"{where}: the lab's account broker reads it from Vault: write vault:{site.secret_mount}/<path>#<field>")
    mount, _, rest = m.group(2).partition("/")
    path, _, prop = rest.partition("#")
    if mount != site.secret_mount or not path or not prop:
        raise RenderError(f"{where}: write vault:{site.secret_mount}/<path>#<field> (this lab's broker reads mount "
                          f"`{site.secret_mount}`, one field)")
    return path, prop


# ------------------------------------------------------------------ rendering
def lane_values(doc, site):
    lab, gh = doc["lab"], doc["github"]
    runners = lab["lane"]["runners"]
    per = memory_mi(lab["lane"]["memory_per_runner"])
    if per != memory_mi(site.runner_memory):
        raise RenderError(f"lab.lane.memory_per_runner: this lab's lane chart gives each runner {site.runner_memory}; "
                          "another size needs the chart's runner template changed, which this version doesn't write")
    org_url = f"https://github.com/{gh['org']}"
    out = {
        "business": {
            "name": doc["id"],
            "githubApp": {"vaultPath": vault_path(gh["runner_app"]["secret"], site)},
            "quota": {"limitsMemory": format_memory(per * runners), "pods": runners},
        },
        "runners": {"githubConfigUrl": org_url, "runnerScaleSetName": lane_name(doc), "maxRunners": runners},
    }
    if lab["timer"]:
        out["timer"] = {"enabled": True, "githubConfigUrl": org_url, "runnerScaleSetName": lane_name(doc) + "-timer"}
    return out


def argo_app(doc, site):
    bid = doc["id"]
    return {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Application",
        "metadata": {"name": f"business-{bid}", "namespace": "argocd",
                     "finalizers": ["resources-finalizer.argocd.argoproj.io"]},
        "spec": {
            "project": site.project,
            "source": {"repoURL": site.repo_url, "targetRevision": "HEAD", "path": site.chart_path,
                       "helm": {"releaseName": f"business-{bid}",
                                "valueFiles": [os.path.relpath(lane_path(site, bid), site.chart_path)]}},
            "destination": {"server": "https://kubernetes.default.svc", "namespace": f"business-{bid}"},
            "syncPolicy": {
                "automated": {"prune": True, "selfHeal": True},
                "syncOptions": ["CreateNamespace=true", "ServerSideApply=true"],
                "managedNamespaceMetadata": {"labels": {site.lane_label[0]: site.lane_label[1]}},
                "retry": {"limit": 10, "backoff": {"duration": "30s", "factor": 2, "maxDuration": "10m"}},
            },
        },
    }


def broker_entry(doc, site):
    gh = doc["github"]
    cr = gh["control_repo"]
    workflows = {}
    for path, purposes in BROKER_WORKFLOWS:
        kept = [p for p in purposes if p != "second-review" or doc["models"]["second_reviewer"]]
        workflows[path] = kept
    entry = {
        "vaultPath": f"{site.accounts_prefix}/{doc['id']}",
        "repositoryOwnerId": gh["org_id"],
        "repositoryId": cr["id"],
        "repository": f"{gh['org']}/{cr['name']}",
        "defaultBranch": cr["default_branch"],
        "workflows": workflows,
    }
    plane = (doc.get("tickets") or {}).get("plane")
    if plane:
        # The broker holds the business's Plane token and is its tick's way to Plane: which
        # workspace, and the one Vault field the token is in. (Linear's key needs no entry in
        # this chart yet: see the control repository's docs/linear.md.)
        path, prop = vault_field(plane["token"], site, "tickets.plane.token")
        entry["plane"] = {"workspace": plane["workspace"], "vaultPath": path, "property": prop}
    return entry


def _header(doc, what):
    return textwrap.wrap(f"{doc['name']}'s {what}. Rendered from its business manifest (schema bromigos.business/v1) "
                         "by `bromigos business render`: change the manifest, not this file.", 88)


def render(doc, site=None):
    """The lab half of a manifest. A business without a lab (no `lab`), or one in a hosted lab
    (not built yet), renders nothing here."""
    site = site or LabSite()
    lab = doc.get("lab")
    paths = {"lane": lane_path(site, doc["id"]), "app": app_path(site, doc["id"]), "broker": site.broker_values}
    if not lab:
        return {"files": {}, "broker_entry": None, "paths": paths, "skipped": "the manifest has no lab"}
    if lab["profile"] != "lab":
        return {"files": {}, "broker_entry": None, "paths": paths,
                "skipped": "lab.profile is hosted: hosted labs aren't built yet, so nothing is rendered for them"}
    files = {
        paths["lane"]: yamltext.dump(lane_values(doc, site), header=_header(doc, "business lane")),
        paths["app"]: yamltext.dump(argo_app(doc, site), header=_header(doc, "business lane's Argo CD application")),
    }
    entry = None
    if lab["broker"]:
        if doc["engine"]["form"] != "engine":
            raise RenderError("lab.broker: the account broker answers our engine's workflows only; "
                              "set it false for an external engine")
        entry = broker_entry(doc, site)
    return {"files": files, "broker_entry": entry, "paths": paths}


def broker_snippet(doc, entry):
    """The entry as the lines to put under `businesses:` in the broker's values."""
    flow = lambda path: len(path) == 4 and path[2] == "workflows"   # noqa: E731
    return yamltext.dump({"businesses": {doc["id"]: entry}}, header=_header(doc, "entry in the account broker's values"),
                         flow=flow)


# ------------------------------------------------------------------ the lab repository's own conventions
def _read_yaml(root, rel):
    try:
        with open(os.path.join(root, rel), encoding="utf-8") as f:
            value, _ = yamltext.load(f.read())
        return value
    except (OSError, yamltext.YamlError):
        return None


def _git_remote(root):
    try:
        p = subprocess.run(["git", "-C", root, "remote", "get-url", "origin"], capture_output=True, text=True,
                           timeout=10, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    url = p.stdout.strip() if p.returncode == 0 else ""
    m = re.match(r"^git@([^:]+):(.+?)(\.git)?$", url)
    if m:
        url = f"https://{m.group(1)}/{m.group(2)}"
    return url[:-4] if url.endswith(".git") else url


def read_site(root):
    """A LabSite from a lab repository checkout. Facts it can't find keep their placeholders;
    `found` says where each one came from."""
    site = LabSite(root=os.path.abspath(root))
    apps = os.path.join(root, site.apps_dir)
    names = sorted(n for n in os.listdir(apps) if n.endswith(".yaml")) if os.path.isdir(apps) else []
    business_apps = [n for n in names if n.startswith("business-")]
    for n in business_apps + [n for n in names if n not in business_apps]:
        doc = _read_yaml(root, f"{site.apps_dir}/{n}")
        spec = doc.get("spec") if isinstance(doc, dict) else None
        src = spec.get("source") if isinstance(spec, dict) else None
        if isinstance(src, dict) and isinstance(src.get("repoURL"), str) and src["repoURL"].startswith("http"):
            site.repo_url = src["repoURL"]
            site.found["repo_url"] = f"{site.apps_dir}/{n}"
            if isinstance(spec.get("project"), str):
                site.project = spec["project"]
                site.found["project"] = f"{site.apps_dir}/{n}"
            break
    if "repo_url" not in site.found:
        url = _git_remote(root)
        if url:
            site.repo_url = url
            site.found["repo_url"] = "git remote origin"

    broker = _read_yaml(root, site.broker_values)
    if isinstance(broker, dict):
        lanes = broker.get("lanes") or {}
        ns = lanes.get("namespaceLabel") if isinstance(lanes, dict) else None
        if isinstance(ns, dict) and isinstance(ns.get("key"), str) and isinstance(ns.get("value"), str):
            site.lane_label = (ns["key"], ns["value"])
            site.found["lane_label"] = site.broker_values
        for name, entry in (broker.get("businesses") or {}).items():
            vp = entry.get("vaultPath") if isinstance(entry, dict) else None
            if isinstance(vp, str) and vp.endswith("/" + name):
                site.accounts_prefix = vp[: -len(name) - 1]
                site.found["accounts_prefix"] = site.broker_values
                break
        if isinstance(broker.get("audience"), str) and broker["audience"]:
            site.broker_url = broker["audience"]
            site.found["broker_url"] = site.broker_values
        elif isinstance(broker.get("port"), int):
            site.broker_url = f"http://agent-broker.agent-broker.svc.cluster.local:{broker['port']}"
            site.found["broker_url"] = site.broker_values

    chart = _read_yaml(root, f"{site.chart_path}/values.yaml")
    try:
        containers = chart["runners"]["template"]["spec"]["containers"]
        runner = next(c for c in containers if c.get("name") == "runner")
        site.runner_memory = runner["resources"]["limits"]["memory"]
        memory_mi(site.runner_memory)
        site.found["runner_memory"] = f"{site.chart_path}/values.yaml"
    except (TypeError, KeyError, StopIteration, AttributeError, RenderError):
        site.runner_memory = LabSite.runner_memory
    return site
