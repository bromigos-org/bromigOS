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
        if kind == "applications.argoproj.io" and args and args[0] != "-A":
            if not R.held(self.app):                                          # Argo CD compares an app it looks after
                self.app.setdefault("status", {})["reconciledAt"] = "9999-12-31T00:00:00Z"
            return copy.deepcopy(self.app)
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


def sts_template(image):
    return {"metadata": {"labels": {"app": "runner"}}, "spec": {"containers": [{"name": "runner", "image": image}]}}


class Forge:
    """The app `forge` (your own Git server): a Deployment `forgejo` (versions 1-2), a StatefulSet `runner`
    (revisions 1-2), a Deployment `forgejo-postgres` (versions 1-2) and Argo CD's syncs 7 and 8 (the newest at Dec 30)."""

    def __init__(self, history=True, starts=True, ends_after=2, compares=True):
        self.log, self.starts, self.ticks, self.ends_after, self.compares = [], starts, 0, ends_after, compares
        self.app = {"metadata": {"name": "forge", "namespace": "argocd"}, "status": {"resources": [
            {"kind": "Deployment", "name": "forgejo", "namespace": "ns"}, {"kind": "StatefulSet", "name": "runner", "namespace": "ns"},
            {"kind": "Deployment", "name": "forgejo-postgres", "namespace": "ns"}, {"kind": "Service", "name": "forgejo", "namespace": "ns"}],
            "history": [{"id": 7, "deployedAt": "2026-12-20T00:00:00Z", "revision": "a"}, {"id": 8, "deployedAt": "2026-12-30T00:00:00Z", "revision": "b"}]
            if history else []}}
        self.deployments = {
            "forgejo": self.deployment("forgejo", "u1", template("forgejo:11.0.1")),
            "forgejo-postgres": self.deployment("forgejo-postgres", "u3", template("postgres:17.2"))}
        self.sets = [Cluster.replica_set(1, template("forgejo:11.0.0")), Cluster.replica_set(2, template("forgejo:11.0.1"))]
        self.sets[0]["metadata"]["creationTimestamp"], self.sets[1]["metadata"]["creationTimestamp"] = "2026-12-10T00:00:00Z", "2026-12-30T00:00:05Z"
        pg = [Cluster.replica_set(1, template("postgres:16.6")), Cluster.replica_set(2, template("postgres:17.2"))]
        for r, t in zip(pg, ("2026-12-10T00:00:00Z", "2026-12-30T00:00:05Z")):
            r["metadata"]["creationTimestamp"], r["metadata"]["ownerReferences"] = t, [{"uid": "u3"}]
        self.sets += pg
        self.sts = {"metadata": {"name": "runner", "namespace": "ns", "uid": "u2", "generation": 1}, "spec": {"replicas": 2, "template": sts_template("runner:6.1")},
                    "status": {"observedGeneration": 1, "currentRevision": "runner-r2", "updateRevision": "runner-r2", "readyReplicas": 2, "updatedReplicas": 2}}
        self.revisions = [
            {"metadata": {"name": f"runner-r{n}", "creationTimestamp": t, "ownerReferences": [{"uid": "u2"}]}, "revision": n,
             "data": {"spec": {"template": {**sts_template(image), "$patch": "replace"}}}}
            for n, image, t in ((1, "runner:6.0", "2026-12-10T00:00:00Z"), (2, "runner:6.1", "2026-12-30T00:00:05Z"))]
        self.config = {"data": {"list": "x"}}

    @staticmethod
    def deployment(name, uid, version):
        return {"metadata": {"name": name, "namespace": "ns", "uid": uid, "generation": 1, "annotations": {R.REVISION: "2"}},
                "spec": {"replicas": 1, "template": copy.deepcopy(version)},
                "status": {"observedGeneration": 1, "replicas": 1, "updatedReplicas": 1, "readyReplicas": 1}}

    def get(self, kind, *args):
        self.log.append(("get", kind) + args[:1])
        if kind == "applications.argoproj.io" and args and args[0] != "-A":
            self.ticks += 1
            state = self.app.get("status", {}).get("operationState")
            if state is not None and self.ticks >= self.ends_after:     # the attempt under way ends
                state.update(phase="Failed", finishedAt="2026-12-31T00:00:00Z")
            elif state is not None and self.ends_after > 10**6:         # one that keeps going: its record changes
                state["message"] = f"syncing, step {self.ticks}"
            if self.compares and not R.held(self.app):
                self.app["status"]["reconciledAt"] = "9999-12-31T00:00:00Z"
            return copy.deepcopy(self.app)
        return copy.deepcopy({"applications.argoproj.io": {"items": [self.app]}, "deployment": self.deployments.get(args[0] if args else "", {}),
                              "replicasets": {"items": self.sets}, "statefulset": self.sts, "controllerrevisions": {"items": self.revisions},
                              "configmap": self.config}[kind])

    def patch(self, kind, name, namespace, operations):
        self.log.append(("patch", kind, name, namespace))
        target = {"applications.argoproj.io": self.app, "configmap": self.config, "statefulset": self.sts}.get(kind) or self.deployments[name]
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
        if kind in ("deployment", "statefulset"):
            target["metadata"]["generation"] += 1
            target["status"]["observedGeneration"] = target["metadata"]["generation"]
            if kind == "statefulset":
                target["status"]["currentRevision"] = target["status"]["updateRevision"] = "runner-r1"
            if not self.starts:
                target["status"]["readyReplicas"] = 0

    @property
    def patches(self):
        return [entry[1:] for entry in self.log if entry[0] == "patch"]


def ask_all(cluster, *argv):
    out, err, clock = io.StringIO(), io.StringIO(), iter(range(0, 10**7))           # a second a look
    was, R.back_all.__defaults__ = R.back_all.__defaults__, (lambda: next(clock), lambda s: None)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = R.main(list(argv), cluster=cluster)
    finally:
        R.back_all.__defaults__ = was
    return code, out.getvalue() + err.getvalue()


class EveryPart(unittest.TestCase):
    """`--all`: your own Git server's app back with it down: only the cluster is read, nothing is fetched."""

    def test_without_apply_it_says_what_it_would_put_back_and_changes_nothing(self):
        forge = Forge()
        code, said = ask_all(forge, "forge", "--all")
        self.assertEqual(code, R.OK, said)
        self.assertEqual(forge.patches, [])
        self.assertIn("Deployment forgejo: forgejo:11.0.1 -> version 1, forgejo:11.0.0", said)
        self.assertIn("StatefulSet runner: runner:6.1 -> version 1, runner:6.0", said)
        self.assertIn("forgejo-postgres: a database (postgres:17.2); its program is never put back", said)
        self.assertIn("before Argo CD first synced its newest commit (2026-12-30T00:00:00Z, sync 8)", said)
        self.assertIn("run it again with --apply", said)

    def test_with_apply_argo_leaves_it_alone_and_every_part_but_the_database_goes_back(self):
        forge = Forge()
        code, said = ask_all(forge, "forge", "--all", "--apply")
        self.assertEqual(code, R.OK, said)
        self.assertEqual(forge.patches[0][:2], ("applications.argoproj.io", "forge"))
        self.assertEqual(forge.app["metadata"]["annotations"][R.SKIP], "true")
        self.assertEqual(R._images(forge.deployments["forgejo"]["spec"]["template"]), ["forgejo:11.0.0"])
        self.assertEqual(R._images(forge.sts["spec"]["template"]), ["runner:6.0"])
        self.assertNotIn("$patch", forge.sts["spec"]["template"])
        self.assertEqual(R._images(forge.deployments["forgejo-postgres"]["spec"]["template"]), ["postgres:17.2"], "a database stays")
        self.assertNotIn(("deployment", "forgejo-postgres", "ns"), forge.patches)
        self.assertIn("done: 2 part(s) run their earlier version", said)
        self.assertIn("bromigos lab rollback forge --resume --apply", said)

    def test_it_reads_only_the_cluster(self):
        forge = Forge()
        ask_all(forge, "forge", "--all", "--apply")
        self.assertTrue({entry[1] for entry in forge.log} <= {"applications.argoproj.io", "deployment", "replicasets", "statefulset",
                                                              "controllerrevisions", "configmap"})

    def test_back_to_how_it_was_after_an_earlier_sync_or_before_a_time(self):
        code, said = ask_all(Forge(), "forge", "--all", "--sync", "7")
        self.assertEqual(code, R.OK, said)
        self.assertIn("how it was after sync 7", said)
        code, said = ask_all(Forge(), "forge", "--all", "--before", "2026-12-25T00:00:00Z")
        self.assertIn("what ran before 2026-12-25T00:00:00Z", said)
        self.assertIn("-> version 1", said)
        code, said = ask_all(Forge(), "forge", "--all", "--before", "2026-12-01T00:00:00Z")
        self.assertIn("no version from before then; it stays as it is", said)

    def test_syncs_of_a_commit_already_in_place_do_not_count(self):
        forge = Forge()
        forge.app["status"]["history"] += [{"id": 9, "deployedAt": "2026-12-31T00:00:00Z", "revision": "b"},
                                           {"id": 10, "deployedAt": "2026-12-31T01:00:00Z", "revision": "b"}]
        code, said = ask_all(forge, "forge", "--all")
        self.assertIn("first synced its newest commit (2026-12-30T00:00:00Z, sync 8)", said)
        self.assertIn("Deployment forgejo: forgejo:11.0.1 -> version 1", said)
        self.assertEqual(ask_all(forge, "forge", "--all", "--sync", "9")[0], R.BAD)
        self.assertIn("how it was after sync 7", ask_all(forge, "forge", "--all", "--sync", "7")[1])

    def test_sync_zero_is_a_sync(self):
        forge = Forge()
        forge.app["status"]["history"][0]["id"] = 0
        code, said = ask_all(forge, "forge", "--all", "--sync", "0")
        self.assertEqual(code, R.OK, said)
        self.assertIn("how it was after sync 0", said)

    def test_only_one_commit_on_record_asks_for_a_time(self):
        forge = Forge()
        for h in forge.app["status"]["history"]:
            h["revision"] = "b"
        code, said = ask_all(forge, "forge", "--all")
        self.assertEqual(code, R.MISSING)
        self.assertIn("--before", said)

    def test_the_newest_sync_or_an_unknown_one_is_refused(self):
        self.assertEqual(ask_all(Forge(), "forge", "--all", "--sync", "8")[0], R.BAD)
        self.assertEqual(ask_all(Forge(), "forge", "--all", "--sync", "3")[0], R.BAD)

    def test_a_sync_counts_from_when_it_began(self):
        forge = Forge()
        forge.app["status"]["history"][-1].update(deployStartedAt="2026-12-30T00:00:00Z", deployedAt="2026-12-30T00:00:09Z")
        code, said = ask_all(forge, "forge", "--all")
        self.assertIn("Deployment forgejo: forgejo:11.0.1 -> version 1, forgejo:11.0.0", said)
        self.assertIn("(2026-12-30T00:00:00Z, sync 8)", said)

    def test_a_sync_argo_cd_queued_or_runs_is_stopped_before_anything_changes(self):
        forge = Forge()
        forge.app["operation"] = {"sync": {"revision": "b"}, "retry": {"limit": 5}}
        forge.app["status"]["operationState"] = {"phase": "Running"}
        code, said = ask_all(forge, "forge", "--all")
        self.assertIn("a sync Argo CD has queued or is retrying: it would be stopped first", said)
        self.assertEqual(forge.patches, [])
        code, said = ask_all(forge, "forge", "--all", "--apply")
        self.assertEqual(code, R.OK, said)
        self.assertNotIn("operation", forge.app)
        app_patches = [i for i, p in enumerate(forge.patches) if p[0] == "applications.argoproj.io"]
        first_workload = next(i for i, p in enumerate(forge.patches) if p[0] in ("deployment", "statefulset"))
        self.assertLess(max(app_patches), first_workload, "the sync is stopped before any workload changes")
        self.assertIn("it is stopped", said)

    def test_a_sync_that_does_not_end_stops_it_before_anything_changes(self):
        forge = Forge(ends_after=10**9)
        forge.app["status"]["operationState"] = {"phase": "Running"}
        code, said = ask_all(forge, "forge", "--all", "--apply")
        self.assertEqual(code, R.FAILED, said)
        self.assertEqual(forge.app["metadata"]["annotations"][R.SKIP], "true")
        self.assertFalse([p for p in forge.patches if p[0] in ("deployment", "statefulset")])
        self.assertIn("didn't end within", said)

    def test_a_retry_waiting_for_its_time_is_noted_as_ended(self):
        forge = Forge(ends_after=10**6)
        forge.app["status"]["operationState"] = {"phase": "Running", "finishedAt": "2026-12-30T00:01:00Z", "retryCount": 2}
        code, said = ask_all(forge, "forge", "--all", "--apply")
        self.assertEqual(code, R.OK, said)
        self.assertEqual(forge.app["status"]["operationState"]["phase"], "Failed")
        self.assertIn("leave the app alone", forge.app["status"]["operationState"]["message"])

    def test_a_running_record_nobody_writes_any_more_is_noted_as_ended(self):
        forge = Forge(ends_after=10**6)
        forge.app["status"]["operationState"] = {"phase": "Running"}
        code, said = ask_all(forge, "forge", "--all", "--apply")
        self.assertEqual(code, R.OK, said)
        self.assertEqual(forge.app["status"]["operationState"]["phase"], "Failed")

    def test_the_hold_switches_automatic_sync_off_and_resume_puts_it_back(self):
        for policy, after in (({"prune": True, "selfHeal": True}, {"prune": True, "selfHeal": True}),
                              ({"prune": True, "enabled": True}, {"prune": True, "enabled": True})):
            with self.subTest(policy=policy):
                forge = Forge()
                forge.app["spec"] = {"syncPolicy": {"automated": dict(policy)}}
                code, said = ask_all(forge, "forge", "--all", "--apply")
                self.assertEqual(code, R.OK, said)
                self.assertIs(forge.app["spec"]["syncPolicy"]["automated"]["enabled"], False)
                hold = next(p for p in forge.patches if p[0] == "applications.argoproj.io")
                self.assertEqual(forge.patches.index(hold), 0, "skip-reconcile and the switch in one patch, before anything")
                code, said = ask_all(forge, "forge", "--resume", "--apply")
                self.assertEqual(code, R.OK, said)
                self.assertEqual(forge.app["spec"]["syncPolicy"]["automated"], after)
                self.assertEqual(forge.app["metadata"]["annotations"], {})

    def test_an_app_without_automatic_sync_keeps_it_off(self):
        forge = Forge()
        forge.app["spec"] = {"syncPolicy": {"automated": {"enabled": False}}}
        ask_all(forge, "forge", "--all", "--apply")
        self.assertNotIn(R.AUTO, forge.app["metadata"]["annotations"])
        ask_all(forge, "forge", "--resume", "--apply")
        self.assertEqual(forge.app["spec"]["syncPolicy"]["automated"], {"enabled": False})

    def test_resume_is_done_only_once_argo_cd_looks_after_it_again(self):
        forge = Forge(compares=False)
        forge.app["spec"] = {"syncPolicy": {"automated": {"prune": True}}}
        ask_all(forge, "forge", "--all", "--apply")
        wait, R.RELEASE_WAIT = R.RELEASE_WAIT, 0
        try:
            code, said = ask_all(forge, "forge", "--resume", "--apply")
        finally:
            R.RELEASE_WAIT = wait
        self.assertEqual(code, R.FAILED, said)
        self.assertIn("isn't back to normal: Argo CD hasn't compared it with the repository since", said)
        forge.compares = True
        code, said = ask_all(forge, "forge", "--resume", "--apply")
        self.assertIn("nothing to do", said, "the notes are off already: it was handed back")

    def test_no_sync_on_record_asks_for_a_time(self):
        code, said = ask_all(Forge(history=False), "forge", "--all")
        self.assertEqual(code, R.MISSING)
        self.assertIn("--before", said)

    def test_a_part_that_does_not_start_is_said_and_argo_stays_off(self):
        forge = Forge(starts=False)
        code, said = ask_all(forge, "forge", "--all", "--apply")
        self.assertEqual(code, R.FAILED)
        self.assertIn("not done", said)
        self.assertEqual(forge.app["metadata"]["annotations"][R.SKIP], "true")

    def test_options_that_do_not_go_together_are_refused(self):
        for argv in (("forge", "--sync", "7"), ("forge", "--before", "2026-12-25T00:00:00Z"), ("forge", "--all", "--to", "2"),
                     ("forge", "--all", "--resume"), ("forge", "--all", "--sync", "7", "--before", "2026-12-25T00:00:00Z"),
                     ("forge", "--all", "--before", "yesterday")):
            with self.subTest(argv=argv):
                self.assertEqual(ask_all(Forge(), *argv)[0], R.BAD)
