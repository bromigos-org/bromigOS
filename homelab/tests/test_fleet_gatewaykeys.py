import argparse
import base64
import hashlib
import json
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from typing import Literal, assert_never

import pytest
from bromigos_homelab.fleetsetup import gatewayapi, gatewaykeys, operations, providers
from bromigos_homelab.fleetsetup.config import SetupError

pytest_plugins = ("test_fleet_providers",)


@contextmanager
def gateway() -> Iterator[tuple[str, dict, list]]:
    rows = {}
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: str) -> None:
            return

        def reply(self, code: int, body: dict) -> None:
            self.send_response(code)
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        def do_GET(self) -> None:
            requests.append((self.path, None))
            digest = self.path.split("key=", 1)[1]
            row = rows.get(digest)
            self.reply(200 if row else 404, {"info": row} if row else {"error": "absent"})

        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.path, body))
            if self.path == "/key/generate":
                digest = hashlib.sha256(body["key"].encode()).hexdigest()
                rows[digest] = {**body, "status": "active"}
            else:
                digest = body["key"]
                rows[digest].update({"models": body["models"]})
            self.reply(200, rows[digest])

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", rows, requests
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def policy() -> gatewayapi.KeyPolicy:
    return {"key": "sk-private-test-key-123456", "key_alias": "fleet-company-author", "models": ["writer"],
            "metadata": {"bromigos_company": "company", "bromigos_role": "author"}}


def test_key_retry_reuses_credential_and_reconciles_model_policy() -> None:
    values = policy()
    with gateway() as (url, rows, requests):
        first = gatewayapi.reconcile(url, "master-test", values)
        assert first == {"ok": True, "key_alias": "fleet-company-author", "models": ["writer"]}
        assert gatewayapi.reconcile(url, "master-test", values) == first
        narrowed = {**values, "models": ["replacement"]}
        assert gatewayapi.reconcile(url, "master-test", narrowed)["models"] == ["replacement"]
        assert len(rows) == 1
        assert [path for path, body in requests].count("/key/generate") == 1
        assert [path for path, body in requests].count("/key/update") == 1
        assert all(values["key"] not in path for path, body in requests)
        assert values["key"] not in json.dumps(first)


@pytest.mark.parametrize("tamper", ["company", "role", "revoked", "blocked"])
def test_existing_foreign_or_revoked_key_is_never_modified(tamper: Literal["company", "role", "revoked", "blocked"]) -> None:
    values = policy()
    with gateway() as (url, rows, requests):
        gatewayapi.reconcile(url, "master-test", values)
        row = next(iter(rows.values()))
        match tamper:
            case "company":
                row["metadata"]["bromigos_company"] = "foreign"
            case "role":
                row["key_alias"] = "review"
            case "revoked":
                row["status"] = "revoked"
            case "blocked":
                row["blocked"] = True
            case unreachable:
                assert_never(unreachable)
        count = len(requests)
        with pytest.raises(gatewayapi.KeyErrorResponse, match="ownership"):
            gatewayapi.reconcile(url, "master-test", values)
        assert len(requests) == count + 1


def test_empty_allowlist_never_creates_an_unrestricted_key() -> None:
    with gateway() as (url, rows, requests), pytest.raises(gatewayapi.KeyErrorResponse, match="nonempty"):
        gatewayapi.reconcile(url, "master-test", {**policy(), "models": []})
    assert requests == []
    assert rows == {}


def test_author_review_policy_separates_models_and_does_not_create_unused_author() -> None:
    company = {"models": {"author": ["gpt", "local"], "work_gpt": {"model": "writer", "fallback_models": ["backup"]},
                          "work_local": {"model": "local-code"}, "gate": ["gate"], "second_models": ["reviewer"]}}
    assert gatewaykeys.policies(company) == {"author": ["backup", "local-code", "writer"], "review": ["gate", "reviewer"]}
    company["models"]["author"] = ["claude"]
    assert gatewaykeys.policies(company) == {"review": ["gate", "reviewer"]}


def test_key_reconcile_refuses_unprivileged_caller(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gatewaykeys.os, "geteuid", lambda: 1000)
    with pytest.raises(SetupError, match="sudo"):
        gatewaykeys.reconcile(None)


def test_interrupted_reconciliation_reuses_stored_key_before_secret_projection(setup, monkeypatch: pytest.MonkeyPatch) -> None:
    stored = {}
    projected = []

    class Store:
        def exists(self, name):
            return name in stored

        def put(self, name, value, typed=False):
            stored[name] = value

        def get(self, name):
            return stored[name]

    monkeypatch.setattr(gatewaykeys.os, "geteuid", lambda: 0)
    monkeypatch.setattr(gatewaykeys.secretstore, "open_store", Store)
    monkeypatch.setattr(gatewaykeys.providerpod, "gateway_pod", lambda config: None)
    monkeypatch.setattr(gatewaykeys, "kubectl", lambda config, argv, data: projected.append((argv, json.loads(data))))
    with gateway() as (url, rows, requests):
        fail = True

        def execute(config, command):
            nonlocal fail
            values = json.loads(command.data)
            assert stored["fleet/example-co-gateway-review"] == values["key"]
            receipt = gatewayapi.reconcile(url, "master-test", values)
            if fail:
                fail = False
                raise SetupError("Connection lost after create")
            return json.dumps(receipt)

        monkeypatch.setattr(gatewaykeys.providerpod, "execute", execute)
        with pytest.raises(SetupError, match="Connection lost"):
            gatewaykeys.reconcile(setup)
        assert not projected
        assert gatewaykeys.reconcile(setup).ok
        assert len(rows) == 1
        assert [path for path, body in requests].count("/key/generate") == 1
    argv, document = projected[0]
    assert document["metadata"] == {"name": "fleet-accounts", "namespace": "fleet-example-co"}
    assert set(document["data"]) == {"review_key"}
    assert "--server-side" in argv
    assert all(secret not in " ".join(argv) for secret in stored.values())


@pytest.mark.parametrize("projection", ["missing", "different", "wrong-company"])
def test_probe_stops_before_model_call_when_company_role_key_is_not_projected(setup, monkeypatch: pytest.MonkeyPatch, projection: str) -> None:
    class Store:
        def get(self, name):
            assert name == "fleet/example-co-gateway-review"
            return "private-role-key"

    monkeypatch.setattr(providers.os, "geteuid", lambda: 0)
    monkeypatch.setattr(providers, "load", lambda path: setup)
    monkeypatch.setattr(gatewaykeys.secretstore, "open_store", Store)
    document = {"metadata": {"name": "fleet-accounts", "namespace": "fleet-example-co"},
                "data": {"review_key": base64.b64encode(b"private-role-key").decode()}}
    if projection == "missing":
        document["data"] = {}
    elif projection == "different":
        document["data"]["review_key"] = base64.b64encode(b"different-key").decode()
    else:
        document["metadata"]["namespace"] = "fleet-another-company"
    monkeypatch.setattr(gatewaykeys, "kubectl", lambda config, argv: json.dumps(document))
    monkeypatch.setattr(providers.providerpod, "execute", lambda *args: pytest.fail("A model must not be called before key projection"))
    args = argparse.Namespace(file=setup.company_manifest, operation="probe", family="gateway", account=1, model="gate-model-a")
    with pytest.raises(SetupError, match="Prepare keys") as failure:
        providers.run(args)
    assert "private-role-key" not in str(failure.value)


def test_projection_readback_uses_real_kubectl_against_loopback_kubernetes_api(setup, monkeypatch: pytest.MonkeyPatch) -> None:
    document = {"apiVersion": "v1", "kind": "Secret", "metadata": {"name": "fleet-accounts", "namespace": "fleet-example-co"},
                "data": {"review_key": base64.b64encode(b"private-role-key").decode()}}
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: str) -> None:
            return

        def do_GET(self) -> None:
            requests.append(self.path)
            path = self.path.split("?")[0]
            docs = {"/api": {"kind": "APIVersions", "apiVersion": "v1", "versions": ["v1"]},
                    "/apis": {"kind": "APIGroupList", "apiVersion": "v1", "groups": []},
                    "/api/v1": {"kind": "APIResourceList", "apiVersion": "v1", "groupVersion": "v1", "resources": [
                        {"name": "secrets", "singularName": "secret", "namespaced": True, "kind": "Secret", "verbs": ["get"]}]},
                    "/api/v1/namespaces/fleet-example-co/secrets/fleet-accounts": document}
            self.send_response(200 if path in docs else 404)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(docs.get(path, {})).encode())

    class Store:
        def get(self, name):
            return "private-role-key"

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    setup.kubeconfig.write_text(json.dumps({"apiVersion": "v1", "kind": "Config", "current-context": "default",
        "contexts": [{"name": "default", "context": {"cluster": "standin", "user": "standin"}}],
        "clusters": [{"name": "standin", "cluster": {"server": f"http://127.0.0.1:{server.server_port}"}}],
        "users": [{"name": "standin", "user": {}}]}))
    monkeypatch.setattr(gatewaykeys.secretstore, "open_store", Store)
    monkeypatch.setattr(operations, "validate_cluster", lambda config: None)

    def kubectl_binary(argv, data=None):
        result = subprocess.run(["/usr/bin/kubectl", *argv[2:]], input=data, capture_output=True, text=True, timeout=10, check=True)
        return result.stdout

    monkeypatch.setattr(operations, "run", kubectl_binary)
    try:
        assert gatewaykeys.projected_key(setup, "review") == "private-role-key"
        document["data"]["review_key"] = base64.b64encode(b"wrong-role-key").decode()
        with pytest.raises(SetupError, match="Prepare keys"):
            gatewaykeys.projected_key(setup, "review")
        assert requests.count("/api/v1/namespaces/fleet-example-co/secrets/fleet-accounts") == 2
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
