"""`bromigos lab argo-source` (labargosource.py) against a stand-in cluster that carries out the JSON
patches. GitHub is asked through a stand-in too. Nothing reaches a real cluster or GitHub."""
import contextlib
import copy
import io
import json
import os
import subprocess
import tempfile
import time
import unittest

from bromigos_homelab import labargosource as S

FORGE = "https://forge.lab.example/bromigos-org/homelab.git"
GITHUB = "https://github.com/bromigos-org/homelab"
SHA, SHA2, NEW = "a" * 40, "b" * 40, "c" * 40


def app(name, source=None, sources=None, revision=SHA, revisions=None, owns_apps=False, synced=True):
    spec = {"sources": sources} if sources is not None else {"source": source}
    sync = {"revisions": revisions} if revisions is not None else {"revision": revision}
    if synced:                                       # Argo CD compared it with these very sources: Synced
        sync.update(status="Synced", comparedTo=copy.deepcopy({"sources": sources} if sources is not None else {"source": source}))
    resources = [{"kind": "Application", "name": "x"}] if owns_apps else [{"kind": "Deployment", "name": name}]
    return {"metadata": {"name": name, "namespace": "argocd"}, "spec": spec,
            "status": {"sync": sync, "resources": resources}}


def web(down=False):
    """An app of the live shape: a chart vendored into the lab repository, its values from the same repository."""
    present = [{"repoURL": FORGE, "path": "vendor/charts/web", "targetRevision": "HEAD", "helm": {"valueFiles": ["$values/helm/web/values.yaml"]}},
               {"repoURL": FORGE, "targetRevision": "HEAD", "ref": "values"}]
    before = [{"repoURL": "https://charts.example.org", "chart": "web", "targetRevision": "1.17.0", "helm": {"valueFiles": ["$values/helm/web/values.yaml"]}},
              {"repoURL": FORGE, "targetRevision": "HEAD", "ref": "values"}]
    made = app("web", sources=present, revisions=[NEW, NEW])
    made["status"]["history"] = [{"id": 28, "revisions": ["1.17.0", SHA], "sources": before, "source": {"repoURL": ""}}]
    if down:                                         # your own Git server down: Argo CD can't compare
        made["status"]["sync"] = {"status": "Unknown"}
    return made


class Cluster:
    def __init__(self, *apps, repos=("https://github.com/bromigos-org/*", FORGE, "https://prometheus-community.github.io/helm-charts"), compares=True):
        self.apps, self.log, self.compares = [copy.deepcopy(a) for a in apps], [], compares
        self.projects = [{"metadata": {"name": "default"}, "spec": {"sourceRepos": list(repos)}}]

    def get(self, kind, *args):
        self.log.append(("get", kind))
        if kind.startswith("applications") and args and args[0] != "-A":
            found = self.named(args[0])
            if self.compares and not S.labrollback.held(found):            # Argo CD compares an app it looks after
                found["status"]["reconciledAt"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            return copy.deepcopy(found)
        return copy.deepcopy({"items": self.apps if kind.startswith("applications") else self.projects})

    def patch(self, kind, name, namespace, operations):
        self.log.append(("patch", kind, name))
        target = next(a for a in self.apps if a["metadata"]["name"] == name)
        for op in operations:
            *path, last = [p.replace("~1", "/").replace("~0", "~") for p in op["path"].split("/")[1:]]
            at = target
            for part in path:
                at = at[int(part)] if isinstance(at, list) else at[part]
            if op["op"] == "test":
                assert at[last] == op["value"], (at[last], op["value"])
            elif op["op"] == "remove":
                del at[last]
            else:
                at[last] = copy.deepcopy(op["value"])

    def named(self, name):
        return next(a for a in self.apps if a["metadata"]["name"] == name)

    @property
    def patches(self):
        return [e[1:] for e in self.log if e[0] == "patch"]


def lab(**kwargs):
    root = app("homelab-apps", {"repoURL": FORGE, "path": "argocd/apps", "targetRevision": "HEAD"}, owns_apps=True)
    root["spec"]["syncPolicy"] = {"automated": {"prune": True, "selfHeal": True}}
    return Cluster(
        root,
        app("queue", {"repoURL": FORGE, "path": "helm/queue", "targetRevision": "HEAD"}, revision=SHA2),
        app("monitoring", sources=[{"repoURL": "https://prometheus-community.github.io/helm-charts", "chart": "kps", "targetRevision": "1.2.2"},
                                   {"repoURL": FORGE, "targetRevision": "HEAD", "ref": "values"}], revisions=["1.2.2", SHA]),
        app("already", {"repoURL": GITHUB, "path": "helm/already", "targetRevision": "HEAD"}), **kwargs)


def ask(cluster, *argv, has=lambda url, sha, paths=(): True):
    out, was, quiet = io.StringIO(), S.to_copy.__defaults__, S.labrollback.QUIET
    S.to_copy.__defaults__, S.labrollback.QUIET = (has,), 0          # the stand-in queues nothing behind a hold
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = S.main(list(argv), cluster=cluster)
    finally:
        S.to_copy.__defaults__, S.labrollback.QUIET = was, quiet
    return code, out.getvalue()


class ArgoSource(unittest.TestCase):
    def test_alone_it_lists_each_source_and_changes_nothing(self):
        cluster = lab()
        code, said = ask(cluster)
        self.assertEqual(code, S.OK, said)
        self.assertEqual(cluster.patches, [])
        self.assertIn(f"queue: {FORGE}, ran {SHA2[:12]} (Argo CD's comparison of it, Synced); Synced", said)
        self.assertIn(f"already: {GITHUB}, ran", said)
        self.assertIn("the root app is homelab-apps", said)

    def test_github_without_apply_says_what_it_would_do(self):
        cluster = lab()
        code, said = ask(cluster, "github")
        self.assertEqual(code, S.OK, said)
        self.assertEqual(cluster.patches, [])
        self.assertIn(f"queue: 1 source(s) {FORGE} -> {GITHUB} at {SHA2[:12]} (Argo CD's comparison of it, Synced)", said)
        self.assertIn("hold the root app homelab-apps first, then move 2 app(s)", said)
        self.assertIn("run it again with --apply", said)

    def test_github_with_apply_holds_the_root_first_and_pins_each_app_to_the_commit_it_ran(self):
        cluster = lab()
        code, said = ask(cluster, "github", "--apply")
        self.assertEqual(code, S.OK, said)
        self.assertEqual(cluster.patches[0], ("applications.argoproj.io", "homelab-apps"))
        root = cluster.named("homelab-apps")
        self.assertEqual(root["metadata"]["annotations"][S.SKIP], "true", "the hold survives the later patches")
        self.assertEqual(root["spec"]["source"]["repoURL"], FORGE, "the root app's own source stays")
        queue = cluster.named("queue")
        self.assertEqual(queue["spec"]["source"]["repoURL"], GITHUB)
        self.assertEqual(queue["spec"]["source"]["targetRevision"], SHA2)
        self.assertEqual(json.loads(queue["metadata"]["annotations"][S.WAS]), {"None": {"repoURL": FORGE, "targetRevision": "HEAD"}})
        mon = cluster.named("monitoring")["spec"]["sources"]
        self.assertEqual(mon[0]["repoURL"], "https://prometheus-community.github.io/helm-charts", "a chart's source stays")
        self.assertEqual((mon[1]["repoURL"], mon[1]["targetRevision"], mon[1]["ref"]), (GITHUB, SHA, "values"))
        self.assertNotIn("annotations", cluster.named("already")["metadata"])
        self.assertIn("bromigos lab argo-source back --apply", said)

    def test_a_sync_of_the_root_app_that_argo_cd_queued_is_stopped_first(self):
        cluster = lab()
        cluster.named("homelab-apps")["operation"] = {"sync": {"revision": "HEAD"}}
        code, said = ask(cluster, "github")
        self.assertIn("a sync Argo CD has queued or is retrying: it would be stopped", said)
        code, said = ask(cluster, "github", "--apply")
        self.assertEqual(code, S.OK, said)
        self.assertNotIn("operation", cluster.named("homelab-apps"))
        self.assertEqual(cluster.patches[1], ("applications.argoproj.io", "homelab-apps"), "stopped before any app moves")

    def test_an_apps_own_queued_sync_is_stopped_before_it_moves_and_it_is_not_held(self):
        cluster = lab()
        cluster.named("queue")["operation"] = {"sync": {"revision": "master"}}
        code, said = ask(cluster, "github")
        self.assertIn("queue: 1 source(s) " + FORGE + " -> " + GITHUB + " at " + SHA2[:12] + " (Argo CD's comparison of it, Synced); a sync Argo CD has queued", said)
        code, said = ask(cluster, "github", "--apply")
        self.assertEqual(code, S.OK, said)
        queue = cluster.named("queue")
        self.assertNotIn("operation", queue)
        self.assertNotIn(S.SKIP, queue["metadata"]["annotations"])
        self.assertEqual(queue["spec"]["source"]["repoURL"], GITHUB)
        mine = [p for p in cluster.patches if p[1] == "queue"]
        self.assertEqual(len(mine), 2, "the stop, then the move")

    def test_the_root_app_is_held_with_its_automatic_sync_off_and_back_puts_it_back(self):
        cluster = lab()
        ask(cluster, "github", "--apply")
        self.assertIs(cluster.named("homelab-apps")["spec"]["syncPolicy"]["automated"]["enabled"], False)
        ask(cluster, "back", "--apply")
        self.assertEqual(cluster.named("homelab-apps")["spec"]["syncPolicy"], {"automated": {"prune": True, "selfHeal": True}})

    def test_while_the_root_app_is_held_the_list_says_so_first_and_fails(self):
        cluster = lab()
        ask(cluster, "github", "--apply")
        code, said = ask(cluster)
        self.assertEqual(code, S.FAILED)
        self.assertTrue(said.startswith("bromigos lab argo-source: the root app homelab-apps is not looked after: "
                                        "Argo CD is still told to leave it alone; its automatic sync is still off"), said)
        self.assertIn("bromigos lab argo-source back --apply", said.splitlines()[0])
        ask(cluster, "back", "--apply")
        self.assertEqual(ask(cluster)[0], S.OK)

    def test_back_fails_in_plain_words_when_argo_cd_does_not_compare_the_root_app_again(self):
        cluster = lab(compares=False)
        ask(cluster, "github", "--apply")
        wait, S.labrollback.RELEASE_WAIT = S.labrollback.RELEASE_WAIT, 0
        try:
            code, said = ask(cluster, "back", "--apply")
        finally:
            S.labrollback.RELEASE_WAIT = wait
        self.assertEqual(code, S.FAILED, said)
        self.assertIn("isn't back to normal: Argo CD hasn't compared it with the repository since", said)
        self.assertIn("nothing you land reaches the lab", said)

    def test_back_switches_on_an_automatic_sync_left_off_by_hand(self):
        cluster = lab()
        cluster.named("homelab-apps")["spec"]["syncPolicy"]["automated"]["enabled"] = False
        code, said = ask(cluster, "back", "--apply")
        self.assertEqual(code, S.OK, said)
        self.assertIs(cluster.named("homelab-apps")["spec"]["syncPolicy"]["automated"]["enabled"], True)

    def test_a_root_app_that_never_had_automatic_sync_says_so_and_does_not_fail(self):
        cluster = lab()
        del cluster.named("homelab-apps")["spec"]["syncPolicy"]
        code, said = ask(cluster)
        self.assertEqual(code, S.OK, said)
        self.assertIn("it has no automatic sync, so what you land reaches the lab when you sync it", said)
        ask(cluster, "github", "--apply")
        self.assertNotIn("syncPolicy", cluster.named("homelab-apps")["spec"], "nothing to switch off")
        code, said = ask(cluster, "back", "--apply")
        self.assertEqual(code, S.OK, said)
        self.assertIn("which has no automatic sync", said)
        self.assertNotIn("syncPolicy", cluster.named("homelab-apps")["spec"], "and none switched on")

    def test_nothing_else_of_an_app_changes(self):
        cluster = lab()
        ask(cluster, "github", "--apply")
        before = next(a for a in lab().apps if a["metadata"]["name"] == "queue")
        after = copy.deepcopy(cluster.named("queue"))
        after["spec"]["source"].update(repoURL=FORGE, targetRevision="HEAD")
        after["metadata"].pop("annotations")
        self.assertEqual(after, before)

    def test_another_copy(self):
        cluster, asked = lab(), []
        code, said = ask(cluster, "github", "--copy", "https://git.example.org/", "--apply", has=lambda url, sha, paths: asked.append(url) or True)
        self.assertEqual(code, S.OK, said)
        self.assertEqual(cluster.named("queue")["spec"]["source"]["repoURL"], FORGE, "the project doesn't allow that copy")
        self.assertIn("its Argo CD project doesn't allow https://git.example.org/bromigos-org/homelab", said)
        self.assertEqual(asked, [])
        cluster = lab()
        cluster.projects[0]["spec"]["sourceRepos"].append("https://git.example.org/*")
        code, said = ask(cluster, "github", "--copy", "https://git.example.org", "--apply", has=lambda url, sha, paths: asked.append(url) or True)
        self.assertEqual(cluster.named("queue")["spec"]["source"]["repoURL"], "https://git.example.org/bromigos-org/homelab")
        self.assertEqual(set(asked), {"https://git.example.org/bromigos-org/homelab"})

    def test_a_denied_copy_stays(self):
        cluster = lab()
        cluster.projects[0]["spec"]["sourceRepos"].append("!https://github.com/bromigos-org/homelab")
        code, said = ask(cluster, "github", "--apply")
        self.assertIn("nothing to move", said)
        self.assertEqual(cluster.patches, [])

    def test_an_app_whose_commit_the_copy_lacks_stays_and_is_named(self):
        cluster = lab()
        code, said = ask(cluster, "github", "--apply", has=lambda url, sha, paths: sha != SHA2)
        self.assertEqual(code, S.OK)
        self.assertIn(f"queue: the copy doesn't have {SHA2[:12]} yet; it stays as it is", said)
        self.assertEqual(cluster.named("queue")["spec"]["source"]["repoURL"], FORGE)
        code, said = ask(lab(), "github", has=lambda url, sha, paths: None)
        self.assertIn("couldn't be asked", said)
        self.assertIn("nothing to move", said)

    def test_back_puts_every_source_back_and_hands_the_root_back(self):
        cluster = lab()
        ask(cluster, "github", "--apply")
        code, said = ask(cluster, "back")
        self.assertEqual(code, S.OK, said)
        self.assertIn(f"queue: back to {FORGE} at HEAD", said)
        self.assertIn("run it again with --apply", said)
        code, said = ask(cluster, "back", "--apply")
        self.assertEqual(code, S.OK, said)
        for start, now in zip(lab().apps, cluster.apps):
            self.assertIn(now["metadata"].pop("annotations", None), (None, {}))
            now["status"].pop("reconciledAt", None)                         # Argo CD compared it again: that is all
            self.assertEqual(now, start)
        self.assertIn("Argo CD looks after the root app again", said)

    def test_github_twice_moves_nothing_more(self):
        cluster = lab()
        ask(cluster, "github", "--apply")
        n = len(cluster.patches)
        code, said = ask(cluster, "github", "--apply")
        self.assertEqual(code, S.OK)
        self.assertEqual(len(cluster.patches), n)
        self.assertIn("on the way back already", said)

    def test_without_a_single_root_app_nothing_is_changed(self):
        cluster = Cluster(app("queue", {"repoURL": FORGE, "path": "helm/queue"}))
        code, said = ask(cluster, "github", "--apply")
        self.assertEqual(code, S.MISSING)
        self.assertEqual(cluster.patches, [])

    def test_the_commit_it_ran_comes_from_argo_cds_history_when_the_server_is_down(self):
        down = app("queue", {"repoURL": FORGE, "path": "helm/queue"}, revision="", synced=False)
        down["status"]["sync"]["status"] = "Unknown"
        down["status"]["history"] = [{"id": 3, "revision": SHA, "source": {"repoURL": FORGE, "path": "helm/queue"}},
                                     {"id": 4, "revision": SHA2, "source": {"repoURL": FORGE, "path": "helm/queue"}}]
        self.assertEqual(S.ran(down, [None])[0], SHA2)
        self.assertEqual(S.ran(app("n", {}, revision="", synced=False), [None])[0], "")

    # ---- one commit per app (Argo CD refuses two commits of one repository in an app)

    def test_the_live_shape_a_chart_newly_vendored_one_commit_from_the_comparison(self):
        """The chart moved from a chart repository into the lab repository (vendor/charts/web) and the app,
        rendering the same, never synced since: its newest history names the old sources and an older commit,
        its sync status the new sources, one commit for both. The history must not win: at its commit
        vendor/charts/web isn't there."""
        cluster, asked = lab(), []
        cluster.apps.append(web())
        code, said = ask(cluster, "github", "--apply", has=lambda url, sha, paths: asked.append((sha, paths)) or True)
        self.assertEqual(code, S.OK, said)
        moved = cluster.named("web")["spec"]["sources"]
        self.assertEqual([(x["repoURL"], x["targetRevision"]) for x in moved], [(GITHUB, NEW), (GITHUB, NEW)])
        self.assertIn((NEW, ("helm/web/values.yaml", "vendor/charts/web")), asked)
        self.assertIn(f"web: 2 source(s) {FORGE} -> {GITHUB} at {NEW[:12]} (Argo CD's comparison of it, Synced)", said)

    def test_the_live_shape_with_the_server_down_takes_the_root_apps_commit(self):
        cluster = lab()
        cluster.apps.append(web(down=True))
        root = cluster.named("homelab-apps")
        root["status"]["sync"] = {"status": "Unknown"}
        root["status"]["history"] = [{"id": 9, "revision": NEW, "source": copy.deepcopy(root["spec"]["source"])}]
        code, said = ask(cluster, "github")
        self.assertIn(f"web: 2 source(s) {FORGE} -> {GITHUB} at {NEW[:12]} (the commit the root app last ran", said)

    def test_two_commits_inside_one_history_record_do_not_count(self):
        multi = web()
        multi["status"]["history"].append({"id": 30, "revisions": [SHA, SHA2], "sources": copy.deepcopy(multi["spec"]["sources"])})
        self.assertEqual(S.ran(multi, [0, 1]), (NEW, "Argo CD's comparison of it, Synced"))
        multi["status"]["history"][-1]["revisions"] = [SHA2, SHA2]
        self.assertEqual(S.ran(multi, [0, 1])[0], SHA2, "one commit for both: that record counts, and it is what last ran")

    def test_no_record_with_one_commit_and_the_server_down_leaves_it_and_writes_nothing(self):
        cluster = lab()
        cluster.apps.append(web(down=True))
        cluster.named("homelab-apps")["status"]["sync"] = {"status": "Unknown"}
        code, said = ask(cluster, "github", "--apply")
        self.assertIn("web: Argo CD names no one commit for all of its sources together; it stays as it is", said)
        self.assertEqual([p for p in cluster.patches if p[1] == "web"], [])

    def test_a_path_the_app_names_missing_at_the_commit_leaves_it(self):
        cluster = lab()
        cluster.apps.append(web())
        code, said = ask(cluster, "github", "--apply", has=lambda url, sha, paths: [p for p in paths if p.startswith("vendor/")] or True)
        self.assertIn(f"web: at {NEW[:12]} the copy lacks vendor/charts/web; it stays as it is", said)
        self.assertEqual([p for p in cluster.patches if p[1] == "web"], [])

    def test_outofsync_or_a_failed_sync_is_named_not_guessed(self):
        for change, words in (({"sync": {"status": "OutOfSync"}}, "Argo CD sees it OutOfSync"),
                              ({"operationState": {"phase": "Failed", "message": "one or more objects failed"}}, "its last sync failed")):
            with self.subTest(words=words):
                cluster = lab()
                cluster.named("queue")["status"].update(change)
                code, said = ask(cluster, "github", "--apply")
                self.assertIn(f"queue: {words}", said)
                self.assertEqual(cluster.named("queue")["spec"]["source"]["repoURL"], FORGE)
        cluster = lab()
        cluster.named("queue")["status"]["operationState"] = {"phase": "Failed", "message": S.labrollback.STOPPED}
        ask(cluster, "github", "--apply")
        self.assertEqual(cluster.named("queue")["spec"]["source"]["repoURL"], GITHUB, "a sync the hold stopped is no failed sync")

    def test_an_app_that_would_read_one_repository_at_two_commits_is_refused(self):
        cluster = lab()
        both = app("both", sources=[{"repoURL": FORGE, "path": "helm/both", "targetRevision": "HEAD"},
                                    {"repoURL": GITHUB, "targetRevision": "HEAD", "ref": "values"}], revisions=[SHA, SHA])
        cluster.apps.append(both)
        code, said = ask(cluster, "github", "--apply")
        self.assertIn("both: it would read one repository at two commits, which Argo CD refuses; it stays as it is", said)
        self.assertEqual([p for p in cluster.patches if p[1] == "both"], [])

    def test_the_paths_an_app_names(self):
        self.assertEqual(S.named_paths(web(), [0, 1]), ["helm/web/values.yaml", "vendor/charts/web"])
        own = app("o", {"repoURL": FORGE, "path": "helm/o/", "helm": {"valueFiles": ["values.yaml", "../shared/x.yaml", "https://x.org/v.yaml"]}})
        self.assertEqual(S.named_paths(own, [None]), ["helm/o", "helm/o/values.yaml", "helm/shared/x.yaml"])

    def test_a_note_that_cannot_be_read_changes_nothing(self):
        cluster = lab()
        cluster.named("queue")["metadata"]["annotations"] = {S.WAS: "{not json"}
        self.assertEqual(ask(cluster, "back", "--apply")[0], S.FAILED)
        self.assertEqual(cluster.patches, [])

    def test_bad_options_are_refused(self):
        for argv in (("--apply",), ("forge",), ("github", "back"), ("github", "--kubeconfig"), ("back", "--copy", "https://x.org"),
                     ("github", "--copy", "ftp://x"), ("github", "--copy", "https://x.org/a b")):
            with self.subTest(argv=argv):
                self.assertEqual(ask(lab(), *argv)[0], S.BAD)

    def test_help_says_you(self):
        code, said = ask(lab(), "--help")
        self.assertEqual(code, S.OK)
        self.assertIn("your own Git server", said)


class AskTheCopy(unittest.TestCase):
    def run_with(self, code, err=""):
        def run(argv, **k):
            return subprocess.CompletedProcess(argv, 0 if "init" in argv else code, "", err)
        return run

    def test_answers(self):
        self.assertTrue(S.has_commit("https://github.com/o/r", SHA, run=self.run_with(0)))
        self.assertFalse(S.has_commit("https://github.com/o/r", SHA, run=self.run_with(128, "fatal: remote error: upload-pack: not our ref " + SHA)))
        self.assertIsNone(S.has_commit("https://github.com/o/r", SHA, run=self.run_with(128, "fatal: unable to access: Could not resolve host")))

        def missing(*a, **k):
            raise OSError("no git")
        self.assertIsNone(S.has_commit("https://github.com/o/r", SHA, run=missing))

    def test_a_real_repository_without_the_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null", "PATH": os.environ.get("PATH", "")}
            sh = lambda *a: subprocess.run(a, cwd=tmp, env=env, capture_output=True, text=True, check=True).stdout.strip()
            sh("git", "init", "-q", "-b", "master")
            sh("git", "-c", "user.name=t", "-c", "user.email=t@x.invalid", "commit", "-q", "--allow-empty", "-m", "x")
            sha = sh("git", "rev-parse", "HEAD")
            sh("git", "config", "uploadpack.allowAnySHA1InWant", "true")
            self.assertTrue(S.has_commit(f"file://{tmp}", sha))
            self.assertFalse(S.has_commit(f"file://{tmp}", "d" * 40))
            os.makedirs(os.path.join(tmp, "vendor/charts/web"))
            with open(os.path.join(tmp, "vendor/charts/web/Chart.yaml"), "w") as f:
                f.write("name: web\n")
            sh("git", "add", "-A")
            sh("git", "-c", "user.name=t", "-c", "user.email=t@x.invalid", "commit", "-q", "-m", "vendored")
            sha = sh("git", "rev-parse", "HEAD")
            self.assertTrue(S.has_commit(f"file://{tmp}", sha, ("vendor/charts/web", "vendor/charts/web/Chart.yaml")))
            self.assertEqual(S.has_commit(f"file://{tmp}", sha, ("vendor/charts/web", "helm/web/values.yaml")), ["helm/web/values.yaml"])
