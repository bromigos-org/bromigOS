"""`bromigos lab argo-source`: where Argo CD reads your lab repository from, and the way back to
its copy on GitHub when your own Git server can't be used. It needs the cluster, your own login to
it and to the copy, and nothing from your own Git server.

    bromigos lab argo-source [--kubeconfig PATH]
    bromigos lab argo-source github [--copy URL] [--apply] [--kubeconfig PATH]
    bromigos lab argo-source back [--apply] [--kubeconfig PATH]

  (alone)    each app's source, the commit it last ran, and how Argo CD sees it; first, and with exit
             status 1, when the root app is held or its automatic sync is off
  github     the way back: every app that reads your lab repository from your own Git server reads
             the copy instead, at the very commit it last ran, so nothing in the lab changes. In
             order, with --apply:
               1. the root app (the one that makes the other apps) is held as `bromigos lab
                  rollback` holds an app: Argo CD leaves it alone and its automatic sync is off,
                  so it can't put the old sources back, also not once your server answers again;
                  a sync of it Argo CD had queued or is running is stopped;
               2. each app's queued or running sync is stopped too (it may name your own Git server
                  or a branch, not the commit the app is pinned to), then
                  its source is noted on the app (bromigos.org/source-was) and set to the copy of
                  the same repository at that commit.
             An app whose commit the copy doesn't have yet, or whose Argo CD project doesn't allow
             the copy, is named and left as it is. The root app's own source stays.
  back       your own Git server is there again: every app noted in step 2 gets its source back as
             it was, then the root app is handed back to Argo CD. Done only once the root app is
             looked after again: not held, its automatic sync on, and compared by Argo CD since
             (exit status 1 when that isn't so within three minutes; nothing you land reaches the lab
             until it is, though Argo CD may show it Synced)
  --copy URL where the copy lives (else https://github.com): the same owner and repository name there
  --apply    do it (else only what it would do, changing nothing)
  --kubeconfig PATH   the lab's kubeconfig (else $BROMIGOS_LAB_KUBECONFIG; else the one in your
                      checkout of the lab repository, ansible/kubeconfig.yml; else kubectl's own)

Nothing is deleted, and no app's sync policy changes: an app pinned to the commit it already ran
has nothing new to sync, so nothing is pruned. Whether the copy has a commit is asked of the copy
itself with git and your own sign-in to it; when it can't be asked, every app is left as it is.

Exit status: 0 done (or, without --apply, it could be done), 1 the cluster refused, 2 a bad option,
3 something it needs is missing.
"""
from __future__ import annotations

import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

from . import labrollback

OK, FAILED, BAD, MISSING = labrollback.OK, labrollback.FAILED, labrollback.BAD, labrollback.MISSING
Stop = labrollback.Stop
SKIP, SINCE = labrollback.SKIP, labrollback.SINCE
WAS = "bromigos.org/source-was"
COPY = "https://github.com"
USAGE = "bromigos lab argo-source [github [--copy URL] | back] [--apply] [--kubeconfig PATH]"
_REPO = re.compile(r"^(https?://[^/\s]+(?:/[^/\s]+)*?)/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")
_BASE = re.compile(r"^https?://[A-Za-z0-9.-]+(:[0-9]{1,5})?(/[A-Za-z0-9_.~-]+)*$")
_SHA = re.compile(r"^[0-9a-f]{40}$")


def say(words):
    print(f"bromigos lab argo-source: {words}")


def _notes(thing):
    return (thing.get("metadata") or {}).get("annotations") or {}


def sources(app):
    """[(index or None, source)] of an app: one `source`, or each of `sources`."""
    spec = app.get("spec") or {}
    if isinstance(spec.get("sources"), list):
        return [(n, s) for n, s in enumerate(spec["sources"]) if isinstance(s, dict)]
    return [(None, spec.get("source") or {})]


def ran(app, index):
    """The commit an app's source last ran, or ''. Argo CD's history of syncs first: with your own Git server
    down, Argo CD can't compare and its sync status may no longer say a commit."""
    status = app.get("status") or {}
    history = sorted((h for h in status.get("history") or [] if isinstance(h, dict)), key=lambda h: int(h.get("id") or 0))
    for record in (history[-1] if history else {}, status.get("sync") or {}):
        many, one = record.get("revisions"), record.get("revision")
        found = (many[index] if index is not None and isinstance(many, list) and index < len(many) else one)
        if isinstance(found, str) and _SHA.fullmatch(found):
            return found
    return ""


def split(url):
    """(where, owner/name) of a git URL, or ('', '')."""
    m = _REPO.match(url or "")
    return (m.group(1), f"{m.group(2)}/{m.group(3)}") if m else ("", "")


def is_git(source):
    return bool(source.get("repoURL")) and not source.get("chart") and bool(split(source["repoURL"])[1])


def root(apps):
    """The app that makes the other apps (it owns Application objects), or None."""
    owners = [a for a in apps if any(r.get("kind") == "Application" for r in (a.get("status") or {}).get("resources") or [])]
    return owners[0] if len(owners) == 1 else None


def has_commit(url, sha, run=subprocess.run):
    """Does the repository at `url` have `sha`? Fetched from it alone (no files), with your own git sign-in; None when it can't be asked."""
    with tempfile.TemporaryDirectory(prefix="argo-source-") as tmp:
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
        try:
            run(["git", "init", "-q", "--bare", tmp], capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL, env=env)
            p = run(["git", "--git-dir", tmp, "fetch", "-q", "--depth=1", "--filter=blob:none", "--no-tags", url, sha],
                    capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL, env=env)
        except (OSError, subprocess.TimeoutExpired):
            return None
    if p.returncode == 0:
        return True
    err = (p.stderr or "").lower()
    return False if ("not our ref" in err or "couldn't find remote ref" in err or "no such remote ref" in err
                     or "upload-pack: not our ref" in err or "unadvertised object" in err) else None


def allowed(projects, app, url):
    """Does the app's Argo CD project allow `url` as a source? As Argo CD reads sourceRepos: a `!` pattern that matches denies, else any match allows."""
    project = projects.get((app.get("spec") or {}).get("project") or "default")
    patterns = ((project or {}).get("spec") or {}).get("sourceRepos") or []
    bare = lambda text: text.rstrip("/").removesuffix(".git")
    if any(p.startswith("!") and fnmatch.fnmatchcase(bare(url), bare(p[1:])) for p in patterns):
        return False
    return any(not p.startswith("!") and fnmatch.fnmatchcase(bare(url), bare(p)) for p in patterns)


def _path(name):
    return "/metadata/annotations/" + name.replace("~", "~0").replace("/", "~1")


def _source_path(index):
    return "/spec/source" if index is None else f"/spec/sources/{index}"


def annotate(cluster, app, operations):
    """Patch an app; its notes here follow, so a second patch never starts the notes afresh over the first one's."""
    meta = app["metadata"]
    if "annotations" not in meta:
        operations = [{"op": "add", "path": "/metadata/annotations", "value": {}}, *operations]
    cluster.patch("applications.argoproj.io", meta["name"], meta["namespace"], operations)
    notes = meta.setdefault("annotations", {})
    for op in operations:
        if op["path"].startswith("/metadata/annotations/"):
            key = op["path"][len("/metadata/annotations/"):].replace("~1", "/").replace("~0", "~")
            if op["op"] == "remove":
                notes.pop(key, None)
            else:
                notes[key] = op["value"]


def listing(cluster):
    apps = sorted(cluster.get("applications.argoproj.io", "-A").get("items", []), key=lambda a: a["metadata"]["name"])
    if not apps:
        raise Stop("Argo CD has no apps in this cluster")
    return apps


def seen(app):
    """How Argo CD sees an app: its sync state, and the first thing it says is wrong."""
    status = app.get("status") or {}
    words = ((status.get("sync") or {}).get("status") or "Unknown")
    trouble = next((c.get("message", "") for c in status.get("conditions") or [] if "Error" in (c.get("type") or "")), "")
    return words + (f", {trouble[:120]}" if trouble else "")


def status(cluster, opts):
    apps = listing(cluster)
    top = root(apps)
    stuck = labrollback.normal(top, True) if top is not None else []
    if stuck:
        say(f"the root app {top['metadata']['name']} is not looked after: {'; '.join(stuck)}. Nothing you land reaches the lab until it is: "
            f"bromigos lab argo-source back --apply")
    for app in apps:
        for index, source in sources(app):
            if is_git(source):
                print(f"   {app['metadata']['name']}: {source['repoURL']} at {source.get('targetRevision') or 'HEAD'}, ran "
                      f"{(ran(app, index) or 'unknown')[:12]}; {seen(app)}" + ("  (on the way back)" if WAS in _notes(app) else ""))
    if top is not None:
        say(f"the root app is {top['metadata']['name']}" + (" (Argo CD leaves it alone)" if labrollback.held(top) else ""))
    return FAILED if stuck else OK


def to_copy(cluster, opts, asks=has_commit):
    apps = listing(cluster)
    top = root(apps)
    if top is None:
        raise Stop("no single app makes the other apps, so there is no root app to hold: nothing was changed")
    projects = {p["metadata"]["name"]: p for p in cluster.get("appprojects.argoproj.io", "-A").get("items", [])}
    copy, plan, kept, asked = opts["copy"].rstrip("/"), [], [], {}
    for app in apps:
        name = app["metadata"]["name"]
        if app is top:
            continue
        if WAS in _notes(app):
            kept.append(f"{name}: on the way back already")
            continue
        changes = []
        for index, source in sources(app):
            where, path = split(source["repoURL"]) if is_git(source) else ("", "")
            if not path or where == copy:
                continue
            url, sha = f"{copy}/{path}", ran(app, index)
            why = ("Argo CD doesn't say which commit it ran" if not sha else
                   f"its Argo CD project doesn't allow {url}" if not allowed(projects, app, url) else "")
            if not why:
                if (url, sha) not in asked:
                    asked[(url, sha)] = asks(url, sha)
                found = asked[(url, sha)]
                why = "" if found else (f"the copy doesn't have {sha[:12]} yet" if found is False else f"the copy couldn't be asked whether it has {sha[:12]}")
            if why:
                kept.append(f"{name}: {why}; it stays as it is")
                changes = None
                break
            changes.append((index, source, url, sha))
        if changes:
            plan.append((app, changes))
    for line in kept:
        print(f"   {line}")
    for app, changes in plan:
        for index, source, url, sha in changes:
            print(f"   {app['metadata']['name']}: {source['repoURL']} -> {url} at {sha[:12]} (the commit it last ran)"
                  + (f"; {labrollback.busy(app)}: it would be stopped" if labrollback.busy(app) else ""))
    if not plan:
        say("nothing to move: no app reads your lab repository from your own Git server, or the copy can't take them")
        return OK
    say(f"it would hold the root app {top['metadata']['name']} first" + (f" ({labrollback.busy(top)}: it would be stopped)" if labrollback.busy(top) else "")
        + f", then move {len(plan)} app(s)")
    if not opts["apply"]:
        say("nothing was changed: run it again with --apply")
        return OK
    labrollback.hold(cluster, top, words=say)
    say(f"Argo CD leaves the root app {top['metadata']['name']} alone now")
    for app, changes in plan:
        if labrollback.busy(app):
            app = {**labrollback.stop(cluster, app, words=say), "metadata": app["metadata"]}
        was = {str(index): {"repoURL": source["repoURL"], "targetRevision": source.get("targetRevision", "")} for index, source, _, _ in changes}
        operations = [{"op": "add", "path": _path(WAS), "value": json.dumps(was, sort_keys=True)}]
        for index, source, url, sha in changes:
            operations += [{"op": "test", "path": _source_path(index) + "/repoURL", "value": source["repoURL"]},
                           {"op": "replace", "path": _source_path(index) + "/repoURL", "value": url},
                           {"op": "add", "path": _source_path(index) + "/targetRevision", "value": sha}]
        annotate(cluster, app, operations)
    say(f"done: {len(plan)} app(s) read the copy at the commit they last ran (`bromigos lab argo-source` shows how Argo CD sees them). "
        f"Once your own Git server is there again: bromigos lab argo-source back --apply")
    return OK


def back(cluster, opts):
    apps = listing(cluster)
    top = root(apps)
    noted = []
    for app in apps:
        if WAS not in _notes(app):
            continue
        try:
            was = json.loads(_notes(app)[WAS])
            assert isinstance(was, dict) and all(isinstance(s, dict) and s.get("repoURL") for s in was.values())
        except (ValueError, AssertionError):
            raise Stop(f"{app['metadata']['name']}: its note {WAS} can't be read, so nothing was changed", FAILED) from None
        noted.append((app, was))
        for key, source in sorted(was.items()):
            print(f"   {app['metadata']['name']}: back to {source['repoURL']} at {source.get('targetRevision') or 'HEAD'}")
    hand_back = top is not None and bool(labrollback.normal(top, True) or labrollback.AUTO in _notes(top))
    if hand_back:
        say(f"then the root app {top['metadata']['name']} is handed back to Argo CD")
    if not noted and not hand_back:
        say("nothing to put back: no app is on the way back")
        return OK
    if not opts["apply"]:
        say("nothing was changed: run it again with --apply")
        return OK
    for app, was in noted:
        operations = []
        for key, source in sorted(was.items()):
            index = None if key == "None" else int(key)
            operations.append({"op": "replace", "path": _source_path(index) + "/repoURL", "value": source["repoURL"]})
            operations.append({"op": "add", "path": _source_path(index) + "/targetRevision", "value": source.get("targetRevision") or "HEAD"})
        operations.append({"op": "remove", "path": _path(WAS)})
        annotate(cluster, app, operations)
    if top is not None:
        since = labrollback._now()
        if hand_back:
            operations = labrollback.release(top)
            automated = ((top.get("spec") or {}).get("syncPolicy") or {}).get("automated")
            if labrollback.AUTO not in _notes(top) and isinstance(automated, dict) and automated.get("enabled") is False:
                operations.append({"op": "replace", "path": "/spec/syncPolicy/automated/enabled", "value": True})   # switched off by hand
            cluster.patch("applications.argoproj.io", top["metadata"]["name"], top["metadata"]["namespace"], operations)
        missing = labrollback.handed_back(cluster, top, since, True)
        if missing:
            say(f"not done: after {labrollback.RELEASE_WAIT // 60} minutes the root app {top['metadata']['name']} isn't back to normal: {missing}. "
                f"Until it is, nothing you land reaches the lab, though Argo CD may show it Synced. Run this again, or look at it in Argo CD")
            return FAILED
    say(f"done: {len(noted)} app(s) read your own Git server again"
        + (f", and Argo CD looks after the root app again, its automatic sync on, and has compared it" if top is not None else ""))
    return OK


def options(argv):
    opts, args = {"verb": "", "apply": False, "kubeconfig": "", "copy": COPY}, list(argv)
    while args:
        a = args.pop(0)
        if a == "--apply":
            opts["apply"] = True
        elif a == "--kubeconfig" and args:
            opts["kubeconfig"] = args.pop(0)
        elif a == "--copy" and args and _BASE.fullmatch(args[0].rstrip("/")):
            opts["copy"] = args.pop(0).rstrip("/")
        elif a in ("github", "back") and not opts["verb"]:
            opts["verb"] = a
        else:
            raise Stop(f"unknown option {a[:40]}: {USAGE}", BAD)
    if (opts["apply"] and not opts["verb"]) or (opts["copy"] != COPY and opts["verb"] != "github"):
        raise Stop(USAGE, BAD)
    return opts


def main(argv, cluster=None, which=shutil.which, environ=None, home=labrollback.HOME):
    if argv and (argv[0] in ("-h", "--help", "help") or "--help" in argv or "-h" in argv):
        print(__doc__.strip())
        return OK
    try:
        opts = options(argv)
        if cluster is None:
            if not which("kubectl"):
                raise Stop("this needs kubectl on this computer")
            path = labrollback.kubeconfig(opts["kubeconfig"], os.environ if environ is None else environ, home)
            say(f"with your own login to the cluster ({path or 'kubectl' + chr(39) + 's own kubeconfig'})")
            cluster = labrollback.Cluster(path)
        return {"": status, "github": to_copy, "back": back}[opts["verb"]](cluster, opts)
    except Stop as stop:
        print(f"bromigos lab argo-source: {stop.words}", file=sys.stderr)
        return stop.code
