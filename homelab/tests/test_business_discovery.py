"""CLI identity discovery rejects mismatched API identities and performs GET only."""
import copy
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = {
    "user": {"login": "example-owner", "id": 10},
    "orgs/example-org/memberships/example-owner": {"state": "active", "role": "admin"},
    "orgs/example-org": {"login": "example-org", "id": 20, "type": "Organization"},
    "repos/example-org/agents": {"name": "agents", "id": 30, "default_branch": "develop",
                                  "owner": {"login": "example-org", "id": 20}},
    "apps/example-app": {"slug": "example-app", "id": 40, "owner": {"login": "example-org"}},
    "orgs/example-org/installations?per_page=100": [
        {"installations": [{"id": 51, "app_id": 41, "app_slug": "another-app",
                            "account": {"id": 20, "login": "example-org"}}]},
        {"installations": [{"id": 50, "app_id": 40, "app_slug": "example-app", "suspended_at": None, "permissions": {"checks":"read", "actions":"read", "statuses":"read", "metadata":"read", "contents":"write", "issues":"write", "pull_requests":"write", "organization_self_hosted_runners":"write"},
                            "account": {"id": 20, "login": "example-org"}}]},
    ],
    "users/example-app%5Bbot%5D": {"login": "example-app[bot]", "id": 60, "type": "Bot"},
}
STUB = '''#!/usr/bin/python
import json, os, pathlib, sys
args=sys.argv[1:]
assert args[:5]==['api','--hostname','github.com','--method','GET'], args
endpoint=args[5]
with open(os.environ['DISCOVERY_CALLS'],'a') as stream:
    stream.write(json.dumps(args)+'\\n')
doc=json.loads(pathlib.Path(os.environ['DISCOVERY_REPLIES']).read_text())
if endpoint not in doc:
    print('fixture private credential must not escape',file=sys.stderr)
    sys.exit(1)
print(json.dumps(doc[endpoint]))
'''


class DiscoveryTests(unittest.TestCase):
    def invoke(self, replies: dict, org: str = "example-org", runner: str = "") -> tuple[subprocess.CompletedProcess[str], list]:
        with tempfile.TemporaryDirectory() as name:
            directory = Path(name)
            gh = directory / "gh"
            gh.write_text(STUB)
            gh.chmod(0o755)
            fixtures = directory / "responses.json"
            fixtures.write_text(json.dumps(replies))
            calls = directory / "calls.jsonl"
            result = subprocess.run([str(ROOT / "bin/bromigos-business"), "discover", "--org", org,
                                     "--control-repo", "agents", "--app", "example-app", "--runner-app", runner, "--json"],
                                    env={**os.environ, "PATH": f"{directory}:/usr/bin", "DISCOVERY_REPLIES": str(fixtures),
                                         "DISCOVERY_CALLS": str(calls)}, capture_output=True, text=True, timeout=10, check=False)
            return result, [json.loads(line) for line in calls.read_text().splitlines()] if calls.exists() else []

    def test_uses_verified_ids_and_paginated_installation_with_get_only(self) -> None:
        result, calls = self.invoke(BASE)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        identity = json.loads(result.stdout)["identity"]
        self.assertEqual(identity["owner"], "example-owner")
        self.assertEqual(identity["org_id"], "20")
        self.assertEqual(identity["control_repo"]["id"], "30")
        self.assertEqual(identity["control_repo"]["default_branch"], "develop")
        self.assertEqual(identity["agent_app"], {"slug": "example-app", "app_id": 40, "installation_id": 50,
                                                 "bot_user_id": 60, "permissions": "default"})
        self.assertTrue(all(call[3:5] == ["--method", "GET"] for call in calls))

    def test_write_permissions_satisfy_reads_but_workflow_access_is_refused(self) -> None:
        replies = copy.deepcopy(BASE)
        permission = replies["orgs/example-org/installations?per_page=100"][1]["installations"][0]["permissions"]
        for name in ("checks", "actions", "statuses"):
            permission[name] = "write"
        result, _calls = self.invoke(replies)
        self.assertEqual(result.returncode, 0, result.stdout)
        permission["workflows"] = "write"
        result, _calls = self.invoke(replies)
        self.assertEqual(result.returncode, 1)
        self.assertIn("workflow-file access", json.loads(result.stdout)["blockers"][0])

    def test_mismatched_repository_owner_cannot_populate_repository_or_app(self) -> None:
        replies = copy.deepcopy(BASE)
        replies["repos/example-org/agents"]["owner"]["id"] = 999
        result, _calls = self.invoke(replies)
        response = json.loads(result.stdout)
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("control_repo", response["identity"])
        self.assertNotIn("agent_app", response["identity"])
        self.assertIn("different organisation", response["blockers"][0])

    def test_foreign_app_owner_cannot_supply_app_identity(self) -> None:
        replies = copy.deepcopy(BASE)
        replies["apps/example-app"]["owner"]["login"] = "someone-else"
        result, _calls = self.invoke(replies)
        response = json.loads(result.stdout)
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("agent_app", response["identity"])

    def test_suspended_or_wrong_org_installation_is_blocked(self) -> None:
        for field, value in (("suspended_at", "2026-01-01"), ("account", {"id": 999, "login": "example-org"})):
            with self.subTest(field=field):
                replies = copy.deepcopy(BASE)
                replies["orgs/example-org/installations?per_page=100"][1]["installations"][0][field] = value
                result, _calls = self.invoke(replies)
                response = json.loads(result.stdout)
                self.assertEqual(result.returncode, 1)
                self.assertNotIn("agent_app", response["identity"])
                self.assertIn("https://github.com/apps/example-app/installations/new", response["setup_urls"])

    def test_auth_failure_exposes_no_command_error_or_identity(self) -> None:
        result, _calls = self.invoke({})
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["identity"], {})
        self.assertNotIn("private credential", result.stdout + result.stderr)

    def test_invalid_endpoint_input_makes_no_api_request(self) -> None:
        result, calls = self.invoke(BASE, "../other-org")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(calls, [])

    def test_reuse_requires_explicit_choice_and_runner_permission(self) -> None:
        result, _calls = self.invoke(BASE, runner="example-app")
        self.assertEqual(json.loads(result.stdout)["identity"]["runner_app"]["app_id"], 40)
        replies = copy.deepcopy(BASE)
        replies["orgs/example-org/installations?per_page=100"][1]["installations"][0]["permissions"].pop("organization_self_hosted_runners")
        result, _calls = self.invoke(replies, runner="example-app")
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("runner_app", json.loads(result.stdout)["identity"])

    def test_missing_repository_permission_does_not_verify_agent(self) -> None:
        replies = copy.deepcopy(BASE)
        replies["orgs/example-org/installations?per_page=100"][1]["installations"][0]["permissions"]["contents"] = "read"
        result, _calls = self.invoke(replies)
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("agent_app", json.loads(result.stdout)["identity"])
