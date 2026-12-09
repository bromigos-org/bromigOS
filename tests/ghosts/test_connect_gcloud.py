"""`bromigos connect gcloud`: a company's own Google Cloud identity, set up once, against a
stand-in gcloud, kubectl, git and gh (no project, no cluster, no network).

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_connect_gcloud.py
"""
import contextlib
import copy
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from test_connect import CONNECT
from test_ghosts import G  # noqa: F401

import bromigos_gcloud_connect as GC

SUBJECT = "system:serviceaccount:agent-broker:agent-broker"
ISSUER = "https://kubernetes.default.svc.cluster.local"
JWKS = {"keys": [{"kty": "RSA", "alg": "RS256", "use": "sig", "kid": "key-one", "n": "AQAB" * 8, "e": "AQAB"}]}
FILE = {
    "company": "example-co", "namespace": "agent-broker",
    "setup": {"pool": "lab-pool", "provider": "example-co-broker", "service_account": "lab-operator", "issuer": ISSUER, "subject": SUBJECT},
    "roles": {"read": ["roles/monitoring.viewer", "roles/run.viewer"],
              "act": {"id": "labOperator", "title": "Lab operator", "description": "acts", "permissions": ["run.services.update", "run.services.get"]},
              "run_as": [], "billing_dataset": "", "subscriptions": ["alerts-lab"]},
    "broker": {"project": "example-prod", "pool": "lab-pool", "provider": "example-co-broker", "managed": "lab", "held": True, "jwks_kids": [],
               "acts": {"switch": "on", "topics": ["lab-events"]}},
}
EMAIL = "lab-operator@example-prod.iam.gserviceaccount.com"
PRINCIPAL = f"principal://iam.googleapis.com/projects/123456789012/locations/global/workloadIdentityPools/lab-pool/subject/{SUBJECT}"


class FakeTools:
    """gcloud, kubectl, git and gh as the command runs them: a project that starts empty
    (or set up), and every call kept."""

    def __init__(self, set_up=False):
        self.calls = []
        self.set_up = set_up
        self.fail = None
        self.fail_said = "PERMISSION_DENIED: not allowed"
        self.testable = [{"name": "run.services.get", "customRolesSupportLevel": "SUPPORTED"},
                         {"name": "run.services.update", "customRolesSupportLevel": "TESTING"}]
        self.signed_in = "founder@example.com"
        self.accounts = []          # the project's service accounts (`iam service-accounts list`)
        self.acting = {"job-runtime"}   # accounts the identity may act as already (serviceAccountUser)
        self.conditional = set()    # ... only under a condition

    def __call__(self, argv, stdin=None):
        self.calls.append(argv)
        line = " ".join(argv)
        if self.fail and self.fail in line:
            return 1, "", self.fail_said
        if argv[:3] == ["kubectl", "get", "--raw"]:
            return 0, json.dumps({"issuer": ISSUER} if "openid-configuration" in argv[3] else JWKS), ""
        if argv[:4] == ["gcloud", "config", "get-value", "account"]:
            return 0, self.signed_in + "\n", ""
        if argv[:3] == ["gcloud", "projects", "describe"]:
            return 0, json.dumps({"projectNumber": "123456789012"}), ""
        if argv[:3] == ["gcloud", "services", "list"]:
            names = ["iam.googleapis.com", "iamcredentials.googleapis.com", "sts.googleapis.com"] if self.set_up else ["iam.googleapis.com"]
            return 0, json.dumps([{"config": {"name": n}} for n in names]), ""
        if "describe" in argv and not self.set_up:
            return 1, "", "NOT_FOUND"
        if argv[:5] == ["gcloud", "iam", "workload-identity-pools", "providers", "describe"]:
            return 0, json.dumps({"oidc": {"issuerUri": ISSUER, "jwksJson": json.dumps(JWKS)}, "attributeCondition": f"assertion.sub == '{SUBJECT}'",
                                  "attributeMapping": {"google.subject": "assertion.sub"}}), ""
        if argv[:4] == ["gcloud", "iam", "roles", "describe"]:
            return 0, json.dumps({"includedPermissions": ["run.services.get", "run.services.update"]}), ""
        if argv[:3] == ["gcloud", "projects", "get-iam-policy"]:
            bindings = [{"role": r, "members": [f"serviceAccount:{EMAIL}"]} for r in
                        ("roles/monitoring.viewer", "roles/run.viewer", "projects/example-prod/roles/labOperator")] if self.set_up else []
            return 0, json.dumps({"bindings": bindings}), ""
        if argv[:4] == ["gcloud", "run", "services", "list"]:
            return 0, json.dumps([{"spec": {"template": {"spec": {"serviceAccountName": "api-runtime@example-prod.iam.gserviceaccount.com"}}}},
                                  {"spec": {"template": {"spec": {}}}}]), ""
        if argv[:4] == ["gcloud", "run", "jobs", "list"]:
            return 0, json.dumps([{"spec": {"template": {"spec": {"template": {"spec": {"serviceAccountName": "job-runtime@example-prod.iam.gserviceaccount.com"}}}}}}]), ""
        if argv[:4] == ["gcloud", "iam", "service-accounts", "list"]:
            return 0, json.dumps([{"email": a} for a in self.accounts]), ""
        if argv[:4] == ["gcloud", "iam", "service-accounts", "get-iam-policy"] and EMAIL not in argv:
            name = argv[4].split("@", 1)[0]
            users = [{"role": "roles/iam.serviceAccountUser", "members": [f"serviceAccount:{EMAIL}"]}] if name in self.acting else []
            users += [{"role": "roles/iam.serviceAccountUser", "members": [f"serviceAccount:{EMAIL}"], "condition": {"title": "weekdays"}}
                      ] if name in self.conditional else []
            return 0, json.dumps({"bindings": users}), ""
        if argv[:4] == ["gcloud", "iam", "service-accounts", "get-iam-policy"]:
            return 0, json.dumps({"bindings": [{"role": "roles/iam.workloadIdentityUser", "members": [PRINCIPAL]}] if self.set_up else []}), ""
        if argv[:4] == ["gcloud", "pubsub", "subscriptions", "get-iam-policy"]:
            return 0, json.dumps({"bindings": [{"role": "roles/pubsub.subscriber", "members": [f"serviceAccount:{EMAIL}"]}] if self.set_up else []}), ""
        if argv[:4] == ["gcloud", "pubsub", "topics", "get-iam-policy"]:
            sender = ("serviceAccount:gmail-api-push@system.gserviceaccount.com" if "mail" in argv[4]
                      else "serviceAccount:service-123456789012@gcp-sa-monitoring-notification.iam.gserviceaccount.com")
            return 0, json.dumps({"bindings": [{"role": "roles/pubsub.publisher", "members": [sender]}] if self.set_up else []}), ""
        if argv[:5] == ["gcloud", "beta", "monitoring", "channels", "list"]:
            return 0, json.dumps([{"name": "projects/example-prod/notificationChannels/9", "type": "pubsub",
                                   "labels": {"topic": "projects/example-prod/topics/agent-alerts"}}] if self.set_up else []), ""
        if argv[:3] == ["gcloud", "essential-contacts", "list"]:
            return 0, json.dumps([{"name": "projects/123456789012/contacts/77", "email": "agents@example.org",
                                   "notificationCategorySubscriptions": ["BILLING", "LEGAL"]}] if self.set_up else []), ""
        if argv[:3] == ["gcloud", "iam", "list-testable-permissions"]:
            return 0, json.dumps(self.testable), ""
        if argv[:5] == ["gcloud", "iam", "service-accounts", "keys", "list"]:
            return 0, "[]", ""
        if argv[:2] == ["git", "-C"] and "remote" in argv:
            return 0, "git@github.com:example-org/lab.git\n", ""
        if argv[:3] == ["gh", "pr", "create"]:
            return 0, "https://github.com/example-org/lab/pull/7\n", ""
        if "describe" in argv:
            return 0, "{}", ""
        return 0, "", ""

    def changes(self):
        return [c for c in self.calls if c[0] == "gcloud" and any(w in c for w in ("create", "create-oidc", "update-oidc", "enable", "update",
                                                                                   "add-iam-policy-binding", "remove-iam-policy-binding", "undelete"))]


class GcloudCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.lab = self.dir.name
        os.makedirs(os.path.join(self.lab, GC.FILE_DIR))
        self.write(FILE)

    def write(self, doc):
        self.path = os.path.join(self.lab, GC.FILE_DIR, "example-co.json")
        with open(self.path, "w", encoding="utf-8") as handle:
            json.dump(doc, handle)

    def read(self):
        with open(self.path, encoding="utf-8") as handle:
            return json.load(handle)

    def run_cli(self, tools, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = CONNECT.gcloud(["--company", "example-co", "--project", "example-prod", "--lab-repo", self.lab, *argv], run=tools)
        return code, out.getvalue(), err.getvalue()


class ConnectGcloud(GcloudCase):
    def test_check_shows_every_change_and_makes_none(self):
        tools = FakeTools()
        code, out, err = self.run_cli(tools, "--check")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(tools.changes(), [], "a dry run changes nothing")
        for words in ("turn on 2 Google API(s): iamcredentials.googleapis.com, sts.googleapis.com (the token exchange)", "make the workload identity pool lab-pool",
                      "make the OIDC provider example-co-broker", "key-one", "make the service account " + EMAIL, "make the custom role labOperator",
                      "give it roles/monitoring.viewer", "give it projects/example-prod/roles/labOperator", "roles/iam.workloadIdentityUser for " + PRINCIPAL,
                      "pull the subscription alerts-lab", "make the topic lab-events", "Checked only: nothing was changed", "founder@example.com",
                      "roles/billing.viewer"):
            self.assertIn(words, out)
        self.assertEqual(self.read(), FILE, "and the file is as it was")

    def test_yes_makes_them_records_them_and_opens_the_pull_request(self):
        tools = FakeTools()
        code, out, err = self.run_cli(tools, "--yes")
        self.assertEqual((code, err), (0, ""), out)
        provider = next(c for c in tools.calls if "create-oidc" in c)
        self.assertIn(f"--attribute-condition=assertion.sub == '{SUBJECT}'", provider)
        self.assertIn("--attribute-mapping=google.subject=assertion.sub", provider)
        self.assertIn(f"--issuer-uri={ISSUER}", provider)
        jwk_flag = next(a for a in provider if a.startswith("--jwk-json-path="))
        self.assertNotIn("{jwks}", jwk_flag, "the public keys went in a file of their own")
        binding = next(c for c in tools.calls if "add-iam-policy-binding" in c and "--role=roles/iam.workloadIdentityUser" in c)
        self.assertIn(f"--member={PRINCIPAL}", binding, "one principal, never a principalSet")
        role = next(c for c in tools.calls if c[:4] == ["gcloud", "iam", "roles", "create"])
        self.assertIn("--permissions=run.services.get,run.services.update", role)
        broker = self.read()["broker"]
        self.assertEqual((broker["held"], broker["project_number"], broker["service_account"], broker["jwks_kids"]),
                         (False, "123456789012", EMAIL, ["key-one"]))
        self.assertIn(["gh", "pr", "create", "--repo", "example-org/lab", "--head", "gcp-connect-example-co", "--title",
                       "example-co: its Google Cloud identity is connected (example-prod)"], [c[:9] for c in tools.calls])
        self.assertIn("https://github.com/example-org/lab/pull/7", out)

    def test_run_again_on_a_project_that_is_set_up_changes_nothing(self):
        tools = FakeTools(set_up=True)
        code, out, _err = self.run_cli(tools, "--yes", "--no-pr")
        self.assertEqual(code, 0)
        self.assertIn("Nothing to change in the project", out)
        self.assertEqual(tools.changes(), [])

    def test_a_role_the_file_no_longer_lists_is_taken_away_and_rotated_keys_are_uploaded(self):
        doc = copy.deepcopy(FILE)
        doc["roles"]["read"] = ["roles/monitoring.viewer"]
        self.write(doc)
        tools = FakeTools(set_up=True)
        rotated = {"keys": [dict(JWKS["keys"][0], kid="key-two")]}
        jwks = os.path.join(self.lab, "jwks.json")
        with open(jwks, "w", encoding="utf-8") as handle:
            json.dump(rotated, handle)
        code, out, _err = self.run_cli(tools, "--check", "--jwks", jwks)
        self.assertEqual(code, 0)
        self.assertIn("take roles/run.viewer away", out)
        self.assertIn("keys key-one to key-two", out)

    def test_refusals(self):
        tools = FakeTools()
        tools.signed_in = ""
        self.assertEqual(self.run_cli(tools, "--check")[0], G.DENIED, "no gcloud sign-in on this computer")
        for bad_role in ("roles/owner", "roles/iam.serviceAccountAdmin", "roles/secretmanager.secretAccessor", "roles/billing.admin"):
            doc = copy.deepcopy(FILE)
            doc["roles"]["read"] = [bad_role]
            self.write(doc)
            code, _out, err = self.run_cli(FakeTools(), "--check")
            self.assertEqual(code, G.BAD, bad_role)
            self.assertIn("never given", err)
        doc = copy.deepcopy(FILE)
        doc["roles"]["act"]["permissions"] = ["run.services.delete"]
        self.write(doc)
        self.assertEqual(self.run_cli(FakeTools(), "--check")[0], G.BAD)
        self.write(dict(FILE, broker=dict(FILE["broker"], managed="external")))
        self.assertIn("own Terraform", self.run_cli(FakeTools(), "--check")[2])
        self.write(FILE)
        private = os.path.join(self.lab, "private.json")
        with open(private, "w", encoding="utf-8") as handle:
            json.dump({"keys": [dict(JWKS["keys"][0], d="secret")]}, handle)
        self.assertIn("private key", self.run_cli(FakeTools(), "--check", "--jwks", private)[2])
        self.assertEqual(CONNECT.gcloud(["--company", "example-co", "--project", "Bad_Project"], run=FakeTools()), G.BAD)
        code, _out, err = self.run_cli(FakeTools(), "--check", "--lab-repo", os.path.join(self.lab, "nowhere"))
        self.assertEqual(code, G.BAD)
        self.assertIn("give --lab-repo", err)

    def test_a_failed_step_stops_and_says_what_is_left(self):
        tools = FakeTools()
        tools.fail = "roles create"
        code, _out, err = self.run_cli(tools, "--yes")
        self.assertEqual(code, 3)
        self.assertIn("make the custom role labOperator (2 permissions), failed", err)
        self.assertIn("run the command again", err)
        self.assertTrue(self.read()["broker"]["held"], "nothing recorded until every step is made")

    def events_file(self):
        doc = copy.deepcopy(FILE)
        doc["roles"]["events"] = [{"topic": "agent-alerts", "subscription": "agent-alerts-lab", "sender": "monitoring", "channel": True},
                                  {"topic": "agents-mail", "subscription": "agents-mail-lab", "sender": "gmail", "channel": False}]
        self.write(doc)

    def test_the_event_bus_plumbing_is_made_here_never_by_the_identity(self):
        self.events_file()
        tools = FakeTools()
        code, out, err = self.run_cli(tools, "--yes", "--no-pr")
        self.assertEqual((code, err), (0, ""), out)
        made = [" ".join(c) for c in tools.changes()]
        for words in ("pubsub topics create agent-alerts", "pubsub topics create agents-mail",
                      "pubsub subscriptions create agent-alerts-lab --topic=agent-alerts --ack-deadline=60 --message-retention-duration=7d "
                      "--expiration-period=never",
                      "pubsub topics add-iam-policy-binding agent-alerts --member=serviceAccount:service-123456789012@gcp-sa-monitoring-notification"
                      ".iam.gserviceaccount.com --role=roles/pubsub.publisher",
                      "pubsub topics add-iam-policy-binding agents-mail --member=serviceAccount:gmail-api-push@system.gserviceaccount.com "
                      "--role=roles/pubsub.publisher",
                      f"pubsub subscriptions add-iam-policy-binding agents-mail-lab --member=serviceAccount:{EMAIL} --role=roles/pubsub.subscriber",
                      "beta monitoring channels create --display-name=Agents' event bus --type=pubsub "
                      "--channel-labels=topic=projects/example-prod/topics/agent-alerts"):
            self.assertTrue(any(words in m for m in made), words)
        self.assertEqual(sum(1 for m in made if "channels create" in m), 1, "a channel only for the alerts")
        role = next(c for c in tools.calls if c[:4] == ["gcloud", "iam", "roles", "create"])
        self.assertIn("--permissions=run.services.get,run.services.update", role, "the identity's own role gains nothing")
        self.assertIn("make the alerts' Pub/Sub notification channel to agent-alerts", out)

    def test_meets_events_topic_is_published_to_by_meet_alone_with_workspace_events_on(self):
        """A call's notices (agents docs/google.md, "Within minutes of a
        call"): Meet's push account publishes, the identity pulls, and the
        Workspace Events API the broker subscribes through is turned on."""
        doc = copy.deepcopy(FILE)
        doc["roles"]["events"] = [{"topic": "meet-events", "subscription": "meet-events-lab", "sender": "meet", "channel": False}]
        self.write(doc)
        tools = FakeTools()
        code, out, err = self.run_cli(tools, "--yes", "--no-pr")
        self.assertEqual((code, err), (0, ""), out)
        made = [" ".join(c) for c in tools.changes()]
        for words in ("pubsub topics create meet-events",
                      "pubsub subscriptions create meet-events-lab --topic=meet-events --ack-deadline=60",
                      "pubsub topics add-iam-policy-binding meet-events --member=serviceAccount:meet-api-event-push@system.gserviceaccount.com "
                      "--role=roles/pubsub.publisher",
                      f"pubsub subscriptions add-iam-policy-binding meet-events-lab --member=serviceAccount:{EMAIL} --role=roles/pubsub.subscriber"):
            self.assertTrue(any(words in m for m in made), words)
        self.assertTrue(any("services enable" in m and "workspaceevents.googleapis.com" in m for m in made), made)
        self.assertIn("workspaceevents for meet's events", out)
        self.assertFalse(any("channels create" in m for m in made), "no alert channel for Meet's notices")

    def test_the_event_bus_set_up_changes_nothing_again(self):
        self.events_file()
        tools = FakeTools(set_up=True)
        code, out, _err = self.run_cli(tools, "--yes", "--no-pr")
        self.assertEqual(code, 0)
        self.assertEqual([c for c in tools.changes() if "pubsub" in c or "channels" in c], [], out)

    def test_a_loose_event_entry_is_refused(self):
        for entry in ({"topic": "agent-alerts", "subscription": "agent-alerts-lab", "sender": "anyone"},
                      {"topic": "agents-mail", "subscription": "agents-mail-lab", "sender": "gmail", "channel": True},
                      {"topic": "meet-events", "subscription": "meet-events-lab", "sender": "meet", "channel": True},
                      {"topic": "a b", "subscription": "agent-alerts-lab", "sender": "monitoring"}):
            doc = copy.deepcopy(FILE)
            doc["roles"]["events"] = [entry]
            self.write(doc)
            code, _out, err = self.run_cli(FakeTools(), "--check")
            self.assertEqual(code, G.BAD, entry)
            self.assertIn("roles.events", err)

    def test_the_essential_contacts_are_the_files(self):
        doc = copy.deepcopy(FILE)
        doc["roles"]["contacts"] = [{"email": "agents@example.org", "categories": ["billing", "legal", "technical"]}]
        self.write(doc)
        tools = FakeTools()
        code, out, err = self.run_cli(tools, "--yes", "--no-pr")
        self.assertEqual((code, err), (0, ""), out)
        made = [" ".join(c) for c in tools.changes()]
        self.assertTrue(any("services enable" in m and "essentialcontacts.googleapis.com" in m for m in made), made)
        self.assertTrue(any("essential-contacts create --email=agents@example.org --notification-categories=billing,legal,technical --language=en" in m
                            for m in made), made)
        tools = FakeTools(set_up=True)
        self.run_cli(tools, "--yes", "--no-pr")
        made = [" ".join(c) for c in tools.changes()]
        self.assertTrue(any("essential-contacts update 77 --notification-categories=billing,legal,technical" in m for m in made), made)
        doc["roles"]["contacts"] = [{"email": "agents@example.org", "categories": ["billing", "legal"]}]
        self.write(doc)
        tools = FakeTools(set_up=True)
        self.run_cli(tools, "--yes", "--no-pr")
        self.assertFalse([c for c in tools.changes() if "essential-contacts" in c], "the same categories again: nothing")
        doc["roles"]["contacts"] = [{"email": "agents@example.org", "categories": ["everything"]}]
        self.write(doc)
        self.assertEqual(self.run_cli(FakeTools(), "--check")[0], G.BAD)

    def test_show_says_what_it_may_do(self):
        code, out, _err = self.run_cli(FakeTools(set_up=True), "--show")
        self.assertEqual(code, 0)
        self.assertIn("roles on the project: projects/example-prod/roles/labOperator, roles/monitoring.viewer, roles/run.viewer", out)
        self.assertIn("who may act as it: " + PRINCIPAL, out)
        self.assertIn("keys: none", out)


if __name__ == "__main__":
    unittest.main()


class GcloudSaysWhy(GcloudCase):
    """The owner, 2026-12-03: "gcloud could not read the project" twice, with the id right and a fresh
    `gcloud auth login`, and nobody could see why. Every gcloud failure now quotes gcloud's own last
    lines, with anything token-shaped cut out; the project check names the account and, when gcloud
    speaks of its sign-in, says to sign in again with --force."""

    REAUTH = ("WARNING: Could not open the configuration file\n"
              "ERROR: (gcloud.projects.describe) There was a problem refreshing your current auth tokens: Reauthentication failed. "
              "cannot prompt during non-interactive execution.\n"
              "Please run:\n\n  $ gcloud auth login\n\nto obtain new credentials. ya29.a0AfB_byC" + "x" * 60 + "\n")

    def test_the_project_check_names_the_account_quotes_gcloud_and_says_force(self):
        tools = FakeTools()
        tools.fail, tools.fail_said = "projects describe", self.REAUTH
        code, _out, err = self.run_cli(tools, "--check")
        self.assertEqual(code, 3)
        self.assertIn("gcloud could not read the project example-prod, signed in as founder@example.com", err)
        self.assertIn("Reauthentication failed", err)
        self.assertIn("gcloud auth login --force", err)
        self.assertNotIn("ya29", err, "never a token")
        self.assertNotIn("WARNING: Could not open", err, "the last three lines only")

    def test_another_refusal_says_whose_project_it_may_be(self):
        tools = FakeTools()
        tools.fail, tools.fail_said = "projects describe", "ERROR: (gcloud.projects.describe) [founder@example.com] does not have permission to access projects instance [example-prod]"
        tools.signed_in = ""
        code, _out, err = self.run_cli(tools, "--check")
        self.assertNotEqual(code, 0)
        self.assertTrue("does not have permission" in err or "not signed in" in err, err)

    def test_a_failed_step_quotes_gcloud_without_a_token(self):
        tools = FakeTools()
        tools.fail, tools.fail_said = "roles create", "line one\nline two\nERROR: (gcloud.iam.roles.create) Bearer abc.def.ghi PERMISSION_DENIED\nfinal: refresh_token=1//0gSECRET"
        code, _out, err = self.run_cli(tools, "--yes")
        self.assertEqual(code, 3)
        self.assertIn("gcloud said: ERROR: (gcloud.iam.roles.create) <hidden> PERMISSION_DENIED / final: <hidden>", err)
        for secret in ("abc.def.ghi", "1//0gSECRET", "line one"):
            self.assertNotIn(secret, err)

    def test_every_call_bills_the_named_project_never_the_computers_default(self):
        """The owner's gcloud had another company's project as its default, and gcloud billed the project
        read to it: USER_PROJECT_DENIED. Every gcloud call now names the project for billing and quota."""
        tools = FakeTools()
        self.assertEqual(self.run_cli(tools, "--yes", "--no-pr")[0], 0)
        gcloud = [c for c in tools.calls if c[0] == "gcloud" and c[1:4] != ["config", "get-value", "account"]]
        self.assertTrue(gcloud)
        for call in gcloud:
            self.assertIn("--billing-project=example-prod", call, call)
        self.assertIn("--billing-project=example-prod", next(c for c in tools.calls if c[1:3] == ["projects", "describe"]))

    def test_another_default_project_is_said_in_plain_words(self):
        tools = FakeTools()
        tools.fail = "projects describe"
        tools.fail_said = ("ERROR: (gcloud.projects.describe) User [founder@example.com] does not have permission to access projects instance "
                           "[example-prod] (or it may not exist): Caller does not have required permission to use project other-prod. Grant the caller "
                           "the roles/serviceusage.serviceUsageConsumer role. reason: USER_PROJECT_DENIED")
        code, _out, err = self.run_cli(tools, "--check")
        self.assertEqual(code, 3)
        self.assertIn("gcloud billed the call to a project this account may not use", err)
        self.assertIn("its own default project", err)
        self.assertIn("now every call names example-prod", err)

    def test_said_keeps_the_last_lines_and_hides_tokens(self):
        self.assertEqual(GC.said("a\n\nb\nc\nd"), "b / c / d")
        self.assertEqual(GC.said("WARNING: x\nERROR: why\nmore\nand more\nlast"), "ERROR: why / more / and more", "from gcloud's ERROR line on")
        self.assertEqual(GC.said("token: eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiIxIn0.sig"), "<hidden>")
        self.assertEqual(GC.said(""), "")


class NeverWaitsUnseen(GcloudCase):
    """The owner's run sat at `gcloud iam roles create`: gcloud asked "Do you want to continue (Y/n)?"
    about permissions in testing, on a terminal it couldn't show. Now gcloud never reads this
    terminal, every call is --quiet, the plan says which permissions are in testing (and leaves out
    any a custom role can't hold), and each step says it is under way."""

    def test_every_gcloud_call_is_quiet_and_each_step_says_working(self):
        tools = FakeTools()
        code, out, _err = self.run_cli(tools, "--yes", "--no-pr")
        self.assertEqual(code, 0, out)
        for call in tools.calls:
            if call[0] == "gcloud":
                self.assertIn("--quiet", call, call)
        self.assertIn("  working: make the custom role labOperator", out)
        self.assertLess(out.index("  working: make the custom role"), out.index("  done: make the custom role"))

    def test_the_plan_says_each_read_before_it_runs(self):
        # The owner, 2026-12-08: the plan printed nothing while list-testable-permissions took a minute, and looked hung.
        tools = FakeTools()
        events = []
        real = tools.__call__

        def run(argv, stdin=None):
            events.append(("call", argv))
            return real(argv, stdin)
        _path, doc = GC.load_file(self.lab, "example-co")
        jwks = {"keys": [{"kid": "key-one"}]}
        GC.Plan(run, doc, "example-prod", doc["setup"]["issuer"], jwks, say=lambda words: events.append(("say", words))).read()
        reads = [i for i, (kind, argv) in enumerate(events) if kind == "call" and argv[0] == "gcloud" and argv[1:3] != ["config", "get-value"]]
        self.assertTrue(reads)
        for i in reads:                                                     # each read has its line, said just before it
            self.assertEqual(events[i - 1][0], "say", events[i][1])
            self.assertTrue(events[i - 1][1].startswith("  reading: "), events[i - 1][1])
        said = [w for kind, w in events if kind == "say"]
        self.assertEqual(len(said), len(reads))
        self.assertIn("  reading: which permissions a custom role may hold (about a minute)", said)
        for words in ("the project example-prod", "its APIs", "the workload identity pool lab-pool", "the OIDC provider example-co-broker",
                      f"the service account {EMAIL}", "the project's role bindings", "the topic lab-events"):
            self.assertIn(f"  reading: {words}", said)
        code, out, err = self.run_cli(FakeTools(), "--check")               # and the command prints them before its plan
        self.assertEqual((code, err), (0, ""), out)
        self.assertLess(out.index("  reading: which permissions"), out.index("change(s):"))

    def test_an_enter_typed_during_the_quiet_reads_doesnt_answer_the_yes(self):
        # The owner, 2026-12-08: an Enter pressed while the plan read for a minute answered
        # "Make these changes? [y/N]" with no. A real terminal (a pty) with that Enter typed ahead.
        import pty
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        tty = os.fdopen(slave, "r", encoding="utf-8")
        self.addCleanup(tty.close)
        os.write(master, b"\n")                                            # typed ahead, before the question

        def answer(prompt=""):
            os.write(master, b"y\n")                                       # typed once the question is asked
            return tty.readline()
        tools = FakeTools()
        with mock.patch("sys.stdin", tty), mock.patch("builtins.input", answer):
            code, out, err = self.run_cli(tools, "--no-pr")
        self.assertEqual((code, err), (0, ""), out)
        self.assertNotIn("Nothing was changed", out)
        self.assertTrue(tools.changes(), "the yes after the question is the answer, not the Enter before it")

    def test_a_piped_answer_is_never_thrown_away(self):
        tools = FakeTools()
        with mock.patch("sys.stdin", io.StringIO("y\n")), mock.patch("termios.tcflush") as flush:
            code, _out, err = self.run_cli(tools, "--no-pr")
        flush.assert_not_called()
        self.assertNotEqual(code, 0)                                         # no terminal: it says so, asks nothing

    def test_permissions_in_testing_are_said_and_unsupported_ones_left_out(self):
        tools = FakeTools()
        tools.testable = [{"name": "run.services.get", "customRolesSupportLevel": "NOT_SUPPORTED"},
                          {"name": "run.services.update", "customRolesSupportLevel": "TESTING"}]
        code, out, _err = self.run_cli(tools, "--yes", "--no-pr")
        self.assertEqual(code, 0, out)
        self.assertIn("In testing for custom roles", out)
        self.assertIn("run.services.update", out)
        self.assertIn("Left out of the custom role", out)
        role = next(c for c in tools.calls if c[:4] == ["gcloud", "iam", "roles", "create"])
        self.assertIn("--permissions=run.services.update", role, "run.services.get is left out")

    def test_the_runner_never_reads_this_terminal(self):
        status, out, _err = GC.run_program(["cat"])      # waits for input, unless it has none
        self.assertEqual((status, out), (0, ""))
        status, out, _err = GC.run_program(["cat"], stdin="given")
        self.assertEqual(out, "given")


class RuntimeAccounts(GcloudCase):
    """roles.run_as: restart and scale make a new revision, which needs
    iam.serviceAccountUser on the service's runtime account."""

    def with_run_as(self, *names):
        doc = copy.deepcopy(FILE)
        doc["roles"]["run_as"] = list(names)
        self.write(doc)

    def test_auto_gives_each_runtime_account_but_the_default_compute_one(self):
        self.with_run_as("auto")
        code, out, _err = self.run_cli(FakeTools(set_up=True), "--check")
        self.assertEqual(code, 0)
        self.assertIn("make Cloud Run revisions as api-runtime@example-prod.iam.gserviceaccount.com", out)
        self.assertNotIn("revisions as job-runtime", out, "already given: not again")
        self.assertNotIn("revisions as 123456789012-compute@developer.gserviceaccount.com", out)
        self.assertIn("run as the default", out)

    def test_default_compute_only_when_named(self):
        self.with_run_as("default-compute")
        code, out, _err = self.run_cli(FakeTools(set_up=True), "--check")
        self.assertEqual(code, 0)
        self.assertIn("revisions as 123456789012-compute@developer.gserviceaccount.com", out)
        self.with_run_as("someone@gmail.com")
        self.assertEqual(self.run_cli(FakeTools(set_up=True), "--check")[0], G.BAD)

    def runtimes(self, *names):
        return [f"{n}@example-prod.iam.gserviceaccount.com" for n in names]

    def test_a_runtime_account_the_file_no_longer_lists_is_taken_away(self):
        # The file once said `auto` (api-runtime, job-runtime); now it names api-runtime alone.
        api, job, admin = self.runtimes("api-runtime", "job-runtime", "admin-runtime")
        self.with_run_as(api)
        tools = FakeTools(set_up=True)
        tools.accounts = [EMAIL, api, job, admin, "123456789012-compute@developer.gserviceaccount.com"]
        tools.acting = {"job-runtime", "123456789012-compute"}
        code, out, _err = self.run_cli(tools, "--yes", "--no-pr")
        self.assertEqual(code, 0, out)
        made = [" ".join(c) for c in tools.changes()]
        removed = [c for c in made if "remove-iam-policy-binding" in c and "serviceAccountUser" in c]
        self.assertEqual(len(removed), 2, made)
        self.assertTrue(any(c.startswith(f"gcloud iam service-accounts remove-iam-policy-binding {job} ") for c in removed), removed)
        self.assertTrue(any("123456789012-compute@developer.gserviceaccount.com" in c for c in removed), "default compute too, never named")
        self.assertTrue(all(f"--member=serviceAccount:{EMAIL}" in c for c in removed))
        self.assertIn(f"stop it making Cloud Run revisions as {job} (roles.run_as no longer gives it)", " ".join(out.split()))
        self.assertTrue(any("add-iam-policy-binding" in c and api in c for c in made), "the one listed is given")
        self.assertFalse(any(admin in c for c in made), "never given, nothing to take away")

    def test_an_empty_run_as_takes_every_one_away_and_a_listed_one_stays(self):
        api, job = self.runtimes("api-runtime", "job-runtime")
        tools = FakeTools(set_up=True)
        tools.accounts, tools.acting = [api, job], {"api-runtime", "job-runtime"}
        self.with_run_as()
        self.assertEqual(self.run_cli(tools, "--yes", "--no-pr")[0], 0)
        self.assertEqual(sorted(c[4] for c in tools.changes() if "remove-iam-policy-binding" in c), [api, job])
        tools = FakeTools(set_up=True)
        tools.accounts, tools.acting = [api, job], {"api-runtime", "job-runtime"}
        self.with_run_as(job, api)
        code, out, _err = self.run_cli(tools, "--yes", "--no-pr")
        self.assertEqual((code, tools.changes()), (0, []), out)
        self.assertIn("Nothing to change in the project", out)

    def test_auto_keeps_what_runs_now_and_takes_away_what_no_longer_does(self):
        api, job, gone = self.runtimes("api-runtime", "job-runtime", "retired-runtime")
        self.with_run_as("auto")
        tools = FakeTools(set_up=True)
        tools.accounts, tools.acting = [api, job, gone], {"job-runtime", "retired-runtime"}
        self.assertEqual(self.run_cli(tools, "--yes", "--no-pr")[0], 0)
        self.assertEqual([c[4] for c in tools.changes() if "remove-iam-policy-binding" in c], [gone])

    def test_nothing_is_taken_away_when_auto_could_not_read_the_services(self):
        job = self.runtimes("job-runtime")[0]
        self.with_run_as("auto")
        tools = FakeTools(set_up=True)
        tools.accounts = [job]
        tools.fail = "run services list"
        code, out, _err = self.run_cli(tools, "--check")
        self.assertEqual(code, 0, out)
        self.assertNotIn("stop it making", out)
        self.assertIn("no runtime account's acting right is taken away", " ".join(out.split()))
        self.assertFalse(any(c[:4] == ["gcloud", "iam", "service-accounts", "list"] for c in tools.calls))

    def test_nothing_is_taken_away_when_the_accounts_could_not_be_read(self):
        self.with_run_as()
        tools = FakeTools(set_up=True)
        tools.fail = "service-accounts list"
        code, out, _err = self.run_cli(tools, "--check")
        self.assertEqual(code, 0, out)
        self.assertIn("The project's service accounts could not be read", " ".join(out.split()))

    def test_a_conditional_grant_is_said_not_removed(self):
        job = self.runtimes("job-runtime")[0]
        self.with_run_as()
        tools = FakeTools(set_up=True)
        tools.accounts, tools.acting, tools.conditional = [job], set(), {"job-runtime"}
        code, out, _err = self.run_cli(tools, "--check")
        self.assertEqual(code, 0, out)
        self.assertNotIn("stop it making", out)
        self.assertIn(f"It may act as {job} under a condition", " ".join(out.split()))

    def test_secret_managers_viewer_is_metadata_and_allowed(self):
        doc = copy.deepcopy(FILE)
        doc["roles"]["read"] = ["roles/secretmanager.viewer"]
        self.write(doc)
        self.assertEqual(self.run_cli(FakeTools(), "--check")[0], 0)
        doc["roles"]["read"] = ["roles/secretmanager.secretAccessor"]
        self.write(doc)
        self.assertEqual(self.run_cli(FakeTools(), "--check")[0], G.BAD)


class Apis(unittest.TestCase):
    """The Google APIs the company's reads and acts call are turned on in the
    same run, once, and said; never one that would turn Compute Engine on."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        os.makedirs(os.path.join(self.dir.name, GC.FILE_DIR))
        doc = copy.deepcopy(FILE)
        doc["broker"]["reads"] = ["traces", "image_cves", "scc_findings", "secret_ages", "gke_health", "edge_reads"]
        doc["broker"]["acts"] = {"switch": "on", "verbs": ["run_job", "pause_scheduler_job"], "topics": ["lab-events"]}
        with open(os.path.join(self.dir.name, GC.FILE_DIR, "example-co.json"), "w", encoding="utf-8") as handle:
            json.dump(doc, handle)

    def run_cli(self, tools, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = CONNECT.gcloud(["--company", "example-co", "--project", "example-prod", "--lab-repo", self.dir.name, *argv], run=tools)
        return code, out.getvalue(), err.getvalue()

    def test_the_reads_and_acts_apis_in_one_step_without_compute(self):
        tools = FakeTools(set_up=True)
        code, out, _err = self.run_cli(tools, "--yes", "--no-pr")
        self.assertEqual(code, 0, out)
        [enable] = [c for c in tools.calls if c[:3] == ["gcloud", "services", "enable"]]
        apis = [a for a in enable[3:] if not a.startswith("--")]
        self.assertEqual(apis, ["certificatemanager.googleapis.com", "cloudscheduler.googleapis.com", "cloudtrace.googleapis.com",
                                "containeranalysis.googleapis.com", "dns.googleapis.com", "run.googleapis.com", "secretmanager.googleapis.com",
                                "securitycenter.googleapis.com"])
        self.assertIn("cloudtrace for traces", out)
        self.assertIn("done: turn on 8 Google API(s)", out, "and the run says what it turned on")
        self.assertIn("Not turned on: compute.googleapis.com, container.googleapis.com", out)

    def test_already_on_is_not_asked_again(self):
        tools = FakeTools(set_up=True)
        on = ["iam.googleapis.com", "iamcredentials.googleapis.com", "sts.googleapis.com", "compute.googleapis.com", "container.googleapis.com",
              "certificatemanager.googleapis.com", "cloudscheduler.googleapis.com", "cloudtrace.googleapis.com", "containeranalysis.googleapis.com",
              "dns.googleapis.com", "run.googleapis.com", "secretmanager.googleapis.com", "securitycenter.googleapis.com"]
        real = tools.__call__

        def answer(argv, stdin=None):
            if argv[:3] == ["gcloud", "services", "list"]:
                tools.calls.append(argv)
                return 0, json.dumps([{"config": {"name": n}} for n in on]), ""
            return real(argv, stdin)
        code, out, _err = self.run_cli(answer, "--check")
        self.assertEqual(code, 0)
        self.assertNotIn("Google API(s)", out)
        self.assertNotIn("Not turned on", out)
