"""Render the shipped control-plane chart by itself and look for the lead.

Needs Helm and PyYAML only (no pytest, no company-file schema), so it runs on a bare checkout:
    cd homelab && PYTHONPATH=lib:../lib python3 -m unittest discover -s tests -p test_fleet_lead_chart.py
The values below have the shape controlplane.settings() writes; test_fleet_lead.py covers the compiler.
"""
import json
import os
import subprocess
import tempfile
import unittest

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
CHARTS = os.path.join(HERE, os.pardir, "share", "fleet-runtime", "charts")
DIGEST_A = "@sha256:" + "1" * 64
DIGEST_B = "@sha256:" + "2" * 64
LEAD_IMAGE = "registry.example.invalid/lead" + DIGEST_B
COMPANY = "acme"


def chart_values(with_lead: bool) -> dict:
    writers = {
        "broker": {"profile": "relay", "token_file": "/runtime-secrets/writer_broker", "tenants": [COMPANY]},
        "broker-ghosts": {"profile": "ghost", "token_file": "/runtime-secrets/writer_broker_ghosts", "tenants": [COMPANY]},
    }
    images = {role: f"registry.example.invalid/{role}{DIGEST_A}" for role in ("postgres", "sessions", "broker")}
    values = {
        "companyId": COMPANY,
        "workerNamespace": f"fleet-{COMPANY}-workers",
        "images": images,
        "sessionsConfig": {"issuer": "https://id.example.invalid/", "jwks_url": "https://id.example.invalid/keys",
                           "tenants": {COMPANY: {"name": "Acme", "members": []}}, "writers": writers},
        "brokerConfig": {"businesses": {COMPANY: {"repository": "acme/control"}}},
    }
    if with_lead:
        images["lead"] = LEAD_IMAGE
        writers["lead"] = {"profile": "lead", "token_file": "/runtime-secrets/writer_lead", "tenants": [COMPANY]}
        values["leadConfig"] = {
            "business": COMPANY,
            "broker_url": "http://fleet-broker:8083", "sessions_url": "http://fleet-sessions:8091",
            "gateway_url": "http://fleet-gateway:4000",
            "local_model": "small", "frontier_models": ["big"],
            "broker_token_file": "/tokens/broker/token", "sessions_token_file": "/tokens/sessions/token",
            "intake_token_file": "/tokens/intake/token", "gateway_key_file": "/tokens/gateway/key",
            "log_path": "/data/lead.log",
        }
    return values


def run_helm(chart: str, values: dict, command: str = "template") -> subprocess.CompletedProcess:
    """`helm template` or `helm lint` on the chart folder itself: no image is fetched and no cluster is reached."""
    with tempfile.NamedTemporaryFile("w", suffix=".json") as handle:
        json.dump(values, handle)
        handle.flush()
        name = ["probe"] if command == "template" else []
        return subprocess.run(["helm", command, *name, os.path.join(CHARTS, chart), "-n", f"fleet-{COMPANY}", "-f", handle.name],
                              capture_output=True, text=True, timeout=60, check=False)


class Rendered:
    def __init__(self, chart: str, values: dict) -> None:
        result = run_helm(chart, values)
        if result.returncode != 0:
            raise AssertionError(result.stderr)
        self.objects = [o for o in yaml.safe_load_all(result.stdout) if o]

    def get(self, kind: str, name: str) -> dict:
        matches = [o for o in self.objects if o["kind"] == kind and o["metadata"]["name"] == name]
        if len(matches) != 1:
            raise AssertionError(f"expected one {kind}/{name}, found {len(matches)}")
        return matches[0]

    def named(self, name: str) -> list[dict]:
        return [o for o in self.objects if o["metadata"]["name"] == name]

    def pod(self, name: str) -> dict:
        return self.get("Deployment", name)["spec"]["template"]["spec"]


def volume(pod: dict, name: str) -> dict:
    return next(v for v in pod["volumes"] if v["name"] == name)


ONLY_LEAD = {"podSelector": {"matchLabels": {"app": "fleet-lead"}}}
LEAD_PORT = {"protocol": "TCP", "port": 8083}


class LeadInTheControlPlane(unittest.TestCase):
    def setUp(self) -> None:
        self.out = Rendered("control-plane", chart_values(with_lead=True))

    def test_the_lead_pod_runs_the_named_image_and_reports_health(self) -> None:
        pod = self.out.pod("fleet-lead")
        (box,) = pod["containers"]
        self.assertEqual(box["image"], LEAD_IMAGE)
        self.assertEqual(box["readinessProbe"]["httpGet"]["path"], "/healthz")
        self.assertEqual(box["readinessProbe"]["httpGet"]["port"], 8090)
        self.assertTrue(box["securityContext"]["readOnlyRootFilesystem"])
        self.assertFalse(box["securityContext"]["allowPrivilegeEscalation"])
        self.assertFalse(pod["automountServiceAccountToken"])
        self.assertEqual(self.out.get("Service", "fleet-lead")["spec"]["ports"][0]["port"], 8090)
        claim = self.out.get("PersistentVolumeClaim", "fleet-lead")
        self.assertEqual(claim["metadata"]["annotations"]["helm.sh/resource-policy"], "keep")

    def test_every_file_the_lead_reads_is_mounted_from_the_right_secret(self) -> None:
        settings = json.loads(self.out.get("ConfigMap", "fleet-service-config")["data"]["lead.json"])
        self.assertEqual(settings["business"], COMPANY)
        pod = self.out.pod("fleet-lead")
        where = {m["name"]: m["mountPath"] for m in pod["containers"][0]["volumeMounts"]}
        served = {}
        for source in volume(pod, "tokens")["projected"]["sources"]:
            for item in source["secret"]["items"]:
                served[f"{where['tokens']}/{item['path']}"] = f"{source['secret']['name']}:{item['key']}"
        expected = {"broker_token_file": "fleet-runtime:lead_broker", "sessions_token_file": "fleet-runtime:writer_lead",
                    "intake_token_file": "fleet-runtime:lead_intake", "gateway_key_file": "fleet-accounts:lead_key"}
        for setting, secret in expected.items():
            self.assertEqual(served.get(settings[setting]), secret, setting)
        self.assertEqual(os.path.dirname(settings["log_path"]), where["data"])

    def test_broker_and_store_know_the_lead(self) -> None:
        broker = self.out.pod("fleet-broker")
        sources = [s["secret"] for s in volume(broker, "accounts")["projected"]["sources"]]
        self.assertIn({"name": "fleet-runtime", "items": [{"key": "lead_broker", "path": "lead_token"}]}, sources)
        self.assertIn({"name": "fleet-accounts", "optional": True}, sources)
        ports = {p["name"]: p["port"] for p in self.out.get("Service", "fleet-broker")["spec"]["ports"]}
        self.assertEqual(ports.get("lead"), 8083)
        store = self.out.pod("fleet-sessions")
        self.assertIn("writer_lead", [i["key"] for i in volume(store, "runtime-secrets")["secret"]["items"]])

    def test_only_the_lead_reaches_the_brokers_lead_port(self) -> None:
        rules = self.out.get("NetworkPolicy", "fleet-broker")["spec"]["ingress"]
        opening = [r for r in rules if LEAD_PORT in r["ports"]]
        self.assertEqual(opening, [{"from": [ONLY_LEAD], "ports": [LEAD_PORT]}])
        self.assertIn(ONLY_LEAD, self.out.get("NetworkPolicy", "fleet-sessions")["spec"]["ingress"][0]["from"])
        lead_rules = self.out.get("NetworkPolicy", "fleet-lead")["spec"]["ingress"]
        self.assertEqual(lead_rules, [{"from": [{"podSelector": {}}], "ports": [{"protocol": "TCP", "port": 8090}]}])

    def test_the_lead_gets_no_reviewers_or_writers_key(self) -> None:
        pod = self.out.pod("fleet-lead")
        keys = {item["key"] for source in volume(pod, "tokens")["projected"]["sources"] for item in source["secret"]["items"]}
        self.assertNotIn("review_key", keys)
        self.assertNotIn("gateway_key", keys)

    def test_the_gateway_admits_the_lead_only_when_it_runs(self) -> None:
        base = {"workerNamespace": f"fleet-{COMPANY}-workers",
                "modelList": [{"model_name": "big", "litellm_params": {"model": "chatgpt/big"}}]}
        gateway = Rendered("gateway", dict(base, lead=True))
        self.assertIn(ONLY_LEAD, gateway.get("NetworkPolicy", "fleet-gateway")["spec"]["ingress"][0]["from"])
        for values in (base, dict(base, lead=False)):
            gateway = Rendered("gateway", values)
            self.assertNotIn(ONLY_LEAD, gateway.get("NetworkPolicy", "fleet-gateway")["spec"]["ingress"][0]["from"])


class HelmLint(unittest.TestCase):
    def test_the_chart_lints_with_and_without_the_lead(self) -> None:
        for with_lead in (True, False):
            result = run_helm("control-plane", chart_values(with_lead), command="lint")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("0 chart(s) failed", result.stdout)
            # helm lint only logs a template's fail() and still exits 0, so a lint that
            # stopped half way would pass on its exit code alone: no fail() means it rendered all.
            self.assertNotIn("funcMap fail", result.stdout + result.stderr)


class NoLeadImageNoLead(unittest.TestCase):
    def test_a_release_without_a_lead_image_renders_as_before(self) -> None:
        blank = chart_values(with_lead=False)
        blank["images"]["lead"] = ""
        for values in (chart_values(with_lead=False), blank):
            out = Rendered("control-plane", values)
            self.assertEqual(out.named("fleet-lead"), [])
            self.assertNotIn("lead.json", out.get("ConfigMap", "fleet-service-config")["data"])
            self.assertEqual(volume(out.pod("fleet-broker"), "accounts")["secret"]["secretName"], "fleet-accounts")
            self.assertNotIn(8083, [p["port"] for p in out.get("Service", "fleet-broker")["spec"]["ports"]])
            for rule in out.get("NetworkPolicy", "fleet-broker")["spec"]["ingress"]:
                self.assertNotIn(LEAD_PORT, rule["ports"])
            items = volume(out.pod("fleet-sessions"), "runtime-secrets")["secret"]["items"]
            self.assertNotIn("writer_lead", [i["key"] for i in items])


    def test_taking_the_image_away_from_lead_values_leaves_no_lead_writer(self) -> None:
        # Values that ran a lead, with its image then left out or emptied: the session
        # store must not keep a lead writer whose token file is no longer mounted.
        never = Rendered("control-plane", chart_values(with_lead=False))
        never_sessions = never.get("ConfigMap", "fleet-service-config")["data"]["sessions.json"]
        never_pod = never.pod("fleet-sessions")  # the pod spec is compared whole below
        for disable in (lambda images: images.pop("lead"), lambda images: images.update(lead="")):
            values = chart_values(with_lead=True)
            disable(values["images"])
            out = Rendered("control-plane", values)
            sessions = json.loads(out.get("ConfigMap", "fleet-service-config")["data"]["sessions.json"])
            self.assertNotIn("lead", sessions["writers"])
            self.assertEqual(out.get("ConfigMap", "fleet-service-config")["data"]["sessions.json"], never_sessions)
            self.assertEqual(out.pod("fleet-sessions"), never_pod)
            self.assertEqual(out.named("fleet-lead"), [])


class TheChartRefusesABrokenLead(unittest.TestCase):
    def refused(self, change) -> str:
        values = chart_values(with_lead=True)
        change(values)
        result = run_helm("control-plane", values)
        self.assertNotEqual(result.returncode, 0)
        return result.stderr

    def test_an_image_by_tag(self) -> None:
        self.assertIn("lead image needs a SHA256 digest",
                      self.refused(lambda v: v["images"].update(lead="registry.example.invalid/lead:latest")))

    def test_settings_for_another_company(self) -> None:
        self.assertIn("leadConfig needs the company's own id",
                      self.refused(lambda v: v["leadConfig"].update(business="someone-else")))

    def test_no_session_store_writer(self) -> None:
        self.assertIn("sessionsConfig needs a lead writer",
                      self.refused(lambda v: v["sessionsConfig"]["writers"].pop("lead")))


if __name__ == "__main__":
    unittest.main()
