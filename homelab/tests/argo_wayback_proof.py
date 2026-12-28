#!/usr/bin/env python3
"""The way back without your own Git server, for real (not part of CI): `bromigos lab rollback APP --all`
and `bromigos lab argo-source github|back` against a throwaway cluster.

    python3 homelab/tests/argo_wayback_proof.py --homelab PATH [--keep]

In Docker on this machine alone: a k3s with Argo CD as the lab repository's ansible/roles/argocd installs
it (chart version and values read from that role), a Forgejo that stands in for your own Git server, and a
second Forgejo that stands in for GitHub's copy. The apps are of the lab's own shape (automated, prune,
selfHeal, a root app that makes the others): `forgejo-bromigos` (a Deployment, a StatefulSet and a
database Deployment) and `tiny` (one Deployment). Each passes two syncs, then the own server is stopped
and the commands are run as you would run them, through bromigos-lab. Each check is one line; it exits 1
at any surprise. Every password is made here and dies with it. Some 10 minutes; needs Docker, helm,
kubectl, git, PyYAML and 5 GB of memory. The throwaway cluster has the shape of the lab repository's own
proof of Argo CD's move (helm/forgejo/tests/argo_proof.py), on its own network so both can run.
"""
import argparse
import base64
import json
import os
import secrets
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import yaml

ap = argparse.ArgumentParser()
ap.add_argument("--homelab", required=True, help="a checkout of the lab repository, for Argo CD's chart and values")
ap.add_argument("--keep", action="store_true")
a = ap.parse_args()
HERE = Path(__file__).resolve().parent
LAB = HERE.parent / "bin" / "bromigos-lab"
P = NET = os.environ.get("PROOF_NAME", "argo-wayback")
SUB = os.environ.get("PROOF_SUBNET", "192.168.218")
K3S, FORGE, COPY = f"{SUB}.2", f"{SUB}.3", f"{SUB}.4"
OWN, GH = f"http://{FORGE}:3000/bromigos-org/homelab.git", f"http://{COPY}:3000"
PW, T = secrets.token_hex(16), Path(tempfile.mkdtemp(prefix="argo-wayback-"))
KC, W = T / "kubeconfig", T / "w"
os.environ.update(HELM_CACHE_HOME=str(T / "hc"), HELM_CONFIG_HOME=str(T / "hf"), HELM_DATA_HOME=str(T / "hd"), KUBECONFIG=str(KC))
IMAGES = ["alpine:3.22", "python:3.13-alpine", "httpd:2.4-alpine", "postgres:16-alpine", "postgres:17-alpine"]
bad = []


def sh(*c, check=True, inp=None, env=None):
    r = subprocess.run(c, capture_output=True, text=True, input=inp, env=env)
    if check and r.returncode:
        raise SystemExit(f"{' '.join(c[:6])}: {r.stderr[-800:]}")
    return r.stdout


def expect(what, got, want=True):
    ok = got == want
    print(f"{'ok   ' if ok else 'WRONG'} {what}" + ("" if ok else f": {got!r}, expected {want!r}"), flush=True)
    if not ok:
        bad.append(what)


def kube(*c, check=True, inp=None):
    return sh("kubectl", "--request-timeout=20s", *c, check=check, inp=inp)


def until(what, fn, seconds=300):
    end, last = time.time() + seconds, None
    while time.time() < end:
        try:
            if fn():
                return True
        except Exception as error:  # noqa: BLE001 - a proof waits through anything
            last = error
        time.sleep(3)
    expect(what, f"not within {seconds} s ({last})", "in time")
    return False


def lab(*argv):
    """bromigos lab, as you'd run it: (exit status, what it said)."""
    r = subprocess.run([sys.executable, str(LAB), *argv, "--kubeconfig", str(KC)], capture_output=True, text=True,
                       env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    print("     $ bromigos lab " + " ".join(argv), flush=True)
    for line in (r.stdout + r.stderr).strip().splitlines():
        print(f"       {line[:220]}", flush=True)
    return r.returncode, r.stdout + r.stderr


def api(host, method, path, body=None):
    req = urllib.request.Request(f"http://{host}:3000/api/v1{path}", method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", "Authorization": "Basic " + base64.b64encode(f"forge-engine:{PW}".encode()).decode()})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.status


def git(*c):
    return sh("git", "-c", "user.name=proof", "-c", "user.email=proof@x.invalid", "-c", "init.defaultBranch=master", *c,
              env={**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}).strip()


def write(path, data):
    (W / path).parent.mkdir(parents=True, exist_ok=True)
    (W / path).write_text(data if isinstance(data, str) else yaml.safe_dump(data, sort_keys=False))


def push(words, *hosts):
    git("-C", str(W), "add", "-A")
    git("-C", str(W), "commit", "-q", "-m", words)
    for host in hosts:
        git("-C", str(W), "push", "-q", "-f", f"http://forge-engine:{PW}@{host}:3000/bromigos-org/homelab.git", "HEAD:refs/heads/master")
    return git("-C", str(W), "rev-parse", "HEAD")


def app(name, path, repo=OWN):
    return {"apiVersion": "argoproj.io/v1alpha1", "kind": "Application",
            "metadata": {"name": name, "namespace": "argocd", "finalizers": ["resources-finalizer.argocd.argoproj.io"]},
            "spec": {"project": "default", "source": {"repoURL": repo, "path": path, "targetRevision": "HEAD"},
                     "destination": {"server": "https://kubernetes.default.svc", "namespace": name},
                     "syncPolicy": {"automated": {"prune": True, "selfHeal": True}, "syncOptions": ["CreateNamespace=true"]}}}


def twice(chart):
    """An app that reads the lab repository twice, as a vendored chart's do: the chart at `chart`, its values from
    the same repository through a `ref` source."""
    made = app("multi", chart)
    made["spec"]["sources"] = [{"repoURL": OWN, "path": chart, "targetRevision": "HEAD", "helm": {"valueFiles": ["$values/values/multi.yaml"]}},
                               {"repoURL": OWN, "targetRevision": "HEAD", "ref": "values"}]
    del made["spec"]["source"]
    return made


def moved_twice(rev):
    """multi reads the copy, at one commit for both of its sources, and Argo CD sees it Synced and Healthy."""
    def check():
        x = get("multi")
        s = x.get("status") or {}
        at = {(y["repoURL"], y["targetRevision"]) for y in x["spec"]["sources"]}
        return (at == {(f"{GH}/bromigos-org/homelab", rev)} and (s.get("sync") or {}).get("status") == "Synced"
                and (s.get("health") or {}).get("status") == "Healthy" and not s.get("conditions"))
    return check


def workload(kind, name, image):
    spec = {"replicas": 1, "selector": {"matchLabels": {"app": name}},
            "template": {"metadata": {"labels": {"app": name}},
                         "spec": {"terminationGracePeriodSeconds": 1,
                                  "containers": [{"name": name, "image": image, "imagePullPolicy": "IfNotPresent", "command": ["sleep", "infinity"]}]}}}
    if kind == "StatefulSet":
        spec["serviceName"] = name
    return {"apiVersion": "apps/v1", "kind": kind, "metadata": {"name": name}, "spec": spec}


def charts(forgejo, runner, database, tiny):
    write("helm/forgejo/Chart.yaml", "apiVersion: v2\nname: forgejo\nversion: 0.1.0\n")
    write("helm/forgejo/templates/forgejo.yaml", workload("Deployment", "forgejo", forgejo))
    write("helm/forgejo/templates/runner.yaml", workload("StatefulSet", "runner", runner))
    write("helm/forgejo/templates/postgres.yaml", workload("Deployment", "forgejo-postgres", database))
    write("helm/tiny/Chart.yaml", "apiVersion: v2\nname: tiny\nversion: 0.1.0\n")
    write("helm/tiny/templates/web.yaml", workload("Deployment", "web", tiny))


def get(name):
    return json.loads(kube("-n", "argocd", "get", "application", name, "-o", "json"))


def refresh(*names):
    for n in names:
        kube("-n", "argocd", "annotate", "application", n, "argocd.argoproj.io/refresh=hard", "--overwrite", check=False)


def synced(rev, *names, repo=None):
    def check():
        for n in names:
            x = get(n)
            s = x.get("status") or {}
            if (s.get("sync") or {}).get("status") != "Synced" or (rev and (s.get("sync") or {}).get("revision") != rev):
                return False
            if (s.get("health") or {}).get("status") != "Healthy":
                return False
            if repo and x["spec"]["source"]["repoURL"] != repo:
                return False
        return True
    return check


def images(ns, kind, name):
    return [c["image"] for c in json.loads(kube("-n", ns, "get", kind, name, "-o", "json"))["spec"]["template"]["spec"]["containers"]]


def running(ns, kind, name, image):
    def check():
        x = json.loads(kube("-n", ns, "get", kind, name, "-o", "json"))
        s = x.get("status") or {}
        pods = json.loads(kube("-n", ns, "get", "pods", "-l", f"app={name}", "-o", "json"))["items"]
        return (x["spec"]["template"]["spec"]["containers"][0]["image"] == image and s.get("readyReplicas") == 1
                and all(p["spec"]["containers"][0]["image"] == image for p in pods) and len(pods) == 1)
    return check


def objects():
    """Every object of the apps' namespaces that could be pruned: {kind/ns/name: uid}."""
    out = {}
    for ns in ("forgejo-bromigos", "tiny", "multi"):
        for i in json.loads(kube("-n", ns, "get", "deploy,statefulset,service,configmap", "-o", "json"))["items"]:
            out[f"{i['kind']}/{ns}/{i['metadata']['name']}"] = i["metadata"]["uid"]
    return out


def why(when):
    """What the proof needs to see who changed the forge: the app's notes, operation and history, and the workloads."""
    x = get("forgejo-bromigos")
    s = x.get("status") or {}
    d = json.loads(kube("-n", "forgejo-bromigos", "get", "deployment", "forgejo", "-o", "json"))
    st = json.loads(kube("-n", "forgejo-bromigos", "get", "statefulset", "runner", "-o", "json"))
    print(f"     [{when}] notes={ {k: v for k, v in (x['metadata'].get('annotations') or {}).items() if 'kubectl' not in k} } "
          f"source={x['spec']['source']} sync={(s.get('sync') or {}).get('status')}/{((s.get('sync') or {}).get('revision') or '')[:8]} "
          f"op={(s.get('operationState') or {}).get('phase')}@{(s.get('operationState') or {}).get('startedAt')} "
          f"history={[(h.get('id'), (h.get('revision') or '')[:8], h.get('deployStartedAt')) for h in s.get('history') or []]} "
          f"deploy={d['spec']['template']['spec']['containers'][0]['image']} rev={d['metadata']['annotations'].get('deployment.kubernetes.io/revision')} "
          f"managers={[(m.get('manager'), m.get('operation'), m.get('time')) for m in d['metadata'].get('managedFields') or []]} "
          f"sts={st['spec']['template']['spec']['containers'][0]['image']}", flush=True)
    if (s.get("operationState") or {}).get("syncResult"):
        print(f"     [{when}] last op: {json.dumps((s.get('operationState') or {}).get('operation'))[:300]} finished={(s.get('operationState') or {}).get('finishedAt')}", flush=True)


def clean():
    for n in ("k3s", "forge", "copy"):
        subprocess.run(["docker", "rm", "-f", f"{P}-{n}"], capture_output=True)
    subprocess.run(["docker", "network", "rm", NET], capture_output=True)


def forgejo(name, ip):
    sh("docker", "run", "-d", "--name", f"{P}-{name}", "--network", NET, "--ip", ip, "--memory", "1g", "-e", "FORGEJO__security__INSTALL_LOCK=true",
       "-e", "FORGEJO__database__DB_TYPE=sqlite3", "-e", "FORGEJO__service__DISABLE_REGISTRATION=true", "codeberg.org/forgejo/forgejo:15.0.13-rootless")


def main():
    clean()
    sh("docker", "network", "create", "--subnet", f"{SUB}.0/24", NET)
    forgejo("forge", FORGE)
    forgejo("copy", COPY)
    sh("docker", "run", "-d", "--name", f"{P}-k3s", "--privileged", "--network", NET, "--ip", K3S, "--memory", "5g", "--tmpfs", "/run", "--tmpfs", "/var/run",
       "rancher/k3s:v1.32.4-k3s1", "server", "--disable=traefik,metrics-server,servicelb", f"--tls-san={K3S}", "--write-kubeconfig-mode=644")
    for host, name in ((FORGE, "forge"), (COPY, "copy")):
        until(f"the {name} answers", lambda h=host: urllib.request.urlopen(f"http://{h}:3000/api/healthz", timeout=2).status == 200)
        sh("docker", "exec", f"{P}-{name}", "forgejo", "admin", "user", "create", "--admin", "--username", "forge-engine", "--password", PW,
           "--email", "e@x.invalid", "--must-change-password=false")
        api(host, "POST", "/orgs", {"username": "bromigos-org", "visibility": "public"})
        api(host, "POST", "/orgs/bromigos-org/repos", {"name": "homelab", "default_branch": "master", "private": False})
    until("k3s wrote its config", lambda: "server:" in sh("docker", "exec", f"{P}-k3s", "cat", "/etc/rancher/k3s/k3s.yaml"))
    KC.write_text(sh("docker", "exec", f"{P}-k3s", "cat", "/etc/rancher/k3s/k3s.yaml").replace("127.0.0.1", K3S))
    KC.chmod(0o600)
    until("the node is ready", lambda: " Ready" in kube("get", "nodes"))
    for image in IMAGES:                                                     # Docker Hub's limit on pulls
        sh("sh", "-c", f"docker save {image} | docker exec -i {P}-k3s ctr -n k8s.io images import -")
    task = next(t for t in yaml.safe_load((Path(a.homelab) / "ansible/roles/argocd/tasks/main.yml").read_text()) if "kubernetes.core.helm" in t)["kubernetes.core.helm"]
    (T / "v.yaml").write_text(yaml.safe_dump(task["values"] if "values" in task else task["release_values"]))
    print(f"     Argo CD chart {task['chart_version']}, the role's own values", flush=True)
    sh("helm", "install", "argocd", "argo-cd", "--repo", "https://argoproj.github.io/argo-helm", "--version", str(task["chart_version"]),
       "-n", "argocd", "--create-namespace", "-f", str(T / "v.yaml"), "--wait", "--timeout", "10m")

    W.mkdir()
    git("init", "-q", str(W))
    write("apps/root.yaml", app("homelab-apps", "apps"))
    write("apps/forgejo-bromigos.yaml", app("forgejo-bromigos", "helm/forgejo"))
    write("apps/tiny.yaml", app("tiny", "helm/tiny"))
    write("apps/multi.yaml", twice("charts/multi"))
    write("charts/multi/Chart.yaml", "apiVersion: v2\nname: multi\nversion: 0.1.0\n")
    multi = workload("Deployment", "web", "alpine:3.22")
    multi["metadata"]["annotations"] = {"word": "WORD"}               # from the values the second source gives
    write("charts/multi/templates/web.yaml", yaml.safe_dump(multi).replace("WORD", "{{ .Values.word }}"))
    write("values/multi.yaml", "word: one\n")
    charts("alpine:3.22", "alpine:3.22", "postgres:16-alpine", "alpine:3.22")
    first = push("the start", FORGE, COPY)
    kube("apply", "-f", str(W / "apps/root.yaml"))
    until("every app runs from your own Git server", synced(first, "homelab-apps", "forgejo-bromigos", "tiny"), 600)
    until("multi too", lambda: (get("multi").get("status") or {}).get("sync", {}).get("status") == "Synced", 300)
    # The chart moves into vendor/, rendering the same: Argo CD compares multi Synced at the newer commit and never
    # syncs it, so its newest history still names charts/multi, which the newer commit no longer has.
    (W / "vendor/charts").mkdir(parents=True)
    (W / "charts/multi").rename(W / "vendor/charts/multi")
    write("apps/multi.yaml", twice("vendor/charts/multi"))
    charts("python:3.13-alpine", "httpd:2.4-alpine", "postgres:17-alpine", "alpine:3.22")
    second = push("a newer forge", FORGE, COPY)
    refresh("forgejo-bromigos")
    until("the newer forge runs", synced(second, "forgejo-bromigos"), 300)
    refresh("homelab-apps")
    until("multi compares Synced with its chart in vendor/", lambda: get("multi")["spec"]["sources"][0]["path"] == "vendor/charts/multi"
          and get("multi")["status"]["sync"].get("status") == "Synced" and get("multi")["status"]["sync"].get("revision") in (second, None), 300)
    expect("and its newest history still names the old place", [x.get("path") for x in get("multi")["status"]["history"][-1]["sources"]][0], "charts/multi")
    until("its pods too", lambda: running("forgejo-bromigos", "deployment", "forgejo", "python:3.13-alpine")()
          and running("forgejo-bromigos", "statefulset", "runner", "httpd:2.4-alpine")(), 240)
    began = objects()
    print(f"     {len(began)} objects watched", flush=True)

    # 1. Your own Git server is down, and its newest version is the broken one.
    sh("docker", "stop", "-t", "1", f"{P}-forge")
    refresh("homelab-apps", "forgejo-bromigos", "tiny")
    time.sleep(15)
    # Argo CD retries a sync it began, also on an app it was told to leave alone: one of each app's is under way, of
    # master, which it can't resolve while the server is down (a commit's manifests it may still have cached).
    for n in ("forgejo-bromigos", "homelab-apps"):
        kube("-n", "argocd", "patch", "application", n, "--type=merge", "-p", json.dumps({"operation": {
            "initiatedBy": {"username": "proof"}, "sync": {"revision": "master", "prune": True}, "retry": {"limit": 5, "backoff": {"duration": "20s", "factor": 1}}}}))
    time.sleep(10)
    code, said = lab("rollback", "forgejo-bromigos", "--all")
    expect("rollback --all, dry: it could be done", code, 0)
    expect("rollback --all, dry: it names the sync Argo CD retries", "it would be stopped first" in said, True)
    expect("rollback --all, dry: it names the database and leaves it", "forgejo-postgres: a database" in said, True)
    expect("rollback --all, dry: nothing changed", images("forgejo-bromigos", "deployment", "forgejo"), ["python:3.13-alpine"])
    code, said = lab("rollback", "forgejo-bromigos", "--all", "--apply")
    expect("rollback --all --apply, with the server down: done", code, 0)
    expect("the sync Argo CD retried is gone", "operation" in get("forgejo-bromigos"), False)
    expect("its automatic sync is off", get("forgejo-bromigos")["spec"]["syncPolicy"]["automated"].get("enabled"), False)
    expect("the server's Deployment runs its earlier version", until("the old pods gone", running("forgejo-bromigos", "deployment", "forgejo", "alpine:3.22"), 90), True)
    expect("its StatefulSet too", until("the old pod gone", running("forgejo-bromigos", "statefulset", "runner", "alpine:3.22"), 90), True)
    why("after rollback --all --apply")
    expect("the database's program stays", images("forgejo-bromigos", "deployment", "forgejo-postgres"), ["postgres:17-alpine"])
    expect("nothing is pruned or made anew", {k: (began[k], v) for k, v in objects().items() if began.get(k) != v}, {})

    # 2. Every app reads the copy meanwhile.
    lab("argo-source")
    code, said = lab("argo-source", "github", "--copy", GH)
    expect("argo-source github, dry: it could be done", code, 0)
    expect("argo-source github, dry: the root app's source unchanged", get("homelab-apps")["spec"]["source"]["repoURL"], OWN)
    code, said = lab("argo-source", "github", "--copy", GH, "--apply")
    expect("argo-source github --apply: done", code, 0)
    expect("the root app's retried sync is gone", "operation" in get("homelab-apps"), False)
    why("after argo-source github --apply")
    refresh("tiny")
    until("tiny reads the copy", synced(None, "tiny", repo=f"{GH}/bromigos-org/homelab"), 180)
    expect("at the commit it ran", get("tiny")["spec"]["source"]["targetRevision"], get("tiny")["status"]["sync"]["revision"])
    refresh("multi")
    until("multi, which reads the repository twice: one commit for both, the one with vendor/, Synced, no error", moved_twice(second), 180)
    expect("the root app is held", get("homelab-apps")["metadata"]["annotations"].get("argocd.argoproj.io/skip-reconcile"), "true")
    code, said = lab("argo-source")
    expect("the list, while the root app is held: exit 1", code, 1)
    expect("and it says so first", said.splitlines()[1].startswith("bromigos lab argo-source: the root app homelab-apps is not looked after"), True)

    # 3. Your own Git server answers again: nothing goes back by itself while you haven't said so.
    sh("docker", "start", f"{P}-forge")
    until("the server answers again", lambda: urllib.request.urlopen(f"http://{FORGE}:3000/api/healthz", timeout=2).status == 200)
    for n in range(4):
        refresh("homelab-apps", "forgejo-bromigos", "tiny")
        time.sleep(30)
        why(f"server back, {30 * (n + 1)} s")
    expect("with the server back, tiny still reads the copy", get("tiny")["spec"]["source"]["repoURL"], f"{GH}/bromigos-org/homelab")
    expect("and the earlier forge still runs", images("forgejo-bromigos", "deployment", "forgejo"), ["alpine:3.22"])
    expect("nothing is pruned or made anew", {k: (began[k], v) for k, v in objects().items() if began.get(k) != v}, {})

    # 4. Back: the sources, the root app, then the forge.
    code, said = lab("argo-source", "back", "--apply")
    expect("argo-source back --apply: done, once the root app is looked after and compared again", code, 0)
    expect("the list then: exit 0", lab("argo-source")[0], 0)
    refresh("homelab-apps", "tiny")
    until("every app reads your own Git server again, the root app too", synced(second, "homelab-apps", "tiny", repo=OWN), 300)
    code, said = lab("rollback", "forgejo-bromigos", "--resume", "--apply")
    expect("rollback --resume --apply: done", code, 0)
    refresh("forgejo-bromigos")
    until("Argo CD brings the forge to what the repository says", lambda: running("forgejo-bromigos", "deployment", "forgejo", "python:3.13-alpine")()
          and running("forgejo-bromigos", "statefulset", "runner", "httpd:2.4-alpine")(), 300)
    until("in the end multi reads your own Git server again", lambda: {y["repoURL"] for y in get("multi")["spec"]["sources"]} == {OWN}, 120)
    for n in ("homelab-apps", "forgejo-bromigos", "tiny", "multi"):
        expect(f"in the end, {n}'s automatic sync is as it was", get(n)["spec"]["syncPolicy"]["automated"], {"prune": True, "selfHeal": True})
    expect("in the end, nothing was pruned or made anew", {k: (began[k], v) for k, v in objects().items() if began.get(k) != v}, {})
    print("BAD" if bad else "PROOF OK", bad, flush=True)


try:
    main()
finally:
    if not a.keep:
        clean()
sys.exit(1 if bad else 0)
