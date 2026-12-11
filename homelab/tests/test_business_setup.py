"""`bromigos business setup`: an owner's GitHub steps, guided, against a stand-in gh and Vault
that answer as the real ones do (and change only when the person "did" the step)."""
import io
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

from bromigos_homelab import guidedprovision as GP
from bromigos_homelab.business import cli, manifest as M, setup as S

FIX = Path(__file__).parent / "fixtures" / "business"
KEY = S.KEY_HEAD + "\nTEST-PRIVATE-KEY-BODY\n-----END RSA PRIVATE KEY-----\n"


class World:
    """GitHub and Vault as the command sees them."""

    def __init__(self, folder):
        self.folder = folder
        self.installs = {}
        self.admin = True
        self.vault = {}                 # path -> {"current_version", "updated_time"}
        self.puts = []
        self.repos = {}                 # "org/name" -> GitHub's repository answer

    def make_repo(self, full, private=True, repo_id=7001, owner_id=123, owner="example-org"):
        self.repos[full] = {"id": repo_id, "private": private, "default_branch": "main",
                            "owner": {"login": owner, "id": owner_id, "type": "Organization"}}

    def install(self, slug, perms=None, app_id=901, inst_id=902):
        self.installs[slug] = {"id": inst_id, "app_id": app_id, "app_slug": slug,
                               "permissions": perms or dict(S.RUNNER_PERMISSIONS)}

    def answer(self, argv):
        if argv[:3] == ["gh", "api", "user"]:
            return 0, json.dumps({"login": "owner-person"}), ""
        if argv[:2] == ["gh", "api"] and argv[2].startswith("user/memberships/orgs/"):
            return 0, json.dumps({"role": "admin" if self.admin else "member", "state": "active"}), ""
        if argv[:2] == ["gh", "api"] and argv[2].startswith("repos/"):
            repo = self.repos.get(argv[2][len("repos/"):])
            if repo is None:
                return 1, "", "gh: Not Found (HTTP 404)"
            return 0, json.dumps(repo), ""
        if argv[:2] == ["gh", "api"] and "/installations" in argv[2]:
            return 0, json.dumps({"installations": list(self.installs.values())}), ""
        if argv[:5] == ["vault", "kv", "metadata", "get", "-format=json"]:
            meta = self.vault.get(argv[5])
            if not meta:
                return 2, "", "No value found"
            v = meta["current_version"]
            return 0, json.dumps({"data": {**meta, "versions": {str(v): {"deletion_time": "", "destroyed": False}}}}), ""
        if argv[:3] == ["vault", "kv", "put"]:
            self.puts.append(argv)
            old = self.vault.get(argv[3], {}).get("current_version", 0)
            now = time.strftime("%Y-%m-%dT%H:%M:%S.123456789Z", time.gmtime())
            self.vault[argv[3]] = {"current_version": old + 1, "updated_time": now}
            return 0, "", ""
        return 1, "", "unexpected " + " ".join(argv)


class Term(GP.Terminal):
    """Scripted answers; `on_wait` is what the person does on GitHub while asked to wait."""

    def __init__(self, world, yes=(), on_wait=()):
        self.world, self.yeses, self.on_wait = world, list(yes), list(on_wait)
        self.lines, self.opened, self.calls = [], [], []

    def say(self, text=""):
        self.lines.append(text)

    def yes(self, question):
        self.lines.append(question)
        return self.yeses.pop(0) if self.yeses else False

    def wait(self, text):
        self.lines.append(text)
        if not self.on_wait:
            raise GP.Stop("Stopped. Run bromigos lab provision again to carry on from here.")
        self.on_wait.pop(0)()

    def open(self, url):
        self.opened.append(url)

    def run(self, argv, data=None):
        self.calls.append(argv)
        return self.world.answer(argv)

    def text(self):
        return "\n".join(self.lines)


class Setup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.downloads = self.root / "downloads"
        self.downloads.mkdir()
        self.file = self.root / "example-co.yaml"
        text = (FIX / "example-co.yaml").read_text().replace(
            '  runner_app: { shared_lab_app: true, secret: "vault:secret/lab/runners" }\n',
            '  runner_app:\n    secret: "vault:secret/lab/runners/example-co"\n')
        self.file.write_text(text)
        self.world = World(self.downloads)

    def setup(self, step, *argv, yes=(), on_wait=()):
        term = Term(self.world, yes, on_wait)
        args = cli.parser().parse_args(["setup", str(self.file), step, "--from", str(self.downloads), *argv])
        args.term = term
        with mock.patch("sys.stdout", io.StringIO()) as out:
            code = args.func(args)
        return code, term, out.getvalue()

    def github_offers_a_key(self, slug="example-co-runners"):
        path = self.downloads / f"{slug}.2026-12-02.private-key.pem"
        path.write_text(KEY)
        return path

    def test_a_new_runner_app_is_made_installed_stored_and_recorded(self):
        def made_it():
            self.world.install("example-co-runners")
            self.github_offers_a_key()
        code, term, out = self.setup("runner-app", yes=[True], on_wait=[made_it])
        self.assertEqual(code, 0, term.text() + out)
        self.assertIn("Acting as owner-person (an owner of example-org)", term.text())
        new = term.opened[0]
        self.assertTrue(new.startswith("https://github.com/organizations/example-org/settings/apps/new?"))
        for part in ("name=example-co-runners", "public=false", "webhook_active=false", "organization_self_hosted_runners=write", "metadata=read"):
            self.assertIn(part, new)
        put = self.world.puts[0]
        self.assertEqual(put[:4], ["vault", "kv", "put", "secret/lab/runners/example-co"])
        self.assertIn("github_app_id=901", put)
        self.assertIn("github_app_installation_id=902", put)
        self.assertTrue(put[-1].startswith("github_app_private_key=@"))     # the file, never the key itself
        self.assertNotIn("TEST-PRIVATE-KEY-BODY", term.text() + out + json.dumps(term.calls))
        self.assertFalse(list(self.downloads.glob("*.pem")))                  # deleted on the person's yes
        doc = M.load(str(self.file))
        self.assertEqual(doc["github"]["runner_app"]["slug"], "example-co-runners")
        self.assertEqual((doc["github"]["runner_app"]["app_id"], doc["github"]["runner_app"]["installation_id"]), (901, 902))

    def test_check_says_what_is_missing_and_changes_nothing(self):
        code, term, _out = self.setup("runner-app", "--check")
        self.assertEqual(code, 1)
        self.assertIn("isn't installed on example-org", term.text())
        self.assertEqual((term.opened, self.world.puts), ([], []))
        self.world.install("example-co-runners")
        self.world.vault["secret/lab/runners/example-co"] = {"current_version": 3, "updated_time": "2026-12-01T00:00:00Z"}
        code, term, _out = self.setup("runner-app", "--check")
        self.assertEqual(code, 0)
        self.assertIn("Vault has secret/lab/runners/example-co (version 3)", term.text())

    def test_a_member_who_isnt_an_owner_is_refused_first(self):
        self.world.admin = False
        code, term, out = self.setup("runner-app")
        self.assertEqual(code, 3)
        self.assertIn("isn't an owner of example-org", out)
        self.assertFalse(any("/installations" in " ".join(c) for c in term.calls))

    def test_a_missing_permission_is_asked_for_and_approved(self):
        self.world.install("example-co-runners", perms={"metadata": "read", "organization_self_hosted_runners": "read"})
        self.world.vault["secret/lab/runners/example-co"] = {"current_version": 1, "updated_time": "2026-12-01T00:00:00Z"}

        def approved():
            self.world.installs["example-co-runners"]["permissions"]["organization_self_hosted_runners"] = "write"
        code, term, _out = self.setup("app-permission", on_wait=[lambda: None, approved])
        self.assertEqual(code, 0, term.text())
        self.assertEqual(term.opened, ["https://github.com/organizations/example-org/settings/apps/example-co-runners/permissions",
                                       "https://github.com/organizations/example-org/settings/installations/902"])
        self.assertIn("doesn't show it yet", term.text())                   # the first "done" wasn't
        self.assertIn("now has organization_self_hosted_runners: write", term.text())

    def test_an_existing_key_is_kept_unless_the_person_says_replace(self):
        self.world.install("example-co-runners")
        self.world.vault["secret/lab/runners/example-co"] = {"current_version": 4, "updated_time": "2026-12-01T00:00:00Z"}
        code, term, _out = self.setup("runner-app", yes=[False])
        self.assertEqual(code, 0, term.text())
        self.assertEqual(self.world.puts, [])
        self.assertIn("Kept what Vault has", term.text())
        self.assertEqual(M.load(str(self.file))["github"]["runner_app"]["installation_id"], 902)

    def test_an_old_key_file_isnt_taken_for_a_new_app(self):
        old = self.github_offers_a_key()
        os.utime(old, (time.time() - 3600, time.time() - 3600))

        def made_it():
            self.world.install("example-co-runners")
        code, term, out = self.setup("runner-app", yes=[True], on_wait=[made_it])
        self.assertEqual(code, 3)                                            # stopped waiting for a new key
        self.assertIn("written since this run started", term.text())
        self.assertEqual(self.world.puts, [])

    def test_the_shared_lab_app_needs_nothing(self):
        self.file.write_text((FIX / "example-co.yaml").read_text())
        code, term, _out = self.setup("runner-app")
        self.assertEqual(code, 0)
        self.assertIn("uses the lab's own runner App", term.text())
        self.assertEqual(term.calls, [])

    def test_the_key_file_is_the_newest_real_one(self):
        (self.downloads / "x-runners.2026-01-01.private-key.pem").write_text("not a key")
        self.assertIsNone(S.key_file(self.downloads, "x-runners"))
        good = self.downloads / "x-runners.2026-12-02.private-key.pem"
        good.write_text(KEY)
        self.assertEqual(S.key_file(self.downloads, "x-runners"), good)


CONTROL = (FIX / "example-co.yaml").read_text().replace('  org_id: "123"\n', "").replace(
    '  control_repo: { name: agents, id: "456", default_branch: main }\n', "  control_repo:\n    name: agents\n")


class ControlRepo(unittest.TestCase):
    """`control-repo`: the business's private control repository, made on GitHub's page."""

    setup = Setup.setup

    def setUp(self):
        Setup.setUp(self)
        self.file.write_text(CONTROL)

    def test_a_new_repository_is_made_private_and_its_ids_recorded(self):
        def made_it():
            self.world.make_repo("example-org/agents")
        code, term, out = self.setup("control-repo", on_wait=[lambda: None, made_it])
        self.assertEqual(code, 0, term.text() + out)
        self.assertIn("Acting as owner-person (an owner of example-org)", term.text())
        new = term.opened[0]
        self.assertTrue(new.startswith("https://github.com/new?"))
        for part in ("owner=example-org", "name=agents", "visibility=private"):
            self.assertIn(part, new)
        for click in ("Owner: example-org. Repository name: agents.", "Private.", "Create repository."):
            self.assertIn(click, term.text())
        self.assertIn("doesn't show it yet", term.text())                   # the first "done" wasn't
        doc = M.load(str(self.file))
        self.assertEqual((doc["github"]["org_id"], doc["github"]["control_repo"]["id"], doc["github"]["control_repo"]["default_branch"]),
                         ("123", "7001", "main"))
        self.assertIn("bromigos business engine take", term.text())

    def test_check_says_what_is_missing_and_changes_nothing(self):
        before = self.file.read_text()
        code, term, _out = self.setup("control-repo", "--check")
        self.assertEqual(code, 1)
        self.assertIn("isn't on GitHub yet", term.text())
        self.world.make_repo("example-org/agents")
        code, term, _out = self.setup("control-repo", "--check")
        self.assertEqual(code, 1)
        self.assertIn("lacks org_id, id", term.text())
        self.assertEqual((term.opened, self.file.read_text()), ([], before))

    def test_a_public_repository_is_refused(self):
        self.world.make_repo("example-org/agents", private=False)
        code, _term, out = self.setup("control-repo")
        self.assertEqual(code, 3)
        self.assertIn("is public", out)
        self.assertIn("Make private", out)
        self.assertEqual(self.file.read_text(), CONTROL)

    def test_a_differing_id_is_said_not_changed(self):
        self.file.write_text(CONTROL.replace("    name: agents\n", '    name: agents\n    id: "999"\n'))
        self.world.make_repo("example-org/agents")
        code, term, _out = self.setup("control-repo")
        self.assertEqual(code, 1, term.text())
        self.assertIn("says otherwise for github.control_repo.id", term.text())
        self.assertEqual(M.load(str(self.file))["github"]["control_repo"]["id"], "999")

    def test_a_member_who_isnt_an_owner_is_refused_first(self):
        self.world.admin = False
        code, term, out = self.setup("control-repo")
        self.assertEqual(code, 3)
        self.assertIn("only an owner can make its repositories", out)
        self.assertFalse(any(len(c) > 2 and c[2].startswith("repos/") for c in term.calls))


class ControlRepoWithoutManifest(unittest.TestCase):
    """`setup control-repo --repo ORG/NAME`: a control repository in an organisation, without a manifest."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.world = World(Path(tmp.name))

    def setup(self, *argv, on_wait=()):
        term = Term(self.world, (), on_wait)
        args = cli.parser().parse_args(["setup", "control-repo", *argv])
        args.term = term
        with mock.patch("sys.stdout", io.StringIO()) as out:
            code = args.func(args)
        return code, term, out.getvalue()

    def test_it_is_made_and_its_ids_printed(self):
        def made_it():
            self.world.make_repo("example-org/agents", repo_id=8123, owner_id=160544560, owner="example-org")
        self.world.admin = True
        code, term, out = self.setup("--repo", "example-org/agents", "--json", on_wait=[made_it])
        self.assertEqual(code, 0, term.text() + out)
        self.assertIn("Acting as owner-person (an owner of example-org)", term.text())
        self.assertTrue(term.opened[0].startswith("https://github.com/new?"))
        for part in ("owner=example-org", "name=agents", "visibility=private"):
            self.assertIn(part, term.opened[0])
        self.assertEqual(json.loads(out), {"ok": True, "repository": "example-org/agents", "id": "8123", "owner_id": "160544560",
                                           "default_branch": "main", "private": True})
        self.assertIn('repositoryOwnerId: "160544560"   repositoryId: "8123"', term.text())

    def test_check_changes_nothing_and_says_when_it_is_missing(self):
        code, term, out = self.setup("--repo", "example-org/agents", "--check", "--json")
        self.assertEqual(code, 1)
        self.assertEqual(term.opened, [])
        self.assertEqual(json.loads(out), {"ok": False, "repository": "example-org/agents", "exists": False})
        self.world.make_repo("example-org/agents", owner="example-org")
        code, term, _out = self.setup("--repo", "example-org/agents", "--check")
        self.assertEqual(code, 0, term.text())
        self.assertIn("Checked only: nothing was changed.", term.text())

    def test_a_public_one_and_a_bad_name_are_refused(self):
        self.world.make_repo("example-org/agents", private=False, owner="example-org")
        code, _term, out = self.setup("--repo", "example-org/agents", "--json")
        self.assertEqual(code, 3)
        self.assertFalse(json.loads(out)["ok"])
        self.assertIn("is public", json.loads(out)["error"])
        self.assertEqual(self.setup("--repo", "not a repo")[0], 2)
        self.assertEqual(self.setup()[0], 2)


class OwnWorld(World):
    """GitHub as the person sees their own account: `user/installations` (the Apps on it, each with
    its account and the repositories it reaches), or a refusal when the gh login can't list them."""

    def __init__(self, folder):
        super().__init__(folder)
        self.listable = True
        self.reach = {}                 # installation id -> [repository ids]

    def install_own(self, slug, repo_ids, perms=None, app_id=911, inst_id=912, selection="selected", account="owner-person"):
        self.installs[slug] = {"id": inst_id, "app_id": app_id, "app_slug": slug, "account": {"login": account},
                               "repository_selection": selection, "permissions": perms or dict(S.REPO_RUNNER_PERMISSIONS)}
        self.reach[inst_id] = list(repo_ids)

    def answer(self, argv):
        if argv[:2] == ["gh", "api"] and argv[2].startswith("user/installations"):
            if not self.listable:
                return 1, "", "gh: You must authenticate with an access token authorized to a GitHub App (HTTP 403)"
            m = __import__("re").fullmatch(r"user/installations/(\d+)/repositories\?per_page=100", argv[2])
            if m:
                return 0, json.dumps({"repositories": [{"id": i} for i in self.reach.get(int(m.group(1)), [])]}), ""
            return 0, json.dumps({"installations": list(self.installs.values())}), ""
        if argv[:2] == ["gh", "api"] and argv[2].startswith("users/"):
            return 0, json.dumps({"login": argv[2][len("users/"):], "type": "User"}), ""
        if argv[:2] == ["gh", "api"] and argv[2].startswith("user/memberships/orgs/"):
            return 1, "", "gh: Not Found (HTTP 404)"
        return super().answer(argv)


class AskingTerm(Term):
    def __init__(self, world, yes=(), on_wait=(), answers=()):
        super().__init__(world, yes, on_wait)
        self.answers = list(answers)

    def ask(self, question, default=""):
        self.lines.append(question)
        return self.answers.pop(0) if self.answers else default


class ControlRepoOnOwnAccount(unittest.TestCase):
    """`setup control-repo --repo LOGIN/NAME`: the personal space's control repository on the
    person's own account, and that repository's own runner App (no organisation-level runners)."""

    REPO = "owner-person/personal-ghosts"
    SLUG = "owner-person-personal-runners"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.downloads = Path(tmp.name)
        self.world = OwnWorld(self.downloads)

    def setup(self, *argv, yes=(), on_wait=(), answers=()):
        term = AskingTerm(self.world, yes, on_wait, answers)
        args = cli.parser().parse_args(["setup", "control-repo", "--repo", self.REPO, "--from", str(self.downloads), *argv])
        args.term = term
        with mock.patch("sys.stdout", io.StringIO()) as out:
            code = args.func(args)
        return code, term, out.getvalue()

    def made(self):
        self.world.make_repo(self.REPO, repo_id=9100, owner_id=4400, owner="owner-person")
        self.world.repos[self.REPO]["owner"]["type"] = "User"

    def offers_key(self):
        (self.downloads / f"{self.SLUG}.2026-12-11.private-key.pem").write_text(KEY)

    def test_an_existing_repository_goes_straight_to_its_checks_and_its_runner_app(self):
        self.made()
        def made_app():
            self.offers_key()
        def installed():
            self.world.install_own(self.SLUG, [9100])
        code, term, out = self.setup("--json", yes=[True], on_wait=[made_app, installed])
        self.assertEqual(code, 0, term.text() + out)
        text = term.text()
        self.assertIn("Acting as owner-person (the repository's owner: your own account)", text)
        self.assertNotIn("github.com/new?", " ".join(term.opened), "the repository is there: no new-repository page")
        self.assertTrue(term.opened[0].startswith("https://github.com/settings/apps/new?"), term.opened)
        for part in (f"name={self.SLUG}", "public=false", "webhook_active=false", "administration=write", "metadata=read",
                     "url=https%3A%2F%2Fgithub.com%2Fowner-person%2Fpersonal-ghosts"):
            self.assertIn(part, term.opened[0])
        self.assertNotIn("organization_self_hosted_runners", term.opened[0])
        self.assertEqual(term.opened[1], f"https://github.com/apps/{self.SLUG}/installations/new/permissions?"
                                         "suggested_target_id=4400&repository_ids%5B%5D=9100")
        put = self.world.puts[0]
        self.assertEqual(put[:6], ["vault", "kv", "put", "secret/homelab/arc/personal", "github_app_id=911", "github_app_installation_id=912"])
        self.assertTrue(put[6].startswith("github_app_private_key=@"))
        self.assertNotIn("TEST-PRIVATE-KEY-BODY", text + out)
        self.assertIn("githubConfigUrl: https://github.com/owner-person/personal-ghosts   githubApp.vaultPath: homelab/arc/personal", text)
        self.assertEqual(json.loads(out), {"ok": True, "repository": self.REPO, "id": "9100", "owner_id": "4400", "default_branch": "main",
                                           "private": True, "runner_app": {"slug": self.SLUG, "app_id": "911", "installation_id": "912",
                                                                           "vault_path": "secret/homelab/arc/personal"}})

    def test_a_new_repository_opens_github_with_the_account_as_owner(self):
        code, term, _out = self.setup("--check")
        self.assertEqual(code, 1)
        self.assertEqual(term.opened, [])
        code, term, _out = self.setup(on_wait=[self.made])     # then stops at the App's page (no more waits)
        self.assertEqual(code, 3)
        for part in ("owner=owner-person", "name=personal-ghosts", "visibility=private"):
            self.assertIn(part, term.opened[0])
        self.assertIn("Owner: owner-person (your own account)", term.text())

    def test_check_says_what_is_there_and_changes_nothing(self):
        self.made()
        code, term, _out = self.setup("--check")
        self.assertEqual(code, 1)
        self.assertIn(f"○ {self.SLUG} isn't installed on {self.REPO}", term.text())
        self.assertEqual((term.opened, self.world.puts), ([], []))
        self.world.install_own(self.SLUG, [9100])
        self.world.vault["secret/homelab/arc/personal"] = {"current_version": 1, "updated_time": "2026-12-11T10:00:00.0Z"}
        code, term, _out = self.setup("--check")
        self.assertEqual(code, 0, term.text())
        self.assertIn("installed on owner-person/personal-ghosts alone", term.text())
        self.assertIn("Checked only: nothing was changed.", term.text())

    def test_an_app_on_every_repository_or_lacking_a_permission_is_refused(self):
        self.made()
        self.world.install_own(self.SLUG, [9100, 9101], selection="all")
        code, term, out = self.setup("--check")
        self.assertEqual(code, 3)
        self.assertIn("reaches more than", out)
        self.world.install_own(self.SLUG, [9100], perms={"metadata": "read"})
        code, _term, out = self.setup("--check")
        self.assertEqual(code, 3)
        self.assertIn("lacks administration: write", out)

    def test_someone_elses_account_is_refused(self):
        self.REPO = "someone-else/personal-ghosts"
        code, _term, out = self.setup()
        self.assertEqual(code, 3)
        self.assertIn("someone-else is a person's own account", out)

    def test_when_github_wont_list_the_apps_the_ids_are_typed(self):
        self.made()
        self.world.listable = False
        self.offers_key()
        code, term, out = self.setup("--company", "personal", "--json", yes=[False], on_wait=[lambda: None, lambda: None],
                                     answers=["931", "932"])
        self.assertEqual(code, 0, term.text() + out)
        self.assertEqual(self.world.puts[0][4:6], ["github_app_id=931", "github_app_installation_id=932"])
        self.assertEqual(json.loads(out)["runner_app"]["installation_id"], "932")

    def test_bad_company_or_vault_path(self):
        self.assertEqual(self.setup("--company", "Not Ok")[0], 2)
        self.assertEqual(self.setup("--vault-path", "nomount")[0], 2)
