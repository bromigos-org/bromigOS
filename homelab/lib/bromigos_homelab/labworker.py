"""`bromigos lab worker`: whether this computer takes the lab's work. The switch is yours: the
lab's cluster sends work to your workstation only while it is on.

It needs this computer to be a node of the lab's cluster already (`bromigos lab provision
add-node` joins one) and your own login to the cluster. It changes two things on this
computer's node, and nothing else:

  on       the label bromigos.org/lab-worker=on, and the node takes new work (uncordoned)
  off      the label bromigos.org/lab-worker=off, and the node takes no new work (it cordons
           the node, as `kubectl cordon` does). What already runs there goes on until it ends;
           --drain moves it to the lab's other nodes now (`kubectl drain`)
  toggle   on when it is off, off when it is on
  status   whether it is on, read from the cluster (the default)

Each change is read back from the cluster before it says so: what it prints is what the cluster
holds.

    bromigos lab worker [status|on|off|toggle] [--drain] [--node NAME] [--kubeconfig PATH] [--json]

  --drain             with off (or a toggle to off): also move what runs here to other nodes
  --node NAME         the node's name in the cluster (else this computer's hostname, which is
                      the name k3s gives a node)
  --kubeconfig PATH   the lab's kubeconfig (else $BROMIGOS_LAB_KUBECONFIG; else the one in your
                      checkout of the lab repository, ansible/kubeconfig.yml; else kubectl's own)
  --json              print the node's state as JSON

Exit status: 0 done, 1 the cluster refused or didn't take the change, 2 a bad option,
3 something it needs is missing (kubectl, the cluster, this computer as a node of it).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import socket
import sys

from . import labrollback, labvault

USAGE = "bromigos lab worker [status|on|off|toggle] [--drain] [--node NAME] [--kubeconfig PATH] [--json]"
OK, FAILED, BAD, MISSING = labvault.OK, labvault.FAILED, labvault.BAD, labvault.MISSING
Stop = labvault.Stop
LABEL = "bromigos.org/lab-worker"
VERBS = ("status", "on", "off", "toggle")
DRAIN_TIMEOUT = "300s"
_NAME = re.compile(r"^[a-z0-9]([a-z0-9.-]{0,251}[a-z0-9])?$")


def say(words):
    print(f"bromigos lab worker: {words}")


class Cluster(labrollback.Cluster):
    """kubectl with one kubeconfig (labrollback.Cluster), and the node verbs this needs."""

    def node(self, name):
        """The node, or None when the cluster has none of that name."""
        try:
            return self.get("node", name)
        except Stop as stop:
            if "NotFound" in stop.words or "not found" in stop.words:
                return None
            raise

    def merge(self, name, patch):
        self.run("patch", "node", name, "--type=merge", "-p", json.dumps(patch))

    def drain(self, name):
        self.run("drain", name, "--ignore-daemonsets", "--delete-emptydir-data", f"--timeout={DRAIN_TIMEOUT}")


def state(node):
    """What a person reads: is it on, and why it says so."""
    meta, spec = node.get("metadata") or {}, node.get("spec") or {}
    label = (meta.get("labels") or {}).get(LABEL, "")
    taking = not spec.get("unschedulable", False)
    return {"node": meta.get("name", ""), "on": taking and label != "off", "label": label or None, "takes_new_work": taking}


def line(s):
    if s["on"]:
        words = "on: the lab may send work to this computer"
        if s["label"] != "on":
            words += " (never switched with this command; `bromigos lab worker off` stops it)"
    elif s["takes_new_work"]:
        words = "off by its label, though the cluster still sends it work: `bromigos lab worker off` cordons it"
    else:
        words = "off: the lab sends no new work to this computer"
    return f"{s['node']} is {words}"


def options(argv):
    opts, args = {"verb": "", "drain": False, "node": "", "kubeconfig": "", "json": False}, list(argv)
    while args:
        a = args.pop(0)
        if a in ("--drain", "--json"):
            opts[a[2:]] = True
        elif a in ("--node", "--kubeconfig") and args:
            opts[a[2:]] = args.pop(0)
        elif a in VERBS and not opts["verb"]:
            opts["verb"] = a
        else:
            raise Stop(f"unknown option {a[:40]}: {USAGE}", BAD)
    opts["verb"] = opts["verb"] or "status"
    if opts["node"] and not _NAME.fullmatch(opts["node"]):
        raise Stop(f"{opts['node'][:60]} isn't a node's name: {USAGE}", BAD)
    if opts["drain"] and opts["verb"] in ("on", "status"):
        raise Stop(f"--drain goes with off or toggle: {USAGE}", BAD)
    return opts


def hostname():
    return socket.gethostname().split(".", 1)[0].lower()


def switch(cluster, opts):
    name = opts["node"] or hostname()
    node = cluster.node(name)
    if node is None:
        raise Stop(f"the lab's cluster has no node named {name}, so this computer doesn't take its work. Join it first "
                   "(bromigos lab provision add-node), or name the node with --node", MISSING)
    before = state(node)
    verb = opts["verb"]
    if verb == "toggle":
        verb = "off" if before["on"] else "on"
    if verb != "status":
        want = verb == "on"
        # nothing to do only when the cluster already holds both halves: the label, and whether it takes new work
        if before["takes_new_work"] == want and before["label"] == verb and not (opts["drain"] and not want):
            say(f"it was {verb} already: nothing to change")
        else:
            # a JSON merge patch (RFC 7386): null removes unschedulable, as `kubectl uncordon` leaves it
            cluster.merge(name, {"metadata": {"labels": {LABEL: verb}}, "spec": {"unschedulable": None if want else True}})
            if opts["drain"] and not want:
                say(f"moving what runs on {name} to the lab's other nodes (at most {DRAIN_TIMEOUT})")
                cluster.drain(name)
        node = cluster.node(name)
        if node is None or state(node)["on"] != want:
            raise Stop(f"the cluster didn't take it: {name} still reads {'off' if want else 'on'}", FAILED)
    after = state(node)
    if opts["json"]:
        print(json.dumps(after, indent=1))
    else:
        say(line(after))
        if verb == "off" and not opts["drain"]:
            say("what already runs there goes on until it ends; --drain moves it now")
    return OK


def main(argv, cluster=None, which=shutil.which, environ=None, home=labrollback.HOME):
    if argv[:1] in (["-h"], ["--help"], ["help"]) or "--help" in argv or "-h" in argv:
        print(__doc__.strip())
        return OK
    try:
        opts = options(argv)
        if cluster is None:
            if not which("kubectl"):
                raise Stop("this needs kubectl on this computer")
            path = labrollback.kubeconfig(opts["kubeconfig"], os.environ if environ is None else environ, home)
            cluster = Cluster(path)
        return switch(cluster, opts)
    except Stop as stop:
        print(f"bromigos lab worker: {stop.words}", file=sys.stderr)
        return stop.code
