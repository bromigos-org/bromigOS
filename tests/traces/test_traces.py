"""lib/bromigos_traces.py: `bromigos traces sign-in` reads the trace store's admin password with the
user's own kube access, puts it on the clipboard through stdin, never prints it or passes it on a
command line, clears it later only if it is still there, and says what to do when it can't."""
import base64
import io
import os
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "lib"))
import bromigos_traces as T  # noqa: E402

PASSWORD = "Gen3ratedInTheCluster0123456789abcdefghijkl"
URL = "https://traces.example.test"
ACCOUNT = "admin@traces.example.test"
DEPLOYMENT = {"spec": {"template": {"spec": {"containers": [{"name": "langfuse-web", "env": [
    {"name": "NEXTAUTH_URL", "value": URL}, {"name": "LANGFUSE_INIT_USER_EMAIL", "value": ACCOUNT},
    {"name": "LANGFUSE_INIT_USER_PASSWORD", "valueFrom": {"secretKeyRef": {"name": "store-admin", "key": "admin_password"}}}]}]}}}}


class Runs:
    """Stand-in subprocess.run and Popen, recording every call."""

    def __init__(self, kubectl_rc=0, secret=PASSWORD):
        self.calls, self.spawned, self.kubectl_rc, self.secret = [], [], kubectl_rc, secret

    def run(self, argv, **kw):
        self.calls.append((argv, kw))
        if argv[:5] == ["kubectl", "-n", "traces", "get", "deployment"]:
            import json
            return subprocess.CompletedProcess(argv, self.kubectl_rc, stdout=json.dumps(DEPLOYMENT) if self.kubectl_rc == 0 else "",
                                               stderr="error: Forbidden" if self.kubectl_rc else "")
        if argv[0] == "kubectl":
            out = base64.b64encode(self.secret.encode()).decode() if self.kubectl_rc == 0 else ""
            return subprocess.CompletedProcess(argv, self.kubectl_rc, stdout=out, stderr="error: Forbidden" if self.kubectl_rc else "")
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

    def popen(self, argv, **kw):
        self.spawned.append((argv, kw))
        return mock.Mock()


def which(*present):
    return lambda name: f"/usr/bin/{name}" if name in present else None


class SignIn(unittest.TestCase):
    def sign_in(self, runs, tools=("kubectl", "wl-copy", "wl-paste", "xdg-open"), **kw):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(T.shutil, "which", which(*tools)), redirect_stdout(out), redirect_stderr(err), \
                mock.patch.dict(os.environ, {"WAYLAND_DISPLAY": "wayland-0"}):
            code = T.sign_in(run=runs.run, spawn=runs.popen, **kw)
        return code, out.getvalue(), err.getvalue()

    def test_the_password_goes_to_the_clipboard_and_nowhere_else(self):
        runs = Runs()
        code, out, err = self.sign_in(runs)
        self.assertEqual(code, 0, err)
        found, kubectl, copied = runs.calls
        self.assertEqual(found[0][:5], ["kubectl", "-n", "traces", "get", "deployment"])
        self.assertEqual(kubectl[0], ["kubectl", "-n", "traces", "get", "secret", "store-admin", "-o", "jsonpath={.data.admin_password}"],
                         "the Secret the deployment names")
        self.assertEqual((copied[0], copied[1]["input"]), (["wl-copy"], PASSWORD), "through stdin")
        self.assertIn(URL, out)
        self.assertIn(ACCOUNT, out)
        self.assertNotIn(PASSWORD, out + err)
        for argv, _kw in runs.calls + runs.spawned:
            self.assertNotIn(PASSWORD, " ".join(argv), "never on a command line")
        clearer, opener = runs.spawned
        self.assertEqual(clearer[1]["env"]["BROMIGOS_TRACES_CLEAR"], PASSWORD, "the clearer compares through its environment")
        self.assertIn("wl-paste", clearer[0])
        self.assertEqual(opener[0], ["/usr/bin/xdg-open", URL])
        self.assertEqual((opener[1]["stdout"], opener[1]["stderr"], opener[1]["start_new_session"]),
                         (subprocess.DEVNULL, subprocess.DEVNULL, True), "nothing from the browser in the terminal")

    def test_no_kube_access_says_so(self):
        code, out, err = self.sign_in(Runs(kubectl_rc=1))
        self.assertEqual(code, 1)
        self.assertIn("kube access", err)
        self.assertEqual(out, "")

    def test_no_clipboard_says_where_the_password_is_and_copies_nothing(self):
        runs = Runs()
        code, out, err = self.sign_in(runs, tools=("kubectl",))
        self.assertEqual(code, 1)
        self.assertIn("no clipboard", err)
        self.assertNotIn(PASSWORD, out + err)
        self.assertEqual([c[0][0] for c in runs.calls], ["kubectl", "kubectl"], "only kubectl ran")

    def test_no_open_and_no_clear(self):
        runs = Runs()
        code, out, _err = self.sign_in(runs, open_browser=False, clear_after=0)
        self.assertEqual((code, runs.spawned), (0, []))
        self.assertNotIn("seconds", out)

    def test_x11_clipboards(self):
        runs = Runs()
        self.sign_in(runs, tools=("kubectl", "xclip"), open_browser=False)
        self.assertEqual(runs.calls[2][0], ["xclip", "-selection", "clipboard", "-in"])

    def test_a_deployment_that_does_not_say_where_is_refused(self):
        runs = Runs()
        broken = {"spec": {"template": {"spec": {"containers": [{"env": [{"name": "NEXTAUTH_URL", "value": URL}]}]}}}}
        with mock.patch.dict(DEPLOYMENT, broken):
            code, _out, err = self.sign_in(runs)
        self.assertEqual(code, 1)
        self.assertIn("doesn't say", err)


if __name__ == "__main__":
    unittest.main()
