"""`bromigos lab rollback APP`: the last resort when an app's newest version is broken and the
repair can't come through your lab repository, for example because the broken app is what merges
there. It needs the cluster and your own login to it, and nothing else: no git, no GitHub.

Argo CD keeps an app as the repository says, so a version put back by hand is undone within
minutes. In order, with --apply:

  1. Argo CD is told to leave this one app alone (its own `skip-reconcile` annotation, noted on the
     app since when), and the app's automatic sync is switched off (`automated.enabled: false`;
     the old value is noted on the app and comes back with --resume). Argo CD reads that annotation
     only when it queues work, so work it queued before, a sync, its retries or a refresh, would
     still sync the app without the switch. A sync under way is stopped, and this waits until it
     has ended;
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
    bromigos lab rollback APP --all [--sync ID | --before TIME] [--apply] [--kubeconfig PATH]
    bromigos lab rollback APP --resume [--apply] [--kubeconfig PATH]

  APP                 the Argo CD application's name
  --to N              this version (the numbers are in the list; else the newest one with another
                      program or other settings than today's)
  --all               every Deployment and StatefulSet of the app at once, each to the version that
                      ran before Argo CD first synced the newest commit (syncs of a commit already in
                      place, such as self-heals, don't count): the way back for an app made of several
                      parts, your own Git server among them. It reads only the cluster, so it works with
                      that server down. A database's program is never put back (its data may already be
                      newer than the older version can read): it is named and left as it is
  --sync ID           with --all: back to how the app was after this sync (the ids are in the list)
  --before TIME       with --all: back to what ran just before this time (UTC, 2026-12-31T08:00:00Z)
  --resume            hand the app back to Argo CD, its automatic sync as it was; done once Argo CD has
                      compared it again (exit status 1 when that isn't so within three minutes)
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
USAGE = ("bromigos lab rollback APP [--to N | --all [--sync ID | --before TIME] | --resume] [--apply] [--deployment NAME] "
         "[--kubeconfig PATH]")
OK, FAILED, BAD, MISSING = labvault.OK, labvault.FAILED, labvault.BAD, labvault.MISSING
Stop = labvault.Stop
SKIP = "argocd.argoproj.io/skip-reconcile"
SINCE = "bromigos.org/held-since"
AUTO = "bromigos.org/held-auto-sync"         # the app's automated.enabled before the hold: unset, true
QUIET = 10
RELEASE_WAIT = 180
STOPPED = "Stopped: Argo CD was told to leave the app alone (bromigos lab)"
CONFIG = "bromigos.org/config"
REVISION = "deployment.kubernetes.io/revision"
# A program whose data lives on its disk: an older version may not read what a newer one wrote.
DATABASE = re.compile(r"(^|/)(postgres|postgresql|pgvector|timescaledb|mysql|mariadb|redis|valkey|mongo|etcd)[^/]*$", re.I)
_TIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
WAIT = 300
STEADY = 20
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


def busy(app):
    """What Argo CD has under way for the app that a hold doesn't stop, or '': Argo CD runs an operation it
    queued (a sync, and its retries) also on an app it was told to leave alone (controller/appcontroller.go:
    only the refresh path asks for skip-reconcile)."""
    state = (app.get("status") or {}).get("operationState") or {}
    if app.get("operation"):
        return "a sync Argo CD has queued or is retrying"
    if state.get("phase") in ("Running", "Terminating") and not state.get("finishedAt"):
        return "a sync Argo CD is running"
    return ""


def holding(app):
    """The JSON patch that holds an app: Argo CD leaves it alone (skip-reconcile), and its automatic sync is off.
    skip-reconcile alone leaks: Argo CD checks it only when it queues a refresh, so one queued before the hold
    still compares and syncs (processAppRefreshQueueItem, autoSync); with automated.enabled false autoSync
    returns at once. The old value is noted on the app, for release()."""
    operations, notes = [], _notes(app)
    if "annotations" not in app["metadata"]:
        operations.append({"op": "add", "path": "/metadata/annotations", "value": {}})
    if not held(app):
        operations += [{"op": "add", "path": _path(SKIP), "value": "true"},
                       {"op": "add", "path": _path(SINCE), "value": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}]
    automated = ((app.get("spec") or {}).get("syncPolicy") or {}).get("automated")
    if isinstance(automated, dict) and automated.get("enabled", True) is not False:
        operations += [{"op": "add", "path": _path(AUTO), "value": "true" if "enabled" in automated else "unset"},
                       {"op": "add", "path": "/spec/syncPolicy/automated/enabled", "value": False}]
    return operations


def release(app):
    """The JSON patch that hands a held app back: its automatic sync as it was, then the notes off."""
    notes, operations = _notes(app), []
    was = notes.get(AUTO)
    if was == "unset":
        operations.append({"op": "remove", "path": "/spec/syncPolicy/automated/enabled"})
    elif was == "true":
        operations.append({"op": "replace", "path": "/spec/syncPolicy/automated/enabled", "value": True})
    return operations + [{"op": "remove", "path": _path(key)} for key in (SKIP, SINCE, AUTO) if key in notes]


def normal(app, auto):
    """What still keeps a handed-back app from normal, in plain words ([] when nothing): told to be left alone,
    its automatic sync off (when `auto`), or not compared by Argo CD since."""
    automated = ((app.get("spec") or {}).get("syncPolicy") or {}).get("automated")
    off = not isinstance(automated, dict) or automated.get("enabled") is False
    return ((["Argo CD is still told to leave it alone"] if held(app) else [])
            + (["its automatic sync is still off"] if auto and off else []))


def handed_back(cluster, app, since, auto, clock=time.monotonic, sleep=time.sleep):
    """'' once Argo CD looks after the app again: not held, its automatic sync on (when `auto`), and compared
    since `since` (status.reconciledAt); else what is missing after RELEASE_WAIT seconds. A release is a step
    that is checked: an app left without automatic sync takes no later change, and Argo CD still shows it Synced."""
    name, namespace = app["metadata"]["name"], app["metadata"]["namespace"]
    end = clock() + RELEASE_WAIT
    while True:
        now = cluster.get("applications.argoproj.io", name, "-n", namespace)
        missing = normal(now, auto) + ([] if ((now.get("status") or {}).get("reconciledAt") or "") >= since
                                       else ["Argo CD hasn't compared it with the repository since"])
        if not missing or clock() >= end:
            return "; ".join(missing)
        sleep(3)


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def hold(cluster, app, clock=time.monotonic, sleep=time.sleep, words=say):
    """Hold the app (holding) in one patch, then nothing Argo CD had under way goes on (stop). Raises Stop when
    that doesn't end in time; the app stays held."""
    operations = holding(app)
    if operations:
        cluster.patch("applications.argoproj.io", app["metadata"]["name"], app["metadata"]["namespace"], operations)
    return stop(cluster, app, clock, sleep, words)


def stop(cluster, app, clock=time.monotonic, sleep=time.sleep, words=say):
    """Nothing Argo CD had under way for the app goes on. Its queued operation is taken away: Argo CD runs an
    operation, and each retry of it, only while the app still has one. An attempt already running is let finish
    (until Argo CD notes its end, or its record stays the same for STEADY seconds). A record still saying
    Running then is noted as ended. Returns the app as it is then; raises Stop when it doesn't end in time."""
    name, namespace = app["metadata"]["name"], app["metadata"]["namespace"]
    end, seen, since = clock() + WAIT, None, clock()
    calm = clock()
    for _ in range(10**6):
        now = cluster.get("applications.argoproj.io", name, "-n", namespace)
        state = (now.get("status") or {}).get("operationState") or {}
        if now.get("operation"):
            words(f"{name}: {busy(now)}: it is stopped")
            cluster.patch("applications.argoproj.io", name, namespace, [{"op": "remove", "path": "/operation"}])
            seen, since = None, clock()
            calm = clock()
            continue
        if state.get("phase") not in ("Running", "Terminating"):
            if clock() - calm >= QUIET:                        # a refresh Argo CD began before the hold may still queue one
                return now
            sleep(3)
            continue
        calm = clock()
        if json.dumps(state, sort_keys=True) != seen:
            seen, since = json.dumps(state, sort_keys=True), clock()
        if state.get("finishedAt") or clock() - since >= STEADY:
            try:                                               # the test fails when Argo CD wrote it meanwhile: look again
                cluster.patch("applications.argoproj.io", name, namespace, [
                    {"op": "test", "path": "/status/operationState/phase", "value": state["phase"]},
                    {"op": "replace", "path": "/status/operationState/phase", "value": "Failed"},
                    {"op": "add", "path": "/status/operationState/message", "value": STOPPED},
                    {"op": "add", "path": "/status/operationState/finishedAt", "value": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}])
                continue
            except Stop:
                pass
        if clock() >= end:
            break
        sleep(3)
    raise Stop(f"{name}: a sync Argo CD has under way didn't end within {WAIT // 60} minutes" + ("; Argo CD leaves it alone" if held(app) else "")
               + ", nothing else was changed", FAILED)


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
    if busy(app):
        say(f"{busy(app)}: it would be stopped first")
    if not opts["apply"]:
        say("nothing was changed: run it again with --apply")
        return OK
    hold(cluster, app, clock, sleep)
    say("Argo CD leaves the app alone now, its automatic sync off")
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


# ------------------------------------------------------------------ every part of an app (--all)

def _created(thing):
    return (thing.get("metadata") or {}).get("creationTimestamp") or ""


def _started(record):
    """When a sync began: what it made is newer. (deployedAt is when it ended, after its new versions were made.)"""
    return record.get("deployStartedAt") or record.get("deployedAt")


def _commit(record):
    """The commit (or, for several sources, the commits) a sync put in place."""
    return tuple(record.get("revisions") or []) or record.get("revision") or ""


def cutoff(app, opts):
    """The time the parts go back to: what ran just before it. --before; else when a commit other than sync
    --sync's came first; else when Argo CD first synced the newest commit. Syncs of a commit that was in place
    already (a self-heal, a sync by hand) change nothing, so they don't count."""
    if opts["before"]:
        return opts["before"], f"what ran before {opts['before']}"
    history = sorted((h for h in (app.get("status") or {}).get("history") or [] if isinstance(h, dict) and _started(h)),
                     key=lambda h: int(h.get("id") or 0))
    if not history:
        raise Stop("Argo CD has no sync of this app on record: say when with --before")
    if opts["sync"] is not None:
        at = next((n for n, h in enumerate(history) if int(h.get("id") or 0) == opts["sync"]), None)
        if at is None:
            raise Stop(f"Argo CD has no sync {opts['sync']} of this app on record (it has {', '.join(str(h.get('id')) for h in history)})", BAD)
        later = next((h for h in history[at + 1:] if _commit(h) != _commit(history[at])), None)
        if later is None:
            raise Stop(f"sync {opts['sync']}'s commit is the one in place today: say another sync, or when with --before", BAD)
        return _started(later), f"how it was after sync {opts['sync']}"
    first = len(history) - 1
    while first > 0 and _commit(history[first - 1]) == _commit(history[-1]):
        first -= 1
    if first == 0:
        raise Stop("Argo CD has synced no other commit of this app on record: say when with --before")
    return _started(history[first]), (f"what ran before Argo CD first synced its newest commit ({_started(history[first])}, sync "
                                      f"{history[first].get('id')})")


def parts(cluster, app):
    """[(kind, namespace, name)] of the app's Deployments and StatefulSets, as Argo CD lists them."""
    return [(r["kind"], r.get("namespace") or "", r["name"]) for r in (app.get("status") or {}).get("resources") or []
            if r.get("kind") in ("Deployment", "StatefulSet") and r.get("name")]


def versions(cluster, kind, namespace, name):
    """(the object, today's number, [(number, template, first ran)] newest first) of one part."""
    thing = cluster.get(kind.lower(), name, "-n", namespace)
    uid = thing["metadata"]["uid"]
    if kind == "Deployment":
        owned = [r for r in cluster.get("replicasets", "-n", namespace).get("items", [])
                 if any(o.get("uid") == uid for o in r["metadata"].get("ownerReferences") or [])]
        found = [(_number(r), template_of(r), _created(r)) for r in owned]
        today = _number(thing)
    else:
        owned = [r for r in cluster.get("controllerrevisions", "-n", namespace).get("items", [])
                 if any(o.get("uid") == uid for o in r["metadata"].get("ownerReferences") or [])]
        found = []
        for r in owned:
            template = json.loads(json.dumps(((r.get("data") or {}).get("spec") or {}).get("template") or {}))
            template.pop("$patch", None)
            ((template.get("metadata") or {}).get("labels") or {}).pop("controller-revision-hash", None)
            found.append((int(r.get("revision") or 0), template, _created(r)))
        current = (thing.get("status") or {}).get("updateRevision") or (thing.get("status") or {}).get("currentRevision")
        today = next((int(r.get("revision") or 0) for r in owned if r["metadata"]["name"] == current), 0)
    return thing, today, sorted(found, key=lambda v: v[0], reverse=True)


def at(found, when):
    """The version that ran at `when`: the newest one first run before it."""
    return next((v for v in found if v[2] and v[2] < when), None)


def ready(cluster, kind, thing, template):
    """'' once the part runs `template` everywhere, else what it waits for."""
    namespace, name = thing["metadata"]["namespace"], thing["metadata"]["name"]
    if kind == "Deployment":
        return runs(cluster, thing, template)
    now = cluster.get("statefulset", name, "-n", namespace)
    status, want = now.get("status") or {}, int(now["spec"].get("replicas", 1))
    if _images(now["spec"]["template"]) != _images(template):
        return "something changed it again"
    if int(status.get("observedGeneration") or 0) < int(now["metadata"].get("generation") or 0):
        return "the cluster hasn't taken it up yet"
    if want and status.get("currentRevision") != status.get("updateRevision"):
        return f"{status.get('updatedReplicas') or 0} of {want} on the older version"
    if int(status.get("readyReplicas") or 0) < want:
        return f"{status.get('readyReplicas') or 0} of {want} ready"
    return ""


def back_all(cluster, opts, clock=time.monotonic, sleep=time.sleep):
    app = application(cluster, opts["app"])
    when, words = cutoff(app, opts)
    say(f"{opts['app']}: every part back to {words}" + (" (Argo CD leaves it alone already)" if held(app) else ""))
    plan, kept = [], []
    for kind, namespace, name in parts(cluster, app):
        thing, today, found = versions(cluster, kind, namespace, name)
        chosen = at(found, when)
        now = _images(thing["spec"]["template"])
        if chosen is None:
            kept.append(f"{kind} {name}: the cluster has no version from before then; it stays as it is")
        elif chosen[0] == today or _images(chosen[1]) == now and not differs(chosen[1], thing["spec"]["template"]):
            kept.append(f"{kind} {name}: unchanged since then ({', '.join(map(short, now))})")
        elif any(DATABASE.search(i.split("@", 1)[0].split(":", 1)[0]) for i in now + _images(chosen[1])):
            kept.append(f"{kind} {name}: a database ({', '.join(map(short, now))}); its program is never put back, since its data may already be "
                        f"newer than {', '.join(map(short, _images(chosen[1])))} can read")
        else:
            plan.append((kind, namespace, name, thing, chosen))
    for line in kept:
        print(f"   {line}")
    for kind, namespace, name, thing, chosen in plan:
        print(f"   {kind} {name}: {', '.join(map(short, _images(thing['spec']['template'])))} -> version {chosen[0]}, "
              f"{', '.join(map(short, _images(chosen[1])))} (first ran {chosen[2]})")
    if not plan:
        say("nothing to put back: no part ran another program or other settings then")
        return OK
    if busy(app):
        say(f"{busy(app)}: it would be stopped first")
    for kind, namespace, name, thing, chosen in plan:
        config = settings(chosen[1])
        gone = lost(cluster, namespace, config or {}, thing["spec"]["template"])
        if gone:
            raise Stop(f"{kind} {name}: that version doesn't carry all of its settings: {', '.join(gone[:10])} would be deleted. Nothing was changed",
                       FAILED)
    if not opts["apply"]:
        say("nothing was changed: run it again with --apply")
        return OK
    hold(cluster, app, clock, sleep)
    say("Argo CD leaves the app alone now, its automatic sync off")
    for kind, namespace, name, thing, chosen in plan:
        for each, data in (settings(chosen[1]) or {}).items():
            cluster.patch("configmap", each, namespace, [{"op": "add", "path": "/data", "value": data}])
        cluster.patch(kind.lower(), name, namespace, [{"op": "test", "path": "/metadata/uid", "value": thing["metadata"]["uid"]},
                                                      {"op": "replace", "path": "/spec/template", "value": chosen[1]}])
    end, waiting = clock() + WAIT, {}
    while clock() < end:
        waiting = {name: why for kind, namespace, name, thing, chosen in plan if (why := ready(cluster, kind, thing, chosen[1]))}
        if not waiting:
            say(f"done: {len(plan)} part(s) run their earlier version. No update reaches {opts['app']} until you hand it back, once the repair "
                f"is in the repository: bromigos lab rollback {opts['app']} --resume --apply")
            return OK
        sleep(3)
    say(f"not done: after {WAIT // 60} minutes, " + "; ".join(f"{n}: {w}" for n, w in waiting.items())
        + ". Argo CD still leaves the app alone: hand it back with --resume --apply, or go back further with --sync")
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
    since, auto = _now(), _notes(app).get(AUTO) in ("unset", "true")
    cluster.patch("applications.argoproj.io", app["metadata"]["name"], app["metadata"]["namespace"], release(app))
    missing = handed_back(cluster, app, since, auto)
    if missing:
        say(f"not done: after {RELEASE_WAIT // 60} minutes {opts['app']} isn't back to normal: {missing}. Until it is, no update reaches it. "
            f"Run this again, or look at it in Argo CD")
        return FAILED
    say("done: Argo CD looks after it again, its automatic sync as it was, and has compared it with the repository")
    return OK


def options(argv):
    opts, args = {"app": "", "to": 0, "resume": False, "apply": False, "deployment": "", "kubeconfig": "", "all": False, "sync": None, "before": ""}, list(argv)
    while args:
        a = args.pop(0)
        if a in ("--apply", "--resume", "--all"):
            opts[a[2:]] = True
        elif a == "--to" and args and re.fullmatch(r"[1-9][0-9]{0,8}", args[0]):
            opts["to"] = int(args.pop(0))
        elif a == "--sync" and args and re.fullmatch(r"[0-9]{1,9}", args[0]):
            opts["sync"] = int(args.pop(0))
        elif a == "--before" and args and _TIME.fullmatch(args[0]):
            opts["before"] = args.pop(0)
        elif a in ("--deployment", "--kubeconfig") and args:
            opts[a[2:]] = args.pop(0)
        elif not a.startswith("-") and not opts["app"] and _NAME.fullmatch(a):
            opts["app"] = a
        else:
            raise Stop(f"unknown option {a[:40]}: {USAGE}", BAD)
    if not opts["app"] or (opts["resume"] and (opts["to"] or opts["all"])) or (opts["deployment"] and not _NAME.fullmatch(opts["deployment"])):
        raise Stop(USAGE, BAD)
    given = opts["sync"] is not None
    if (given or opts["before"]) and not opts["all"] or (given and opts["before"]) or (opts["all"] and (opts["to"] or opts["deployment"])):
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
        return (resume if opts["resume"] else back_all if opts["all"] else back)(cluster, opts)
    except Stop as stop:
        print(f"bromigos lab rollback: {stop.words}", file=sys.stderr)
        return stop.code
