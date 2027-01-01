"""`bromigos lab vault apply` (labvault.py): one tag of the lab's Vault playbook, applied with the
person's own Vault login, against a stand-in lab repository and a stand-in runner that writes
down each playbook run it was asked for. Nothing reaches a real Vault or playbook."""
import contextlib
import io
import os
import tempfile
import unittest

from bromigos_homelab import labvault as V

PLAY = """---
- name: Bootstrap HashiCorp Vault
  hosts: localhost
  gather_facts: false
  roles:
    - vault
"""

TASKS = """---
- name: Connections receiver | policy
  ansible.builtin.uri:
    url: "{{ vault_addr }}/v1/sys/policies/acl/connections-receiver"
  tags: [connections]

- name: Desk check | role
  ansible.builtin.uri:
    url: x
  tags: [desk-check, always]

- name: Builders | token
  ansible.builtin.uri:
    url: x
  tags:
    - builders
    - builders-token

- name: Sandbox check
  ansible.builtin.uri:
    url: x
  tags: sandbox-check
"""


class Runner:
    def __init__(self, codes=None):
        self.ran, self.codes = [], list(codes or [])

    def __call__(self, args, cwd):
        self.ran.append((args, cwd))
        return self.codes.pop(0) if self.codes else 0


class Apply(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(tempfile.TemporaryDirectory())
        self.homelab = os.path.join(self.root, "homelab")
        self.ansible = os.path.join(self.homelab, "ansible")
        os.makedirs(os.path.join(self.ansible, "playbooks", "services"))
        os.makedirs(os.path.join(self.ansible, "roles", "vault", "tasks"))
        with open(os.path.join(self.ansible, V.PLAYBOOK), "w") as handle:
            handle.write(PLAY)
        with open(os.path.join(self.ansible, "roles", "vault", "tasks", "main.yml"), "w") as handle:
            handle.write(TASKS)
        self.home = os.path.join(self.root, "home")
        os.makedirs(self.home)
        with open(os.path.join(self.home, ".vault-token"), "w") as handle:
            handle.write("hvs.secret-token-value\n")
        self.runner = Runner()

    def apply(self, *argv, environ=None, which=lambda tool: "/usr/bin/" + tool, fetch=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = V.apply([*argv, *(() if fetch else ("--homelab", self.homelab))], run=self.runner, which=which, fetch=fetch,
                               environ=environ if environ is not None else {}, home=self.home)
            except V.Stop as stop:
                code = stop.code
                print("STOP", stop.words)
        return code, out.getvalue()

    def test_the_tags_are_the_playbook_s_own(self):
        self.assertEqual(V.playbook_tags(self.ansible), {"connections", "desk-check", "builders", "builders-token", "sandbox-check"},
                         "Ansible's own `always` is never one")

    def test_without_apply_only_the_check(self):
        code, said = self.apply("connections")
        self.assertEqual(code, V.OK, said)
        self.assertEqual(self.runner.ran, [(["ansible-playbook", V.PLAYBOOK, "--tags", "connections", "--check"], self.ansible)])
        self.assertIn("ready: run it again with --apply", said)
        self.assertIn("your own Vault login, from ~/.vault-token", said)
        self.assertNotIn("hvs.secret-token-value", said, "the token is never shown")

    def test_apply_checks_applies_and_checks_again(self):
        code, said = self.apply("connections", "--apply", environ={"VAULT_TOKEN": "hvs.from-env"})
        self.assertEqual(code, V.OK, said)
        self.assertEqual([args for args, _ in self.runner.ran],
                         [["ansible-playbook", V.PLAYBOOK, "--tags", "connections", "--check"],
                          ["ansible-playbook", V.PLAYBOOK, "--tags", "connections"],
                          ["ansible-playbook", V.PLAYBOOK, "--tags", "connections", "--check"]])
        self.assertIn("from $VAULT_TOKEN", said)
        self.assertNotIn("hvs.from-env", said)
        self.assertIn("nothing left to change", said)

    def test_a_failed_check_applies_nothing(self):
        self.runner.codes = [2]
        code, said = self.apply("connections", "--apply")
        self.assertEqual(code, V.FAILED)
        self.assertEqual(len(self.runner.ran), 1)
        self.assertIn("nothing was applied", said)

    def test_a_failed_apply_is_said(self):
        self.runner.codes = [0, 1]
        code, said = self.apply("connections", "--apply")
        self.assertEqual(code, V.FAILED)
        self.assertEqual(len(self.runner.ran), 2)
        self.assertIn("the playbook failed", said)

    def test_a_tag_the_playbook_lacks_is_refused_with_the_ones_it_has(self):
        code, said = self.apply("root-everything", "--apply")
        self.assertEqual(code, V.BAD)
        self.assertIn("has no tag root-everything", said)
        self.assertIn("connections", said)
        self.assertEqual(self.runner.ran, [])
        self.assertEqual(self.apply("always")[0], V.BAD, "never Ansible's own tags")

    def test_bad_tags_and_options(self):
        for argv in (["Bad Tag"], ["connections", "--force"], [], ["--apply"]):
            self.assertEqual(self.apply(*argv)[0], V.BAD, argv)
        self.assertEqual(self.runner.ran, [])

    def test_no_vault_login_is_said_before_anything_runs(self):
        os.remove(os.path.join(self.home, ".vault-token"))
        code, said = self.apply("connections", "--apply")
        self.assertEqual(code, V.MISSING)
        self.assertIn("vault login", said)
        self.assertEqual(self.runner.ran, [])

    def test_which_login_is_said_as_the_playbook_signs_in(self):
        """The lab's group_vars: $VAULT_TOKEN, else with BROMIGOS_BUILDER set the builders' token file,
        else ~/.vault-token. A command that calls Vault itself (playbook=False) reads ~/.vault-token."""
        builders = os.path.join(self.home, ".config", "bromigos", "builders.vault-token")
        os.makedirs(os.path.dirname(builders))
        with open(builders, "w") as handle:
            handle.write("hvs.builders\n")
        login = V.vault_login({"BROMIGOS_BUILDER": "1"}, self.home)
        self.assertIn("the builders' Vault token, from ~/.config/bromigos/builders.vault-token", login)
        self.assertEqual(V.vault_login({"BROMIGOS_BUILDER": "1"}, self.home, playbook=False), "your own Vault login, from ~/.vault-token")
        self.assertEqual(V.vault_login({}, self.home), "your own Vault login, from ~/.vault-token")
        self.assertEqual(V.vault_login({"BROMIGOS_BUILDER": "1", "VAULT_TOKEN": "hvs.x"}, self.home), "your own Vault login, from $VAULT_TOKEN")
        os.remove(os.path.join(self.home, ".vault-token"))
        self.assertIn("builders' Vault token", V.vault_login({"BROMIGOS_BUILDER": "1"}, self.home))
        with self.assertRaises(V.Stop):
            V.vault_login({"BROMIGOS_BUILDER": "1"}, self.home, playbook=False)

    def test_ansible_missing_is_said(self):
        code, said = self.apply("connections", which=lambda tool: None)
        self.assertEqual(code, V.MISSING)
        self.assertIn("ansible-playbook", said)

    def test_no_path_given_fetches_bromigos_s_own_copy(self):
        asked = []

        def fetch(name, override="", env="", say=print):
            asked.append((name, override, env))
            return self.homelab
        code, said = self.apply("connections", fetch=fetch)
        self.assertEqual(code, V.OK, said)
        self.assertEqual(asked, [("homelab", "", "BROMIGOS_HOMELAB_REPO")])

    def test_main_says_its_one_verb(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(V.main(["remove", "connections"]), V.BAD)
        self.assertIn("the one verb is apply", err.getvalue())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(V.main(["--help"]), V.OK)
        self.assertIn("bromigos lab vault apply TAG", out.getvalue())


class Shared(unittest.TestCase):
    def test_identity_add_uses_the_same_stop_and_playbook(self):
        from bromigos_homelab import labidentity as L
        self.assertIs(L.Stop, V.Stop)
        self.assertEqual(L.PLAYBOOK, V.PLAYBOOK)


class NothingSecretIsShown(unittest.TestCase):
    def test_a_token_in_the_last_lines_of_a_failed_run_is_hidden_and_said_once(self):
        said, token = [], "hvs." + "CAESIabcdefgh"
        code = V.run_playbook(["sh", "-c", f"echo 'TASK [A] ***'; echo 'changed: [localhost]'; echo 'refused: {token}'; exit 3"], "/", say=said.append)
        self.assertEqual((code, [line.strip() for line in said]), (3, ["changed: A (localhost)", "refused: [hidden]"]))


if __name__ == "__main__":
    unittest.main()
