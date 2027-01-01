"""The lead in the fleet runtime's control plane: rendered only when the release names its image."""
import json
import subprocess
from pathlib import Path

import pytest
import yaml
from bromigos_homelab.fleetsetup.config import SetupError
from bromigos_homelab.fleetsetup.controlplane import ControlPlane, Identity, Images, compile_chart, lead_settings

FIXTURE = Path(__file__).parent / "fixtures/business/example-co.yaml"
IMAGE = "example.invalid/{}@sha256:" + "a" * 64
LEAD = "example.invalid/lead@sha256:" + "b" * 64
GATEWAY_CHART = Path(__file__).resolve().parents[1] / "share/fleet-runtime/charts/gateway"
# What the chart must wire for the lead, in our words: who it works for, the three in-namespace services it
# calls and the model names it asks, the four credential files it reads, and where it keeps its log.
WIRED = {"business", "broker_url", "gateway_url", "sessions_url", "local_model", "frontier_models",
         "broker_token_file", "sessions_token_file", "intake_token_file", "gateway_key_file", "log_path"}


@pytest.fixture
def company(tmp_path: Path) -> Path:
    document = yaml.safe_load(FIXTURE.read_text())
    document.pop("tickets")
    document["models"]["gateway"] = "http://fleet-gateway.fleet-example-co.svc.cluster.local:4000"
    document["models"]["model_families"] = {"gate-model-a": "gpt", "gate-model-b": "gpt", "small-local": "lab"}
    document["github"]["runner_app"] = {"slug": "example-runner", "app_id": 4, "installation_id": 5,
                                        "secret": "local:fleet/example-co-runner-app"}
    target = tmp_path / "company.yaml"
    target.write_text(yaml.safe_dump(document))
    return target


def render(tmp_path: Path, lead: str) -> list[dict]:
    images = Images(IMAGE.format("postgres"), IMAGE.format("sessions"), IMAGE.format("broker"), lead)
    identity = Identity("https://identity.example.invalid/", "https://identity.example.invalid/jwks", "owner-42")
    values_file = compile_chart(ControlPlane(FIXTURE, identity, images), tmp_path / ("with" if lead else "without"))
    rendered = subprocess.run(["helm", "template", "fleet-control", str(values_file.parent / "charts" / "control-plane"),
                               "--namespace", "fleet-example-co", "-f", str(values_file)], check=True, capture_output=True, text=True)
    return [d for d in yaml.safe_load_all(rendered.stdout) if d]


def find(docs: list[dict], kind: str, name: str) -> dict:
    return next(d for d in docs if d["kind"] == kind and d["metadata"]["name"] == name)


def test_lead_runs_beside_the_broker_with_its_own_walls(tmp_path: Path) -> None:
    docs = render(tmp_path, LEAD)
    lead = find(docs, "Deployment", "fleet-lead")
    pod = lead["spec"]["template"]["spec"]
    container = pod["containers"][0]
    assert container["image"] == LEAD
    assert container["securityContext"]["readOnlyRootFilesystem"] is True
    assert pod["automountServiceAccountToken"] is False
    assert container["readinessProbe"]["httpGet"] == {"path": "/healthz", "port": 8090}
    assert {e["name"]: e["value"] for e in container["env"]}["LEAD_CONFIG"] == "/config/lead.json"
    assert find(docs, "PersistentVolumeClaim", "fleet-lead")["metadata"]["annotations"]["helm.sh/resource-policy"] == "keep"
    assert find(docs, "Service", "fleet-lead")["spec"]["ports"] == [{"name": "intake", "port": 8090, "targetPort": 8090}]

    config = json.loads(find(docs, "ConfigMap", "fleet-service-config")["data"]["lead.json"])
    assert set(config) == WIRED
    assert config["business"] == "example-co"
    assert config["broker_url"] == "http://fleet-broker:8083"
    assert config["frontier_models"] == ["gate-model-a", "gate-model-b"] and config["local_model"] == "small-local"
    mounts = {m["name"]: m["mountPath"] for m in container["volumeMounts"]}
    tokens = next(v for v in pod["volumes"] if v["name"] == "tokens")["projected"]["sources"]
    paths = {mounts["tokens"] + "/" + item["path"]: (source["secret"]["name"], item["key"])
             for source in tokens for item in source["secret"]["items"]}
    assert paths[config["broker_token_file"]] == ("fleet-runtime", "lead_broker")
    assert paths[config["sessions_token_file"]] == ("fleet-runtime", "writer_lead")
    assert paths[config["intake_token_file"]] == ("fleet-runtime", "lead_intake")
    assert paths[config["gateway_key_file"]] == ("fleet-accounts", "lead_key")
    assert config["log_path"].startswith(mounts["data"] + "/")

    # The broker finds the same token as <accounts>/<company>/lead_token and serves its lead port.
    broker = find(docs, "Deployment", "fleet-broker")["spec"]["template"]["spec"]
    accounts_mount = next(m for m in broker["containers"][0]["volumeMounts"] if m["name"] == "accounts")["mountPath"]
    assert accounts_mount == "/accounts/example-co"
    accounts = next(v for v in broker["volumes"] if v["name"] == "accounts")["projected"]["sources"]
    assert {"name": "fleet-runtime", "items": [{"key": "lead_broker", "path": "lead_token"}]} in [s["secret"] for s in accounts]
    assert {"name": "fleet-accounts", "optional": True} in [s["secret"] for s in accounts]
    assert {"name": "lead", "port": 8083, "targetPort": 8083} in find(docs, "Service", "fleet-broker")["spec"]["ports"]

    # The session store knows the lead as a lead-profile writer of this one tenant, with its token mounted.
    sessions_config = json.loads(find(docs, "ConfigMap", "fleet-service-config")["data"]["sessions.json"])
    assert sessions_config["writers"]["lead"] == {"profile": "lead", "token_file": "/runtime-secrets/writer_lead", "tenants": ["example-co"]}
    sessions = find(docs, "Deployment", "fleet-sessions")["spec"]["template"]["spec"]
    items = next(v for v in sessions["volumes"] if v["name"] == "runtime-secrets")["secret"]["items"]
    assert {"key": "writer_lead", "path": "writer_lead"} in items

    # Walls: the lead alone reaches the lead port; the workers never do.
    broker_policy = find(docs, "NetworkPolicy", "fleet-broker")["spec"]["ingress"]
    lead_rule = [r for r in broker_policy if {"protocol": "TCP", "port": 8083} in r["ports"]]
    assert lead_rule == [{"from": [{"podSelector": {"matchLabels": {"app": "fleet-lead"}}}], "ports": [{"protocol": "TCP", "port": 8083}]}]
    sessions_from = find(docs, "NetworkPolicy", "fleet-sessions")["spec"]["ingress"][0]["from"]
    assert {"podSelector": {"matchLabels": {"app": "fleet-lead"}}} in sessions_from
    lead_policy = find(docs, "NetworkPolicy", "fleet-lead")["spec"]
    assert lead_policy["ingress"] == [{"from": [{"podSelector": {}}], "ports": [{"protocol": "TCP", "port": 8090}]}]


def test_without_a_lead_image_nothing_changes(tmp_path: Path) -> None:
    docs = render(tmp_path, "")
    assert not [d for d in docs if d["metadata"]["name"] == "fleet-lead"]
    assert "lead.json" not in find(docs, "ConfigMap", "fleet-service-config")["data"]
    sessions_config = json.loads(find(docs, "ConfigMap", "fleet-service-config")["data"]["sessions.json"])
    assert set(sessions_config["writers"]) == {"broker", "broker-ghosts"}
    broker = find(docs, "Deployment", "fleet-broker")["spec"]["template"]["spec"]
    assert next(v for v in broker["volumes"] if v["name"] == "accounts")["secret"] == {
        "secretName": "fleet-accounts", "defaultMode": 0o440, "optional": True}
    assert all(p["port"] != 8083 for p in find(docs, "Service", "fleet-broker")["spec"]["ports"])
    assert all({"protocol": "TCP", "port": 8083} not in r["ports"] for r in find(docs, "NetworkPolicy", "fleet-broker")["spec"]["ingress"])


def test_chart_refuses_a_lead_without_its_settings(tmp_path: Path) -> None:
    images = Images(IMAGE.format("postgres"), IMAGE.format("sessions"), IMAGE.format("broker"))
    values_file = compile_chart(ControlPlane(FIXTURE, None, images), tmp_path / "compiled")
    chart = values_file.parent / "charts" / "control-plane"
    values = json.loads(values_file.read_text())
    values["images"]["lead"] = LEAD
    values_file.write_text(json.dumps(values))
    refused = subprocess.run(["helm", "template", "fleet-control", str(chart), "-f", str(values_file)], capture_output=True, text=True)
    assert refused.returncode != 0 and "leadConfig" in refused.stderr
    values["images"]["lead"] = "example.invalid/lead:latest"
    values["leadConfig"] = lead_settings(yaml.safe_load(FIXTURE.read_text()))
    values_file.write_text(json.dumps(values))
    refused = subprocess.run(["helm", "template", "fleet-control", str(chart), "-f", str(values_file)], capture_output=True, text=True)
    assert refused.returncode != 0 and "lead image needs a SHA256 digest" in refused.stderr
    with pytest.raises(SetupError, match="SHA256"):
        Images(IMAGE.format("postgres"), IMAGE.format("sessions"), IMAGE.format("broker"), "example.invalid/lead:latest")


@pytest.mark.parametrize("lead", [True, False, None])
def test_gateway_lets_the_lead_in_only_when_it_runs(lead: bool | None) -> None:
    values = {"workerNamespace": "fleet-example-co-workers", "modelList": [{"model_name": "gate-model-a", "litellm_params": {"model": "chatgpt/gate-model-a"}}]}
    flag = [] if lead is None else ["--set", f"lead={str(lead).lower()}"]
    rendered = subprocess.run(["helm", "template", "gateway", str(GATEWAY_CHART), "--set-json", "modelList=" + json.dumps(values["modelList"]),
                               "--set", "workerNamespace=" + values["workerNamespace"], *flag], capture_output=True, text=True, check=True)
    policy = find([d for d in yaml.safe_load_all(rendered.stdout) if d], "NetworkPolicy", "fleet-gateway")
    admitted = {"podSelector": {"matchLabels": {"app": "fleet-lead"}}} in policy["spec"]["ingress"][0]["from"]
    assert admitted is bool(lead)


def test_bundle_with_a_lead_image_lists_the_lead(company: Path, tmp_path: Path) -> None:
    from bromigos_homelab.fleetsetup.bundle import Build, build
    from bromigos_homelab.fleetsetup.release import load
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({
        "source_commit": "c" * 40, "identity": None,
        "images": {"postgres": IMAGE.format("postgres"), "sessions": IMAGE.format("sessions"), "broker": IMAGE.format("broker"), "lead": LEAD},
        "gateway": {"modelList": [{"model_name": "gate-model-a", "litellm_params": {"model": "chatgpt/gate-model-a", "mode": "responses"}}]}}))
    release = load(build(Build(company, settings, tmp_path / "bundle")).parent)
    assert ("fleet-lead", "lead") in {(w.resource.name, w.role) for w in release.workloads}
    assert "fleet-lead" in {c.name for c in release.persistent_claims}
    assert LEAD in release.images
    assert json.loads((tmp_path / "bundle" / "gateway.json").read_text())["lead"] is True
    runtime = next(s for s in release.secrets if s.resource.name == "fleet-runtime")
    assert {runtime.keys[k] for k in ("lead_broker", "writer_lead", "lead_intake")} == {
        "store:fleet/example-co-lead-broker", "store:fleet/example-co-writer-lead", "store:fleet/example-co-lead-intake"}
    assert {g.name for g in release.generated_secrets} >= set(runtime.keys[k].removeprefix("store:") for k in ("lead_broker", "writer_lead", "lead_intake"))


def test_bundle_without_a_lead_image_has_no_lead(company: Path, tmp_path: Path) -> None:
    from bromigos_homelab.fleetsetup.bundle import Build, build
    from bromigos_homelab.fleetsetup.release import load
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({
        "source_commit": "c" * 40, "identity": None,
        "images": {"postgres": IMAGE.format("postgres"), "sessions": IMAGE.format("sessions"), "broker": IMAGE.format("broker")},
        "gateway": {"modelList": [{"model_name": "gate-model-a", "litellm_params": {"model": "chatgpt/gate-model-a", "mode": "responses"}}]}}))
    release = load(build(Build(company, settings, tmp_path / "bundle")).parent)
    assert "lead" not in {w.role for w in release.workloads}
    assert not [k for s in release.secrets for k in s.keys if "lead" in k]
    assert "lead" not in json.loads((tmp_path / "bundle" / "gateway.json").read_text())


def test_bundle_with_an_empty_lead_image_is_one_without_a_lead(company: Path, tmp_path: Path) -> None:
    from bromigos_homelab.fleetsetup.bundle import Build, build
    from bromigos_homelab.fleetsetup.release import load
    images = {"postgres": IMAGE.format("postgres"), "sessions": IMAGE.format("sessions"), "broker": IMAGE.format("broker")}
    gateway = {"modelList": [{"model_name": "gate-model-a", "litellm_params": {"model": "chatgpt/gate-model-a", "mode": "responses"}}]}
    loaded = {}
    for name, given in (("blank", dict(images, lead="")), ("none", images)):
        settings = tmp_path / f"{name}.json"
        settings.write_text(json.dumps({"source_commit": "c" * 40, "identity": None, "images": given, "gateway": gateway}))
        loaded[name] = load(build(Build(company, settings, tmp_path / name)).parent)
        assert "lead" not in json.loads((tmp_path / name / "gateway.json").read_text())
    assert "" not in loaded["blank"].images
    assert loaded["blank"].images == loaded["none"].images
    assert loaded["blank"].workloads == loaded["none"].workloads
    assert loaded["blank"].persistent_claims == loaded["none"].persistent_claims
    assert [s.keys for s in loaded["blank"].secrets] == [s.keys for s in loaded["none"].secrets]


@pytest.mark.parametrize("images,ok", [({"sessions", "broker"}, True), ({"sessions", "broker", "lead"}, True),
                                        ({"sessions", "broker", "other"}, False), ({"sessions"}, False)])
def test_catalog_accepts_an_optional_lead_image(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, images: set, ok: bool) -> None:
    from bromigos_homelab.fleetsetup import channel
    entry = {"version": "0.2.0", "repository": "bromigos-org/ghost-shift",
             "archive_url": "https://github.com/bromigos-org/ghost-shift/releases/download/v0.2.0/ghost-shift-0.2.0.tar.gz",
             "archive_sha256": "d" * 64, "source_commit": "e" * 40,
             "images": {role: f"ghcr.io/bromigos-org/ghost-shift/{role}@sha256:" + "f" * 64 for role in images}}
    (tmp_path / "channel.json").write_text(json.dumps({"schema": "bromigos.fleet-channel/v1", "releases": [entry]}))
    monkeypatch.setattr(channel, "assets", lambda: tmp_path)
    if ok:
        assert channel.catalog()[0]["images"] == entry["images"]
    else:
        with pytest.raises(SetupError, match="catalog is invalid"):
            channel.catalog()
