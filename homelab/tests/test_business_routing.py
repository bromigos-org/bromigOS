import copy
import unittest
from pathlib import Path

from bromigos_homelab.business import adopt as A
from bromigos_homelab.business import manifest as M
from bromigos_homelab.business import render_github as R
from bromigos_homelab.business import yamltext as Y
from bromigos_homelab.business.routing import Value

FIX = Path(__file__).parent / "fixtures" / "business"


def company() -> dict[str, Value]:
    doc = M.load(FIX / "example-co.yaml")
    doc["tickets"] = {}
    doc["models"].update({
        "author": ["gpt", "local"], "second_reviewer": "gateway",
        "second_models": ["review-local", "claude-review"],
        "model_families": {"review-local": "lab"},
        "work_gpt": {"model": "gpt-primary", "fallback_models": ["gpt-backup"], "merge": "after_review",
                     "claude_for": {"labels": [], "words": []}},
        "work_local": {"model": "local-code", "merge": "after_review", "context_tokens": 65536},
    })
    doc["writers"] = {"weights": {"claude": 0, "gpt": 100}, "second_try": "important",
                      "schedules_on_claude": False, "account_week_pct": 70,
                      "lanes": {"small": {"families": ["lab", "gpt"], "labels": ["small-change"]}}}
    return doc


class RoutingTests(unittest.TestCase):
    def test_writer_and_gateway_review_policy_is_rendered(self):
        doc = company()
        self.assertEqual(M.check(doc), [])
        rendered, _ = Y.load(R.render(M.with_defaults(doc))["files"]["business.yml"])
        self.assertEqual(rendered["work_gpt"]["fallback_models"], ["gpt-backup"])
        self.assertEqual(rendered["work_local"]["context_tokens"], 65536)
        self.assertEqual(rendered["review"]["second_models"], ["review-local", "claude-review"])
        self.assertEqual(rendered["review"]["model_families"], {"review-local": "lab"})
        self.assertEqual(rendered["writers"], doc["writers"])

    def test_author_gpt_sets_cloud_share_without_silent_claude_default(self):
        doc = company()
        del doc["writers"]
        del doc["models"]["work_gpt"]["claude_for"]
        rendered = R.business_data(M.with_defaults(doc))
        self.assertEqual(rendered["writers"]["weights"], {"claude": 0, "gpt": 1})
        self.assertFalse(rendered["writers"]["schedules_on_claude"])
        self.assertEqual(rendered["work_gpt"]["claude_for"], {"labels": [], "words": []})

    def test_invalid_routing_fails_with_specific_policy_path(self):
        cases = [
            (("models", "author"), ["local"], ("models", "author")),
            (("models", "second_models"), [], ("models", "second_models")),
            (("models", "second_reviewer"), "claude", ("models", "second_models")),
            (("models", "second_models"), ["copilot-gpt-6.2-sol"], ("models", "second_models")),
            (("models", "work_gpt", "fallback_models"), ["gpt-primary"], ("models", "work_gpt", "fallback_models")),
            (("models", "work_gpt", "fallback_models"), ["claude-writer"], ("models", "work_gpt", "fallback_models")),
            (("models", "work_gpt", "fallback_models"), ["gpt6.2"], ("models", "work_gpt", "fallback_models")),
            (("models", "work_gpt", "fallback_models"), ["copilot-gpt-6.2-sol"], ("models", "work_gpt", "fallback_models")),
            (("writers", "weights"), {"claude": 0, "gpt": 0}, ("writers", "weights")),
            (("writers", "lanes", "small", "labels"), [], ("writers", "lanes", "small")),
        ]
        for path, value, expected in cases:
            with self.subTest(path=path, value=value):
                doc = company()
                parent = doc
                for key in path[:-1]:
                    parent = parent[key]
                parent[path[-1]] = value
                self.assertIn(expected, [problem.path for problem in M.check(doc)])

    def test_adoption_retains_writer_and_review_policies(self):
        doc = company()
        engine = R.business_data(M.with_defaults(doc))
        engine.update({key: copy.deepcopy(doc["models"][key]) for key in ("work_gpt", "work_local")})
        engine["writers"] = copy.deepcopy(doc["writers"])
        engine["review"].update({key: doc["models"][key] for key in ("second_models", "model_families")})
        live = A.Live(bid="example-co", control_repo="example-org/agents", business_yml=Y.dump(engine, subset=True),
                      repo={"id": 456, "owner": {"id": 123}, "name": "agents"},
                      installations=[{"app_slug": "example-agent", "app_id": 1, "id": 2}],
                      variables={"AGENT_BOT_USER_ID": "3"})
        adopted, _ = A.adopt("example-co", live)
        self.assertEqual(M.check(adopted), [])
        result = R.business_data(M.with_defaults(adopted))
        for key in ("work_gpt", "work_local", "writers", "review"):
            self.assertEqual(result[key], engine[key], key)

    def test_adopting_configured_writers_keeps_engine_default_cloud_shares(self):
        doc = company()
        engine = R.business_data(M.with_defaults(doc))
        del engine["writers"]
        engine["work_local"] = {"model": "", "merge": "after_claude"}
        live = A.Live(bid="example-co", control_repo="example-org/agents", business_yml=Y.dump(engine, subset=True),
                      repo={"id": 456, "owner": {"id": 123}, "name": "agents"},
                      installations=[{"app_slug": "example-agent", "app_id": 1, "id": 2}],
                      variables={"AGENT_BOT_USER_ID": "3"})
        adopted, _ = A.adopt("example-co", live)
        self.assertEqual(M.check(adopted), [])
        result = R.business_data(M.with_defaults(adopted))
        self.assertEqual(result["writers"]["weights"], {"claude": 1, "gpt": 0})
        self.assertNotIn("local", adopted["models"]["author"])
        self.assertEqual(result["work_local"]["model"], "")
