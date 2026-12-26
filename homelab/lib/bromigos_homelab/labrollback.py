"""`bromigos lab rollback APP`: the last resort when an app's newest version is broken and the
repair can't come through your lab repository, for example because the broken app is what merges
there. It needs the cluster and your own login to it, and nothing else: no git, no GitHub.

Argo CD keeps an app as the repository says, so a version put back by hand is undone within
minutes. In order, with --apply:

  1. Argo CD is told to leave this one app alone (its own `skip-reconcile` annotation), and it is
     noted on the app since when;
  2. the earlier version's settings go back into their ConfigMaps, when that version carries them
     (below), then its pod template into the Deployment;
  3. it waits until the app runs that version again and nothing else of the app does.

Then the repair can land in the repository. `--resume --apply` hands the app back to Argo CD, which
brings it to what the repository says: do it once the repair is there. Until then no update reaches
the app; `bromigos lab doctor` says so.

Which versions there are, comes from the Deployment's own ReplicaSets (ten, unless the app says
otherwise). A pod template may carry its settings in the annotation `bromigos.org/config`, as JSON:
{"CONFIGMAP": {"KEY": "TEXT"}}, with every key of that ConfigMap: it is put back whole. One with a
key that neither today's version nor the earlier one carries is refused, since that key would be
lost. Without the annotation only the program goes back, and the settings stay today's.

    bromigos lab rollback APP [--to N] [--apply] [--deployment NAME] [--kubeconfig PATH]
    bromigos lab rollback APP --resume [--apply] [--kubeconfig PATH]

  APP                 the Argo CD application's name
  --to N              this version (the numbers are in the list; else the newest one with another
                      program or other settings than today's)
  --resume            hand the app back to Argo CD
  --apply             do it (else only what it would do, changing nothing)
  --deployment NAME   which one, for an app with several
  --kubeconfig PATH   the lab's kubeconfig (else $BROMIGOS_LAB_KUBECONFIG; else the one in your
                      checkout of the lab repository, ansible/kubeconfig.yml; else kubectl's own)

Exit status: 0 done (or, without --apply, it could be done), 1 the cluster refused or the version
didn't start, 2 a bad option, 3 something it needs is missing.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time

from . import labvault, managedrepos

HOME = os.path.expanduser("~")
USAGE = "bromigos lab rollback APP [--to N | --resume] [--apply] [--deployment NAME] [--kubeconfig PATH]"
OK, FAILED, BAD, MISSING = labvault.OK, labvault.FAILED, labvault.BAD, labvault.MISSING
Stop = labvault.Stop
SKIP = "argocd.argoproj.io/skip-reconcile"
SINCE = "bromigos.org/held-since"
CONFIG = "bromigos.org/config"
REVISION = "deployment.kubernetes.io/revision"
WAIT = 300
_NAME = re.compile(r"^[a-z0-9]([a-z0-9.-]{0,251}[a-z0-9])?$")


def say(words):
    print(f"bromigos lab rollback: {words}")


class Cluster:
    """kubectl with one kubeconfig. Errors are its own words."""

    def __init__(self, kubeconfig=""):
        self.base = ["kubectl", "--request-timeout=20s"] + (["--kubeconfig", kubeconfig] if kubeconfig else [])

    def run(self, *args):
        try:
            p = subprocess.run([*self.base, *args], capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise Stop(f"kubectl didn't answer: {error}", FAILED) from None
        if p.returncode != 0:
            raise Stop(f"the cluster said no: {(p.stderr or p.stdout).strip()[:400]}", FAILED)
        return p.stdout

    def get(self, *args):
        return json.loads(self.run("get", *args, "-o", "json"))

    def patch(self, kind, name, namespace, operations):
        self.run("patch", kind, name, "-n", namespace, "--type=json", "-p", json.dumps(operations))


def kubeconfig(given, environ, home):
    """The kubeconfig to use, "" for kubectl's own."""
    named = given or (environ.get("BROMIGOS_LAB_KUBECONFIG") or "").strip()
    if named:
        path = os.path.abspath(os.path.expanduser(named))
        if not os.path.isfile(path):
            raise Stop(f"no kubeconfig at {path}")
        return path
    path = os.path.join(home, "github.com", managedrepos.ORG, "homelab", "ansible", "kubeconfig.yml")
    return path if os.path.isfile(path) else ""


# ------------------------------------------------------------------ what there is

def _notes(thing):
    return (thing.get("metadata") or {}).get("annotations") or {}


def _number(thing):
    text = _notes(thing).get(REVISION, "")
    return int(text) if text.isdigit() else 0


def _images(template):
    return [c.get("image", "") for c in (template.get("spec") or {}).get("containers") or []]


def short(image):
    """An image as a person reads it: its name and tag, without the registry or a digest."""
    name = image.split("@", 1)[0].rsplit("/", 1)[-1]
    head, _, tag = name.partition(":")
    return f"{head}:{tag[:16]}" if tag else head


def template_of(replica_set):
    """The pod template as the Deployment had it: the ReplicaSet adds one label of its own."""
    template = json.loads(json.dumps(replica_set["spec"]["template"]))
    ((template.get("metadata") or {}).get("labels") or {}).pop("pod-template-hash", None)
    return template


def differs(one, other):
    """Another program, or other settings; not only a restart."""
    return _images(one) != _images(other) or _notes(one).get(CONFIG) != _notes(other).get(CONFIG)


def settings(template):
    """{ConfigMap: {key: text}} that a version carries, only for ConfigMaps its pod mounts; None when it carries none."""
    text = _notes(template).get(CONFIG)
    if not text:
        return None
    mounted = {(v.get("configMap") or {}).get("name") for v in (template.get("spec") or {}).get("volumes") or []}
    try:
        found = json.loads(text)
        good = isinstance(found, dict) and found and all(
            name in mounted and isinstance(data, dict) and all(isinstance(v, str) for v in data.values()) for name, data in found.items())
    except ValueError:
        good = False
    if not good:
        raise Stop(f"that version's settings ({CONFIG}) can't be read, so nothing was changed", FAILED)
    return found


def application(cluster, name):
    apps = [a for a in cluster.get("applications.argoproj.io", "-A").get("items", []) if a["metadata"]["name"] == name]
    if len(apps) != 1:
        raise Stop(f"Argo CD has {'no app' if not apps else 'more than one app'} named {name}")
    return apps[0]


def lost(cluster, namespace, config, today):
    """The keys, as CONFIGMAP/KEY, that putting `config` back would delete although neither version says they are its own."""
    try:
        now = settings(today) or {}
    except Stop:
        now = {}
    return sorted(f"{name}/{key}" for name, data in config.items()
                  for key in cluster.get("configmap", name, "-n", namespace).get("data") or {} if key not in data and key not in now.get(name, {}))


def look(cluster, app, wanted=""):
    """The application, its Deployment, and the versions of it, newest first."""
    found = application(cluster, app)
    ours = [(r.get("namespace") or "", r["name"]) for r in (found.get("status") or {}).get("resources") or []
            if r.get("kind") == "Deployment" and r.get("name") and (not wanted or r["name"] == wanted)]
    if len(ours) != 1:
        raise Stop(f"{app} has {'no such Deployment' if not ours else 'several Deployments: ' + ', '.join(n for _, n in ours) + '; say which with --deployment'}")
    namespace, name = ours[0]
    deployment = cluster.get("deployment", name, "-n", namespace)
    uid = deployment["metadata"]["uid"]
    sets = [r for r in cluster.get("replicasets", "-n", namespace).get("items", [])
            if any(o.get("uid") == uid for o in r["metadata"].get("ownerReferences") or [])]
    return found, deployment, sorted(sets, key=_number, reverse=True)


def held(app):
    return _notes(app).get(SKIP) == "true"


# ------------------------------------------------------------------ doing it

def annotate(cluster, app, operations):
    meta = app["metadata"]
    if "annotations" not in meta:
        operations = [{"op": "add", "path": "/metadata/annotations", "value": {}}, *operations]
    cluster.patch("applications.argoproj.io", meta["name"], meta["namespace"], operations)


def _path(name):
    return "/metadata/annotations/" + name.replace("~", "~0").replace("/", "~1")


def runs(cluster, deployment, template):
    """'' once the Deployment runs this template and no pod of another version is left, else what it waits for."""
    namespace, name = deployment["metadata"]["namespace"], deployment["metadata"]["name"]
    now = cluster.get("deployment", name, "-n", namespace)
    status, want = now.get("status") or {}, int(now["spec"].get("replicas", 1))
    if _images(now["spec"]["template"]) != _images(template):
        return "something changed the Deployment again"
    if int(status.get("observedGeneration") or 0) < int(now["metadata"].get("generation") or 0):
        return "the cluster hasn't taken it up yet"
    if not (want == int(status.get("updatedReplicas") or 0) == int(status.get("readyReplicas") or 0) == int(status.get("replicas") or 0)):
        return f"{status.get('readyReplicas') or 0} of {want} ready"
    return ""


def back(cluster, opts, clock=time.monotonic, sleep=time.sleep):
    app, deployment, sets = look(cluster, opts["app"], opts["deployment"])
    name, namespace, today = deployment["metadata"]["name"], deployment["metadata"]["namespace"], _number(deployment)
    say(f"{opts['app']}: the versions the cluster still has, newest first" + (" (Argo CD leaves it alone already)" if held(app) else ""))
    for r in sets:
        images = ", ".join(map(short, _images(r["spec"]["template"])))
        print(f"   {_number(r):>4}  {images}  first ran {r['metadata'].get('creationTimestamp', '?')}"
              + ("  with its settings" if _notes(r["spec"]["template"]).get(CONFIG) else "") + ("  <- today's" if _number(r) == today else ""))
    if held(app) and not opts["to"]:
        raise Stop("it was put back already, and the version before today's may be the broken one: say which with --to", BAD)
    chosen = next((r for r in sets if _number(r) == opts["to"]), None) if opts["to"] else \
        next((r for r in sets if _number(r) < today and differs(r["spec"]["template"], deployment["spec"]["template"])), None)
    if chosen is None or _number(chosen) == today:
        raise Stop("that is today's version" if opts["to"] == today and today else "the cluster has no such version to go back to")
    template = template_of(chosen)
    config = settings(template)
    gone = lost(cluster, namespace, config or {}, deployment["spec"]["template"])
    if gone:
        raise Stop(f"that version doesn't carry all of its settings: {', '.join(gone[:10])} would be deleted. Nothing was changed. Every key belongs in "
                   f"the app's {CONFIG} annotation, or choose a version without one (--to)", FAILED)
    if _images(template) == _images(deployment["spec"]["template"]):
        say(f"version {_number(chosen)} is the same program as today's; only its settings may differ")
    say(f"it would go back to version {_number(chosen)}" + (f", with its settings ({', '.join(config)})" if config else "; its settings aren't kept, so they stay today's"))
    if not opts["apply"]:
        say("nothing was changed: run it again with --apply")
        return OK
    if not held(app):
        annotate(cluster, app, [{"op": "add", "path": _path(SKIP), "value": "true"},
                                {"op": "add", "path": _path(SINCE), "value": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}])
    say("Argo CD leaves the app alone now")
    for each, data in (config or {}).items():
        cluster.patch("configmap", each, namespace, [{"op": "add", "path": "/data", "value": data}])
    cluster.patch("deployment", name, namespace, [{"op": "test", "path": "/metadata/uid", "value": deployment["metadata"]["uid"]},
                                                  {"op": "replace", "path": "/spec/template", "value": template}])
    end, why = clock() + WAIT, "it hasn't started"
    while clock() < end:
        why = runs(cluster, deployment, template)
        if not why:
            say(f"done: version {_number(chosen)} runs. No update reaches {opts['app']} until you hand it back, once the repair is in the repository: "
                f"bromigos lab rollback {opts['app']} --resume --apply")
            return OK
        sleep(3)
    say(f"not done: after {WAIT // 60} minutes, {why}. Argo CD still leaves the app alone: try another version with --to, or hand it back with --resume --apply")
    return FAILED


def resume(cluster, opts):
    app = application(cluster, opts["app"])
    if not held(app):
        say(f"Argo CD looks after {opts['app']} already: nothing to do")
        return OK
    since = _notes(app).get(SINCE)
    say(f"Argo CD has left {opts['app']} alone" + (f" since {since}" if since else "") + ". Handed back, it brings the app to what the repository says, the broken version too if the repair isn't there")
    if not opts["apply"]:
        say("nothing was changed: run it again with --apply")
        return OK
    annotate(cluster, app, [{"op": "remove", "path": _path(key)} for key in (SKIP, SINCE) if key in _notes(app)])
    say("done: Argo CD looks after it again (it takes up to a few minutes to act)")
    return OK


def options(argv):
    opts, args = {"app": "", "to": 0, "resume": False, "apply": False, "deployment": "", "kubeconfig": ""}, list(argv)
    while args:
        a = args.pop(0)
        if a in ("--apply", "--resume"):
            opts[a[2:]] = True
        elif a == "--to" and args and re.fullmatch(r"[1-9][0-9]{0,8}", args[0]):
            opts["to"] = int(args.pop(0))
        elif a in ("--deployment", "--kubeconfig") and args:
            opts[a[2:]] = args.pop(0)
        elif not a.startswith("-") and not opts["app"] and _NAME.fullmatch(a):
            opts["app"] = a
        else:
            raise Stop(f"unknown option {a[:40]}: {USAGE}", BAD)
    if not opts["app"] or (opts["resume"] and opts["to"]) or (opts["deployment"] and not _NAME.fullmatch(opts["deployment"])):
        raise Stop(USAGE, BAD)
    return opts


def main(argv, cluster=None, which=shutil.which, environ=None, home=HOME):
    if not argv or argv[0] in ("-h", "--help", "help") or "--help" in argv or "-h" in argv:
        print(__doc__.strip())
        return OK if argv else BAD
    try:
        opts = options(argv)
        if cluster is None:
            if not which("kubectl"):
                raise Stop("this needs kubectl on this computer")
            path = kubeconfig(opts["kubeconfig"], os.environ if environ is None else environ, home)
            say(f"with your own login to the cluster ({path or 'kubectl' + chr(39) + 's own kubeconfig'})")
            cluster = Cluster(path)
        return (resume if opts["resume"] else back)(cluster, opts)
    except Stop as stop:
        print(f"bromigos lab rollback: {stop.words}", file=sys.stderr)
        return stop.code
