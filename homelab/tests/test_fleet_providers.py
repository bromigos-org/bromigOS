import argparse
import base64
import json
import os
import pwd
import subprocess
from pathlib import Path
from typing import Literal, assert_never
from unittest import mock

import pytest
import yaml
from bromigos_homelab.business.routing import Value
from bromigos_homelab.fleetsetup import providerclaude, providerpod, providers
from bromigos_homelab.fleetsetup.config import SetupConfig, SetupError
from test_business_routing import company as mixed_company
from test_fleetsetup import runtime_bundle


@pytest.fixture
def setup(tmp_path: Path) -> SetupConfig:
    company = tmp_path / "company.yaml"
    document = yaml.safe_load((Path(__file__).parent / "fixtures/business/example-co.yaml").read_text())
    document["models"]["gateway"] = "http://fleet-gateway.fleet-example-co.svc.cluster.local:4000"
    company.write_text(yaml.safe_dump(document))
    kubeconfig = tmp_path / "kubeconfig"
    kubeconfig.write_text("{}")
    return SetupConfig(company, runtime_bundle(tmp_path), kubeconfig)


def cluster_documents() -> dict[str, Value]:
    return {
        "deployment": {"metadata": {"uid": "deployment-1"}, "spec": {"replicas": 1, "selector": {"matchLabels": {"app": "gateway"}}}},
        "pods": {"items": [{"metadata": {"name": "gateway-pod", "ownerReferences": [
            {"controller": True, "kind": "ReplicaSet", "name": "gateway-rs", "uid": "replica-1"}]},
            "status": {"phase": "Running"}, "spec": {"containers": [{"name": "gateway", "image": "gateway@" + providerpod.IMAGE_DIGEST,
            "env": [{"name": "CHATGPT_TOKEN_DIR", "value": providerpod.TOKEN_DIR}],
            "volumeMounts": [{"name": "accounts", "mountPath": providerpod.TOKEN_DIR}]}],
            "volumes": [{"name": "accounts", "persistentVolumeClaim": {"claimName": "fleet-gateway-accounts"}}]}}]},
        "replicaset": {"metadata": {"uid": "replica-1", "ownerReferences": [
            {"controller": True, "kind": "Deployment", "uid": "deployment-1"}]}},
    }


@pytest.mark.parametrize("tamper", ["image", "owner", "pvc", "replicas", "token-directory", "replica-uid"])
def test_gateway_account_access_refuses_unverified_pod(setup: SetupConfig, monkeypatch: pytest.MonkeyPatch,
        tamper: Literal["image", "owner", "pvc", "replicas", "token-directory", "replica-uid"]) -> None:
    docs = cluster_documents()
    pod = docs["pods"]["items"][0]
    match tamper:
        case "image":
            pod["spec"]["containers"][0]["image"] = "untrusted:latest"
        case "owner":
            docs["replicaset"]["metadata"]["ownerReferences"][0]["uid"] = "another-deployment"
        case "pvc":
            pod["spec"]["volumes"][0] = {"name": "accounts", "hostPath": {"path": "/home"}}
        case "replicas":
            docs["deployment"]["spec"]["replicas"] = 2
        case "token-directory":
            pod["spec"]["containers"][0]["env"][0]["value"] = "/tmp/accounts"
        case "replica-uid":
            docs["replicaset"]["metadata"]["uid"] = "another-replica"
        case unreachable:
            assert_never(unreachable)
    monkeypatch.setattr(providerpod, "kubectl", lambda config, args: json.dumps(docs[args[1]]))
    with pytest.raises(SetupError):
        providerpod.gateway_pod(setup)


def test_gateway_account_access_resolves_verified_owned_pod(setup: SetupConfig, monkeypatch: pytest.MonkeyPatch) -> None:
    docs = cluster_documents()
    monkeypatch.setattr(providerpod, "kubectl", lambda config, args: json.dumps(docs[args[1]]))
    target = providerpod.gateway_pod(setup)
    assert target == providerpod.GatewayPod("gateway-pod", "fleet-example-co", "gateway")


def test_gateway_account_access_accepts_actual_helm_chart(setup: SetupConfig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    chart = Path(__file__).parents[1] / "share/fleet-runtime/charts/gateway"
    values = tmp_path / "gateway-values.json"
    values.write_text(json.dumps({"workerNamespace": "fleet-example-co-workers", "modelList": [
        {"model_name": "own-writer", "litellm_params": {"model": "chatgpt/gpt-own"}}]}))
    result = subprocess.run(["helm", "template", "fleet-gateway", str(chart), "-n", "fleet-example-co", "-f", str(values)],
                            text=True, capture_output=True, timeout=30, check=True)
    deployment = next(doc for doc in yaml.safe_load_all(result.stdout) if doc["kind"] == "Deployment")
    docs = cluster_documents()
    deployment["metadata"]["uid"] = "deployment-1"
    docs["deployment"] = deployment
    docs["pods"]["items"][0]["spec"] = deployment["spec"]["template"]["spec"]
    monkeypatch.setattr(providerpod, "kubectl", lambda config, args: json.dumps(docs[args[1]]))
    assert providerpod.gateway_pod(setup).name == "gateway-pod"
    docs["pods"]["items"][0]["spec"]["containers"][0]["volumeMounts"].append(
        {"name": "temporary", "mountPath": providerpod.TOKEN_DIR})
    with pytest.raises(SetupError, match="persistent"):
        providerpod.gateway_pod(setup)


def test_provider_status_cannot_accept_user_written_receipts(setup: SetupConfig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(providers, "CACHE", tmp_path / "receipts")
    with mock.patch.object(providers.os, "geteuid", return_value=0):
        for target in providers.required(setup):
            providers.record(setup, target)
    result = providers.status(setup)
    if os.getuid() == 0:
        assert result.ok
    else:
        assert not result.ok
        assert {service.state for service in result.services} == {"unknown"}


@pytest.mark.parametrize("tamper", ["none", "expired", "protocol", "model", "manifest", "writable"])
def test_provider_receipt_binds_freshness_protocol_model_and_setup(setup: SetupConfig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tamper: str) -> None:
    cache = tmp_path / "receipts"
    monkeypatch.setattr(providers, "CACHE", cache)
    with mock.patch.object(providers.os, "geteuid", return_value=0):
        for target in providers.required(setup):
            providers.record(setup, target)
    path = next(cache.iterdir())
    receipt = json.loads(path.read_text())
    changes = {"expired": {"checked_at": 0}, "protocol": {"protocol": "presence-only"}, "model": {"model": "different"}}
    receipt.update(changes.get(tamper, {}))
    path.write_text(json.dumps(receipt))
    if tamper == "manifest":
        setup.company_manifest.write_text(setup.company_manifest.read_text() + "\n# changed\n")
    if tamper == "writable":
        path.chmod(0o666)
    original_stat = Path.stat

    def root_receipt_stat(path: Path, *args, **kwargs):
        result = original_stat(path, *args, **kwargs)
        if path.parent == cache:
            parts = list(result)
            parts[4] = 0
            return os.stat_result(parts)
        return result

    monkeypatch.setattr(Path, "stat", root_receipt_stat)
    result = providers.status(setup)
    assert result.ok == (tamper == "none")


def test_provider_record_requires_root_and_status_makes_no_model_call(setup: SetupConfig, monkeypatch: pytest.MonkeyPatch) -> None:
    with mock.patch.object(providers.os, "geteuid", return_value=1000), pytest.raises(SetupError, match="administrator"):
        providers.record(setup, providers.ProbeTarget("gateway", "gate-model-a"))
    monkeypatch.setattr(providerpod, "execute", lambda *args: pytest.fail("status must not call a model"))
    assert not providers.status(setup).ok


def test_replacing_account_invalidates_receipts_even_when_login_fails(setup: SetupConfig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(providers, "CACHE", tmp_path / "receipts")
    monkeypatch.setattr(providers, "load", lambda path: setup)
    monkeypatch.setattr(providers.os, "geteuid", lambda: 0)
    monkeypatch.setattr(providers.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(providers.sys.stdout, "isatty", lambda: True)
    for target in providers.required(setup):
        providers.record(setup, target)

    def failed_login(*args):
        raise SetupError("Cancelled sign-in")

    monkeypatch.setattr(providerpod, "execute", failed_login)
    args = argparse.Namespace(file=tmp_path / "setup.json", operation="login", family="chatgpt", account=1)
    with pytest.raises(SetupError, match="Cancelled"):
        providers.run(args)
    assert not any(providers.receipt_path(providers.identity(setup, target)).exists()
                   for target in providers.required(setup) if target.family == "gateway")


def test_multiple_claude_accounts_are_individually_reported(setup: SetupConfig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(providerclaude, "configured", lambda company: (1, 2, 3))
    targets = [target for target in providers.required(setup) if target.family == "claude"]
    assert {target.account for target in targets} == {1, 2, 3}
    cache = tmp_path / "receipts"
    monkeypatch.setattr(providers, "CACHE", cache)
    monkeypatch.setattr(providers.os, "geteuid", lambda: 0)
    for target in providers.required(setup):
        if target.family != "claude" or target.account == 2:
            providers.record(setup, target)
    original_stat = Path.stat

    def root_receipt_stat(path: Path, *args, **kwargs):
        result = original_stat(path, *args, **kwargs)
        if path.parent == cache:
            parts = list(result)
            parts[4] = 0
            return os.stat_result(parts)
        return result

    monkeypatch.setattr(Path, "stat", root_receipt_stat)
    result = providers.status(setup)
    assert result.ok
    claude = [service for service in result.services if service.name.startswith("provider:claude:")]
    assert [service.state for service in claude] == ["unknown", "ready", "unknown"]


def test_writer_alias_also_used_for_review_requires_both_protocols(setup: SetupConfig) -> None:
    company = mixed_company()
    company["models"]["gate"] = ["gpt-primary"]
    setup.company_manifest.write_text(json.dumps(company))
    selected = [target for target in providers.required(setup) if target.model == "gpt-primary"]
    assert {target.protocol for target in selected} == {"tool-roundtrip-v1", "responses-tool-roundtrip-v1"}


def test_claude_projection_uses_only_own_numbered_account_and_stdin(setup: SetupConfig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class Store:
        def get(self, name):
            assert name == "fleet/example-co-claude-2"
            return "private-setup-token"

    captured = []
    monkeypatch.setattr(providerclaude, "ACCOUNTS", tmp_path / "accounts")
    monkeypatch.setattr(providerclaude.secretstore, "open_store", lambda config: Store())
    monkeypatch.setattr(providerclaude, "kubectl", lambda config, argv, data: captured.append((argv, json.loads(data))))
    providerclaude.project(setup, 2)
    argv, document = captured[0]
    assert document["metadata"] == {"name": "fleet-accounts", "namespace": "fleet-example-co"}
    assert document["data"] == {"claude_2": base64.b64encode(b"private-setup-token").decode()}
    assert "private-setup-token" not in " ".join(argv)
    assert (tmp_path / "accounts/example-co/2").read_text() == "configured\n"


@pytest.mark.parametrize("method", ["SUDO_UID", "PKEXEC_UID"])
def test_claude_owner_accepts_verified_sudo_and_polkit_identity(method: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SUDO_UID", raising=False)
    monkeypatch.delenv("PKEXEC_UID", raising=False)
    monkeypatch.setenv(method, "1000")
    person = pwd.struct_passwd(("desktop-owner", "x", 1000, 1000, "", "/home/desktop-owner", "/bin/sh"))
    monkeypatch.setattr(providerclaude.pwd, "getpwuid", lambda uid: person if uid == 1000 else pytest.fail("wrong identity"))
    binary = tmp_path / "claude"
    binary.write_text("installed program")
    original_stat = Path.stat

    def binary_stat(path: Path, *args, **kwargs):
        result = original_stat(path, *args, **kwargs)
        if path == binary:
            parts = list(result)
            parts[4] = 0
            return os.stat_result(parts)
        return result

    monkeypatch.setattr(Path, "resolve", lambda path, strict=False: binary)
    monkeypatch.setattr(Path, "stat", binary_stat)
    assert providerclaude.owner() == person
    binary.chmod(0o777)
    with pytest.raises(SetupError, match="root-owned"):
        providerclaude.owner()
    monkeypatch.setenv(method, "0")
    with pytest.raises(SetupError, match="root login"):
        providerclaude.owner()


def test_remote_gateway_cannot_reuse_local_pod_receipt(setup: SetupConfig) -> None:
    company = yaml.safe_load(setup.company_manifest.read_text())
    company['models']['gateway'] = 'https://different.example/gateway'
    setup.company_manifest.write_text(yaml.safe_dump(company))
    with pytest.raises(SetupError, match='Single-machine fleet'):
        providers.identity(setup, providers.ProbeTarget('gateway', 'gate-model-a'))


def test_claude_onboarding_refuses_account_gap_before_login(setup: SetupConfig, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(providers, 'load', lambda path: setup)
    monkeypatch.setattr(providers.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(providerclaude, 'configured', lambda company: ())
    login = mock.Mock(side_effect=AssertionError('No account login is allowed before account 1 exists'))
    monkeypatch.setattr(providerclaude, 'login', login)
    args = argparse.Namespace(file=setup.company_manifest, operation='login', family='claude', account=2)
    with pytest.raises(SetupError, match='in order starting at 1'):
        providers.run(args)
    login.assert_not_called()
