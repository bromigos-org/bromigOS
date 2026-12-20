"""`bromigos connect gcloud` as a program, the way it is installed: an unread policy stops the grant
flow before any write, and makes --show exit nonzero (bromigOS#666). Run against the checkout:

    PYTHONPATH=lib python3 -m unittest discover -s tests/ghosts -p test_connect_gcloud_installed.py

and against the published package (bromigos-core installs the command at
/usr/lib/bromigos/bin/bromigos-connect and its library at /usr/lib/bromigos/lib, which it loads):

    BROMIGOS_CONNECT=/usr/lib/bromigos/bin/bromigos-connect python3 -m unittest discover -s tests/ghosts -p test_connect_gcloud_installed.py

The command runs in its own process, with gcloud, kubectl, git and gh on its PATH replaced by a
stand-in that answers as test_connect_gcloud.FakeTools does (the in-process tests' stand-in; see
test_connect_gcloud_policy_reads.py for where Google defines each answer). Nothing calls Google,
and no one's sign-in is used (CR-12): HOME and the XDG folders are throwaway ones, and the session
bus address leads nowhere.
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE))

from test_connect_gcloud import EMAIL, FILE, FakeTools  # noqa: E402
import bromigos_gcloud_connect as GC  # noqa: E402

CLI = os.environ.get("BROMIGOS_CONNECT") or str(REPO / "bin" / "bromigos-connect")
DENIED = ("ERROR: (gcloud.iam.service-accounts.describe) PERMISSION_DENIED: Permission 'iam.serviceAccounts.get' denied on resource "
          "(or it may not exist).")
NOT_FOUND = "ERROR: (gcloud.iam.service-accounts.get-iam-policy) NOT_FOUND: Unknown service account"
# A JSON object that is not a Policy: the shape of an error body (https://cloud.google.com/apis/design/errors).
ERROR_OBJECT = '{"error": {"code": 403, "status": "PERMISSION_DENIED"}}'
# A binding without its members (a Binding always has `members`, https://cloud.google.com/iam/docs/reference/rest/v1/Policy).
NO_MEMBERS = '{"bindings": [{"role": "roles/iam.workloadIdentityUser"}], "etag": "ACAB"}'

# The stand-in program: FakeTools' answer to its own command line, unless the scenario names another;
# every call it gets is kept, one JSON line each.
STUB = f"""#!{sys.executable}
import json, os, sys
sys.path.insert(0, {str(HERE)!r})
argv = [os.path.basename(sys.argv[0]), *sys.argv[1:]]
with open(os.environ["FAKE_GCLOUD_LOG"], "a", encoding="utf-8") as log:
    log.write(json.dumps(argv) + "\\n")
scene = json.loads(os.environ["FAKE_GCLOUD"])
for starts, where, status, out, err in scene["answers"]:
    if argv[:len(starts)] == starts and (not where or where in argv):
        break
else:
    from test_connect_gcloud import FakeTools
    tools = FakeTools(set_up=scene["set_up"])
    tools.accounts = scene["accounts"]
    status, out, err = tools(argv)
sys.stdout.write(out)
sys.stderr.write(err)
sys.exit(status)
"""

SA_POLICY = ["gcloud", "iam", "service-accounts", "get-iam-policy"]
SA_DESCRIBE = ["gcloud", "iam", "service-accounts", "describe"]
KEYS = ["gcloud", "iam", "service-accounts", "keys", "list"]


class Installed(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        root = pathlib.Path(self.dir.name)
        self.bin, self.lab, self.home, self.log = root / "bin", root / "lab", root / "home", root / "calls.jsonl"
        self.bin.mkdir()
        (self.lab / GC.FILE_DIR).mkdir(parents=True)
        (self.lab / GC.FILE_DIR / "example-co.json").write_text(json.dumps(FILE), encoding="utf-8")
        stub = self.bin / "gcloud"
        stub.write_text(STUB, encoding="utf-8")
        stub.chmod(0o755)
        for name in ("kubectl", "git", "gh"):
            (self.bin / name).symlink_to(stub)

    def cli(self, *argv, set_up=True, accounts=(), answers=()):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLOUDSDK_", "BROMIGOS_", "GOOGLE_"))}
        env.update(PATH=f"{self.bin}{os.pathsep}{env.get('PATH', '')}", HOME=str(self.home), XDG_CONFIG_HOME=str(self.home / "config"),
                   XDG_DATA_HOME=str(self.home / "data"), XDG_CACHE_HOME=str(self.home / "cache"), XDG_STATE_HOME=str(self.home / "state"),
                   XDG_RUNTIME_DIR=str(self.home / "run"), DBUS_SESSION_BUS_ADDRESS="unix:path=/nonexistent/bus", PYTHONPATH="",
                   FAKE_GCLOUD_LOG=str(self.log),
                   FAKE_GCLOUD=json.dumps({"set_up": set_up, "accounts": list(accounts), "answers": [list(a) for a in answers]}))
        self.log.write_text("", encoding="utf-8")
        done = subprocess.run([sys.executable, CLI, "gcloud", "--company", "example-co", "--project", "example-prod", "--lab-repo", str(self.lab), *argv],
                              env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300, check=False)
        tools = FakeTools()
        tools.calls = [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines() if line]
        return done.returncode, done.stdout, done.stderr, tools

    def test_it_runs_the_command_asked_for(self):
        code, out, err, tools = self.cli("--show")
        self.assertEqual(code, 0, err)
        self.assertIn("keys: none (workload identity only)", out)
        self.assertTrue(any(c[:1] == ["gcloud"] for c in tools.calls), "the stand-in answered")

    def test_an_unread_policy_stops_the_grant_flow_before_any_write(self):
        for what, answers in (("blank", [[SA_POLICY, EMAIL, 0, "", ""]]),
                              ("bindings false", [[SA_POLICY, EMAIL, 0, '{"bindings": false}', ""]]),
                              ("an error object", [[SA_POLICY, EMAIL, 0, ERROR_OBJECT, ""]]),
                              ("a binding without members", [[SA_POLICY, EMAIL, 0, NO_MEMBERS, ""]]),
                              ("version 2", [[SA_POLICY, EMAIL, 0, '{"version": 2, "etag": "ACAB"}', ""]]),
                              ("an audit config not an object", [[SA_POLICY, EMAIL, 0, '{"auditConfigs": [false], "etag": "ACAB"}', ""]]),
                              ("version 1.0", [[SA_POLICY, EMAIL, 0, '{"version": 1.0, "etag": "ACAB"}', ""]]),
                              ("an empty audit config", [[SA_POLICY, EMAIL, 0, '{"auditConfigs": [{}]}', ""]]),
                              ("not a list", [[SA_POLICY, EMAIL, 0, "[]", ""]]),
                              ("NOT_FOUND while the account lookup is denied", [[SA_DESCRIBE, EMAIL, 1, "", DENIED], [SA_POLICY, EMAIL, 1, "", NOT_FOUND]])):
            code, _out, err, tools = self.cli("--yes", "--no-pr", answers=answers)
            self.assertEqual((code, tools.changes()), (3, []), f"{what}: {err}")
            self.assertIn(f"could not read who may act as {EMAIL}", err, what)

    def test_show_exits_nonzero_instead_of_none(self):
        for what, answers, name in (("bindings false", [[SA_POLICY, EMAIL, 0, '{"bindings": false}', ""]], "who may act as it"),
                                    ("blank policy", [[SA_POLICY, EMAIL, 0, "", ""]], "who may act as it"),
                                    ("an error object", [[SA_POLICY, EMAIL, 0, ERROR_OBJECT, ""]], "who may act as it"),
                                    ("a binding without members", [[SA_POLICY, EMAIL, 0, NO_MEMBERS, ""]], "who may act as it"),
                                    ("version 99", [[SA_POLICY, EMAIL, 0, '{"version": 99, "etag": "ACAB"}', ""]], "who may act as it"),
                                    ("an audit config not an object", [[SA_POLICY, EMAIL, 0, '{"auditConfigs": [false], "etag": "ACAB"}', ""]],
                                     "who may act as it"),
                                    ("version 3.0", [[SA_POLICY, EMAIL, 0, '{"version": 3.0, "etag": "ACAB"}', ""]], "who may act as it"),
                                    ("an empty audit config", [[SA_POLICY, EMAIL, 0, '{"auditConfigs": [{}]}', ""]], "who may act as it"),
                                    ("a logType outside the enum",
                                     [[SA_POLICY, EMAIL, 0, '{"auditConfigs": [{"service": "allServices", "auditLogConfigs": [{"logType": "ALL"}]}]}', ""]],
                                     "who may act as it"),
                                    ("project policy NOT_FOUND", [[["gcloud", "projects", "get-iam-policy"], "", 1, "",
                                                                   "ERROR: (gcloud.projects.get-iam-policy) NOT_FOUND: Requested entity was not found."]],
                                     "roles on the project"),
                                    ("policy NOT_FOUND while the account lookup is denied",
                                     [[SA_DESCRIBE, EMAIL, 1, "", DENIED], [SA_POLICY, EMAIL, 1, "", NOT_FOUND]], "who may act as it"),
                                    ("policy denied while the account lookup is denied",
                                     [[SA_DESCRIBE, EMAIL, 1, "", DENIED], [SA_POLICY, EMAIL, 1, "", DENIED.replace("describe", "get-iam-policy")]],
                                     "who may act as it"),
                                    ("keys an object", [[KEYS, "", 0, "{}", ""]], "keys"),
                                    ("blank keys", [[KEYS, "", 0, "", ""]], "keys"),
                                    ("NOT_FOUND while the account lookup is denied", [[SA_DESCRIBE, EMAIL, 1, "", DENIED], [KEYS, "", 1, "", NOT_FOUND]], "keys")):
            code, out, err, _tools = self.cli("--show", answers=answers)
            self.assertEqual(code, 3, f"{what}: {out}{err}")
            self.assertIn(f"{name}: could not be read", out, what)
            if name == "keys":
                self.assertNotIn("keys: none", out, what)
            elif name == "who may act as it":
                self.assertNotIn("who may act as it: nobody", out, what)
            else:
                self.assertNotIn("the project is not there", out, what)


if __name__ == "__main__":
    unittest.main()
