"""`bromigos lab identity add` (labidentity.py): a platform service identity made ready in one
step, against a stand-in Vault, stand-in checkouts of the platform and lab repositories, and a
stand-in runner that writes down each program it was asked to run. Nothing reaches a real
Vault, account system or playbook."""
import contextlib
import io
import json
import os
import tempfile
import unittest

from bromigos_homelab import labidentity as L

NAME = "desk-check-example-co"


class Vault:
    def __init__(self, entries=None):
        self.entries = dict(entries or {})
        self.calls = []

    def __call__(self, method, path, body=None):
        self.calls.append((method, path, body))
        key = path.replace("/v1/secret/data/", "secret/")
        if method == "GET":
            return (200, {"data": {"data": self.entries[key]}}) if key in self.entries else (404, {})
        if body["options"]["cas"] == 0 and key in self.entries:
            return 400, {}
        self.entries[key] = dict(body["data"])
        return 200, {}


class Runner:
    def __init__(self, codes=None):
        self.ran, self.codes = [], dict(codes or {})

    def __call__(self, args, cwd):
        self.ran.append((args, cwd))
        return self.codes.get(" ".join(args[-2:]) if "--check" not in args else "check", 0) if args[0] == "ansible-playbook" else self.codes.get("seed", 0)


class Add(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.platform = os.path.join(self.root, "platform")
        self.homelab = os.path.join(self.root, "homelab")
        os.makedirs(os.path.join(self.platform, "identity", "kratos", "service-identities"))
        os.makedirs(os.path.join(self.platform, "identity", "deploy", "gcp"))
        os.makedirs(os.path.join(self.homelab, "ansible", "playbooks", "services"))
        open(os.path.join(self.platform, L.SEEDER), "w").close()
        open(os.path.join(self.homelab, "ansible", L.PLAYBOOK), "w").close()
        self.write_definition()
        self.vault, self.runner = Vault(), Runner()

    def write_definition(self, **meta):
        with open(os.path.join(self.platform, "identity", "kratos", "service-identities", f"{NAME}.json"), "w") as handle:
            json.dump({"key": NAME, "schema_id": "bromigos-service-v1", "traits": {"email": f"{NAME}@desk-check.invalid"},
                       "metadata_public": {"sandbox": False, **meta}, "password_in_vault": "homelab/arc/example-co/desk-check password"}, handle)

    def add(self, *extra, which=lambda tool: "/usr/bin/" + tool):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                code = L.add([NAME, "--platform", self.platform, "--homelab", self.homelab, *extra], vault=self.vault, run=self.runner, which=which)
            except L.Stop as stop:
                code = stop.code
                print("STOP", stop.words)
        return code, out.getvalue()

    def test_without_apply_it_changes_nothing(self):
        code, said = self.add("--vault-tag", "desk-check")
        self.assertEqual(code, L.OK)
        self.assertNotIn("POST", [c[0] for c in self.vault.calls], "no password written")
        self.assertIn("would be made in Vault at secret/homelab/arc/example-co/desk-check (password)", said)
        self.assertEqual(self.runner.ran, [(["ansible-playbook", L.PLAYBOOK, "--tags", "desk-check", "--check"], os.path.join(self.homelab, "ansible"))],
                         "only the playbook's own check; the seeder never runs")
        self.assertIn("run it again with --apply", said)

    def test_apply_does_the_three_in_order(self):
        code, said = self.add("--vault-tag", "desk-check", "--apply")
        self.assertEqual(code, L.OK, said)
        password = self.vault.entries["secret/homelab/arc/example-co/desk-check"]["password"]
        self.assertGreaterEqual(len(password), 40)
        self.assertNotIn(password, said, "the password is never shown")
        self.assertEqual([args[:3] if args[0] == "bash" else args for args, _ in self.runner.ran],
                         [["bash", os.path.join(self.platform, L.SEEDER), NAME],
                          ["ansible-playbook", L.PLAYBOOK, "--tags", "desk-check", "--check"],
                          ["ansible-playbook", L.PLAYBOOK, "--tags", "desk-check"]])
        self.assertEqual(self.runner.ran[0][1], self.platform)

    def test_a_password_that_is_there_is_kept(self):
        self.vault.entries["secret/homelab/arc/example-co/desk-check"] = {"password": "already-chosen"}
        code, said = self.add("--vault-tag", "desk-check", "--apply")
        self.assertEqual(code, L.OK)
        self.assertEqual(self.vault.entries["secret/homelab/arc/example-co/desk-check"]["password"], "already-chosen")
        self.assertIn("already in Vault", said)
        self.assertNotIn("POST", [c[0] for c in self.vault.calls])

    def test_an_entry_without_the_field_is_never_overwritten(self):
        self.vault.entries["secret/homelab/arc/example-co/desk-check"] = {"other": "x"}
        code, said = self.add("--apply")
        self.assertEqual(code, L.FAILED)
        self.assertIn("never overwritten", said)
        self.assertEqual(self.runner.ran, [])

    def test_a_failed_seed_stops_before_the_policy(self):
        self.runner.codes["seed"] = 1
        code, said = self.add("--vault-tag", "desk-check", "--apply")
        self.assertEqual(code, L.FAILED)
        self.assertEqual(len(self.runner.ran), 1)
        self.assertIn("Nothing after it was done", said)

    def test_a_failed_check_applies_nothing(self):
        self.runner.codes["check"] = 2
        code, _ = self.add("--vault-tag", "desk-check", "--apply")
        self.assertEqual(code, L.FAILED)
        self.assertNotIn(["ansible-playbook", L.PLAYBOOK, "--tags", "desk-check"], [a for a, _ in self.runner.ran])

    def test_the_tag_from_the_definition(self):
        self.write_definition(vault_tag="desk-check")
        code, _ = self.add()
        self.assertEqual(code, L.OK)
        self.assertEqual(self.runner.ran[-1][0][:4], ["ansible-playbook", L.PLAYBOOK, "--tags", "desk-check"])

    def test_no_tag_leaves_the_policy_out(self):
        code, said = self.add("--apply")
        self.assertEqual(code, L.OK)
        self.assertIn("left out", said)
        self.assertEqual([a[0] for a, _ in self.runner.ran], ["bash"])

    def test_what_is_missing_is_said(self):
        code, said = self.add("--apply", which=lambda tool: None if tool == "gcloud" else "/usr/bin/" + tool)
        self.assertEqual(code, L.MISSING)
        self.assertIn("gcloud", said)
        self.assertNotIn("POST", [c[0] for c in self.vault.calls], "nothing written when a step cannot run")

    def test_a_name_with_no_definition(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            with self.assertRaises(L.Stop) as caught:
                L.add(["desk-check-nobody", "--platform", self.platform], vault=self.vault, run=self.runner)
        self.assertEqual(caught.exception.code, L.BAD)
        self.assertIn("pull request to the platform first", caught.exception.words)

    def test_bad_names_and_options(self):
        for argv in (["Bad Name"], [NAME, "--force"], [NAME, "--vault-tag", "Bad Tag", "--platform", self.platform]):
            with self.assertRaises(L.Stop) as caught:
                L.add(argv, vault=self.vault, run=self.runner)
            self.assertEqual(caught.exception.code, L.BAD, argv)


if __name__ == "__main__":
    unittest.main()
