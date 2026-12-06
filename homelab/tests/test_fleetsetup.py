import json
from pathlib import Path

import pytest
from bromigos_homelab.fleetsetup.config import SetupConfig, SetupError, load, save


def test_request_roundtrip_and_existing_setup_preserved(tmp_path: Path) -> None:
    target = tmp_path / "fleet.json"
    config = SetupConfig(tmp_path / "company.yaml", tmp_path / "runtime")
    save(target, config)
    assert load(target) == config
    assert target.stat().st_mode & 0o777 == 0o600
    with pytest.raises(SetupError):
        save(target, SetupConfig(tmp_path / "other.yaml", tmp_path / "other"))
    assert load(target) == config


def test_relative_paths_belong_to_request_directory(tmp_path: Path) -> None:
    target = tmp_path / "fleet.json"
    target.write_text(json.dumps({"schema": 1, "company_manifest": "company.yaml", "runtime_bundle": "runtime", "kubeconfig": "/etc/rancher/k3s/k3s.yaml", "context": "default"}))
    assert load(target) == SetupConfig(tmp_path / "company.yaml", tmp_path / "runtime")


@pytest.mark.parametrize("document", [
    {"schema": True, "company_manifest": "company.yaml", "runtime_bundle": "runtime", "kubeconfig": "/etc/rancher/k3s/k3s.yaml", "context": "default"},
    {"schema": 1, "company_manifest": "company.yaml", "runtime_bundle": "runtime", "kubeconfig": "/etc/rancher/k3s/k3s.yaml", "context": "default", "token": "private"},
    {"schema": 1, "company_manifest": "", "runtime_bundle": "runtime", "kubeconfig": "/etc/rancher/k3s/k3s.yaml", "context": "default"},
    {"schema": 1, "company_manifest": "company.yaml", "runtime_bundle": ["runtime"]},
])
def test_invalid_request_refused(tmp_path: Path, document: dict[str, str | int | bool | list[str]]) -> None:
    target = tmp_path / "fleet.json"
    target.write_text(json.dumps(document))
    with pytest.raises(SetupError):
        load(target)


def test_cli_missing_bundle_blocks_without_creating_runtime(tmp_path: Path) -> None:
    import subprocess
    binary = Path(__file__).resolve().parents[1] / "bin" / "bromigos-fleet"
    company = Path(__file__).parent / "fixtures" / "business" / "example-co.yaml"
    request = tmp_path / "fleet.json"
    initialized = subprocess.run([str(binary), "init", str(request), "--company-manifest", str(company),
                                  "--runtime-bundle", str(tmp_path / "missing"), "--json"], capture_output=True, text=True, check=True)
    assert json.loads(initialized.stdout)["state"] == "configured"
    planned = subprocess.run([str(binary), "plan", str(request), "--json"], capture_output=True, text=True, check=False)
    result = json.loads(planned.stdout)
    assert planned.returncode == 1
    assert result["state"] == "blocked"
    assert result["services"] == []
    assert not (tmp_path / "missing").exists()


def test_payload_checksum_and_symlink_refused(tmp_path: Path) -> None:
    import hashlib

    from bromigos_homelab.fleetsetup.release import load as load_release
    payload = tmp_path / "payload"
    payload.write_text("original")
    data = {"schema": 1, "source_commit": "a" * 40,
            "files": {"payload": hashlib.sha256(b"original").hexdigest()},
            "images": [], "charts": [], "secrets": [], "generated_secrets": [], "workloads": [], "persistent_claims": [],
            "runner_namespace": "workers", "control_repo": "example-org/agents", "workflows": []}
    (tmp_path / "release.json").write_text(json.dumps(data))
    payload.write_text("changed")
    with pytest.raises(SetupError, match="checksum mismatch"):
        load_release(tmp_path)
    payload.unlink()
    payload.symlink_to("/etc/passwd")
    with pytest.raises(SetupError, match="symlinks"):
        load_release(tmp_path)


def runtime_bundle(tmp_path: Path) -> Path:
    import hashlib
    root = tmp_path / "runtime"
    chart = root / "charts" / "services"
    (chart / "templates").mkdir(parents=True)
    (chart / "Chart.yaml").write_text("apiVersion: v2\nname: fleet-test\nversion: 1.0.0\n")
    (root / "values.yaml").write_text("{}\n")
    image = "example.invalid/runtime@sha256:" + "b" * 64
    roles = ("postgres", "session-store", "broker", "gateway", "worker-controller")
    template = ""
    for role in roles:
        template += (f"---\napiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: {role}\nspec:\n"
                     f"  template:\n    spec:\n      containers:\n        - name: service\n          image: {image}\n")
    (chart / "templates" / "services.yaml").write_text(template)
    data = {"schema": 1, "source_commit": "a" * 40,
            "files": {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob("*") if p.is_file()},
            "images": [image], "charts": [{"name": "fleet-test", "namespace": "fleet-system", "path": "charts/services", "values": "values.yaml"}],
            "secrets": [], "generated_secrets": [], "workloads": [{"name": role, "namespace": "fleet-system", "kind": "deployment", "role": role} for role in roles],
            "persistent_claims": [{"name": "database", "namespace": "fleet-system"}],
            "runner_namespace": "workers", "control_repo": "example-org/agents", "workflows": ["tick.yml"]}
    (root / "release.json").write_text(json.dumps(data))
    return root


def test_real_helm_render_enforces_release_image_boundary(tmp_path: Path) -> None:
    import subprocess

    from bromigos_homelab.fleetsetup.release import load as load_release
    from bromigos_homelab.fleetsetup.runtime import inspect_rendered
    release = load_release(runtime_bundle(tmp_path))
    rendered = subprocess.run(["helm", "template", "fleet-test", str(release.charts[0].path)],
                              check=True, capture_output=True, text=True).stdout
    inspect_rendered(rendered, release)
    with pytest.raises(SetupError, match="image absent"):
        inspect_rendered(rendered.replace(release.images[0], "example.invalid/changed:latest"), release)


def test_snapshot_rejects_plan_drift_and_retains_owned_copy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from bromigos_homelab.fleetsetup import snapshot
    bundle = runtime_bundle(tmp_path)
    company = tmp_path / "company.yaml"
    company.write_text("company: original\n")
    kubeconfig = tmp_path / "kubeconfig"
    kubeconfig.write_text("{}")
    config = SetupConfig(company, bundle, kubeconfig)
    monkeypatch.setattr(snapshot, "STATE", tmp_path / "installed")
    reviewed = snapshot.fingerprint(config)
    company.write_text("company: changed\n")
    with pytest.raises(SetupError, match="changed after review"):
        snapshot.stage(config, reviewed)
    assert not (tmp_path / "installed").exists()
    reviewed = snapshot.fingerprint(config)
    copied = snapshot.stage(config, reviewed)
    company.write_text("company: later\n")
    assert copied.company_manifest.read_text() == "company: changed\n"
    assert copied.runtime_bundle != config.runtime_bundle
    assert copied.runtime_bundle.joinpath("release.json").read_bytes() == bundle.joinpath("release.json").read_bytes()


def test_control_plane_compiler_preserves_company_identity(tmp_path: Path) -> None:
    import subprocess

    import yaml
    from bromigos_homelab.fleetsetup.controlplane import (
        ControlPlane,
        Identity,
        Images,
        compile_chart,
    )
    company = Path(__file__).parent / "fixtures" / "business" / "example-co.yaml"
    image = "example.invalid/service@sha256:" + "a" * 64
    request = ControlPlane(company, Identity("https://identity.example.invalid/", "https://identity.example.invalid/jwks", "owner-42"), Images(image, image, image))
    values_file = compile_chart(request, tmp_path / "compiled")
    values = json.loads(values_file.read_text())
    assert values["sessionsConfig"]["tenants"]["example-co"]["members"] == [{"sub": "owner-42", "role": "owner"}]
    assert values["brokerConfig"]["businesses"]["example-co"]["repository_id"] == "456"
    assert values["brokerConfig"]["audience"] == "http://fleet-broker.fleet-example-co.svc.cluster.local:8080"
    rendered = subprocess.run(["helm", "template", "fleet-control", str(values_file.parent / "charts" / "control-plane"),
                               "--namespace", "fleet-example-co", "-f", str(values_file)], check=True, capture_output=True, text=True)
    docs = list(yaml.safe_load_all(rendered.stdout))
    claims = {d["metadata"]["name"] for d in docs if d["kind"] == "PersistentVolumeClaim"}
    assert claims == {"fleet-postgres", "fleet-broker"}
    broker = next(d for d in docs if d["kind"] == "Deployment" and d["metadata"]["name"] == "fleet-broker")
    secret = next(v["secret"] for v in broker["spec"]["template"]["spec"]["volumes"] if v["name"] == "runtime-secrets")
    assert {i["key"] for i in secret["items"]} == {"writer_broker", "writer_broker_ghosts"}


def test_gateway_chart_rejects_paid_provider_and_accepts_chatgpt(tmp_path: Path) -> None:
    import subprocess

    import yaml
    chart = Path(__file__).resolve().parents[1] / "share/fleet-runtime/charts/gateway"
    values = tmp_path / "gateway.json"
    config = {"workerNamespace": "fleet-example-co-workers", "modelList": [{"model_name": "writer", "litellm_params": {"model": "anthropic/claude"}}]}
    values.write_text(json.dumps(config))
    refused = subprocess.run(["helm", "template", "gateway", str(chart), "-f", str(values)], capture_output=True, text=True, check=False)
    assert refused.returncode != 0
    config["modelList"][0]["litellm_params"]["model"] = "chatgpt/gpt-5.1-codex"
    values.write_text(json.dumps(config))
    accepted = subprocess.run(["helm", "template", "gateway", str(chart), "-f", str(values)], capture_output=True, text=True, check=True)
    docs = list(yaml.safe_load_all(accepted.stdout))
    deployment = next(d for d in docs if d["kind"] == "Deployment")
    env = {e["name"]: e for e in deployment["spec"]["template"]["spec"]["containers"][0]["env"]}
    assert env["CHATGPT_TOKEN_DIR"]["value"] == "/var/lib/litellm/chatgpt"
    assert env["LITELLM_MASTER_KEY"]["valueFrom"]["secretKeyRef"] == {"name": "fleet-gateway", "key": "master_key"}
