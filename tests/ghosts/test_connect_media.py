"""`bromigos connect media`: a company's media writer key, made by the lab's receiver, against the
stand-in store (fake_command.py). Nothing of the key ever reaches this computer.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_connect_media.py
"""
import contextlib
import io

from test_connect import CONNECT
from test_ghosts import Base, G  # noqa: F401


class ConnectMedia(Base):
    def run_media(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = CONNECT.main(["media", *argv])
        return code, out.getvalue(), err.getvalue()

    def test_made_once_and_never_shown(self):
        code, out, err = self.run_media("--company", "example-co")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("example-co's media writer key (s3_access_key, s3_secret_key): made", out)
        self.assertNotIn("f" * 64, out, "the secret never reaches this computer")
        code, out, _err = self.run_media("--company", "example-co")
        self.assertEqual(code, 0)
        self.assertIn(": already", out)
        self.assertEqual(list(self.store.command.media), ["example-co"])

    def test_check_makes_nothing(self):
        code, out, _err = self.run_media("--company", "example-co", "--check")
        self.assertEqual(code, 0)
        self.assertIn("would make", out)
        self.assertEqual(self.store.command.media, {})

    def test_without_the_lab_policy_it_says_exactly_which_play(self):
        self.store.command.media_policy = False
        for argv in (("--company", "example-co"), ("--company", "example-co", "--check")):
            code, out, _err = self.run_media(*argv)
            self.assertEqual(code, G.DENIED, argv)
            self.assertIn("ansible-playbook playbooks/services/vault.yml --tags connections --check --diff", out)
            self.assertIn("    ansible-playbook playbooks/services/vault.yml --tags connections\n", out)
        self.assertEqual(self.store.command.media, {})

    def test_refusals(self):
        self.assertEqual(self.run_media()[0], G.BAD)
        self.assertEqual(self.run_media("--company", "Not A Slug")[0], G.BAD)
        self.assertEqual(self.run_media("--company", "example-co", "--secret", "x")[0], G.BAD)
        code, _out, err = self.run_media("--company", "nobody-co")
        self.assertNotEqual(code, 0)
        self.assertIn("doesn't know nobody-co", err)
        self.store.command.no_media_route = True
        code, _out, err = self.run_media("--company", "example-co")
        self.assertNotEqual(code, 0)
        self.assertIn("older than this bromigos", err)
