"""`bromigos connect gcloud`: a company's own Google Cloud identity, set up once, against a
stand-in gcloud, kubectl, git and gh (no project, no cluster, no network).

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_connect_gcloud.py
"""
import contextlib
import copy
import io
import json
import os
import re
import subprocess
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
        self.settings = {}          # gcloud's other settings on this computer
        self.accounts = []          # the project's other service accounts (`iam service-accounts list`)
        self.mark = GC.ACCOUNT_MARK     # how the identity's account is described, once it is there
        self.pool_mark = GC.POOL_MARK
        self.role_words = "acts" + GC.ROLE_MARK
        self.apis = ["pubsub.googleapis.com"]   # on besides the exchange's, once it is set up
        self.provider_more = {}     # more of the broker's provider, or other values
        self.role_more = {}         # more of the custom role, such as `deleted`
        self.providers = []         # other providers of the pool
        self.keys = []              # keys someone made for the identity
        self.topics = {"lab-events", "agent-alerts", "agents-mail", "meet-events"} if set_up else set()
        self.subs = {"alerts-lab": "agent-alerts", **({"agent-alerts-lab": "agent-alerts", "agents-mail-lab": "agents-mail", "meet-events-lab": "meet-events"}
                                                      if set_up else {})}
        self.publisher_on = {"lab-events"} if set_up else set()     # the identity may publish to
        self.subscriber_on = {"alerts-lab"} if set_up else set()    # ... and pull
        self.roles = {}             # what an account has on the project: {address: [role]}
        self.holds = {}             # what a role holds, when a test says so
        self.on_account = {}        # more bindings on a service account: {address: [binding]}
        self.above = None           # what is given above the project; None: Google refuses to say
        self.acting = {"job-runtime"}   # accounts the identity may act as already (serviceAccountUser)
        self.conditional = set()    # ... only under a condition

    def __call__(self, argv, stdin=None):
        self.calls.append(argv)
        line = " ".join(argv)
        if self.fail and self.fail in line:
            return 1, "", self.fail_said
        if argv[:3] == ["kubectl", "get", "--raw"]:
            return 0, json.dumps({"issuer": ISSUER} if "openid-configuration" in argv[3] else JWKS), ""
        if argv[:3] == ["gcloud", "config", "list"]:
            return 0, json.dumps({"core": {"account": self.signed_in}, **self.settings}), ""
        if argv[:3] == ["gcloud", "projects", "describe"]:
            return 0, json.dumps({"projectNumber": "123456789012"}), ""
        if argv[:3] == ["gcloud", "services", "list"]:
            names = ["iam.googleapis.com", "iamcredentials.googleapis.com", "sts.googleapis.com", *self.apis] if self.set_up else ["iam.googleapis.com"]
            return 0, json.dumps([{"config": {"name": n}} for n in names]), ""
        if "describe" in argv and not self.set_up:
            return 1, "", "NOT_FOUND"
        if argv[:4] == ["gcloud", "iam", "workload-identity-pools", "list"]:
            return 0, json.dumps([{"name": "projects/123456789012/locations/global/workloadIdentityPools/lab-pool", "description": self.pool_mark,
                                   "state": "ACTIVE"}] if self.set_up else []), ""
        if argv[:3] == ["gcloud", "projects", "get-ancestors-iam-policy"]:
            return (1, "", "PERMISSION_DENIED: no") if self.above is None else (0, json.dumps(
                [{"type": "organization", "id": "1", "policy": {"bindings": self.above}}]), "")
        if argv[:4] == ["gcloud", "iam", "roles", "list"]:
            return 0, json.dumps([{"name": "projects/example-prod/roles/labOperator"}] if self.set_up else []), ""
        if argv[:4] == ["gcloud", "iam", "roles", "describe"] and argv[4] != "labOperator":
            return 0, json.dumps({"includedPermissions": self.holds.get(argv[4], ["x.y.get"])}), ""
        for group, names in (("topics", self.topics), ("subscriptions", self.subs)):
            if argv[:4] == ["gcloud", "pubsub", group, "list"]:
                return 0, json.dumps([{"name": f"projects/example-prod/{group}/{n}", **({"topic": f"projects/example-prod/topics/{self.subs[n]}"}
                                                                                        if group == "subscriptions" else {})} for n in sorted(names)]), ""
        if argv[:5] == ["gcloud", "iam", "workload-identity-pools", "providers", "list"]:
            mine = {"name": "projects/123456789012/locations/global/workloadIdentityPools/lab-pool/providers/example-co-broker"}
            return 0, json.dumps([*self.providers, {**mine, "oidc": {"issuerUri": ISSUER, "jwksJson": json.dumps(JWKS)}, "attributeCondition": f"assertion.sub == '{SUBJECT}'",
                                  "attributeMapping": {"google.subject": "assertion.sub"}, **self.provider_more}]), ""
        if argv[:4] == ["gcloud", "iam", "roles", "describe"]:
            return 0, json.dumps({"includedPermissions": ["run.services.get", "run.services.update"], "description": self.role_words,
                                  "name": "projects/example-prod/roles/labOperator", **self.role_more}), ""
        if argv[:3] == ["gcloud", "projects", "get-iam-policy"]:
            bindings = [{"role": r, "members": [f"serviceAccount:{EMAIL}"]} for r in
                        ("roles/monitoring.viewer", "roles/run.viewer", "projects/example-prod/roles/labOperator")] if self.set_up else []
            bindings += [{"role": role, "members": [f"serviceAccount:{a}"]} for a, roles in self.roles.items() for role in roles]
            return 0, json.dumps({"bindings": bindings}), ""
        if argv[:4] == ["gcloud", "run", "services", "list"]:
            return 0, json.dumps([{"spec": {"template": {"spec": {"serviceAccountName": "api-runtime@example-prod.iam.gserviceaccount.com"}}}},
                                  {"spec": {"template": {"spec": {}}}}]), ""
        if argv[:4] == ["gcloud", "run", "jobs", "list"]:
            return 0, json.dumps([{"spec": {"template": {"spec": {"template": {"spec": {"serviceAccountName": "job-runtime@example-prod.iam.gserviceaccount.com"}}}}}}]), ""
        if argv[:4] == ["gcloud", "iam", "service-accounts", "list"]:
            return 0, json.dumps([{"email": a} for a in self.accounts] + ([{"email": EMAIL, "description": self.mark}] if self.set_up else [])), ""
        if argv[:4] == ["gcloud", "iam", "service-accounts", "get-iam-policy"] and EMAIL not in argv:
            name = argv[4].split("@", 1)[0]
            users = [{"role": "roles/iam.serviceAccountUser", "members": [f"serviceAccount:{EMAIL}"]}] if name in self.acting else []
            users += [{"role": "roles/iam.serviceAccountUser", "members": [f"serviceAccount:{EMAIL}"], "condition": {"title": "weekdays", "expression": "request.time.getDayOfWeek() < 5"}}
                      ] if name in self.conditional else []
            return 0, json.dumps({"bindings": users + self.on_account.get(argv[4], [])}), ""
        if argv[:4] == ["gcloud", "iam", "service-accounts", "get-iam-policy"]:
            return 0, json.dumps({"bindings": [{"role": "roles/iam.workloadIdentityUser", "members": [PRINCIPAL]}, *self.on_account.get(EMAIL, [])] if self.set_up else []}), ""
        if argv[:4] == ["gcloud", "pubsub", "subscriptions", "get-iam-policy"]:
            return 0, json.dumps({"bindings": [{"role": "roles/pubsub.subscriber", "members": [f"serviceAccount:{EMAIL}"]}] if argv[4] in self.subscriber_on
                                  else []}), ""
        if argv[:4] == ["gcloud", "pubsub", "topics", "get-iam-policy"]:
            sender = ("serviceAccount:gmail-api-push@system.gserviceaccount.com" if "mail" in argv[4]
                      else "serviceAccount:service-123456789012@gcp-sa-monitoring-notification.iam.gserviceaccount.com")
            who = ([sender] if self.set_up and argv[4] != "lab-events" else []) + ([f"serviceAccount:{EMAIL}"] if argv[4] in self.publisher_on else [])
            return 0, json.dumps({"bindings": [{"role": "roles/pubsub.publisher", "members": who}]}), ""
        if argv[:5] == ["gcloud", "beta", "monitoring", "channels", "list"]:
            return 0, json.dumps([{"name": "projects/example-prod/notificationChannels/9", "type": "pubsub",
                                   "labels": {"topic": "projects/example-prod/topics/agent-alerts"}}] if self.set_up else []), ""
        if argv[:3] == ["gcloud", "essential-contacts", "list"]:
            return 0, json.dumps([{"name": "projects/123456789012/contacts/77", "email": "agents@example.org",
                                   "notificationCategorySubscriptions": ["BILLING", "LEGAL"]}] if self.set_up else []), ""
        if argv[:3] == ["gcloud", "iam", "list-testable-permissions"]:
            return 0, json.dumps(self.testable), ""
        if argv[:5] == ["gcloud", "iam", "service-accounts", "keys", "list"]:
            return 0, json.dumps(self.keys), ""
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

    def run_cli(self, tools, *argv, project="example-prod"):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = CONNECT.gcloud(["--company", "example-co", "--project", project, "--lab-repo", self.lab, *argv], run=tools)
        return code, out.getvalue(), err.getvalue()


class ConnectGcloud(GcloudCase):
    def test_check_shows_every_change_and_makes_none(self):
        tools = FakeTools()
        code, out, err = self.run_cli(tools, "--check")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(tools.changes(), [], "a dry run changes nothing")
        for words in ("turn on 3 Google API(s): iamcredentials.googleapis.com, sts.googleapis.com, pubsub.googleapis.com (the token exchange; pubsub for its topics and subscriptions)", "make the workload identity pool lab-pool",
                      "make the OIDC provider example-co-broker", "key-one", "make the service account " + EMAIL, "make the custom role labOperator",
                      "give it roles/monitoring.viewer", "give it projects/example-prod/roles/labOperator", "roles/iam.workloadIdentityUser for " + PRINCIPAL,
                      "pull the subscription alerts-lab", "make the topic lab-events", "Checked only: nothing was changed", "founder@example.com",
                      "roles/billing.viewer"):
            self.assertIn(words, out)
        self.assertEqual(self.read(), FILE, "and the file is as it was")

    def test_yes_makes_them_and_fills_in_the_file_of_the_checkout_it_was_given(self):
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
        self.assertIn(f"Filled in {self.path}. Commit it", out)
        self.assertEqual([c for c in tools.calls if c[0] in ("git", "gh")], [], "a checkout it was given is the person's: no branch, commit or push")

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
            self.assertIn("isn't one of the roles and permissions", err)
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
        self.assertIn("there is no helm/agent-broker/gcp/example-co.json in the lab repository", err)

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
        tools.subscriber_on = {"alerts-lab", "agent-alerts-lab", "agents-mail-lab"}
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
        self.assertIn("its acts (labOperator): run.services: get, update", out)
        self.assertTrue(out.startswith("As founder@example.com:"))

    def test_show_never_takes_an_unread_part_for_none(self):
        for fail, name in (("keys list", "keys"), ("roles describe", "its acts (labOperator)"), ("service-accounts get-iam-policy", "who may act as it"),
                           ("projects get-iam-policy", "roles on the project")):
            tools = FakeTools(set_up=True)
            tools.fail = fail
            code, out, _err = self.run_cli(tools, "--show")
            self.assertEqual(code, G.DENIED)
            self.assertIn(f"{name}: could not be read. gcloud said: PERMISSION_DENIED: not allowed", out)
            self.assertEqual(out.count("could not be read"), 1, "and the other parts are said")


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
        gcloud = [c for c in tools.calls if c[0] == "gcloud" and c[1:3] != ["config", "list"]]
        self.assertTrue(gcloud)
        for call in gcloud:
            self.assertIn("--billing-project=example-prod", call, call)
            self.assertIn("--account=founder@example.com", call, "the account that was shown, whatever gcloud's own becomes")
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
        for words in ("the project example-prod", "its APIs", "the project's workload identity pools", "the project's service accounts", "the project's role bindings",
                      "the project's custom roles", "the project's topics", "the project's subscriptions"):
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
        tools = FakeTools(set_up=True)
        tools.accounts = [*self.runtimes("api-runtime", "job-runtime"), "123456789012-compute@developer.gserviceaccount.com"]
        code, out, _err = self.run_cli(tools, "--check")
        self.assertEqual(code, 0)
        self.assertIn("make Cloud Run revisions as api-runtime@example-prod.iam.gserviceaccount.com", out)
        self.assertNotIn("revisions as job-runtime", out, "already given: not again")
        self.assertNotIn("revisions as 123456789012-compute@developer.gserviceaccount.com", out)
        self.assertIn("run as the default", out)

    def test_default_compute_only_when_named(self):
        self.with_run_as("default-compute")
        tools = FakeTools(set_up=True)
        tools.accounts = ["123456789012-compute@developer.gserviceaccount.com"]
        code, out, _err = self.run_cli(tools, "--check")
        self.assertEqual(code, 0)
        self.assertIn("revisions as 123456789012-compute@developer.gserviceaccount.com", out)
        tools.roles = {tools.accounts[0]: ["roles/editor"]}
        code, _out, err = self.run_cli(tools, "--yes")
        self.assertEqual((code, tools.changes()), (G.BAD, []))
        self.assertIn("its roles/editor gives nearly everything", err)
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

    def test_a_region_that_did_not_answer_is_no_answer(self):
        """gcloud says it on stderr and still ends well: what runs there must not lose its grant."""
        job = self.runtimes("job-runtime")[0]
        self.with_run_as("auto")
        tools = FakeTools(set_up=True)
        tools.accounts = [job]

        def run(argv, stdin=None):
            if argv[:4] in (["gcloud", "run", "jobs", "list"], ["gcloud", "run", "services", "list"]):
                tools.calls.append(argv)
                return 0, "[]", "WARNING: The following Cloud Run regions did not respond: us-east1. List results may be incomplete."
            return tools(argv, stdin)
        code, out, _err = self.run_cli(run, "--yes")
        self.assertEqual((code, tools.changes()), (0, []), out)
        self.assertIn("no runtime account's acting right is taken away", " ".join(out.split()))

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

    def run_cli(self, tools, *argv, project="example-prod"):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = CONNECT.gcloud(["--company", "example-co", "--project", project, "--lab-repo", self.dir.name, *argv], run=tools)
        return code, out.getvalue(), err.getvalue()

    def test_the_reads_and_acts_apis_in_one_step_without_compute(self):
        tools = FakeTools(set_up=True)
        code, out, _err = self.run_cli(tools, "--yes", "--no-pr")
        self.assertEqual(code, 0, out)
        [enable] = [c for c in tools.calls if c[:3] == ["gcloud", "services", "enable"]]
        apis = [a for a in enable[3:] if not a.startswith("--")]
        self.assertEqual(apis, ["certificatemanager.googleapis.com", "cloudscheduler.googleapis.com", "cloudtrace.googleapis.com",
                                "containeranalysis.googleapis.com", "dns.googleapis.com", "run.googleapis.com", "secretmanager.googleapis.com",
                                "securitycenter.googleapis.com"], "Pub/Sub is on already")
        self.assertIn("cloudtrace for traces", out)
        self.assertIn("done: turn on 8 Google API(s)", out, "and the run says what it turned on")
        self.assertIn("Not turned on: compute.googleapis.com, container.googleapis.com", out)

    def test_already_on_is_not_asked_again(self):
        tools = FakeTools(set_up=True)
        on = ["iam.googleapis.com", "iamcredentials.googleapis.com", "sts.googleapis.com", "compute.googleapis.com", "container.googleapis.com",
              "certificatemanager.googleapis.com", "cloudscheduler.googleapis.com", "cloudtrace.googleapis.com", "containeranalysis.googleapis.com", "pubsub.googleapis.com",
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


COUNTER = {"name": "jobs_stuck", "description": "A line said that a job is stuck.", "filter": 'jsonPayload.event = "jobs" AND jsonPayload.stuck > 0',
           "metricDescriptor": {"metricKind": "DELTA", "valueType": "INT64", "unit": "1"}}
RULE = {"displayName": "app: jobs are stuck", "combiner": "OR", "severity": "WARNING", "userLabels": {"kind": "jobs"},
        "conditions": [{"displayName": "stuck", "conditionThreshold": {
            "filter": 'resource.type = "cloud_run_revision" AND metric.type = "logging.googleapis.com/user/jobs_stuck"',
            "comparison": "COMPARISON_GT", "thresholdValue": 0, "duration": "60s"}}]}


def rule_there(**over):
    """RULE as Google gives it back: names of its own, the broker's channel, and no zero."""
    doc = copy.deepcopy(RULE)
    doc.update(name="projects/example-prod/alertPolicies/5", enabled=True, notificationChannels=["projects/example-prod/notificationChannels/9"],
               creationRecord={"mutateTime": "2026-12-18T20:00:00Z"})
    doc["conditions"][0]["name"] = "projects/example-prod/alertPolicies/5/conditions/1"
    del doc["conditions"][0]["conditionThreshold"]["thresholdValue"]
    doc.update(over)
    return doc


class AlertTools(FakeTools):
    """FakeTools for a project with counters and alerts, whose calls that read a file keep what it said."""

    def __init__(self, set_up=True, counters=(), rules=(), unknown=0):
        super().__init__(set_up)
        self.counters, self.rules, self.unknown, self.made = list(counters), list(rules), unknown, []

    def __call__(self, argv, stdin=None):
        if argv[:4] == ["gcloud", "logging", "metrics", "list"] and not (self.fail and self.fail in " ".join(argv)):
            self.calls.append(argv)
            return 0, json.dumps(self.counters), ""
        if argv[:4] == ["gcloud", "monitoring", "policies", "list"] and not (self.fail and self.fail in " ".join(argv)):
            self.calls.append(argv)
            return 0, json.dumps(self.rules), ""
        if argv[:3] == ["gcloud", "services", "list"] and self.set_up and self.fail != "services list":
            self.calls.append(argv)
            return 0, json.dumps([{"config": {"name": f"{n}.googleapis.com"}} for n in ("iam", "iamcredentials", "sts", "logging", "monitoring", "pubsub")]), ""
        if argv[:4] == ["gcloud", "monitoring", "policies", "create"] and self.unknown:
            self.calls.append(argv)
            self.unknown -= 1
            return 1, "", 'ERROR: NOT_FOUND: Cannot find metric(s) that match type = "logging.googleapis.com/user/jobs_stuck".'
        for flag in ("--config-from-file=", "--policy-from-file="):
            for a in argv:
                if a.startswith(flag):
                    with open(a[len(flag):], encoding="utf-8") as handle:
                        self.made.append(json.load(handle))
        return super().__call__(argv, stdin)


class Alerts(GcloudCase):
    def setUp(self):
        super().setUp()
        self.app = os.path.join(self.lab, "app-repo")
        os.makedirs(os.path.join(self.app, "ops", "alerts", "metrics"))
        # The repository's checkout is made by fresh_checkout, which OneCommand tests with real git.
        self.enterContext(mock.patch.object(GC, "fresh_checkout", lambda run, name, source, may_be_old, say: contextlib.nullcontext(source)))
        self.put("jobs-stuck.json", RULE)
        self.put("metrics/jobs_stuck.json", COUNTER)
        self.write(dict(FILE, alerts=[{"repo": "my-app", "path": "ops/alerts"}]))
        self.enterContext(mock.patch.dict(os.environ, {"BROMIGOS_MY_APP_REPO": self.app}))

    def put(self, name, body):
        with open(os.path.join(self.app, "ops", "alerts", name), "w", encoding="utf-8") as handle:
            json.dump(body, handle)

    def test_missing_alerts_are_in_the_plan_and_made_after_a_yes_the_counter_first(self):
        tools = AlertTools()
        code, out, err = self.run_cli(tools, "--check")
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(tools.changes(), [], "--check makes none")
        self.assertIn("  1. fill in helm/agent-broker/gcp/example-co.json", out)
        self.assertIn('  2. make the counter "jobs_stuck" (my-app ops/alerts/metrics/jobs_stuck.json)', out)
        self.assertIn('  3. make the alert "app: jobs are stuck" (my-app ops/alerts/jobs-stuck.json)', out)
        with mock.patch.object(CONNECT.sys.stdin, "isatty", lambda: True), mock.patch.object(CONNECT, "ask", lambda words: "n"):
            self.assertEqual(self.run_cli(tools)[0], G.DENIED)
        self.assertEqual(tools.changes(), [], "nor does a no")
        self.assertEqual(self.run_cli(tools, "--yes")[0], 0)
        self.assertEqual([c[1:4] for c in tools.changes()], [["logging", "metrics", "create"], ["monitoring", "policies", "create"]])
        self.assertEqual(tools.changes()[0][4], "jobs_stuck")
        self.assertEqual(tools.made, [COUNTER, RULE], "what the files say")

    def test_one_that_is_there_is_left_alone_and_said_when_it_differs(self):
        tools = AlertTools(counters=[dict(COUNTER, createTime="2026-12-18T20:00:00Z")], rules=[rule_there()])
        code, out, _err = self.run_cli(tools, "--yes")
        self.assertEqual((code, tools.changes()), (0, []), out)
        self.assertIn("Nothing to change in the project", out)
        self.assertNotIn("is there already, but", out)
        tools = AlertTools(counters=[dict(COUNTER, filter="another")], rules=[rule_there(severity="CRITICAL", enabled=False)])
        code, out, _err = self.run_cli(tools, "--yes")
        self.assertEqual((code, tools.changes()), (0, []))
        said = " ".join(out.split())
        self.assertIn('The counter "jobs_stuck" is there already, but not as my-app ops/alerts/metrics/jobs_stuck.json says (filter)', said)
        self.assertIn("jobs-stuck.json says (severity)", said)
        self.assertIn("switched off", said)

    def test_a_list_google_refuses_makes_none_rather_than_a_second_one(self):
        tools = AlertTools()
        tools.fail = "monitoring policies list"
        code, out, err = self.run_cli(tools, "--yes")
        self.assertEqual((code, tools.made), (1, [COUNTER]))
        self.assertNotIn("make the alert", out)
        self.assertIn("the project's alerts could not be read, so none is made", err)
        self.write(dict(FILE, alerts=[{"repo": "my-app", "path": "ops/alerts"}]))
        tools = AlertTools()
        tools.fail = "logging metrics list"
        with mock.patch.object(GC.time, "sleep") as sleep:
            code, _out, err = self.run_cli(tools, "--yes")
        self.assertEqual((code, tools.changes(), sleep.call_count), (1, [], 0), "nor an alert that reads one, waiting for nobody")
        self.assertIn("the project's counters could not be read", err)
        self.assertIn('the alert "app: jobs are stuck" reads jobs_stuck, which isn\'t known to be there', err)

    def test_an_alert_whose_counter_nobody_makes_is_left_out(self):
        os.remove(os.path.join(self.app, "ops", "alerts", "metrics", "jobs_stuck.json"))
        tools = AlertTools()
        code, _out, err = self.run_cli(tools, "--yes")
        self.assertEqual((code, tools.changes()), (1, []))
        self.assertIn("isn't made in this run", err)
        self.assertEqual(self.run_cli(AlertTools(counters=[COUNTER]), "--yes")[0], 0, "there already")

    def test_an_alert_google_refuses_holds_nothing_else_up(self):
        """The identity is made and the company's file filled in first; then each alert on its own."""
        self.put("another.json", dict(RULE, displayName="app: another"))
        for refuse, made in (("policies create", [COUNTER]), ("metrics create", [])):
            self.write(dict(FILE, alerts=[{"repo": "my-app", "path": "ops/alerts"}]))
            tools = AlertTools()
            plain = AlertTools.__call__

            def run(argv, stdin=None, tools=tools, refuse=refuse):
                if refuse in " ".join(argv):
                    tools.calls.append(argv)
                    return 1, "", "INVALID_ARGUMENT: refused for good"
                return plain(tools, argv, stdin)
            code, out, err = self.run_cli(run, "--yes")
            self.assertEqual((code, tools.made), (1, made), err)
            self.assertFalse(self.read()["broker"]["held"], "connected all the same")
            self.assertEqual(err.count("make the alert"), 2, "both were tried, or said")
            self.assertLess(out.index("Filled in"), out.index('working: make the counter "jobs_stuck"'))
        self.assertIn("the counter it reads was not made", err)

    def test_a_new_counter_is_waited_for_and_not_for_ever(self):
        tools = AlertTools(unknown=3)
        with mock.patch.object(GC.time, "sleep") as sleep:
            code, out, err = self.run_cli(tools, "--yes")
        self.assertEqual((code, sleep.call_count), (0, 3), err)
        self.assertEqual(out.count("waiting:"), 1)
        tools = AlertTools(unknown=10 ** 6)
        with mock.patch.object(GC.time, "sleep") as sleep:
            code, _out, err = self.run_cli(tools, "--yes")
        self.assertEqual((code, sleep.call_count * GC.KNOWN_EVERY), (1, GC.KNOWN_WITHIN))
        self.assertIn("Cannot find metric", err)

    def test_the_plan_shows_all_an_alert_says(self):
        self.put("metrics/jobs_stuck.json", dict(COUNTER, labelExtractors={"who": "EXTRACT(jsonPayload.who)"}))
        _code, out, _err = self.run_cli(AlertTools(), "--check")
        for words in (f"filter: {json.dumps(COUNTER['filter'])}", 'labelExtractors: {"who": "EXTRACT(jsonPayload.who)"}',
                      f"conditions: {json.dumps(RULE['conditions'])}", 'severity: "WARNING"'):
            self.assertIn(words, out)
        self.put("jobs-stuck.json", dict(RULE, documentation={"content": "one\n  9. nothing\x1b[2K\u202e"}))
        _code, out, _err = self.run_cli(AlertTools(), "--check")
        self.assertNotIn("\x1b", out)
        self.assertNotIn("\u202e", out)
        self.assertNotIn("\n  9. nothing", out)

    def test_a_list_of_apis_google_refuses_stops_the_run(self):
        tools = AlertTools(counters=[COUNTER], rules=[rule_there()])
        tools.fail = "services list"
        code, _out, err = self.run_cli(tools, "--yes")
        self.assertEqual((code, tools.changes()), (3, []))
        self.assertIn("could not read which Google APIs", err)

    def test_a_folder_that_is_not_there_has_none(self):
        self.write(dict(FILE, alerts=[{"repo": "my-app", "path": "ops/nothing"}]))
        code, out, err = self.run_cli(AlertTools(), "--check")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Nothing to change in the project", out)

    def test_an_unfit_file_sets_every_alert_aside_and_the_rest_goes_on(self):
        doc = dict(copy.deepcopy(FILE), alerts=[{"repo": "my-app", "path": "ops/alerts"}])
        doc["roles"]["read"] = ["roles/monitoring.viewer"]
        strategy = {"notificationChannelStrategy": [{"notificationChannelNames": ["x"]}]}
        for name, body, words in (("jobs-stuck.json", dict(RULE, notificationChannels=["x"]), "notificationChannels"),
                                  ("jobs-stuck.json", dict(RULE, alertStrategy=strategy), "names a notification channel"),
                                  ("jobs-stuck.json", dict(RULE, displayName="two\nlines"), "displayName on one line"),
                                  ("metrics/jobs_stuck.json", dict(COUNTER, name="a b"), "a counter has a name"),
                                  ("other.json", RULE, "two alerts have the same name"),
                                  ("x\x1b[1A\x1b[2K.json", RULE, "a name that isn't plain")):
            self.write(doc)
            self.put(name, body)
            tools = AlertTools()
            code, out, err = self.run_cli(tools, "--yes")
            self.assertEqual(code, 1, "not a clean end")
            self.assertIn(words, " ".join(out.split()))
            self.assertIn(words, err)
            self.assertNotIn("\x1b", out + err)
            self.assertEqual([c[:3] for c in tools.changes()], [["gcloud", "projects", "remove-iam-policy-binding"]],
                             "no alert, and the role the file no longer lists is taken away")
            os.remove(os.path.join(self.app, "ops", "alerts", name))
            self.put("jobs-stuck.json", RULE)
            self.put("metrics/jobs_stuck.json", COUNTER)

    def test_a_link_never_leads_out_of_the_repository(self):
        outside = os.path.join(self.lab, "outside")
        os.makedirs(outside)
        with open(os.path.join(outside, "x.json"), "w", encoding="utf-8") as handle:
            json.dump(dict(RULE, displayName="x"), handle)
        os.symlink(outside, os.path.join(self.app, "linked"))
        os.symlink(os.path.join(outside, "x.json"), os.path.join(self.app, "ops", "alerts", "x.json"))
        for path, words in (("linked", "is a link, or in one"), ("ops/alerts", "is not a file of its own")):
            self.write(dict(FILE, alerts=[{"repo": "my-app", "path": path}]))
            code, _out, err = self.run_cli(AlertTools(), "--yes")
            self.assertEqual(code, 1)
            self.assertIn(words, err)

    def test_a_loose_entry_and_a_project_of_two_companies_are_refused(self):
        for bad in ({"repo": "my-app", "path": "../x"}, {"repo": "my-app", "path": "/etc"}, {"repo": "a/b", "path": "ops"}, {"repo": "my-app"}, "ops"):
            self.write(dict(FILE, alerts=[bad]))
            self.assertIn("alerts is [{repo, path}]", self.run_cli(AlertTools(), "--check")[2], bad)
        self.write(FILE)
        other = os.path.join(self.lab, GC.FILE_DIR, "another-co.json")
        for body, words in (('{"broker": {"project": "example-prod"}}', "names the project example-prod too"), ("{", "can't be read"),
                            ('{"broker": {"project": "another-prod"}}', "")):
            with open(other, "w", encoding="utf-8") as handle:
                handle.write(body)
            code, _out, err = self.run_cli(AlertTools(), "--check")
            self.assertEqual(code, G.BAD if words else 0)
            self.assertIn(words, err)
        # A file that names no project: the one given is asked about all the same.
        self.write(dict(FILE, broker={k: v for k, v in FILE["broker"].items() if k != "project"}))
        tools = AlertTools()
        code, _out, err = self.run_cli(tools, "--yes", project="another-prod")
        self.assertEqual((code, tools.calls), (G.BAD, []))
        self.assertIn("names the project another-prod too", err)


class Allowed(GcloudCase):
    """What a company's file may ask for, whose gcloud does it, and what a failed read means."""

    def roles(self, **over):
        doc = copy.deepcopy(FILE)
        doc["roles"].update(over)
        self.write(doc)

    def test_only_the_listed_roles_and_permissions(self):
        for role in ("roles/storage.objectAdmin", "roles/container.clusterAdmin", "roles/compute.instanceAdmin.v1", "roles/viewer", "roles/logging.viewer",
                     "roles/storage.objectViewer", "roles/cloudfunctions.developer"):
            self.roles(read=[role])
            tools = FakeTools()
            code, _out, err = self.run_cli(tools, "--yes")
            self.assertEqual((code, tools.changes()), (G.BAD, []), role)
            self.assertIn(f"{role} isn't one of", err)
        for role in ("roles/compute.viewer", "roles/cloudtrace.user"):
            self.roles(read=[role])
            self.assertIn("is no longer given", self.run_cli(FakeTools(), "--check")[2])
        for permission in ("compute.instances.setMetadata", "container.pods.exec", "storage.objects.get", "cloudfunctions.functions.update"):
            self.roles(act=dict(FILE["roles"]["act"], permissions=[permission]))
            self.assertEqual(self.run_cli(FakeTools(), "--check")[0], G.BAD, permission)
        self.roles(read=sorted(GC.READ_ROLES), act=dict(FILE["roles"]["act"], permissions=sorted(GC.ACT_PERMISSIONS)))
        self.assertEqual(self.run_cli(FakeTools(), "--check")[0], 0)

    def test_run_as_only_the_projects_own_accounts(self):
        for account in ("runtime@another-prod.iam.gserviceaccount.com", "999999999999-compute@developer.gserviceaccount.com"):
            self.roles(run_as=[account])
            tools = FakeTools()
            code, _out, err = self.run_cli(tools, "--yes")
            self.assertEqual((code, tools.changes()), (G.BAD, []))
            self.assertIn("is not a service account of example-prod", err)
        self.roles(run_as=["auto"])

        class Elsewhere(FakeTools):
            def __call__(self, argv, stdin=None):
                if argv[:4] == ["gcloud", "run", "services", "list"]:
                    self.calls.append(argv)
                    return 0, json.dumps([{"spec": {"template": {"spec": {"serviceAccountName": "x@another-prod.iam.gserviceaccount.com"}}}}]), ""
                return super().__call__(argv, stdin)
        tools = Elsewhere()
        code, out, _err = self.run_cli(tools, "--yes")
        self.assertEqual(code, 0)
        self.assertIn("isn't an account of example-prod", " ".join(out.split()))
        self.assertFalse([c for c in tools.changes() if "x@another-prod.iam.gserviceaccount.com" in c])

    def test_a_gcloud_that_acts_as_another_identity_is_refused(self):
        for key in ("impersonate_service_account", "access_token_file", "credential_file_override"):
            tools = FakeTools()
            tools.settings = {"auth": {key: "x"}}
            for argv in (["--yes"], ["--show"]):
                code, _out, err = self.run_cli(tools, *argv)
                self.assertEqual((code, tools.changes()), (G.DENIED, []))
                self.assertIn(f"auth/{key}", err)
        tools = FakeTools()
        tools.settings = {"api_endpoint_overrides": {"iam": "https://example.com/"}}
        self.assertEqual((self.run_cli(tools, "--yes")[0], tools.changes()), (G.DENIED, []))
        for name in ("CLOUDSDK_AUTH_ACCESS_TOKEN", "CLOUDSDK_AUTH_ACCESS_TOKEN_FILE"):
            with mock.patch.dict(os.environ, {name: "ya29.secret"}):
                tools = FakeTools()
                code, out, err = self.run_cli(tools, "--yes")
                self.assertEqual((code, tools.calls), (G.DENIED, []))
                self.assertIn(f"{name} is set", err)
                self.assertNotIn("ya29", out + err)

    def test_the_plan_names_the_custom_roles_permissions(self):
        _code, out, _err = self.run_cli(FakeTools(), "--check")
        self.assertIn("make the custom role labOperator (2 permissions)\n       run.services: get, update\n       at worst: run any code as each account", out)

    def test_a_read_that_failed_stops_the_run_before_any_change(self):
        doc = copy.deepcopy(FILE)
        doc["roles"].update(run_as=["api-runtime@example-prod.iam.gserviceaccount.com"], contacts=[{"email": "agents@example.org", "categories": ["billing"]}],
                            events=[{"topic": "agent-alerts", "subscription": "agent-alerts-lab", "sender": "monitoring", "channel": True}])
        self.write(doc)
        for read in ("workload-identity-pools list", "providers list", "service-accounts list", "keys list", "list-testable-permissions", "iam roles list",
                     "roles describe labOperator", "projects get-iam-policy", f"service-accounts get-iam-policy {EMAIL}",
                     "service-accounts get-iam-policy api-runtime@", "essential-contacts list", "pubsub topics list", "pubsub subscriptions list",
                     "topics get-iam-policy agent-alerts", "subscriptions get-iam-policy", "channels list"):
            tools = FakeTools(set_up=True)
            tools.fail, tools.accounts = read, ["api-runtime@example-prod.iam.gserviceaccount.com"]
            code, _out, err = self.run_cli(tools, "--yes")
            self.assertEqual((code, tools.changes()), (3, []), read)
            self.assertIn("gcloud said: PERMISSION_DENIED: not allowed", err)
        tools = FakeTools(set_up=True)
        tools.fail, tools.fail_said = "service-accounts list", "PERMISSION_DENIED: denied on resource (or it may not exist)"
        self.assertEqual((self.run_cli(tools, "--yes")[0], tools.changes()), (3, []), "Google not saying is not Google saying no")

        def blank(argv, stdin=None):
            return (0, "", "") if "topics list" in " ".join(argv) else tools(argv, stdin)
        tools.fail, tools.accounts = None, ["api-runtime@example-prod.iam.gserviceaccount.com"]
        self.assertEqual((self.run_cli(blank, "--yes")[0], tools.changes()), (3, []), "a blank answer isn't an empty list")


class RunAsPower(GcloudCase):
    """A runtime account is judged by what its roles hold: whoever can change a service of its could use that."""
    API = "api-runtime@example-prod.iam.gserviceaccount.com"

    def tools(self, **over):
        tools = FakeTools(set_up=True)
        tools.accounts, tools.acting = [self.API, "other@example-prod.iam.gserviceaccount.com"], set()
        for key, value in over.items():
            setattr(tools, key, value)
        return tools

    def ask(self, tools, run_as):
        doc = copy.deepcopy(FILE)
        doc["roles"]["run_as"] = [run_as]
        self.write(doc)
        return self.run_cli(tools, "--yes")

    def test_what_is_refused(self):
        odd = "roles/some.harmlessName"
        acts = {"role": "roles/iam.serviceAccountTokenCreator", "members": [f"serviceAccount:{self.API}"]}
        holds = {"roles/iam.serviceAccountTokenCreator": ["iam.serviceAccounts.signBlob"], "roles/iam.serviceAccountUser": ["iam.serviceAccounts.actAs"]}
        for over, words in (
                ({"roles": {self.API: ["roles/owner"]}}, "its roles/owner gives nearly everything"), ({"roles": {self.API: ["roles/editor"]}}, "its roles/editor gives nearly everything"),
                *(({"roles": {self.API: [odd]}, "holds": {odd: ["run.services.get", held]}}, f"its {odd} holds {held}") for held in (
                    "run.services.setIamPolicy", "iam.serviceAccounts.actAs", "iam.serviceAccounts.getAccessToken", "iam.serviceAccounts.getOpenIdToken",
                    "iam.serviceAccounts.signJwt", "iam.serviceAccounts.implicitDelegation", "iam.serviceAccountKeys.create", "iam.roles.update",
                    "iam.workloadIdentityPoolProviders.create", "cloudbuild.builds.create", "deploymentmanager.deployments.update",
                    "compute.instances.setMetadata", "compute.projects.setCommonInstanceMetadata", "container.pods.exec")),
                ({"holds": holds, "on_account": {self.API: [acts]}}, "on itself holds iam.serviceAccounts.signBlob"),
                ({"holds": holds, "on_account": {"other@example-prod.iam.gserviceaccount.com": [dict(acts, role="roles/iam.serviceAccountUser")]}},
                 "on other@example-prod.iam.gserviceaccount.com holds iam.serviceAccounts.actAs"),
                ({"above": [{"role": "roles/editor", "members": [f"serviceAccount:{self.API}"], "condition": {"title": "x", "expression": "request.time.getDayOfWeek() < 5"}}]}, "its roles/editor gives nearly everything")):
            tools = self.tools(**over)
            code, _out, err = self.ask(tools, self.API)
            self.assertEqual((code, tools.changes()), (G.BAD, []), words)
            self.assertIn(words, err)
            tools = self.tools(**over)
            tools.acting = {"api-runtime"}
            code, out, _err = self.ask(tools, "auto")
            self.assertEqual(code, 0)
            self.assertRegex(" ".join(out.split()), "which is not given: .*" + re.escape(words))
            self.assertEqual([c[3:5] for c in tools.changes()], [["remove-iam-policy-binding", self.API]], "and an earlier right on it goes")

    def test_an_organisations_role_is_asked_for_there_and_refused_when_it_cannot_be_read(self):
        role = "organizations/123/roles/ops"
        tools = self.tools(roles={self.API: [role]}, holds={"ops": ["run.services.get"]})
        code, out, _err = self.ask(tools, self.API)
        self.assertEqual(code, 0, out)
        (call,) = [c for c in tools.calls if c[:5] == ["gcloud", "iam", "roles", "describe", "ops"]]
        self.assertIn("--organization=123", call)
        self.assertNotIn("--project=example-prod", call, "one or the other")
        for answer in ((1, "", "PERMISSION_DENIED: no"), (0, "", ""), (0, '{"name": "organizations/123/roles/ops"}', "")):
            tools = self.tools(roles={self.API: [role]})

            def run(argv, stdin=None, tools=tools, answer=answer):
                return answer if argv[:5] == ["gcloud", "iam", "roles", "describe", "ops"] else tools(argv, stdin)
            code, _out, err = self.ask(run, self.API)
            self.assertEqual((code, tools.changes()), (G.BAD, []), answer)
            self.assertIn(f"its {role} can't be read, so what it gives isn't known", err)

    def test_a_blank_answer_never_lets_one_pass(self):
        for blank, code_is in (("projects get-iam-policy", 3), ("run services list", 0), ("run jobs list", 0)):
            tools = self.tools(roles={self.API: ["roles/owner"]}, acting=set())

            def run(argv, stdin=None, tools=tools, blank=blank):
                return (0, "", "") if blank in " ".join(argv) else tools(argv, stdin)
            code, out, _err = self.ask(run, "auto")
            self.assertEqual((code, tools.changes()), (code_is, []), blank)
            if code_is == 0:
                self.assertIn("could not be read, so `auto` is not known in full", " ".join(out.split()))

    def test_a_right_is_never_taken_on_a_read_that_failed(self):
        """One role that can't be read for a moment, under `auto`: the run stops and says so."""
        role = "roles/some.role"
        for also, lists in ((None, True), (None, False), ("roles/editor", True)):
            tools = self.tools(roles={self.API: [role, *([also] if also else [])]}, acting={"api-runtime"})

            def run(argv, stdin=None, tools=tools, lists=lists):
                if argv[:5] == ["gcloud", "iam", "roles", "describe", role] or not lists and argv[:3] == ["gcloud", "run", "jobs"]:
                    return 1, "", "ERROR: UNAVAILABLE: 503"
                return tools(argv, stdin)
            code, out, err = self.ask(run, "auto")
            if also:
                self.assertEqual((code, [c[3] for c in tools.changes()]), (0, ["remove-iam-policy-binding"]), "known to hold too much all the same")
                continue
            self.assertEqual((code, tools.changes()), (3, []), out)
            self.assertIn(f"role {role} could not be read, so it isn't certain", err)
        # Without a right there already, it is left out and said.
        tools = self.tools(roles={self.API: [role]}, acting=set())
        code, out, _err = self.ask(lambda argv, stdin=None: (1, "", "503") if argv[:5] == ["gcloud", "iam", "roles", "describe", role] else tools(argv, stdin), "auto")
        self.assertEqual((code, tools.changes()), (0, []))
        self.assertIn("can't be read, so what it gives isn't known", " ".join(out.split()))

    def test_one_that_became_strong_loses_its_right_whatever_the_lists_say(self):
        other = "other@example-prod.iam.gserviceaccount.com"
        tools = self.tools(roles={self.API: ["roles/editor"]}, acting={"api-runtime", "other"}, fail="run jobs list")
        code, out, _err = self.ask(tools, "auto")
        self.assertEqual(code, 0, out)
        self.assertEqual([c[3:5] for c in tools.changes()], [["remove-iam-policy-binding", self.API]], f"{other} keeps its own: the lists aren't known")
        self.assertIn(f"stop it making Cloud Run revisions as {self.API} (its roles/editor gives nearly everything)", out)

    def test_what_is_given_is_said_with_its_roles(self):
        push = "roles/firebasecloudmessaging.admin"
        tools = self.tools(roles={self.API: [push, "roles/secretmanager.secretAccessor"]},
                           holds={push: ["cloudmessaging.messages.create"], "roles/secretmanager.secretAccessor": ["secretmanager.versions.access"],
                                  "roles/iam.serviceAccountUser": ["iam.serviceAccounts.actAs"]},
                           on_account={self.API: [{"role": "roles/iam.serviceAccountUser", "members": [f"serviceAccount:{self.API}"]}]})
        code, out, _err = self.ask(tools, self.API)
        self.assertEqual(code, 0, out)
        self.assertIn(f"whose roles are: {push}, roles/secretmanager.secretAccessor; it can read every secret of the project", out)
        self.assertIn("the folders and the organisation give (this account may not read that)", " ".join(out.split()))


class SomeoneElses(GcloudCase):
    """What has a name of the company's file already, and this command didn't make."""

    def test_it_is_refused_until_it_is_named(self):
        for over, name in (({"mark": "Payments"}, EMAIL), ({"role_words": "Payments"}, "labOperator"), ({"pool_mark": ""}, "lab-pool")):
            tools = FakeTools(set_up=True)
            for key, value in over.items():
                setattr(tools, key, value)
            code, _out, err = self.run_cli(tools, "--yes")
            self.assertEqual((code, tools.changes()), (3, []), name)
            self.assertIn(f"--adopt {name}", err)
            self.assertEqual(self.run_cli(tools, "--yes", "--adopt", "another")[0], 3)
            code, out, _err = self.run_cli(tools, "--yes", "--adopt", name)
            self.assertEqual(code, 0, out)
            self.assertIn(f"{name}, which this command didn't make", out)
            self.assertEqual([c[3] for c in tools.changes()], ["update"])

    def test_the_plan_says_what_an_adopted_account_is(self):
        tools = FakeTools(set_up=True)
        tools.mark, tools.keys = "Payments\x1b[2K", [{"name": "k1"}]
        tools.roles = {EMAIL: ["roles/some.role"]}
        tools.holds = {"roles/iam.serviceAccountTokenCreator": ["iam.serviceAccounts.getAccessToken"]}
        tools.on_account = {EMAIL: [{"role": "roles/iam.serviceAccountTokenCreator", "members": ["user:sam@example.com"]}]}
        _code, out, _err = self.run_cli(tools, "--check", "--adopt", EMAIL)
        self.assertNotIn("\x1b", out)
        for words in ('described as "Payments', "its roles on the project: projects/example-prod/roles/labOperator, roles/monitoring.viewer, roles/run.viewer, roles/some.role",
                      "user:sam@example.com (roles/iam.serviceAccountTokenCreator)", "keys someone made: 1", "take roles/some.role away"):
            self.assertIn(words, out)

    def test_a_pool_with_another_provider_is_refused(self):
        tools = FakeTools(set_up=True)
        base = "projects/123456789012/locations/global/workloadIdentityPools/lab-pool/providers/"
        tools.providers = [{"name": base + "ci"}]
        for argv in ([], ["--adopt", "lab-pool"]):
            code, _out, err = self.run_cli(tools, "--yes", *argv)
            self.assertEqual((code, tools.changes()), (3, []))
            self.assertIn("has other providers (ci)", err)
        tools.providers = [{"name": base + "ci", "state": "DELETED"}]
        self.assertEqual(self.run_cli(tools, "--yes")[0], 0)

    def test_a_deleted_role_is_brought_back_before_it_is_changed(self):
        tools = FakeTools(set_up=True)
        tools.role_words, tools.role_more = "Payments", {"deleted": True}
        tools.roles = {"pay@example-prod.iam.gserviceaccount.com": ["projects/example-prod/roles/labOperator"]}
        code, out, _err = self.run_cli(tools, "--yes", "--adopt", "labOperator")
        self.assertEqual(code, 0, out)
        self.assertEqual([c[3] for c in tools.changes()], ["undelete", "update"])
        self.assertIn("who else holds it: serviceAccount:pay@example-prod.iam.gserviceaccount.com", out)

    def test_the_providers_keys_and_its_switch(self):
        other = {"keys": [dict(JWKS["keys"][0], n="BBBB")]}
        for more, words, flag in (({"oidc": {"issuerUri": ISSUER, "jwksJson": json.dumps(other)}}, "(other keys under the same ids)", False),
                                  ({"disabled": True}, "it is switched off: switch it on", True)):
            tools = FakeTools(set_up=True)
            tools.provider_more = more
            code, out, _err = self.run_cli(tools, "--yes")
            self.assertEqual(code, 0)
            self.assertIn(words, out)
            (update,) = tools.changes()
            self.assertEqual((update[4], "--no-disabled" in update), ("update-oidc", flag))

    def test_a_deleted_name_is_said(self):
        tools = FakeTools(set_up=True)

        def run(argv, stdin=None):
            if argv[:4] == ["gcloud", "iam", "workload-identity-pools", "list"]:
                return 0, json.dumps([{"name": "projects/123456789012/locations/global/workloadIdentityPools/lab-pool", "state": "DELETED"}]), ""
            return tools(argv, stdin)
        code, _out, err = self.run_cli(run, "--yes")
        self.assertEqual((code, tools.changes()), (3, []))
        self.assertIn("was deleted, and Google keeps its name", err)


class TopicsAndSubscriptions(GcloudCase):
    def test_publishing_is_given_on_each_topic_alone(self):
        tools = FakeTools()
        self.assertEqual(self.run_cli(tools, "--yes")[0], 0)
        self.assertIn([*"gcloud pubsub topics add-iam-policy-binding lab-events".split(), f"--member=serviceAccount:{EMAIL}", "--role=roles/pubsub.publisher"],
                      [c[:7] for c in tools.changes()])
        doc = copy.deepcopy(FILE)
        doc["roles"]["act"]["permissions"] = ["pubsub.topics.publish"]
        self.write(doc)
        code, _out, err = self.run_cli(FakeTools(), "--check")
        self.assertEqual(code, G.BAD)
        self.assertIn("publishing is given on each topic of broker.acts.topics alone", err)

    def test_a_right_the_file_no_longer_gives_is_taken_away(self):
        tools = FakeTools(set_up=True)
        tools.publisher_on, tools.subscriber_on = {"lab-events", "agents-mail"}, {"alerts-lab", "meet-events-lab"}
        self.assertEqual(self.run_cli(tools, "--yes")[0], 0)
        self.assertEqual([c[2:5] + c[6:7] for c in tools.changes()],
                         [["topics", "remove-iam-policy-binding", "agents-mail", "--role=roles/pubsub.publisher"],
                          ["subscriptions", "remove-iam-policy-binding", "meet-events-lab", "--role=roles/pubsub.subscriber"]])

    def test_a_subscription_is_of_the_topic_it_is_named_with(self):
        doc = copy.deepcopy(FILE)
        doc["roles"]["events"] = [{"topic": "agents-mail", "subscription": "agent-alerts-lab", "sender": "gmail"}]
        self.write(doc)
        tools = FakeTools(set_up=True)
        code, _out, err = self.run_cli(tools, "--yes")
        self.assertEqual((code, tools.changes()), (G.BAD, []))
        self.assertIn("projects/example-prod/topics/agent-alerts', not of the topic agents-mail", err)
        self.write(FILE)
        tools = FakeTools()
        self.assertIn("let it pull the subscription alerts-lab (of the topic agent-alerts)", self.run_cli(tools, "--check")[1])
        tools.subs = {}
        self.assertIn("has no subscription alerts-lab", self.run_cli(tools, "--yes")[2])


class WithoutPubSub(GcloudCase):
    def test_a_project_that_uses_none_of_it_is_set_up_without_it(self):
        doc = copy.deepcopy(FILE)
        doc["roles"]["subscriptions"], doc["broker"]["acts"]["topics"] = [], []
        self.write(doc)
        tools = FakeTools(set_up=True)
        tools.apis = []
        code, out, _err = self.run_cli(tools, "--yes")
        self.assertEqual((code, tools.changes()), (0, []), out)
        self.assertEqual([c for c in tools.calls if "pubsub" in c], [])
        for named in ({"subscriptions": ["alerts-lab"]}, {}):
            doc["roles"].update(named)
            doc["broker"]["acts"]["topics"] = [] if named else ["lab-events"]
            self.write(doc)
            self.assertIn("turn on 1 Google API(s): pubsub.googleapis.com", self.run_cli(tools, "--check")[1])

    def test_two_events_may_share_a_topic(self):
        doc = copy.deepcopy(FILE)
        doc["roles"]["events"] = [{"topic": "agent-alerts", "subscription": f"lab-{n}", "sender": "monitoring", "channel": True} for n in (1, 2)]
        self.write(doc)
        tools = FakeTools()
        self.assertEqual(self.run_cli(tools, "--yes")[0], 0)
        made = [" ".join(c) for c in tools.changes()]
        for words, times in (("topics create agent-alerts", 1), ("channels create", 1), ("gcp-sa-monitoring-notification", 1), ("subscriptions create lab-", 2)):
            self.assertEqual(sum(words in c for c in made), times, words)


class ApisOff(GcloudCase):
    """A first run: while an API is off, Google can't say what is there."""

    class Tools(FakeTools):
        def __init__(self, there, slow=0):
            super().__init__(set_up=True)
            self.on, self.there, self.slow = False, there, slow

        def __call__(self, argv, stdin=None):
            line = " ".join(argv)
            if "services list" in line:
                names = ["iam", "iamcredentials", "sts", "pubsub"] + (["essentialcontacts"] if self.on else [])
                self.calls.append(argv)
                return 0, json.dumps([{"config": {"name": f"{n}.googleapis.com"}} for n in names]), ""
            if "services enable" in line:
                self.on = True
            if "essential-contacts list" in line and (not self.on or self.slow):
                self.slow -= self.on
                self.calls.append(argv)
                return 1, "", "ERROR: PERMISSION_DENIED: Essential Contacts API has not been used in project 1 before or it is disabled. reason: SERVICE_DISABLED"
            if "essential-contacts list" in line:
                self.calls.append(argv)
                return 0, json.dumps(self.there), ""
            return super().__call__(argv, stdin)

    def setUp(self):
        super().setUp()
        doc = copy.deepcopy(FILE)
        doc["roles"]["contacts"] = [{"email": "agents@example.org", "categories": ["billing"]}]
        self.write(doc)

    def made(self, tools):
        return [c[1:3] for c in tools.changes()]

    def test_nothing_there_and_the_one_yes_holds(self):
        tools, asked = self.Tools([], slow=2), []
        with (mock.patch.object(CONNECT.sys.stdin, "isatty", lambda: True), mock.patch.object(CONNECT, "ask", lambda words: asked.append(words) or "y"),
              mock.patch.object(GC.time, "sleep") as sleep):
            code, out, err = self.run_cli(tools)
        self.assertEqual((code, err, len(asked), sleep.call_count), (0, "", 1, 2), out)
        self.assertIn("Google can't say whether these are there: the project's essential contacts", " ".join(out.split()))
        self.assertEqual(self.made(tools), [["services", "enable"], ["essential-contacts", "create"]])

    def test_there_after_all_and_it_asks_again(self):
        there = [{"name": "projects/1/contacts/7", "email": "agents@example.org", "notificationCategorySubscriptions": ["BILLING"]}]
        for second, code_is in (("n", G.DENIED), ("y", 0)):
            tools, answers = self.Tools(there), ["y", second]
            with mock.patch.object(CONNECT.sys.stdin, "isatty", lambda: True), mock.patch.object(CONNECT, "ask", lambda words: answers.pop(0)):
                code, out, _err = self.run_cli(tools)
            self.assertEqual((code, answers), (code_is, []), out)
            self.assertIn("With the APIs on, there is more to say", out)
            self.assertEqual(self.made(tools), [["services", "enable"]], "no second contact")

    def test_what_is_only_seen_then_is_said_and_asked_about(self):
        """A key on the account that Google could only speak of once the API was on."""
        tools, answers = self.Tools([]), ["y", "n"]
        plain = tools.__call__

        def run(argv, stdin=None):
            if tools.on and "keys list" in " ".join(argv):
                return 0, '[{"name": "k1"}]', ""
            return plain(argv, stdin)
        with mock.patch.object(CONNECT.sys.stdin, "isatty", lambda: True), mock.patch.object(CONNECT, "ask", lambda words: answers.pop(0)):
            code, out, _err = self.run_cli(run)
        self.assertEqual((code, answers), (G.DENIED, []))
        self.assertIn("has 1 key(s) someone made", " ".join(out[out.index("there is more to say"):].split()))
        self.assertEqual(self.made(tools), [["services", "enable"]])

    def test_an_api_that_never_answers_stops(self):
        tools = self.Tools([], slow=10 ** 6)
        with mock.patch.object(GC.time, "sleep"):
            code, _out, err = self.run_cli(tools, "--yes")
        self.assertEqual((code, self.made(tools)), (3, [["services", "enable"]]))
        self.assertIn("nothing more was changed", err)

    def test_an_api_still_off_after_it_was_turned_on_stops(self):
        """Its list says off a little longer: a second plan with something unknown is never made."""
        tools = self.Tools([])
        plain = tools.__call__

        def run(argv, stdin=None):
            if "services enable" in " ".join(argv):
                tools.calls.append(argv)
                return 0, "", ""
            return plain(argv, stdin)
        with mock.patch.object(GC.time, "sleep"):
            code, _out, err = self.run_cli(run, "--yes")
        self.assertEqual((code, self.made(tools)), (3, [["services", "enable"]]))
        self.assertIn("ore was changed", err)


class OneCommand(unittest.TestCase):
    """`bromigos connect gcloud --company X` and nothing else: real git, against a lab repository
    that is a folder here; gcloud, kubectl and gh are stand-ins."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.hub, self.mine = os.path.join(self.root, "hub.git"), os.path.join(self.root, "mine")
        self.app = os.path.join(self.root, "app.git")
        settings = os.path.join(self.root, "gitconfig")
        with open(settings, "w", encoding="utf-8") as handle:
            handle.write(f'[user]\n\tname = Sam\n\temail = sam@example.com\n[init]\n\tdefaultBranch = trunk\n'
                         f'[url "{self.hub}"]\n\tinsteadOf = git@github.com:example-org/lab.git\n'
                         f'[url "{self.app}"]\n\tinsteadOf = git@github.com:example-org/my-app.git\n')
        self.enterContext(mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": settings, "GIT_CONFIG_SYSTEM": os.devnull, "BROMIGOS_HOMELAB_REPO": self.mine}))
        os.environ.pop("BROMIGOS_LAB_REPO", None)
        self.seed = seed = os.path.join(self.root, "seed")
        self.git("init", "--quiet", "--bare", self.hub)
        self.git("init", "--quiet", seed)
        self.commit(seed, FILE)
        self.git("-C", seed, "remote", "add", "origin", self.hub)
        self.git("-C", seed, "push", "--quiet", "origin", "trunk")
        # The founder's own checkout: on another branch, with work in it, and one change behind.
        self.git("clone", "--quiet", "git@github.com:example-org/lab.git", self.mine)
        self.git("-C", self.mine, "checkout", "--quiet", "-b", "my-work")
        with open(os.path.join(self.mine, "notes.txt"), "w", encoding="utf-8") as handle:
            handle.write("not committed")
        self.newest = dict(FILE, note="newer")
        self.commit(seed, self.newest)
        self.git("-C", seed, "push", "--quiet", "origin", "trunk")
        self.before = self.state()
        self.prs, self.refuse = [], ""

    def git(self, *args):
        return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout

    def commit(self, repo, doc):
        path = os.path.join(repo, GC.FILE_DIR, "example-co.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(doc, handle)
        self.git("-C", repo, "add", "-A")
        self.git("-C", repo, "commit", "--quiet", "-m", "file")

    def state(self):
        return [self.git("-C", self.mine, *a) for a in (("rev-parse", "HEAD"), ("status", "--porcelain", "--branch"), ("for-each-ref",))]

    def run_cli(self, tools, *argv):
        def run(call, stdin=None):
            if self.refuse and self.refuse in " ".join(call):
                return 1, "", "refused for the test"
            if call[0] == "git":
                return GC.run_program(call, stdin)
            if call[:3] == ["gh", "pr", "list"]:
                return 0, json.dumps(self.prs), ""
            if call[:3] == ["gh", "pr", "create"]:
                url = f"https://github.com/example-org/lab/pull/{7 + len(self.prs)}"
                self.prs.append({"url": url, "headRefName": call[call.index("--head") + 1], "isCrossRepository": False})
                return 0, url + "\n", ""
            return tools(call, stdin)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = CONNECT.gcloud(["--company", "example-co", *argv], run=run)
        self.assertEqual(self.state(), self.before, "the founder's checkout is as it was")
        return code, out.getvalue(), err.getvalue()

    def branches(self):
        return self.git("--git-dir", self.hub, "for-each-ref", "--format=%(refname:short)", "refs/heads/gcp-connect-*").split()

    def pushed(self, branch=None):
        return json.loads(self.git("--git-dir", self.hub, "show", f"{branch or self.branches()[0]}:{GC.FILE_DIR}/example-co.json"))

    def test_no_other_option_is_needed_and_the_branch_starts_at_the_newest_default(self):
        with tempfile.TemporaryDirectory() as elsewhere, contextlib.chdir(elsewhere):
            code, out, err = self.run_cli(FakeTools(), "--yes")
            self.assertEqual(os.listdir(elsewhere), [])
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("https://github.com/example-org/lab/pull/7", out)
        self.assertIn("in example-prod", out, "the project is the file's")
        (branch,) = self.branches()
        self.assertEqual(self.git("--git-dir", self.hub, "rev-parse", f"{branch}^"), self.git("--git-dir", self.hub, "rev-parse", "trunk"))
        self.assertEqual((self.pushed()["note"], self.pushed()["broker"]["held"]), ("newer", False))

    def test_the_work_in_the_given_checkout_never_counts(self):
        """Its branch may be anything: only what GitHub has as the default branch is read."""
        self.commit(self.mine, dict(FILE, note="from my work"))
        self.git("-C", self.mine, "remote", "set-head", "origin", "--delete")
        self.before = self.state()
        self.assertEqual(self.run_cli(FakeTools(), "--yes")[0], 0)
        self.assertEqual(self.pushed()["note"], "newer")

    def test_check_and_no_change_nothing(self):
        for argv, answer in ((("--check",), ""), ((), "n")):
            tools = FakeTools()
            with mock.patch.object(CONNECT.sys.stdin, "isatty", lambda: True), mock.patch.object(CONNECT, "ask", lambda words, a=answer: a):
                self.run_cli(tools, *argv)
            self.assertEqual((tools.changes(), self.prs, self.branches()), ([], [], []))

    def test_the_pull_request_is_asked_for_even_when_google_needs_nothing(self):
        tools = FakeTools(set_up=True)
        code, out, err = self.run_cli(tools)
        self.assertEqual((code, self.prs, self.branches()), (G.DENIED, [], []), "no terminal and no --yes")
        self.assertIn("nothing was changed", err)
        self.assertIn("1 change(s):\n  1. fill in helm/agent-broker/gcp/example-co.json and open the lab repository's pull request (example-org/lab,", out)
        self.assertIn("broker.held: true to false", out)
        self.assertIn('broker.project_number: null to "123456789012"', out)
        asked = []
        with mock.patch.object(CONNECT.sys.stdin, "isatty", lambda: True), mock.patch.object(CONNECT, "ask", lambda words: asked.append(words) or "y"):
            self.assertEqual(self.run_cli(tools)[0], 0)
        self.assertEqual((len(asked), len(self.prs)), (1, 1))

    def test_a_second_run_opens_the_pull_request_that_failed(self):
        for step, branches in (("push", 0), ("pr create", 1)):
            self.refuse = step
            code, _out, err = self.run_cli(FakeTools(), "--yes")
            self.assertEqual((code, len(self.branches())), (5, branches))
            self.assertIn("Run the command again", err)
        self.refuse = ""
        code, out, err = self.run_cli(FakeTools(set_up=True), "--yes")
        self.assertEqual((code, err, len(self.prs)), (0, "", 1), out)
        self.assertIn("is there already", out)
        code, out, _err = self.run_cli(FakeTools(set_up=True))
        self.assertEqual((code, len(self.prs)), (0, 1), "a third has nothing to ask and opens no second one")
        self.assertIn("pull/7", out)

    def test_a_reviewers_commits_are_never_pushed_over(self):
        self.assertEqual(self.run_cli(FakeTools(), "--yes")[0], 0)
        (branch,) = self.branches()
        theirs = os.path.join(self.root, "theirs")
        self.git("clone", "--quiet", "--branch", branch, self.hub, theirs)
        self.commit(theirs, dict(self.pushed(), note="a reviewer's"))
        self.git("-C", theirs, "push", "--quiet", "origin", branch)
        tip = self.git("--git-dir", self.hub, "rev-parse", branch)
        code, out, _err = self.run_cli(FakeTools(set_up=True), "--yes")
        self.assertEqual((code, self.git("--git-dir", self.hub, "rev-parse", branch), len(self.prs)), (0, tip, 1))
        self.assertIn("Someone has changed it: read it before you merge it", out)
        self.assertNotIn("the identity works", out)
        # The lab's file changes meanwhile: a branch of its own, and the older one is named.
        self.commit(self.seed, dict(FILE, note="newest"))
        self.git("-C", self.seed, "push", "--quiet", "origin", "trunk")
        code, out, _err = self.run_cli(FakeTools(set_up=True), "--yes")
        self.assertEqual((code, len(self.branches()), len(self.prs)), (0, 2, 2))
        self.assertIn("An earlier run's pull request is open too: https://github.com/example-org/lab/pull/7", " ".join(out.split()))
        self.assertEqual(self.git("--git-dir", self.hub, "rev-parse", branch), tip)
        # Closed, with the reviewer's change on its branch: not opened again as if it were ours.
        self.git("-C", self.seed, "reset", "--quiet", "--hard", "HEAD^")
        self.git("-C", self.seed, "push", "--quiet", "--force", "origin", "trunk")
        self.prs = []
        tools = FakeTools(set_up=True)
        code, _out, err = self.run_cli(tools, "--yes")
        self.assertEqual((code, self.prs, tools.changes()), (5, [], []))
        self.assertIn("isn't what this run would write", err)

    def test_other_files_on_the_branch_are_never_passed_on_unseen(self):
        self.refuse = "pr create"
        self.assertEqual(self.run_cli(FakeTools(), "--yes")[0], 5)
        self.refuse = ""
        (branch,) = self.branches()
        theirs = os.path.join(self.root, "theirs")
        self.git("clone", "--quiet", "--branch", branch, self.hub, theirs)
        for name in ("other.txt", "x\x1b[2K.txt"):
            with open(os.path.join(theirs, name), "w", encoding="utf-8") as handle:
                handle.write("x")
        self.git("-C", theirs, "add", "-A")
        self.git("-C", theirs, "commit", "--quiet", "-m", "more")
        self.git("-C", theirs, "push", "--quiet", "origin", branch)
        tools = FakeTools(set_up=True)
        code, _out, err = self.run_cli(tools, "--yes")
        self.assertEqual((code, self.prs, tools.changes()), (5, [], []))
        self.assertIn("it also changes 'other.txt', 'x\\x1b[2K.txt'", err)

    def test_what_github_cant_say_stops_the_run_before_google_is_changed(self):
        for step in ("ls-remote --symref", "fetch --quiet --no-tags origin", "pr list", "ls-remote --heads"):
            self.refuse = step
            tools = FakeTools()
            code, _out, err = self.run_cli(tools, "--yes")
            self.assertEqual((code, tools.changes(), self.branches()), (4, [], []), step)
            self.assertIn("nothing was changed", err)

    def test_a_look_may_read_an_old_copy_and_says_so(self):
        for step in ("ls-remote --symref", "pr list"):
            self.refuse = step
            for argv in (["--show"], ["--check"]):
                code, out, err = self.run_cli(FakeTools(), *argv)
                self.assertEqual((code, err), (0, ""), step)
                if step != "pr list":
                    self.assertIn("may be old", out)
                elif argv == ["--check"]:
                    self.assertIn("whether its pull request is open is not known", " ".join(out.split()))

    def test_the_alerts_repository_must_be_fresh_too(self):
        app, old = os.path.join(self.root, "app"), os.path.join(self.root, "old")
        self.git("init", "--quiet", "--bare", self.app)
        self.git("init", "--quiet", app)
        rule = os.path.join(app, "ops", "jobs.json")
        os.makedirs(os.path.dirname(rule))
        for name in ("old", "new"):
            with open(rule, "w", encoding="utf-8") as handle:
                json.dump(dict(RULE, displayName=name), handle)
            self.git("-C", app, "add", "-A")
            self.git("-C", app, "commit", "--quiet", "-m", name)
            self.git("-C", app, "push", "--quiet", self.app, "trunk")
            if name == "old":
                self.git("clone", "--quiet", "git@github.com:example-org/my-app.git", old)
        self.commit(self.seed, dict(FILE, alerts=[{"repo": "my-app", "path": "ops"}]))
        self.git("-C", self.seed, "push", "--quiet", "origin", "trunk")
        with mock.patch.dict(os.environ, {"BROMIGOS_MY_APP_REPO": old}):
            tools = AlertTools(counters=[COUNTER])
            self.assertEqual(self.run_cli(tools, "--yes")[0], 0)
            self.assertEqual([m["displayName"] for m in tools.made], ["new"])
            self.refuse = "my-app ls-remote"
            tools = AlertTools()
            code, _out, err = self.run_cli(tools, "--yes")
        self.assertEqual((code, tools.changes()), (4, []))
        self.assertIn("couldn't reach the my-app repository", err)

    def test_the_project_must_be_the_files_and_no_pr_needs_a_checkout(self):
        code, _out, err = self.run_cli(FakeTools(), "--project", "another-prod")
        self.assertEqual(code, G.BAD)
        self.assertIn("is for the project example-prod, not another-prod", err)
        tools = FakeTools()
        code, _out, err = self.run_cli(tools, "--no-pr", "--yes")
        self.assertEqual((code, tools.calls), (G.BAD, []))
        self.assertIn("--lab-repo DIR", err)
