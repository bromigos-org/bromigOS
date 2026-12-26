"""`bromigos connect gcloud`: a binding's condition without its rule (`expression`) is not a policy
(bromigOS#811).

    PYTHONPATH=lib python3 -m unittest discover -s tests/ghosts -p test_connect_gcloud_condition_expression.py

Google's Expr (https://cloud.google.com/iam/docs/reference/rest/Shared.Types/Expr, IAM API v1,
as cited by this repository; no network in this run, Google not called live, CR-12) marks
`expression` required, and a conditional role binding is refused without it
(https://cloud.google.com/iam/docs/conditions-overview: every condition has an expression; title
and description are optional). A condition with only a title says nothing of when the role holds.
"""
import unittest

from test_connect_gcloud import EMAIL, FakeTools, GcloudCase
from test_connect_gcloud_policy_reads import SA_POLICY, answering, only_for
from test_ghosts import G

TITLE_ONLY = ('{"version": 3, "bindings": [{"role": "roles/viewer", "members": ["serviceAccount:%s"], '
              '"condition": {"title": "weekdays"}}], "etag": "ACAB"}' % EMAIL)
TITLE_AND_DESCRIPTION = ('{"version": 3, "bindings": [{"role": "roles/viewer", "members": ["serviceAccount:%s"], '
                         '"condition": {"title": "weekdays", "description": "Mon to Fri"}}], "etag": "ACAB"}' % EMAIL)


class ConditionWithoutExpression(GcloudCase):

    def test_show_exits_3_on_a_condition_with_only_a_title(self):
        for answer in (TITLE_ONLY, TITLE_AND_DESCRIPTION):
            for starts, name in ((SA_POLICY, "who may act as it"), (["gcloud", "projects", "get-iam-policy"], "roles on the project")):
                tools = FakeTools(set_up=True)
                code, out, err = self.run_cli(answering(tools, starts, (0, answer, "")), "--show")
                self.assertEqual(code, G.DENIED, f"{name}: {answer}: {out}")
                self.assertEqual(code, 3)
                self.assertIn(f"{name}: could not be read", out, name)
                self.assertNotIn("under a condition", out, name)
                self.assertNotIn("Traceback", err + out, name)

    def test_connect_stops_before_any_write(self):
        tools = FakeTools(set_up=True)
        tools.keys = []
        code, out, err = self.run_cli(only_for(tools, SA_POLICY, EMAIL, (0, TITLE_ONLY, "")), "--yes", "--no-pr")
        self.assertEqual((code, tools.changes()), (3, []))
        self.assertIn(f"who may act as {EMAIL}", err)


if __name__ == "__main__":
    unittest.main()
