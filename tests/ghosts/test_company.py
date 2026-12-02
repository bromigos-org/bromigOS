"""`bromigos company setup`: a company's generated secrets, made by the lab on an owner's word,
against the stand-in receiver (fake_command.py), with a golden text in golden/.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_company.py
"""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import socket

from test_ghosts import REPO, Base, G  # noqa: F401


def load_company():
    loader = importlib.machinery.SourceFileLoader("company_cli", str(REPO / "bin" / "bromigos-company"))
    spec = importlib.util.spec_from_loader("company_cli", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


COMPANY = load_company()


class CompanySetup(Base):
    def run_company(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = COMPANY.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def assert_nothing_secret(self, *texts):
        for text in texts:
            for word in ("test-token", "member-token", "reader-token", "Bearer", "Authorization"):
                self.assertNotIn(word, text)

    def test_each_secret_by_name_then_what_remains(self):
        code, out, err = self.run_company("setup", "example-co")
        self.assertEqual(code, COMPANY.FAILED, err)                       # one of the three failed
        self.assertEqual(err, "")
        self.golden("company-setup.txt", out)
        self.assertRegex(out, r"● signing_key +made\n")
        self.assertRegex(out, r"● webhook_secret +already there\n")
        self.assertIn("✕ relay_key failed: the receiver's policy does not let it make this one (403)", " ".join(out.split()))
        self.assertIn("Still to do, outside this command:\n  - the gateway key: made by the lab's own key play", out)
        self.assertIn("Made 1, 1 there already, 1 failed.", out)
        self.assertEqual(self.store.command.setups[-1], {"company": "example-co", "check": False, "surface": "cli"})
        self.assert_nothing_secret(out, err)

    def test_nothing_failed_is_exit_0(self):
        self.store.command.setup["example-co"]["secrets"] = [("signing_key", "made", None), ("webhook_secret", "already", None)]
        self.addCleanup(self.store.command.setup.pop, "example-co")
        code, out, err = self.run_company("setup", "example-co")
        self.assertEqual((code, err), (0, ""), out)
        self.assertNotIn("failed:", out)

    def test_check_sends_check_and_writes_nothing(self):
        code, out, err = self.run_company("setup", "example-co", "--check")
        self.assertEqual(self.store.command.setups[-1]["check"], True)
        self.assertEqual(code, COMPANY.FAILED, err)                       # the one the lab may not make still fails
        self.assertIn("nothing was written. This only checks whether each secret could be made", " ".join(out.split()))
        self.assertRegex(out, r"○ signing_key +would be made\n")
        self.assertRegex(out, r"○ webhook_secret +would be made\n")
        self.assertRegex(out, r"✕ relay_key +failed: ")
        self.assertNotIn(" made\n", out.replace("would be made\n", ""))
        self.assertIn("Still to do, outside this command:", out)
        self.assert_nothing_secret(out, err)

    def test_json_is_the_labs_answer_as_it_is(self):
        code, out, err = self.run_company("setup", "example-co", "--check", "--json")
        self.assertEqual(code, COMPANY.FAILED, err)
        doc = json.loads(out)
        self.assertEqual((doc["schema"], doc["company"], doc["check"]), (1, "example-co", True))
        self.assertEqual([(s["name"], s["state"]) for s in doc["secrets"]],
                         [("signing_key", "would_make"), ("webhook_secret", "would_make"), ("relay_key", "failed")])
        self.assertEqual(doc["remains"], ["the gateway key: made by the lab's own key play"])
        for s in doc["secrets"]:
            self.assertFalse({"value", "secret", "token"} & set(s))

    def test_a_member_is_told_only_an_owner_may(self):
        os.environ["BROMIGOS_TOKEN"] = "member-token"
        code, out, err = self.run_company("setup", "example-co")
        self.assertEqual((code, out), (G.DENIED, ""))
        self.assertIn("you're not an owner of example-co", err)
        self.assert_nothing_secret(out, err)

    def test_a_reading_sign_in_is_refused_in_the_labs_words(self):
        self.store.accept.add("reader-token")
        self.store.command.readers.add("reader-token")
        os.environ["BROMIGOS_TOKEN"] = "reader-token"
        code, _out, err = self.run_company("setup", "example-co")
        self.assertEqual(code, G.DENIED)
        self.assertIn("This sign-in can read but not connect", err)
        self.assert_nothing_secret(err)

    def test_another_companys_is_404(self):
        os.environ["BROMIGOS_TOKEN"] = "member-token"                  # a member of example-co only
        code, out, err = self.run_company("setup", "other-co")
        self.assertEqual((code, out), (G.DENIED, ""))
        self.assertIn("your lab doesn't know other-co as one of your companies", err)

    def test_nothing_set_up_is_409(self):
        code, out, err = self.run_company("setup", "other-co")          # an owner, but no settings for it
        self.assertEqual((code, out), (G.DENIED, ""))
        self.assertIn("the lab has nothing set up to make for other-co yet", err)
        self.assertEqual(self.store.command.setups, [])

    def test_an_older_receiver_says_so(self):
        self.store.command.no_setup_route = True
        code, _out, err = self.run_company("setup", "example-co")
        self.assertEqual(code, G.DENIED)
        self.assertIn("older than this bromigos", err)

    def test_a_lab_that_doesnt_answer(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        self.write_config(f'url = "http://127.0.0.1:{port}"\n')
        code, out, err = self.run_company("setup", "example-co")
        self.assertEqual((code, out), (G.UNREACHABLE, ""))
        self.assertIn("your lab didn't answer", err)
        self.assertIn("Nothing was made.", err)

    def test_a_lab_that_errors(self):
        self.store.down = True
        code, _out, err = self.run_company("setup", "example-co")
        self.assertEqual(code, G.UNREACHABLE)
        self.assertIn("your lab didn't answer (error 503", err)

    def test_an_expired_sign_in(self):
        os.environ["BROMIGOS_TOKEN"] = "expired-token"                 # the store refuses it, and nothing refreshes it
        code, _out, err = self.run_company("setup", "example-co")
        self.assertEqual(code, G.DENIED)
        self.assertIn("bromigos login", err)
        self.assert_nothing_secret(err)

    def test_bad_options(self):
        for argv in ((), ("setup",), ("setup", "Not A Slug"), ("setup", "example-co", "--frobnicate"), ("setup", "a", "b"), ("frob",)):
            self.assertEqual(self.run_company(*argv)[0], G.BAD, argv)
        self.assertEqual(self.store.command.setups, [])
        code, out, _err = self.run_company("--help")
        self.assertEqual(code, 0)
        self.assertIn("would be made", out)
