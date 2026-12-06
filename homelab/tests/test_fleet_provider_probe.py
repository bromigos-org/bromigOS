import json
import os
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest
from bromigos_homelab.fleetsetup import providerprobe
from bromigos_homelab.fleetsetup.providerprobe import (
    RESPONSES,
    ProbeError,
    ProbeOptions,
    probe,
)


@contextmanager
def endpoint(mode: str) -> Iterator[str]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: str) -> None:
            return

        def do_GET(self) -> None:
            if mode == "restricted-key" and self.headers.get("Authorization") != "Bearer selected-role-key":
                self.send_response(401)
                self.end_headers()
                return
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"data": [{"id": "local-code"}]}).encode())

        def do_POST(self) -> None:
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            messages = request.get("messages", request.get("input"))
            nonce = messages[0]["content"].split()[-1]
            if self.path.endswith("/responses"):
                if mode == "chat-only":
                    self.send_response(404)
                    self.end_headers()
                    return
                if messages[-1].get("type") == "function_call_output":
                    output = [{"type": "message", "role": "assistant", "content": [
                        {"type": "output_text", "text": nonce if mode != "wrong-result" else "wrong"}]}]
                else:
                    output = [{"type": "function_call", "call_id": "call-1", "name": "fleet_probe" if mode != "wrong-tool" else "shell",
                               "arguments": json.dumps({"nonce": nonce if mode != "wrong-arguments" else "wrong"})}]
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({"output": output}).encode())
                return
            if mode == "unauthorized":
                self.send_response(401)
                self.end_headers()
                self.wfile.write(b"private-service-credential")
                return
            if messages[-1]["role"] == "tool":
                message = {"role": "assistant", "content": nonce if mode != "wrong-result" else "wrong"}
            else:
                message = {"role": "assistant", "content": None, "tool_calls": [{"id": "call-1", "type": "function",
                           "function": {"name": "fleet_probe" if mode != "wrong-tool" else "shell",
                                        "arguments": json.dumps({"nonce": nonce if mode != "wrong-arguments" else "wrong"})}}]}
            if mode == "text-only":
                message = {"role": "assistant", "content": "ready"}
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"choices": [{"message": message}]}).encode())

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1"
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=5)


def test_endpoint_probe_requires_model_and_complete_tool_roundtrip() -> None:
    with endpoint("ready") as url:
        assert probe(url, "local-code") == "tool-roundtrip-v1"


@pytest.mark.parametrize("mode", ["unauthorized", "wrong-tool", "wrong-result", "wrong-arguments", "text-only"])
def test_probe_refuses_unusable_models_without_returning_service_secrets(mode: str) -> None:
    with endpoint(mode) as url, pytest.raises(ProbeError) as failure:
        probe(url, "local-code")
    assert "private-service-credential" not in str(failure.value)


def test_probe_refuses_absent_model_and_credentials_in_endpoint() -> None:
    with endpoint("ready") as url, pytest.raises(ProbeError, match="model"):
        probe(url, "missing")
    with pytest.raises(ProbeError, match="endpoint"):
        probe("http://secret:credential@127.0.0.1/v1", "local-code")


def test_responses_probe_requires_a_complete_function_call_continuation() -> None:
    with endpoint("ready") as url:
        assert probe(url, "local-code", ProbeOptions(protocol=RESPONSES)) == RESPONSES


@pytest.mark.parametrize("mode", ["chat-only", "wrong-tool", "wrong-result", "wrong-arguments"])
def test_chat_success_cannot_substitute_for_responses_writer_readiness(mode: str) -> None:
    with endpoint(mode) as url, pytest.raises(ProbeError):
        probe(url, "local-code", ProbeOptions(protocol=RESPONSES))


def test_pod_probe_uses_selected_role_key_from_stdin_and_never_master_env() -> None:
    with endpoint("restricted-key") as url:
        payload = {"endpoint": url, "model": "local-code", "api_key": "selected-role-key"}
        result = subprocess.run([sys.executable, providerprobe.__file__], input=json.dumps(payload),
                                env={**os.environ, "LITELLM_MASTER_KEY": "wrong-master"}, text=True, capture_output=True, timeout=10, check=False)
    assert result.returncode == 0
    assert json.loads(result.stdout) == {"ok": True, "protocol": "tool-roundtrip-v1"}
    assert "selected-role-key" not in result.stdout + result.stderr
    assert "wrong-master" not in result.stdout + result.stderr
