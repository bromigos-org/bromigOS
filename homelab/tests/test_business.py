"""bromigos business: manifests, their renders, adopt and diff (docs/business.md).

Placeholder businesses only (tests/fixtures/business): Example Co, whose engine is ours and
whose lane is in a lab, and Outside Co, which has an engine of its own and only a lab lane.
GitHub is a stand-in `gh` (fixtures/business/gh) on the PATH; the lab repository is a
fixture folder; Vault is a recorded stand-in. No network, no login.

    BROMIGOS_UPDATE_GOLDEN=1 …      rewrite tests/golden/business/ after a deliberate change
"""
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from bromigos_homelab import secretstore
from bromigos_homelab.business import adopt as A, cli, diff as D, manifest as M, provision as P, render_github as RG, render_lab as RL
from bromigos_homelab.business import yamltext as Y

HERE = Path(__file__).resolve().parent
FIX = HERE / "fixtures" / "business"
GOLDEN = HERE / "golden" / "business"
LAB = FIX / "lab"
BIN = HERE.parent / "bin" / "bromigos-business"


def text(name):
    return (FIX / name).read_text()


def golden(test, rel, actual):
    path = GOLDEN / rel
    if os.environ.get("BROMIGOS_UPDATE_GOLDEN"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(actual)
    test.assertEqual(path.read_text(), actual, f"golden {rel} (BROMIGOS_UPDATE_GOLDEN=1 rewrites it)")


def problems(src):
    """The problems a manifest's text has, as "path: message" strings (lines left out)."""
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as f:
        f.write(src)
    try:
        M.load(f.name)
    except M.ManifestError as e:
        return [f"{Y.path_text(p.path)}: {p.message}" for p in e.problems], e.problems
    finally:
        os.unlink(f.name)
    return [], []


class FakeGh:
    """The stand-in gh on the PATH, answering from fixtures/business/github/answers.json."""

    def __enter__(self):
        self.dir = tempfile.mkdtemp()
        os.symlink(FIX / "gh", os.path.join(self.dir, "gh"))
        self.log = os.path.join(self.dir, "calls.jsonl")
        self._env = mock.patch.dict(os.environ, {"PATH": self.dir + os.pathsep + os.environ.get("PATH", ""),
                                                 "FAKE_GH_ANSWERS": str(FIX / "github" / "answers.json"),
                                                 "FAKE_GH_LOG": self.log})
        self._env.start()
        return self

    def calls(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as f:
            return [json.loads(line) for line in f]

    def __exit__(self, *exc):
        self._env.stop()
        shutil.rmtree(self.dir)


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


# ------------------------------------------------------------------ the manifest
class ManifestTests(unittest.TestCase):
    def test_both_examples_are_valid(self):
        for name in ("example-co.yaml", "outside-co.yaml"):
            self.assertEqual(problems(text(name))[0], [], name)

    def test_defaults_are_filled_in(self):
        doc = M.load(FIX / "outside-co.yaml")
        self.assertEqual(doc["people"]["lead_owner"], "jo-example")         # the first owner
        self.assertEqual(doc["people"]["start_work"], [])
        self.assertEqual(doc["repos"], {"exclude": [], "include_public": False, "skip_archived": True, "skip_forks": True})
        self.assertEqual(doc["engine"]["channel"], "stable")
        self.assertEqual(doc["lab"], {"profile": "lab", "lane": {"runners": 1, "memory_per_runner": "12Gi"},
                                      "timer": False, "broker": False, "lead": False, "readers": []})
        self.assertEqual(doc["limits"], {"max_parallel_work": 2, "tick_minutes": 10})
        self.assertEqual(doc["review"]["high_risk_paths"], {"use_default": True, "add": []})
        self.assertNotIn("brodec", doc)          # no default: absent means none
        self.assertNotIn("models", doc)

    def test_unknown_keys_are_errors_at_every_level(self):
        src = text("outside-co.yaml") + "colour: blue\n"
        src = src.replace("  profile: lab\n", "  profile: lab\n  size: big\n")
        found, probs = problems(src)
        self.assertIn("colour: unknown key", found)
        self.assertIn("lab.size: unknown key", found)
        lines = {Y.path_text(p.path): p.line for p in probs}
        self.assertEqual(lines["lab.size"], src.splitlines().index("  size: big") + 1)

    def test_every_problem_at_once_with_paths(self):
        src = text("example-co.yaml")
        src = src.replace("timezone: America/Los_Angeles", "timezone: 42")
        src = src.replace("channel: stable", "channel: nightly")
        src = src.replace("runners: 2,", "runners: 99,")
        src = src.replace('id: "456"', "id: 456")
        src = src.replace("id: example-co", "id: Example_Co")
        found, _ = problems(src)
        self.assertEqual(sorted(found), sorted([
            "id: has an unexpected shape: 'Example_Co'",
            "timezone: must be text (put it in quotes)",
            "github.control_repo.id: must be text (put it in quotes)",
            "engine.channel: must be one of canary, stable",
            "lab.lane.runners: must be at most 20",
        ]))

    def test_missing_and_wrong_schema(self):
        self.assertEqual(problems("id: x\n")[0], ["schema: missing: the first key is `schema: bromigos.business/v1`"])
        self.assertEqual(problems("schema: bromigos.business/v2\n")[0],
                         ["schema: is 'bromigos.business/v2': this version reads bromigos.business/v1 only"])
        self.assertEqual(problems("- a\n- b\n")[0][0].split(":")[0], "(top)")
        found, _ = problems("schema: bromigos.business/v1\nid: x\n")
        self.assertEqual(sorted(found), ["engine: missing", "github: missing", "name: missing", "people: missing",
                                         "timezone: missing"])

    def test_yaml_mistakes_say_their_line(self):
        found, probs = problems("schema: bromigos.business/v1\nid: a\nid: b\n")
        self.assertEqual(found, ["id: appears twice"])
        self.assertEqual(probs[0].line, 3)
        found, probs = problems("schema: bromigos.business/v1\nname: [unclosed\n")
        self.assertEqual(probs[0].line, 3)
        found, _ = problems("schema: bromigos.business/v1\non: true\n")     # YAML 1.1 reads `on` as true
        self.assertIn("keys must be plain words", found[0])

    def test_rules_beyond_the_schema(self):
        src = text("example-co.yaml")
        cases = {
            "timezone: America/Los_Angeles": ("timezone: Mars/Olympus_Mons",
                                              "timezone: 'Mars/Olympus_Mons' isn't a time zone this machine knows (like America/Los_Angeles)"),
            "lead_owner: alex-example": ("lead_owner: someone-else", "people.lead_owner: someone-else isn't one of people.owners"),
            "start_work: [alex-example]": ("start_work: []", "people.start_work: needs at least one login: only these people's label starts work"),
            'runner_app: { shared_lab_app: true, secret: "vault:secret/lab/runners" }':
                ('runner_app: { shared_lab_app: true, slug: x, secret: "vault:secret/lab/runners" }',
                 "github.runner_app.slug: leave it out: shared_lab_app uses the lab's own App"),
        }
        for old, (new, want) in cases.items():
            self.assertIn(old, src)
            self.assertEqual(problems(src.replace(old, new))[0], [want], new)
        # an engine of ours needs its control repository and its reviewers; its App may be left
        # out (no App: AGENT_APP=none, own-account-co.yaml)
        cut = "\n".join(line for line in src.splitlines() if not line.startswith(("  control_repo:", "  agent_app:")))
        cut = cut.split("models:")[0] + "review:" + cut.split("review:", 1)[1]
        found, _ = problems(cut + "\n")
        self.assertEqual(sorted(found), [
            "github.control_repo: missing: engine.form is `engine`, so the control repository's files need it",
            "models: missing: engine.form is `engine`, so its reviewers need a gateway and a gate model",
        ])
        # a lab lane needs the App its runners register with; an App of its own needs all three ids
        out = text("outside-co.yaml")
        found, _ = problems(out.replace("    app_id: 11\n", ""))
        self.assertEqual(found, ["github.runner_app.app_id: missing: give the App's slug, app_id and installation_id, "
                                 "or set shared_lab_app: true"])
        no_app = out.split("  runner_app:")[0] + "engine:" + out.split("engine:", 1)[1]
        self.assertEqual(problems(no_app)[0], ["github.runner_app: missing: a lab lane's runners register with this GitHub App"])
        # connections: a list of mappings, each with an id, used once
        dup = src.replace("  - id: payments\n    kind: stripe\n", "  - id: payments\n  - id: payments\n")
        self.assertEqual(problems(dup)[0], ["connections[1].id: payments is used twice"])
        self.assertEqual(problems(src.replace("  - id: payments\n    kind: stripe\n", "  - kind: stripe\n"))[0],
                         ["connections[0].id: missing"])
        self.assertEqual(problems(src.replace("policy:\n  deploys:", "policy: [a]\nold_policy:\n  deploys:"))[0][0],
                         "policy: must be a mapping")

    def test_the_schema_file_is_the_one_checked(self):
        self.assertEqual(M.SCHEMA["title"], M.SCHEMA_ID)
        self.assertFalse(M.SCHEMA["additionalProperties"])
        top = set(M.SCHEMA["properties"])
        self.assertEqual(top, {"schema", "id", "name", "timezone", "people", "github", "repos", "engine", "lab", "accounts",
                           "models", "writers", "review", "limits", "tickets", "policy", "commits", "connections", "records",
                               "data", "budgets", "brodec", "desktop"})


# ------------------------------------------------------------------ rendering
class RenderTests(unittest.TestCase):
    def setUp(self):
        self.site = RL.read_site(str(LAB))

    def test_the_lab_repository_gives_its_conventions(self):
        s = self.site
        self.assertEqual(s.repo_url, "https://git.example.org/example/lab")
        self.assertEqual(s.project, "lab")
        self.assertEqual(s.lane_label, ("lab.example.org/business-lane", "true"))
        self.assertEqual(s.accounts_prefix, "lab/accounts")
        self.assertEqual(s.broker_url, "http://agent-broker.agent-broker.svc.cluster.local:8080")
        self.assertEqual(s.runner_memory, "12Gi")
        self.assertEqual(s.found["repo_url"], "gitops/argocd-apps/business-example-co.yaml")
        # without a lab repository: placeholders, nobody's own
        d = RL.LabSite()
        self.assertIn("example.org", d.repo_url)
        self.assertEqual(d.found, {})

    def test_example_co_goldens(self):
        doc = M.load(FIX / "example-co.yaml")
        gh = RG.render(doc, self.site)
        golden(self, "example-co/business.yml", gh["files"]["business.yml"])
        golden(self, "example-co/policy.yml", gh["files"]["policy.yml"])
        golden(self, "example-co/repository.json", json.dumps({k: gh[k] for k in ("variables", "environments", "unmanaged")}, indent=1) + "\n")
        lab = RL.render(doc, self.site)
        self.assertEqual(sorted(lab["files"]), ["gitops/argocd-apps/business-example-co.yaml",
                                                "helm/business/businesses/example-co.yaml"])
        golden(self, "example-co/lane.yaml", lab["files"]["helm/business/businesses/example-co.yaml"])
        golden(self, "example-co/argocd-app.yaml", lab["files"]["gitops/argocd-apps/business-example-co.yaml"])
        golden(self, "example-co/broker-entry.yaml", RL.broker_snippet(doc, lab["broker_entry"]))

    def test_outside_co_goldens(self):
        doc = M.load(FIX / "outside-co.yaml")
        gh = RG.render(doc, self.site)
        self.assertEqual(gh["files"], {})
        self.assertIn("external", gh["skipped"])
        lab = RL.render(doc, self.site)
        self.assertIsNone(lab["broker_entry"])
        golden(self, "outside-co/lane.yaml", lab["files"]["helm/business/businesses/outside-co.yaml"])
        golden(self, "outside-co/argocd-app.yaml", lab["files"]["gitops/argocd-apps/business-outside-co.yaml"])

    def test_business_yml_stays_in_the_control_repositorys_subset(self):
        """Its reader takes mappings, lists of plain values, quoted or plain strings, whole numbers
        and true/false, two spaces per level: no flow mappings, no lists of mappings, no null."""
        doc = M.load(FIX / "example-co.yaml")
        files = RG.render(doc, self.site)["files"]
        for name, body in files.items():
            for line in body.splitlines():
                if line.lstrip().startswith("#"):
                    continue
                indent = len(line) - len(line.lstrip(" "))
                self.assertEqual(indent % 2, 0, line)
                self.assertNotIn("{", line, line)
                stripped = line.strip()
                if stripped.startswith("- "):
                    self.assertNotRegex(stripped[2:], r"^[A-Za-z0-9_]+:( |$)", line)
                self.assertNotIn(": null", line)
                self.assertNotIn("\t", line)
        data = Y.load(files["business.yml"])[0]
        self.assertEqual(data, RG.business_data(doc, self.site))
        self.assertEqual(set(data), {"business", "org", "control_repo", "bot_login", "allowed_actors", "runners",
                                     "exclude_repos", "skip_archived", "skip_forks", "scope", "labels", "limits",
                                     "review", "accounts", "tickets", "agent_model", "timezone"})

    def test_what_the_manifest_decides(self):
        doc = M.load(FIX / "example-co.yaml")
        data = RG.business_data(doc, self.site)
        self.assertEqual(data["bot_login"], "example-agent[bot]")
        self.assertEqual(data["runners"], {"lane": "example-co-agents", "public": "example-co-agents"})
        self.assertEqual(data["review"]["gate_model"], "gate-model-a")
        self.assertEqual(data["review"]["gate_fallback_models"], ["gate-model-b"])
        self.assertEqual(data["review"]["high_risk_paths"][-1], "**/billing-rules/**")
        self.assertEqual(data["accounts"], {"source": "broker"})
        # the engine's default high-risk list is left to the engine when nothing is added
        doc["review"]["high_risk_paths"]["add"] = []
        self.assertNotIn("high_risk_paths", RG.business_data(doc, self.site)["review"])
        # without a lab: GitHub's runners, the tokens in GitHub secrets, no lab variables
        del doc["lab"]
        data = RG.business_data(doc, self.site)
        self.assertEqual(data["runners"]["lane"], RG.NO_LAB_RUNNER)
        self.assertEqual(data["accounts"]["source"], "github-secrets")
        self.assertEqual(RG.variables(doc, self.site), {"AGENT_BOT_USER_ID": "3"})
        # no policy: no policy.yml
        doc["policy"] = {}
        self.assertNotIn("policy.yml", RG.render(doc, self.site)["files"])

    def test_render_refuses_what_the_lab_cant_take(self):
        doc = M.load(FIX / "example-co.yaml")
        doc["lab"]["lane"]["memory_per_runner"] = "16Gi"
        with self.assertRaisesRegex(Y.RenderError, "gives each runner 12Gi"):
            RL.render(doc, self.site)
        doc = M.load(FIX / "example-co.yaml")
        for ref in ("sops:lab-runners", "vault:kv/lab/runners", "vault:secret/lab/runners#private_key"):
            doc["github"]["runner_app"]["secret"] = ref
            with self.assertRaisesRegex(Y.RenderError, "runner_app.secret"):
                RL.render(doc, self.site)
        doc = M.load(FIX / "outside-co.yaml")
        doc["lab"]["broker"] = True
        with self.assertRaisesRegex(Y.RenderError, "external engine"):
            RL.render(doc, self.site)
        doc = M.load(FIX / "example-co.yaml")
        doc["policy"] = {"rules": [{"name": "a"}]}
        with self.assertRaisesRegex(Y.RenderError, r"policy\.yml|rules\[0\]"):
            RG.render(doc, self.site)

    def test_hosted_and_no_lab_render_nothing_for_the_lab(self):
        doc = M.load(FIX / "example-co.yaml")
        doc["lab"]["profile"] = "hosted"
        self.assertEqual(RL.render(doc, self.site)["files"], {})
        del doc["lab"]
        self.assertIn("no lab", RL.render(doc, self.site)["skipped"])


class YamlTextTests(unittest.TestCase):
    def test_strings_survive_both_ways(self):
        tricky = ["", "yes", "no", "on", "true", "1", "1.0", "0x1", "*x", "-x", "a: b", "a #b", "#x", "x[bot]",
                  ".github", "null", "~", "2026-11-28", " pad", "colon:", 'say "hi"', "back\\slash", "%x", "@x"]
        doc = {"k": tricky, "nested": {"v": "vault:secret/a/b", "url": "https://example.org/x"}}
        for subset in (False, True):
            self.assertEqual(Y.load(Y.dump(doc, subset=subset))[0], doc)

    def test_subset_refusals(self):
        for bad in ({"a": None}, {"a": [{"b": 1}]}, {"a": {}}, {"a": 1.5}, {"a": "two\nlines"}, {"a b": 1}, {"a": [[1]]},
                    {"on": 1}, {"123": 1}):
            with self.assertRaises(Y.RenderError, msg=bad):
                Y.dump(bad, subset=True)

    def test_reading_is_strict(self):
        with self.assertRaisesRegex(Y.YamlError, "refers to a value it is part of"):
            Y.load("a: &x [*x]\n")
        with self.assertRaisesRegex(Y.YamlError, "appears twice"):
            Y.load("a:\n  b: 1\n  b: 2\n")
        with self.assertRaises(Y.YamlError):
            Y.load("a: 1\n---\nb: 2\n")

    def test_merge_keys_are_read_as_helm_reads_them(self):
        # the shape of a lab values file: a runner template anchored once, merged into a list item
        text = ("runner: &runner\n  name: runner\n  image: ghcr.io/example/runner:1\n  resources: {cpu: 2}\n"
                "limits: &limits\n  memory: 4Gi\n  cpu: 4\n"
                "shell:\n  template:\n    spec:\n      containers:\n"
                "        - <<: *runner\n          image: ghcr.io/example/runner:2\n"
                "        - <<: [*runner, *limits]\n          name: second\n")
        doc, lines = Y.load(text)
        first, second = doc["shell"]["template"]["spec"]["containers"]
        self.assertEqual(first, {"name": "runner", "image": "ghcr.io/example/runner:2", "resources": {"cpu": 2}})
        self.assertEqual(second, {"name": "second", "image": "ghcr.io/example/runner:1", "resources": {"cpu": 2},
                                  "memory": "4Gi", "cpu": 4})
        # a key the item sets itself keeps its own line; a merged one has the anchor's
        self.assertEqual(lines[("shell", "template", "spec", "containers", 0, "image")], 13)
        self.assertEqual(lines[("shell", "template", "spec", "containers", 0, "name")], 2)
        for bad in ("a: &x 1\nb:\n  <<: *x\n", "a: &x [1]\nb:\n  <<: [*x]\n"):
            with self.assertRaisesRegex(Y.YamlError, "merge key"):
                Y.load(bad)

    def test_canonical_ignores_order_and_comments(self):
        a = Y.load("# x\nb: 1\na: [1, 2]\n")[0]
        b = Y.load("a:\n  - 1\n  - 2\nb: 1  # y\n")[0]
        self.assertEqual(Y.canonical(a), Y.canonical(b))


# ------------------------------------------------------------------ adopt and diff
class AdoptTests(unittest.TestCase):
    def test_adopt_reads_and_round_trips(self):
        with FakeGh() as gh:
            live = A.read_live("example-co", "example-org/agents", str(LAB))
            m, notes = A.adopt("example-co", live)
            calls = gh.calls()
        self.assertEqual(M.check(m), [])
        fixture = M.load(FIX / "example-co.yaml")
        full = M.with_defaults(m)
        for key in ("github", "repos", "models", "limits", "policy", "timezone", "name"):
            self.assertEqual(full[key], fixture[key], key)
        self.assertEqual(full["review"]["high_risk_paths"], fixture["review"]["high_risk_paths"])
        for key in ("profile", "lane", "timer", "broker"):
            self.assertEqual(full["lab"][key], fixture["lab"][key], key)
        self.assertEqual(full["people"]["start_work"], ["alex-example"])
        self.assertTrue(any("people.owners" in n for n in notes))
        self.assertTrue(any("engine.version" in n for n in notes))
        self.assertTrue(any(n.startswith("AGENTS_ENABLED=true") for n in notes))
        # the adopted manifest renders exactly what's live
        items = D.compare(full, live)
        self.assertTrue(D.equal(items), [i.diff for i in items if not i.equal])
        # read-only: `gh api` GETs, nothing else
        self.assertEqual([c[-1] for c in calls], [
            "repos/example-org/agents",
            "repos/example-org/agents/contents/business.yml?ref=main",
            "repos/example-org/agents/contents/policy.yml?ref=main",
            "repos/example-org/agents/actions/variables?per_page=30",
            "repos/example-org/agents/environments?per_page=100",
            "orgs/example-org/installations",
        ])
        for c in calls:
            self.assertEqual(c[0], "api")
            self.assertFalse(set(c) & {"-X", "--method", "-f", "-F", "--field", "--raw-field", "--input"}, c)

    def test_adopt_written_manifest_loads(self):
        with FakeGh(), tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "example-co.yaml")
            code, stdout, stderr = run_cli("adopt", "example-co", "--control-repo", "example-org/agents",
                                           "--lab-repo", str(LAB), "--out", out, "--secrets", "off")
            self.assertEqual(code, 0, stderr)
            doc = M.load(out)
            body = Path(out).read_text()
        self.assertEqual(doc["id"], "example-co")
        self.assertIn("# Check these by hand before trusting it:", body)
        self.assertIn("wrote", stdout)

    def test_adopt_lab_only_is_an_external_engine(self):
        with FakeGh() as gh:
            live = A.read_live("outside-co", None, str(LAB))
            m, notes = A.adopt("outside-co", live)
            calls = gh.calls()
        self.assertEqual([c[-1] for c in calls], ["orgs/outside-org/installations"])
        self.assertEqual(m["engine"]["form"], "external")
        self.assertEqual(m["github"], {"org": "outside-org", "runner_app": {
            "slug": "outside-runners", "app_id": 11, "installation_id": 22, "secret": "vault:secret/lab/runners/outside-co"}})
        self.assertEqual(M.check(m), [])
        self.assertTrue(D.equal(D.compare(M.with_defaults(m), live, ("lab",))))

    def lab_with_instance(self, d, values_entry, instance_entry, more=None):
        """The fixture lab, with example-co's broker entry moved (or split) into a second
        instance of the chart, as a business with a broker of its own has it."""
        lab = Path(d) / "lab"
        shutil.copytree(LAB, lab)
        values = lab / "helm/agent-broker/values.yaml"
        doc = Y.load(values.read_text())[0]
        doc["businesses"] = dict(doc["businesses"])
        if values_entry is None:
            doc["businesses"].pop("example-co")
        else:
            doc["businesses"]["example-co"] = values_entry
        values.write_text(Y.dump(doc))
        (lab / "helm/agent-broker/instances").mkdir()
        (lab / "helm/agent-broker/instances/example-co.yaml").write_text(
            "# a second instance of the chart\n" + Y.dump({"businesses": {"other": None, "example-co": instance_entry}}))
        for name, entry in (more or {}).items():
            (lab / f"helm/agent-broker/instances/{name}.yaml").write_text(Y.dump({"businesses": {"example-co": entry}}))
        return lab

    def test_a_broker_instance_of_its_own_is_read_as_helm_lays_it_over(self):
        entry = Y.load((LAB / "helm/agent-broker/values.yaml").read_text())[0]["businesses"]["example-co"]
        with FakeGh(), tempfile.TemporaryDirectory() as d:
            lab = self.lab_with_instance(d, None, entry)
            live = A.read_live("example-co", "example-org/agents", str(lab))
            self.assertEqual(live.broker_entry, entry)
            self.assertEqual(live.broker_file, "helm/agent-broker/instances/example-co.yaml")
            m, _notes = A.adopt("example-co", live)
            self.assertTrue(M.with_defaults(m)["lab"]["broker"])
            items = D.compare(M.with_defaults(m), live, ("lab",))
            self.assertTrue(D.equal(items), [i.diff for i in items if not i.equal])
            self.assertTrue(any("instances/example-co.yaml" in i.name for i in items))
        # an instance over the chart's own entry: merged key by key, null removes
        with FakeGh(), tempfile.TemporaryDirectory() as d:
            over = {"plane": {"property": "token"}, "workflows": None}
            lab = self.lab_with_instance(d, entry, over)
            got = A.read_live("example-co", None, str(lab), installations=False).broker_entry
            self.assertEqual(got["plane"], dict(entry["plane"], property="token"))
            self.assertNotIn("workflows", got)
            self.assertEqual(got["vaultPath"], entry["vaultPath"])
        with FakeGh(), tempfile.TemporaryDirectory() as d:
            lab = self.lab_with_instance(d, None, entry, more={"again": entry})
            with self.assertRaisesRegex(A.ReadError, "more than one instance"):
                A.read_live("example-co", None, str(lab), installations=False)

    def test_adopt_reports_what_gh_cant_read(self):
        with FakeGh():
            with self.assertRaises(A.ReadError) as e:
                A.read_live("nobody", "example-org/missing", None)
        self.assertEqual(e.exception.kind, "no-access")
        with self.assertRaises(A.ReadError):
            A.read_live("x", "not a repo", None)
        with FakeGh():
            code, _, err = run_cli("adopt", "Bad_Id", "--lab-repo", str(LAB))
        self.assertEqual(code, 2)
        self.assertIn("isn't a business id", err)


class DiffTests(unittest.TestCase):
    def live(self):
        with FakeGh():
            return A.read_live("example-co", "example-org/agents", str(LAB), installations=False)

    def test_equal(self):
        doc = M.load(FIX / "example-co.yaml")
        items = D.compare(doc, self.live())
        self.assertTrue(D.equal(items), [i.diff for i in items if not i.equal])
        self.assertEqual([(i.target, i.name) for i in items], [
            ("github", "business.yml"), ("github", "policy.yml"), ("github", "variables"), ("github", "environments"),
            ("lab", "helm/business/businesses/example-co.yaml"), ("lab", "gitops/argocd-apps/business-example-co.yaml"),
            ("lab", "helm/agent-broker/values.yaml businesses.example-co")])
        variables = items[2]
        self.assertEqual(variables.extra["unmanaged"], {"AGENTS_ENABLED": "true", "AGENT_ACCOUNT_COUNT": "2"})

    def test_different(self):
        doc = M.load(FIX / "example-co.yaml")
        doc["lab"]["lane"]["runners"] = 3
        doc["models"]["gate"] = ["gate-model-c"]
        doc["github"]["agent_app"]["bot_user_id"] = 4
        items = {i.name: i for i in D.compare(doc, self.live())}
        self.assertFalse(items["business.yml"].equal)
        self.assertIn("\n-  gate_model: gate-model-a\n", items["business.yml"].diff)
        self.assertIn("\n+  gate_model: gate-model-c\n", items["business.yml"].diff)
        self.assertIn("-    - gate-model-b\n", items["business.yml"].diff)
        self.assertIn("-AGENT_BOT_USER_ID=3\n+AGENT_BOT_USER_ID=4\n", items["variables"].diff)
        lane = items["helm/business/businesses/example-co.yaml"]
        self.assertIn("+  maxRunners: 3", lane.diff)
        self.assertIn("+    limitsMemory: 36Gi", lane.diff)
        self.assertTrue(items["gitops/argocd-apps/business-example-co.yaml"].equal)

    def test_missing_live_files(self):
        live = self.live()
        live.lane_text, live.lane, live.broker_entry = None, None, None
        live.business_yml = None
        items = {i.name: i for i in D.compare(M.load(FIX / "example-co.yaml"), live)}
        self.assertFalse(items["business.yml"].equal)
        self.assertEqual(items["business.yml"].note, "the control repository has no business.yml")
        self.assertEqual(items["helm/business/businesses/example-co.yaml"].note, "the lab repository has no such file")
        self.assertFalse(items["helm/agent-broker/values.yaml businesses.example-co"].equal)

    def test_cli_exit_codes_and_json(self):
        with FakeGh():
            code, out, _ = run_cli("render", str(FIX / "example-co.yaml"), "--diff", "--control-repo", "example-org/agents",
                                   "--lab-repo", str(LAB))
            self.assertEqual(code, 0)
            self.assertIn("Nothing would change.", out)
            with tempfile.TemporaryDirectory() as d:
                changed = text("example-co.yaml").replace("max_parallel_work: 3", "max_parallel_work: 4")
                path = os.path.join(d, "m.yaml")
                Path(path).write_text(changed)
                code, out, _ = run_cli("render", path, "--diff", "--control-repo", "example-org/agents",
                                       "--lab-repo", str(LAB), "--json")
            self.assertEqual(code, 1)
            doc = json.loads(out)
            self.assertFalse(doc["equal"])
            bad = [i for i in doc["items"] if not i["equal"]]
            self.assertEqual([i["name"] for i in bad], ["business.yml"])
            self.assertIn("+  max_parallel_work: 4", bad[0]["diff"])
            # the lab half alone needs no GitHub
            code, out, _ = run_cli("render", str(FIX / "outside-co.yaml"), "--diff", "--lab-repo", str(LAB))
            self.assertEqual(code, 0, out)
        code, _, err = run_cli("render", str(FIX / "example-co.yaml"), "--diff", "--lab-repo", str(LAB))
        self.assertEqual(code, 2)
        self.assertIn("--control-repo", err)

    def test_no_lab_repo_given_uses_bromigos_own_up_to_date_copy(self):
        from bromigos_homelab import managedrepos
        asked = []
        with mock.patch.object(managedrepos, "get", lambda name, **kw: asked.append((name, kw.get("env"))) or str(LAB)):
            code, out, _ = run_cli("render", str(FIX / "outside-co.yaml"), "--diff")
        self.assertEqual(code, 0, out)
        self.assertEqual(asked, [("homelab", "BROMIGOS_HOMELAB_REPO")])

        def offline(name, **kw):
            raise managedrepos.RepoError("couldn't get the homelab repository")
        with mock.patch.object(managedrepos, "get", offline):
            code, _, err = run_cli("render", str(FIX / "outside-co.yaml"), "--diff")
        self.assertEqual(code, 2)
        self.assertIn("couldn't get the homelab repository (or give --lab-repo PATH)", err)


# ------------------------------------------------------------------ secrets: metadata, never values
class SecretMetadataTests(unittest.TestCase):
    def test_vault_cli_asks_for_metadata_only(self):
        calls = []

        def run(argv, data=None, env=None, timeout=60):
            calls.append(argv)
            return 0, json.dumps({"data": {"current_version": 3, "updated_time": "2026-11-01T00:00:00Z",
                                           "versions": {"3": {"deletion_time": "", "destroyed": False}}}}), ""

        row = secretstore.ref_metadata("vault:secret/lab/runners", run=run)
        self.assertEqual(calls, [["vault", "kv", "metadata", "get", "-format=json", "-mount=secret", "lab/runners"]])
        self.assertEqual(row, {"ref": "vault:secret/lab/runners", "checked": True, "exists": True, "version": 3,
                               "updated": "2026-11-01T00:00:00Z", "reason": ""})

    def test_missing_deleted_and_unreachable(self):
        miss = secretstore.ref_metadata("vault:secret/x", run=lambda argv, **k: (2, "", "No value found at secret/metadata/x"))
        self.assertEqual((miss["checked"], miss["exists"]), (True, False))
        gone = secretstore.ref_metadata("vault:secret/x", run=lambda argv, **k: (0, json.dumps({"data": {
            "current_version": 2, "versions": {"2": {"deletion_time": "2026-11-02T00:00:00Z"}}}}), ""))
        self.assertFalse(gone["exists"])
        down = secretstore.ref_metadata("vault:secret/x", run=lambda argv, **k: (2, "", "Error: dial tcp: connection refused"))
        self.assertFalse(down["checked"])
        self.assertNotIn("dial tcp", down["reason"])           # vault's own words aren't passed on
        for ref in ("sops:lab-runners", "env:TOKEN", "bitwarden:item#field"):
            self.assertFalse(secretstore.ref_metadata(ref, run=lambda *a, **k: self.fail("ran"))["checked"], ref)

    def test_vault_store_never_reads_a_data_path(self):
        seen = []

        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def opener(req):
            seen.append(req.full_url)
            if "/data/" in req.full_url:
                raise AssertionError("read a value")
            if req.full_url.endswith("auth/token/lookup-self"):
                return Resp(json.dumps({"data": {"policies": ["reader"]}}).encode())
            return Resp(json.dumps({"data": {"current_version": 1, "updated_time": "t", "versions": {"1": {}},
                                             "custom_metadata": None}}).encode())

        with tempfile.TemporaryDirectory() as root:
            store = secretstore.VaultStore("http://127.0.0.1:8200", auth={"method": "token", "token": "t0"}, root=root,
                                           opener=opener)
            row = secretstore.ref_metadata("vault:secret/lab/accounts/example-co#claude_1", store=store)
        self.assertTrue(row["exists"])
        self.assertEqual(seen[-1], "http://127.0.0.1:8200/v1/secret/metadata/lab/accounts/example-co")
        self.assertEqual(set(row), {"ref", "checked", "exists", "version", "updated", "reason"})

    def test_adopt_checks_its_references(self):
        with FakeGh():
            live = A.read_live("example-co", "example-org/agents", str(LAB))
        m, _ = A.adopt("example-co", live)
        refs = A.secret_refs(m, live)
        self.assertEqual(refs, [("github.runner_app.secret", "vault:secret/lab/runners"),
                                ("the account broker's sign-ins", "vault:secret/lab/accounts/example-co"),
                                ("tickets.linear.token", "vault:secret/lab/linear/example-co"),
                                ("tickets.plane.token", "vault:secret/lab/plane")])
        calls = []
        rows = A.check_secrets(refs, "cli", run=lambda argv, **k: (calls.append(argv), (0, '{"data": {"current_version": 1}}', ""))[1])
        self.assertEqual([r["exists"] for r in rows], [True] * 4)
        self.assertTrue(all(c[:4] == ["vault", "kv", "metadata", "get"] for c in calls))
        self.assertEqual([r["checked"] for r in A.check_secrets(refs, "off")], [False] * 4)


# ------------------------------------------------------------------ the command
class CommandTests(unittest.TestCase):
    def test_validate(self):
        code, out, _ = run_cli("validate", str(FIX / "example-co.yaml"))
        self.assertEqual(code, 0)
        self.assertIn("Example Co (example-co), engine engine, lab", out)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "bad.yaml")
            Path(path).write_text(text("outside-co.yaml") + "extra: 1\n")
            code, out, _ = run_cli("validate", path, "--json")
            self.assertEqual(code, 1)
            line = len(text("outside-co.yaml").splitlines()) + 1
            self.assertEqual(json.loads(out)["problems"], [{"path": "extra", "line": line, "message": "unknown key"}])
            code, _, err = run_cli("validate", os.path.join(d, "none.yaml"))
            self.assertEqual(code, 1)
            self.assertIn("can't read it", err)

    def test_render_out_writes_local_files_only(self):
        with tempfile.TemporaryDirectory() as d:
            code, out, _ = run_cli("render", str(FIX / "example-co.yaml"), "--lab-repo", str(LAB), "--out", d)
            self.assertEqual(code, 0)
            written = sorted(str(p.relative_to(d)) for p in Path(d).rglob("*") if p.is_file())
        self.assertEqual(written, ["github/business.yml", "github/policy.yml", "github/repository.json",
                                   "lab/gitops/argocd-apps/business-example-co.yaml",
                                   "lab/helm/agent-broker/businesses-example-co.yaml",
                                   "lab/helm/business/businesses/example-co.yaml"])
        code, out, _ = run_cli("render", str(FIX / "example-co.yaml"), "--target", "github", "--json")
        doc = json.loads(out)
        self.assertEqual(list(doc["targets"]), ["github"])
        self.assertEqual(doc["targets"]["github"]["variables"]["AGENT_BROKER_URL"], RG.DEFAULT_BROKER_URL)
        code, out, _ = run_cli("render", str(FIX / "outside-co.yaml"), "--target", "github")
        self.assertEqual(code, 0)
        self.assertIn("external", out)

    def test_the_executable(self):
        env = dict(os.environ, NO_COLOR="1")
        p = subprocess.run([sys.executable, str(BIN), "--help"], capture_output=True, text=True, env=env)
        self.assertEqual(p.returncode, 0)
        self.assertIn("bromigos business validate FILE", p.stdout)
        p = subprocess.run([sys.executable, str(BIN), "validate", str(FIX / "outside-co.yaml"), "--json"],
                           capture_output=True, text=True, env=env)
        self.assertEqual(json.loads(p.stdout), {"ok": True, "file": str(FIX / "outside-co.yaml"), "id": "outside-co",
                                                "form": "external", "lab": "lab"})


# ------------------------------------------------------------------ tickets
FAKE_GH_PR = """#!/bin/sh
# A stand-in gh for `provision tickets --pr`: records its arguments, answers with an address.
printf '%s\\n' "$*" >> "$FAKE_GH_PR_LOG"
echo "https://git.example.org/example/lab/pull/7"
"""


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=True).stdout.strip()


class TicketsTests(unittest.TestCase):
    """The manifest's `tickets`: Plane and Linear, the control repository's keys plus where the
    broker's token is and what to provision; its render; and `provision tickets`."""

    def setUp(self):
        self.site = RL.read_site(str(LAB))
        self.doc = M.load(FIX / "example-co.yaml")

    def test_defaults_and_the_rules(self):
        t = self.doc["tickets"]
        self.assertEqual((t["plane"]["ready_label"], t["plane"]["per_tick"], t["plane"]["url"]), ("ghost-ready", 2, ""))
        self.assertEqual(t["plane"]["projects"]["EXA"]["states"]["working"], "group:started")
        self.assertEqual(t["linear"]["teams"]["ENG"], {"default_repo": "", "states": RG.TRACKER_STATES})
        src = text("example-co.yaml")
        cases = {
            "a lower-case project": (src.replace("      EXA: {", "      exa: {"), "tickets.plane.projects"),
            "a ready label that names a repository": (src.replace("    open_at_once: 3\n", "    ready_label: repo:x\n", 1),
                                                      "tickets.plane.ready_label: has an unexpected shape"),
            "a state that isn't one": (src.replace("review: In Review", "review: group:later"), "tickets.plane.projects.OPS.states.review"),
            "an unknown key": (src.replace("    open_at_once: 3\n", "    open_at_once: 3\n    api_token: x\n", 1), "tickets.plane.api_token: unknown key"),
            "no token": (src.replace('    token: "vault:secret/lab/linear/example-co#api_key"\n', ""), "tickets.linear.token: missing"),
            "a token without its field": (src.replace("lab/plane#api_token", "lab/plane"), "tickets.plane.token: write vault:<mount>/<path>#<field>"),
            "no broker": (src.replace("  broker: true", "  broker: false"), "tickets.plane: needs lab.broker: true"),
            "an excluded default repository": (src.replace("default_repo: app", "default_repo: agents"),
                                               "tickets.plane.projects.OPS.default_repo: agents is in repos.exclude"),
        }
        for name, (changed, words) in cases.items():
            found = problems(changed)[0]
            self.assertTrue(any(words in f for f in found), f"{name}: {found}")

    def test_business_yml_carries_the_engines_keys_only(self):
        data = RG.business_data(self.doc)
        self.assertEqual(data["tickets"], {
            "plane": {"workspace": "example", "ready_label": "ghost-ready", "open_at_once": 3, "per_tick": 2,
                      "projects": {"EXA": {"default_repo": ""}, "OPS": {"default_repo": "app", "states": {"review": "In Review"}}}},
            "linear": {"workspace": "example-co", "ready_label": "ghost-ready", "open_at_once": 4, "per_tick": 2,
                       "teams": {"ENG": {"default_repo": ""}}},
        })
        self.assertEqual(list(data).index("tickets"), list(data).index("accounts") + 1, "after accounts, as the engine's file has it")
        text_ = RG.render(self.doc, self.site)["files"]["business.yml"]
        self.assertNotIn("token:", text_)
        self.assertNotIn("provision", text_)
        self.assertNotIn("vault:", text_)
        # A live file that spells out the defaults is the same file.
        live = Y.load(text_)[0]
        live["tickets"]["plane"]["url"] = ""
        live["tickets"]["linear"]["teams"]["ENG"]["states"] = {"working": "group:started"}
        self.assertEqual(Y.canonical(RG.normalize_business(live)), Y.canonical(RG.normalize_business(Y.load(text_)[0])))

    def test_the_broker_entry_says_where_the_plane_token_is(self):
        entry = RL.render(self.doc, self.site)["broker_entry"]
        self.assertEqual(entry["plane"], {"workspace": "example", "vaultPath": "lab/plane", "property": "api_token"})
        self.assertNotIn("linear", entry, "the broker's chart takes Linear's key in a later version")
        other = M.with_defaults(dict(self.doc, tickets={"plane": dict(self.doc["tickets"]["plane"], token="vault:other/lab/plane#x")}))
        with self.assertRaises(RL.RenderError):
            RL.render(other, self.site)

    def test_provision_renders_the_plane_charts_block(self):
        r = P.render(self.doc, self.site)
        (path, (key, block)), = r["blocks"].items()
        self.assertEqual((path, key), ("helm/plane/values.yaml", "ghostsBot"))
        golden(self, "example-co/plane-ghosts-bot.yaml", block)
        self.assertEqual(Y.load(block)[0], {"ghostsBot": {"enabled": True, "workspace": "example", "username": "ghosts", "displayName": "ghosts",
                                                           "projects": ["EXA", "OPS"], "readyLabel": "ghost-ready", "repoLabels": ["app", "site"]}})
        self.assertTrue(any(n.startswith("Linear: hosted by Linear") for n in r["notes"]))
        self.assertNotIn("vault:", block, "where the token is stays in the secret store's reference, not the chart's block")
        linear_only = M.with_defaults({k: v for k, v in self.doc.items() if k != "tickets"} | {"tickets": {"linear": self.doc["tickets"]["linear"]}})
        self.assertEqual(P.render(linear_only, self.site)["blocks"], {})
        nothing = M.with_defaults({k: v for k, v in self.doc.items() if k != "tickets"})
        self.assertIn("nothing to provision", P.render(nothing, self.site)["notes"][0])

    def test_replacing_the_block_leaves_the_rest_of_the_file(self):
        block = P.render(self.doc, self.site)["blocks"]["helm/plane/values.yaml"][1]
        before = (LAB / "helm" / "plane" / "values.yaml").read_text()
        once = P.replace_block(before, "ghostsBot", block)
        golden(self, "example-co/plane-values.yaml", once)
        self.assertIn("# The bot member the agent fleet comments as. Kept by hand", once, "someone's comment above it stays")
        self.assertNotIn(P.MARK, once, "and the block goes in without our header there")
        self.assertTrue(once.endswith("\n# Telemetry stays off.\ntelemetryOff: true\n"))
        self.assertEqual(P.replace_block(once, "ghostsBot", block), once, "a second run changes nothing")
        added = P.replace_block("telemetryOff: true\n", "ghostsBot", block)
        self.assertEqual(added, "telemetryOff: true\n\n" + block)
        self.assertEqual(P.replace_block(added, "ghostsBot", block), added, "its own header is found and kept once")
        changed = P.replace_block(added, "ghostsBot", block.replace("[app, site]", "[app]"))
        self.assertEqual(changed.count(P.MARK), 1)
        self.assertIn("repoLabels: [app]\n", changed)

    def test_provision_out_write_and_pull_request(self):
        with tempfile.TemporaryDirectory() as d:
            code, out, _ = run_cli("provision", "tickets", str(FIX / "example-co.yaml"), "--out", d)
            self.assertEqual(code, 0, out)
            self.assertEqual([str(p.relative_to(d)) for p in Path(d).rglob("*") if p.is_file()], ["lab/helm/plane/ghostsBot-example-co.yaml"])
            code, _, err = run_cli("provision", "tickets", str(FIX / "example-co.yaml"), "--write")
            self.assertEqual(code, 2)
            self.assertIn("--lab-repo", err)
            # --write: the checkout's values file, nothing else.
            lab = Path(d) / "lab-checkout"
            shutil.copytree(LAB, lab)
            code, out, _ = run_cli("provision", "tickets", str(FIX / "example-co.yaml"), "--lab-repo", str(lab), "--write")
            self.assertEqual(code, 0, out)
            self.assertEqual((lab / "helm/plane/values.yaml").read_text(), (GOLDEN / "example-co/plane-values.yaml").read_text())
            # --pr: a branch, one commit of that file, a push, a pull request; a dirty checkout is refused.
            remote = Path(d) / "remote.git"
            subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
            repo = Path(d) / "lab-repo"
            shutil.copytree(LAB, repo)
            for args in (("init", "-q", "-b", "main"), ("config", "user.email", "ops@example.org"), ("config", "user.name", "Ops"),
                         ("add", "-A"), ("commit", "-q", "-m", "lab"), ("remote", "add", "origin", str(remote))):
                git(repo, *args)
            bindir = Path(d) / "bin"
            bindir.mkdir()
            (bindir / "gh").write_text(FAKE_GH_PR)
            (bindir / "gh").chmod(0o755)
            log = Path(d) / "gh.log"
            env = {"PATH": f"{bindir}{os.pathsep}{os.environ.get('PATH', '')}", "FAKE_GH_PR_LOG": str(log)}
            (repo / "stray.txt").write_text("x")
            with mock.patch.dict(os.environ, env):
                code, _, err = run_cli("provision", "tickets", str(FIX / "example-co.yaml"), "--lab-repo", str(repo), "--pr")
                self.assertEqual(code, 2)
                self.assertIn("uncommitted changes", err)
                (repo / "stray.txt").unlink()
                code, out, err = run_cli("provision", "tickets", str(FIX / "example-co.yaml"), "--lab-repo", str(repo), "--pr", "--json")
            self.assertEqual(code, 0, err)
            self.assertEqual(json.loads(out)["pull_request"], "https://git.example.org/example/lab/pull/7")
            self.assertEqual(git(repo, "rev-parse", "--abbrev-ref", "HEAD"), "business-example-co-tickets")
            self.assertEqual(git(repo, "show", "--name-only", "--format=", "HEAD"), "helm/plane/values.yaml")
            self.assertIn("business-example-co-tickets", git(remote, "--git-dir", str(remote), "branch"))
            self.assertIn("pr create --head business-example-co-tickets", log.read_text())

    def test_adopt_reads_the_tickets(self):
        with FakeGh():
            live = A.read_live("example-co", "example-org/agents", str(LAB))
            m, notes = A.adopt("example-co", live)
        self.assertEqual(m["tickets"]["plane"]["token"], "vault:secret/lab/plane#api_token")
        self.assertEqual(m["tickets"]["plane"]["projects"]["OPS"], {"default_repo": "app", "states": {"review": "In Review"}})
        self.assertTrue(any(n.startswith("tickets.linear.token: the lab doesn't say") for n in notes))
        self.assertTrue(any(n.startswith("tickets.plane.provision") for n in notes))
        self.assertIn(("tickets.plane.token", "vault:secret/lab/plane"), A.secret_refs(m, live))


if __name__ == "__main__":
    unittest.main()
