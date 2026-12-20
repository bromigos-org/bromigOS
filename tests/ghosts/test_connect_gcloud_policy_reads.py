"""`bromigos connect gcloud`: a policy Google did not give whole is never read as an empty one
(bromigOS#666, as VECTOR narrowed it on 2026-12-19).

    PYTHONPATH=lib python3 -m unittest discover -s tests/ghosts -p test_connect_gcloud_policy_reads.py

The stand-in is test_connect_gcloud.FakeTools; each test changes only the one answer it is about.
What the real thing answers, from Google's published reference (cited from it; this run had no network,
so the pages were not fetched again, and Google was not called live, CR-12):
- getIamPolicy answers a Policy, a JSON object (`bindings`, `etag`, `version`):
  https://cloud.google.com/iam/docs/reference/rest/v1/Policy, and `gcloud ... get-iam-policy
  --format=json` prints that object. Never a list, a string or `null`.
- `gcloud iam service-accounts keys list --format=json` prints a JSON list (`[]` with none):
  https://cloud.google.com/iam/docs/reference/rest/v1/projects.serviceAccounts.keys/list
- A service account that isn't there: projects.serviceAccounts.get answers 404 NOT_FOUND
  ("Unknown service account"); one the caller may not read answers 403 PERMISSION_DENIED, whose
  message says "(or it may not exist)":
  https://cloud.google.com/iam/docs/reference/rest/v1/projects.serviceAccounts/get
  gcloud prints these on stderr as `ERROR: (gcloud.<command>) NOT_FOUND: ...` and exits 1.
"""
import unittest

from test_connect_gcloud import EMAIL, FakeTools, GcloudCase
from test_ghosts import G

OTHER = "api-runtime@example-prod.iam.gserviceaccount.com"
NOT_FOUND = "ERROR: (gcloud.iam.service-accounts.get-iam-policy) NOT_FOUND: Unknown service account"
DENIED = ("ERROR: (gcloud.iam.service-accounts.describe) PERMISSION_DENIED: Permission 'iam.serviceAccounts.get' denied on resource "
          "(or it may not exist).")
UNAVAILABLE = "ERROR: (gcloud.iam.service-accounts.get-iam-policy) UNAVAILABLE: The service is currently unavailable."
# Not a policy: blank, a half answer, not JSON, and JSON of another shape.
BAD_ANSWERS = (("blank", (0, "", "")), ("not JSON", (0, "{bindings: [", "")), ("a list", (0, "[]", "")),
               ("null", (0, "null", "")), ("a string", (0, '"bindings"', "")), ("a number", (0, "0", "")))
# JSON objects that are still not a Policy (only its fields `version` (0, 1 or 3), `bindings`,
# `auditConfigs` and `etag`, at least one of them; `bindings` a list of objects, each a `role` string
# and `members` a list of strings; `auditConfigs` a list of AuditConfig objects): never one that gives
# nothing. Google's reference for each: https://cloud.google.com/iam/docs/reference/rest/v1/Policy
# (Policy, Binding, AuditConfig, AuditLogConfig; IAM API v1, read 2026-12-19 from the reference as
# cited by this repository; no network in this run, Google not called live, CR-12).
MALFORMED = (("bindings false", (0, '{"bindings": false}', "")), ("bindings an object", (0, '{"bindings": {}}', "")),
             ("a binding not an object", (0, '{"bindings": [1]}', "")),
             ("a binding without a role", (0, '{"bindings": [{"members": ["user:a@example.com"]}]}', "")),
             ("members a string", (0, '{"bindings": [{"role": "roles/viewer", "members": "user:a@example.com"}]}', "")),
             ("a member not a string", (0, '{"bindings": [{"role": "roles/viewer", "members": [7]}]}', "")),
             ("a condition not an object", (0, '{"bindings": [{"role": "roles/viewer", "members": [], "condition": "x"}]}', "")),
             # An object with no Policy field, or one Policy never has: an error body is not "nobody".
             ("an error object", (0, '{"error": {"code": 403, "status": "PERMISSION_DENIED"}}', "")),
             ("an error beside empty bindings", (0, '{"bindings": [], "error": {"code": 403}}', "")),
             ("an empty object", (0, "{}", "")), ("etag not a string", (0, '{"etag": 5}', "")),
             ("version not a number", (0, '{"version": "1", "etag": "ACAB"}', "")),
             ("auditConfigs not a list", (0, '{"auditConfigs": {}, "etag": "ACAB"}', "")),
             # A binding always carries its members; one without them says nothing of who holds the role.
             ("a binding without members", (0, '{"bindings": [{"role": "roles/iam.workloadIdentityUser"}], "etag": "ACAB"}', "")),
             # The Policy's `version` is 0, 1 or 3; Google gives no other.
             ("version 2", (0, '{"version": 2, "etag": "ACAB"}', "")), ("version 99", (0, '{"version": 99, "etag": "ACAB"}', "")),
             ("version true", (0, '{"version": true, "etag": "ACAB"}', "")),
             # An AuditConfig is an object: `service` a string, `auditLogConfigs` a list of objects with a `logType` string.
             ("an audit config not an object", (0, '{"auditConfigs": [false], "etag": "ACAB"}', "")),
             ("an audit config's service not a string", (0, '{"auditConfigs": [{"service": 7}], "etag": "ACAB"}', "")),
             ("an audit log config not an object", (0, '{"auditConfigs": [{"service": "allServices", "auditLogConfigs": [1]}], "etag": "ACAB"}', "")),
             ("an audit log config without a logType",
              (0, '{"auditConfigs": [{"service": "allServices", "auditLogConfigs": [{"exemptedMembers": []}]}], "etag": "ACAB"}', "")),
             # `version` is an integer: JSON's 1.0 or 3.0 is a float, and Python's 1.0 == 1 must not let it through.
             ("version 1.0", (0, '{"version": 1.0, "etag": "ACAB"}', "")), ("version 3.0", (0, '{"version": 3.0, "etag": "ACAB"}', "")),
             ("version 0.0", (0, '{"version": 0.0, "bindings": []}', "")),
             # An AuditConfig always carries `service` and `auditLogConfigs`; a `logType` is one of the
             # LogType enum's values (LOG_TYPE_UNSPECIFIED, ADMIN_READ, DATA_WRITE, DATA_READ), and
             # `exemptedMembers` a list of strings.
             ("an empty audit config", (0, '{"auditConfigs": [{}], "etag": "ACAB"}', "")),
             ("an empty audit config alone", (0, '{"auditConfigs": [{}]}', "")),
             ("an audit config without a service", (0, '{"auditConfigs": [{"auditLogConfigs": [{"logType": "DATA_READ"}]}], "etag": "ACAB"}', "")),
             ("an audit config without its log configs", (0, '{"auditConfigs": [{"service": "allServices"}], "etag": "ACAB"}', "")),
             ("an audit config's log configs not a list",
              (0, '{"auditConfigs": [{"service": "allServices", "auditLogConfigs": {}}], "etag": "ACAB"}', "")),
             ("a logType outside the enum",
              (0, '{"auditConfigs": [{"service": "allServices", "auditLogConfigs": [{"logType": "EVERYTHING"}]}], "etag": "ACAB"}', "")),
             ("exemptedMembers a string",
              (0, '{"auditConfigs": [{"service": "allServices", "auditLogConfigs": [{"logType": "DATA_READ", "exemptedMembers": "user:a@example.com"}]}], '
                  '"etag": "ACAB"}', "")),
             ("an exempted member not a string",
              (0, '{"auditConfigs": [{"service": "allServices", "auditLogConfigs": [{"logType": "DATA_READ", "exemptedMembers": [7]}]}], "etag": "ACAB"}', "")))
# An AuditLogConfig's `logType` is a string of the LogType enum; a list or an object there is not a
# policy either, and must not crash the check (a list or a dict cannot be looked up in a set).
LOG_TYPE_NOT_A_STRING = tuple(
    (f"a logType {what}", (0, '{"auditConfigs": [{"service": "allServices", "auditLogConfigs": [{"logType": %s}]}], "etag": "ACAB"}' % value, ""))
    for what, value in (("a list", '["DATA_READ"]'), ("an object", '{"type": "DATA_READ"}'), ("an empty list", "[]"),
                        ("a number", "1"), ("null", "null")))
# A binding's `condition` is an Expr (https://cloud.google.com/iam/docs/reference/rest/Shared.Types/Expr):
# `expression`, `title`, `description` and `location`, each a string (cited from Google's reference;
# no network in this run, Google not called live, CR-12). A condition that is empty, all blank, or
# with a field that is not a string (or one Expr does not have) says nothing of when the role holds: it
# is not a policy, never read as no condition (an empty one would be) or as some condition.
CONDITION_NOT_WHOLE = tuple(
    (f"a condition {what}", (0, '{"version": 3, "bindings": [{"role": "roles/viewer", "members": ["user:a@example.com"], "condition": %s}], '
                                '"etag": "ACAB"}' % value, ""))
    for what, value in (("empty", "{}"), ("all blank", '{"title": "", "description": ""}'),
                        ("with an empty expression", '{"title": "weekdays", "expression": ""}'),
                        ("with an expression not a string", '{"title": "weekdays", "expression": true}'),
                        ("with an expression a list", '{"title": "weekdays", "expression": ["request.time < x"]}'),
                        ("with an expression an object", '{"title": "weekdays", "expression": {}}'),
                        ("with a title not a string", '{"title": 7, "expression": "request.time.getDayOfWeek() < 5"}'),
                        ("with a description not a string", '{"expression": "request.time.getDayOfWeek() < 5", "description": []}'),
                        ("with a location not a string", '{"expression": "request.time.getDayOfWeek() < 5", "location": {}}'),
                        ("with a field Expr does not have", '{"expression": "request.time.getDayOfWeek() < 5", "grant": "all"}'),
                        ("a list", "[]"), ("null", "null"), ("a string", '"request.time < x"')))
POLICY_ANSWERS = BAD_ANSWERS + MALFORMED + LOG_TYPE_NOT_A_STRING + CONDITION_NOT_WHOLE


def answering(tools, starts: list, answer: tuple):
    """`tools`, but `answer` to every call that starts with `starts`."""
    def run(argv, stdin=None):
        if argv[:len(starts)] == starts:
            tools.calls.append(argv)
            return answer
        return tools(argv, stdin)
    return run


def only_for(tools, starts: list, where: str, answer: tuple):
    """`tools`, but `answer` to every call that starts with `starts` and names `where`."""
    def run(argv, stdin=None):
        if argv[:len(starts)] == starts and where in argv:
            tools.calls.append(argv)
            return answer
        return tools(argv, stdin)
    return run


SA_POLICY = ["gcloud", "iam", "service-accounts", "get-iam-policy"]
SA_DESCRIBE = ["gcloud", "iam", "service-accounts", "describe"]
KEYS = ["gcloud", "iam", "service-accounts", "keys", "list"]


class GrantFlow(GcloudCase):
    """A blank or invalid policy stops the plan before anything is changed."""

    def _stops(self, answers):
        for what, answer in answers:
            for account, set_up in ((EMAIL, True), (OTHER, False)):
                tools = FakeTools(set_up=set_up)
                tools.keys, tools.accounts = [], [] if set_up else [OTHER]
                code, out, err = self.run_cli(only_for(tools, SA_POLICY, account, answer), "--yes", "--no-pr")
                self.assertEqual((code, tools.changes()), (3, []), f"{account}: {what}")
                self.assertIn(f"who may act as {account}", err, what)
                self.assertNotIn("Traceback", err + out, what)

    def test_a_logtype_not_a_string_stops_before_any_write(self):
        self._stops(LOG_TYPE_NOT_A_STRING)

    def test_a_condition_empty_or_not_strings_stops_before_any_write(self):
        self._stops(CONDITION_NOT_WHOLE)

    def test_a_bad_policy_of_the_identity_stops_before_any_write(self):
        for what, answer in POLICY_ANSWERS:
            tools = FakeTools(set_up=True)
            tools.keys = []
            code, out, err = self.run_cli(only_for(tools, SA_POLICY, EMAIL, answer), "--yes", "--no-pr")
            self.assertEqual((code, tools.changes()), (3, []), what)
            self.assertIn(f"who may act as {EMAIL}", err, what)

    def test_a_bad_policy_of_another_account_stops_before_any_write(self):
        for what, answer in POLICY_ANSWERS:
            tools = FakeTools()
            tools.accounts = [OTHER]
            code, out, err = self.run_cli(only_for(tools, SA_POLICY, OTHER, answer), "--yes", "--no-pr")
            self.assertEqual((code, tools.changes()), (3, []), what)
            self.assertIn(f"who may act as {OTHER}", err, what)

    def test_a_bad_policy_of_a_topic_or_subscription_stops_before_any_write(self):
        for group in ("topics", "subscriptions"):
            for what, answer in POLICY_ANSWERS:
                tools = FakeTools(set_up=True)
                code, out, err = self.run_cli(answering(tools, ["gcloud", "pubsub", group, "get-iam-policy"], answer), "--yes", "--no-pr")
                self.assertEqual((code, tools.changes()), (3, []), f"{group}: {what}")

    def test_an_error_on_a_listed_account_stops_before_any_write(self):
        """The project lists the account, so its policy can't be "not there": NOT_FOUND, denied or
        unavailable on it, with looking the account up failing too, is a read that failed."""
        for said in (NOT_FOUND, DENIED, UNAVAILABLE):
            for lookup in ((1, "", DENIED), (1, "", UNAVAILABLE), (1, "", NOT_FOUND.replace("get-iam-policy", "describe")), (0, "", "")):
                for account, set_up in ((EMAIL, True), (OTHER, False)):
                    tools = FakeTools(set_up=set_up)
                    tools.accounts = [OTHER]
                    policy = only_for(tools, SA_POLICY, account, (1, "", said))
                    # Looking the account itself up fails too, so no fallback lookup can make it "not there".
                    code, out, err = self.run_cli(self._lookup_fails(policy, tools, account, lookup), "--yes", "--no-pr")
                    self.assertEqual((code, tools.changes()), (3, []), f"{account}: {said}; lookup {lookup}")
                    self.assertIn("could not read", err)

    @staticmethod
    def _lookup_fails(policy, tools, account, lookup):
        """`policy`, with every lookup of `account` itself (describe) answering `lookup`."""
        def run(argv, stdin=None):
            if argv[:4] == SA_DESCRIBE and account in argv:
                tools.calls.append(argv)
                return lookup
            return policy(argv, stdin)
        return run


class Show(GcloudCase):
    """--show never reports nobody or no keys from an answer it could not read."""

    def show(self, run):
        return self.run_cli(run, "--show")

    def test_a_bad_policy_or_key_list_is_never_none(self):
        bad_keys = (*BAD_ANSWERS[:2], ("an object", (0, "{}", "")), *BAD_ANSWERS[3:])
        for starts, answers, name in ((SA_POLICY, POLICY_ANSWERS, "who may act as it"), (KEYS, bad_keys, "keys"),
                                      (["gcloud", "projects", "get-iam-policy"], POLICY_ANSWERS, "roles on the project")):
            for what, answer in answers:
                tools = FakeTools(set_up=True)
                code, out, _err = self.show(answering(tools, starts, answer))
                self.assertEqual(code, G.DENIED, f"{name}: {what}")
                self.assertIn(f"{name}: could not be read", out, f"{name}: {what}")
                if name == "keys":
                    self.assertNotIn("keys: none", out, what)

    def _unread(self, answers):
        for starts, name in ((SA_POLICY, "who may act as it"), (["gcloud", "projects", "get-iam-policy"], "roles on the project")):
            for what, answer in answers:
                tools = FakeTools(set_up=True)
                code, out, err = self.show(answering(tools, starts, answer))
                self.assertEqual(code, G.DENIED, f"{name}: {what}")
                self.assertIn(f"{name}: could not be read", out, f"{name}: {what}")
                self.assertNotIn("Traceback", err + out, what)

    def test_a_logtype_not_a_string_is_unread(self):
        self._unread(LOG_TYPE_NOT_A_STRING)

    def test_a_condition_empty_or_not_strings_is_unread(self):
        self._unread(CONDITION_NOT_WHOLE)

    def test_a_whole_condition_is_still_read(self):
        """A condition as Google gives it (title and expression, a description too) is still read: the
        role is said to be held under a condition, and --show succeeds."""
        for condition in ('{"title": "weekdays", "expression": "request.time.getDayOfWeek() < 5"}',
                          '{"title": "weekdays", "description": "Mon to Fri", "expression": "request.time.getDayOfWeek() < 5"}'):
            answer = ('{"version": 3, "bindings": [{"role": "roles/viewer", "members": ["serviceAccount:%s"], "condition": %s}], "etag": "ACAB"}'
                      % (EMAIL, condition))
            tools = FakeTools(set_up=True)
            code, out, _err = self.show(answering(tools, ["gcloud", "projects", "get-iam-policy"], (0, answer, "")))
            self.assertEqual(code, 0, f"{condition}: {out}")
            self.assertIn("roles/viewer (under a condition)", out, condition)

    def test_an_error_when_the_account_lookup_fails_too_is_not_none(self):
        for lookup in ((1, "", DENIED), (1, "", UNAVAILABLE), (0, "", ""), (0, "[]", "")):
            for starts, name in ((SA_POLICY, "who may act as it"), (KEYS, "keys")):
                tools = FakeTools(set_up=True)
                code, out, _err = self.show(self._both(tools, starts, lookup))
                self.assertEqual(code, G.DENIED, f"{name}, lookup {lookup}")
                self.assertIn(f"{name}: could not be read", out)
                self.assertNotIn("the account is not there", out)

    def _both(self, tools, starts, lookup):
        def run(argv, stdin=None):
            if argv[:len(starts)] == starts:
                tools.calls.append(argv)
                return 1, "", NOT_FOUND
            if argv[:4] == SA_DESCRIBE:
                tools.calls.append(argv)
                return lookup
            return tools(argv, stdin)
        return run

    def test_an_account_google_says_is_not_there_is_said(self):
        tools = FakeTools(set_up=True)

        def run(argv, stdin=None):
            if argv[:4] == SA_DESCRIBE or argv[:4] == SA_POLICY or argv[:5] == KEYS:
                tools.calls.append(argv)
                return 1, "", NOT_FOUND
            return tools(argv, stdin)
        code, out, _err = self.show(run)
        self.assertEqual(code, 0, out)
        self.assertIn("who may act as it: nobody: the account is not there", out)
        self.assertIn("keys: none: the account is not there", out)
        self.assertTrue(any(c[:4] == SA_DESCRIBE and EMAIL in c for c in tools.calls), "the account itself was looked up")

    def test_the_project_policy_not_found_is_unread(self):
        """The project is the one being shown: NOT_FOUND on its policy (Google answers a project it
        does not know with a denial, not NOT_FOUND) is a read that failed, never "not there"."""
        tools = FakeTools(set_up=True)
        code, out, _err = self.show(answering(tools, ["gcloud", "projects", "get-iam-policy"],
                                              (1, "", "ERROR: (gcloud.projects.get-iam-policy) NOT_FOUND: Requested entity was not found.")))
        self.assertEqual(code, G.DENIED, out)
        self.assertIn("roles on the project: could not be read", out)
        self.assertNotIn("the project is not there", out)

    def test_an_empty_policy_is_still_nobody(self):
        """What Google gives for a policy with no bindings, `{"etag": "ACAB"}` (with `version` too,
        or the stand-in's `{"bindings": []}`), is read as giving nothing, as before."""
        for answer in ('{"etag": "ACAB"}', '{"version": 1, "etag": "BwXhqDxyz"}', '{"bindings": []}', '{"version": 3, "etag": "ACAB"}',
                       '{"auditConfigs": [{"service": "allServices", "auditLogConfigs": [{"logType": "DATA_READ"}]}], "etag": "ACAB"}',
                       '{"auditConfigs": [{"service": "storage.googleapis.com", "auditLogConfigs": [{"logType": "ADMIN_READ"}, '
                       '{"logType": "DATA_WRITE", "exemptedMembers": ["user:a@example.com"]}]}], "etag": "ACAB"}'):
            tools = FakeTools(set_up=True)
            code, out, _err = self.show(answering(tools, SA_POLICY, (0, answer, "")))
            self.assertEqual(code, 0, f"{answer}: {out}")
            self.assertIn("who may act as it: nobody", out, answer)

    def test_a_whole_answer_is_still_said(self):
        tools = FakeTools(set_up=True)
        tools.keys = [{"name": "k1"}]
        code, out, _err = self.show(tools)
        self.assertEqual(code, 0, out)
        self.assertIn("keys: 1 user-managed key(s)", out)


if __name__ == "__main__":
    unittest.main()
