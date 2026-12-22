"""`bromigos lab rollback` (labrollback.py) against a stand-in cluster that carries out the JSON
patches and the ReplicaSets' numbers as Kubernetes does. Nothing reaches a real cluster."""
import contextlib
import copy
import io
import json
import os
import tempfile
import unittest

from bromigos_homelab import labrollback as R
from bromigos_homelab.adapters import kube


def template(image, settings=None, **notes):
    if settings is not None:
        notes[R.CONFIG] = json.dumps({"queue": settings})
    return {"metadata": {"labels": {"app": "queue"}, "annotations": notes},
            "spec": {"containers": [{"name": "queue", "image": image}], "volumes": [{"name": "config", "configMap": {"name": "queue"}}]}}


class Cluster:
    """The app `queue`: one Deployment, its versions oldest first, its ConfigMap."""

    def __init__(self, *versions, starts=True, others=()):
        self.starts, self.log = starts, []
        self.app = {"metadata": {"name": "queue", "namespace": "argocd"}, "status": {"resources": [
            {"kind": "Deployment", "name": n, "namespace": "ns"} for n in ("queue", *others)]}}
        self.config = {"data": {"list": "today's", "new": "x"}}
        self.sets = [self.replica_set(n, t) for n, t in enumerate(versions, 1)]
        self.deployment = {"metadata": {"name": "queue", "namespace": "ns", "uid": "u1", "generation": 1, "annotations": {R.REVISION: str(len(versions))}},
                           "spec": {"replicas": 1, "template": copy.deepcopy(versions[-1])}}
        self.settle()

    @staticmethod
    def replica_set(number, version):
        made = copy.deepcopy(version)
        made["metadata"]["labels"]["pod-template-hash"] = f"h{number}"
        return {"metadata": {"annotations": {R.REVISION: str(number)}, "creationTimestamp": f"2026-12-0{number}T00:00:00Z", "ownerReferences": [{"uid": "u1"}]},
                "spec": {"template": made}}

    def settle(self):
        self.deployment["status"] = {"observedGeneration": self.deployment["metadata"]["generation"], "replicas": 1, "updatedReplicas": 1,
                                     "readyReplicas": 1 if self.starts else 0}

    def get(self, kind, *args):
        self.log.append(("get", kind))
        other = {"metadata": {"annotations": {R.REVISION: "99"}, "ownerReferences": [{"uid": "u2"}]}, "spec": {"template": template("other:1")}}
        return copy.deepcopy({"applications.argoproj.io": {"items": [self.app]}, "deployment": self.deployment, "replicasets": {"items": [*self.sets, other]},
                              "configmap": self.config}[kind])

    def patch(self, kind, name, namespace, operations):
        self.log.append(("patch", kind, name, namespace))
        target = {"applications.argoproj.io": self.app, "configmap": self.config, "deployment": self.deployment}[kind]
        for op in operations:
            *path, last = [p.replace("~1", "/").replace("~0", "~") for p in op["path"].split("/")[1:]]
            at = target
            for part in path:
                at = at[part]
            if op["op"] == "test":
                assert at[last] == op["value"]
            elif op["op"] == "remove":
                del at[last]
            else:
                at[last] = copy.deepcopy(op["value"])
        if kind == "deployment":
            self.deployment["metadata"]["generation"] += 1
            self.settle()

    @property
    def patches(self):
        return [entry[1:] for entry in self.log if entry[0] == "patch"]


def ask(cluster, *argv):
    out, err, clock = io.StringIO(), io.StringIO(), iter(range(0, 10**6, 60))
    was, R.back.__defaults__ = R.back.__defaults__, (lambda: next(clock), lambda s: None)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = R.main(list(argv), cluster=cluster)
    finally:
        R.back.__defaults__ = was
    return code, out.getvalue() + err.getvalue()


OLD, NEW = template("ghcr.io/x/queue:sha-1@sha256:aa", {"list": "old"}), template("ghcr.io/x/queue:sha-2@sha256:bb", {"list": "today's", "new": "x"})


class Rollback(unittest.TestCase):
    def test_without_apply_it_only_says_what_it_would_do(self):
        c = Cluster(OLD, NEW)
        code, said = ask(c, "queue")
        self.assertEqual((code, c.patches), (R.OK, []))
        self.assertIn("queue:sha-1  first ran 2026-12-01T00:00:00Z  with its settings", said)
        self.assertIn("would go back to version 1, with its settings (queue)", said)
        self.assertNotIn("other:1", said, "another Deployment's versions are not this one's")

    def test_argo_cd_is_held_first_then_the_settings_then_the_program(self):
        c = Cluster(OLD, NEW)
        code, said = ask(c, "queue", "--apply")
        self.assertEqual(code, R.OK, said)
        self.assertEqual([kind for kind, *_ in c.patches], ["applications.argoproj.io", "configmap", "deployment"])
        self.assertEqual(c.app["metadata"]["annotations"][R.SKIP], "true")
        self.assertEqual(c.config["data"], {"list": "old"}, "whole: a file of the newer version goes")
        self.assertEqual(c.deployment["spec"]["template"], OLD, "as it was, without the ReplicaSet's own label")
        self.assertIn("--resume --apply", said)

    def test_put_back_once_the_next_step_must_be_named(self):
        c = Cluster(OLD, NEW)
        ask(c, "queue", "--apply")
        c.sets[0]["metadata"]["annotations"][R.REVISION] = c.deployment["metadata"]["annotations"][R.REVISION] = "3"      # as Kubernetes renumbers it
        done = len(c.patches)
        code, said = ask(c, "queue", "--apply")
        self.assertEqual((code, len(c.patches)), (R.BAD, done), "the one before is the broken one")
        self.assertIn("--to", said)
        self.assertEqual(ask(c, "queue", "--to", "2", "--apply")[0], R.OK)
        self.assertEqual(c.patches[done:], [("configmap", "queue", "ns"), ("deployment", "queue", "ns")], "held already")

    def test_a_restart_is_no_other_version(self):
        again = copy.deepcopy(NEW)
        again["metadata"]["annotations"]["restartedAt"] = "now"
        self.assertIn("would go back to version 1,", ask(Cluster(OLD, NEW, again), "queue")[1])

    def test_a_version_without_settings_says_so(self):
        c = Cluster(template("queue:1"), NEW)
        code, said = ask(c, "queue", "--apply")
        self.assertEqual((code, c.config["data"]["list"]), (R.OK, "today's"))
        self.assertIn("its settings aren't kept", said)

    def test_settings_that_cannot_be_read_change_nothing(self):
        for text in ("{", "[]", "{}", '{"another": {"a": "b"}}', '{"queue": {"a": 1}}'):
            with self.subTest(text):
                c = Cluster(template("queue:1", **{R.CONFIG: text}), NEW)
                self.assertEqual((ask(c, "queue", "--apply")[0], c.patches), (R.FAILED, []))

    def test_a_key_that_no_version_carries_would_be_lost_and_is_refused(self):
        c = Cluster(OLD, NEW)
        c.config["data"]["by hand"] = "x"
        for argv in ((), ("--apply",)):
            code, said = ask(c, "queue", *argv)
            self.assertEqual((code, c.patches), (R.FAILED, []))
            self.assertIn("queue/by hand would be deleted", said)
        for today in (template("queue:2"), template("queue:2", **{R.CONFIG: "{"})):
            c = Cluster(OLD, today)
            self.assertEqual((ask(c, "queue", "--apply")[0], c.patches), (R.FAILED, []), "nothing says that `new` is today's own")
            del c.config["data"]["new"]
            self.assertEqual(ask(c, "queue", "--apply")[0], R.OK)

    def test_a_version_that_does_not_start_is_said_and_stays_held(self):
        c = Cluster(OLD, NEW, starts=False)
        code, said = ask(c, "queue", "--apply")
        self.assertEqual(code, R.FAILED)
        self.assertIn("0 of 1 ready", said)
        self.assertTrue(R.held(c.app))

    def test_nothing_to_go_back_to(self):
        for c, more in ((Cluster(NEW), ()), (Cluster(OLD, NEW), ("--to", "2")), (Cluster(OLD, NEW), ("--to", "7"))):
            self.assertEqual((ask(c, "queue", *more, "--apply")[0], c.patches), (R.MISSING, []))

    def test_which_app_and_which_deployment(self):
        self.assertEqual(ask(Cluster(OLD, NEW), "other")[0], R.MISSING)
        c = Cluster(OLD, NEW, others=("web",))
        self.assertIn("queue, web", ask(c, "queue")[1])
        self.assertEqual(ask(c, "queue", "--deployment", "queue")[0], R.OK)

    def test_handing_it_back(self):
        c = Cluster(OLD, NEW)
        self.assertIn("nothing to do", ask(c, "queue", "--resume", "--apply")[1])
        ask(c, "queue", "--apply")
        done = len(c.patches)
        self.assertEqual((ask(c, "queue", "--resume")[0], len(c.patches)), (R.OK, done))
        self.assertEqual(ask(c, "queue", "--resume", "--apply")[0], R.OK)
        self.assertEqual(c.app["metadata"]["annotations"], {})
        self.assertEqual(c.patches[done:], [("applications.argoproj.io", "queue", "argocd")], "the app itself is Argo CD's to bring back")

    def test_bad_options(self):
        for argv in (["--apply"], ["queue", "--to"], ["queue", "--to", "x"], ["queue", "--to", "1", "--resume"], ["queue", "--force"], ["Queue"], ["queue", "two"]):
            c = Cluster(OLD, NEW)
            self.assertEqual((ask(c, *argv)[0], c.log), (R.BAD, []), argv)

    def test_the_kubeconfig(self):
        with tempfile.TemporaryDirectory() as home:
            self.assertEqual(R.kubeconfig("", {}, home), "", "kubectl's own")
            own = os.path.join(home, "github.com", R.managedrepos.ORG, "homelab", "ansible", "kubeconfig.yml")
            os.makedirs(os.path.dirname(own))
            for path in (own, os.path.join(home, "k")):
                open(path, "w").close()
            self.assertEqual(R.kubeconfig("", {}, home), own)
            self.assertEqual(R.kubeconfig("", {"BROMIGOS_LAB_KUBECONFIG": os.path.join(home, "k")}, home), os.path.join(home, "k"))
            with self.assertRaises(R.Stop):
                R.kubeconfig(os.path.join(home, "none"), {}, home)

    def test_the_doctor_names_a_held_app(self):
        found = kube.held_findings({"queue": "2026-12-25T00:00:00Z"})
        self.assertEqual([(f["id"], f["status"]) for f in found], [("argo.queue.held", "warn")])
        self.assertIn("since 2026-12-25", found[0]["detail"])
        self.assertIn("--resume --apply", found[0]["fix"])


if __name__ == "__main__":
    unittest.main()
