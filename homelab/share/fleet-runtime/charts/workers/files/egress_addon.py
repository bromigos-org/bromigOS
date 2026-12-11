"""An outside fleet's shell egress proxy: a mitmproxy addon (charts/workers, `egress`).

mitmdump runs it with `-s egress_addon.py`; egress_rules.py beside it decides. It never
reads TLS: an allowed CONNECT is a plain tunnel, and a tunnel whose TLS names another
host than the one it CONNECTed to is not passed through when enforcing. Plain HTTP
requests are decided the same way. Every decision is one JSON line on stdout, never a
header value or a body.

Refusals answer 403 with `X-Egress-Decision: deny` and `X-Egress-Reason`. In observe
mode, what enforce would refuse goes through marked `X-Egress-Decision: would-deny`, so
the in-shell check (shell-check.sh) can see the mode.
"""
from __future__ import annotations

import json
import os
import sys
import time

from mitmproxy import http, tls

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import egress_rules as rules  # noqa: E402

POLICY_FILE = os.environ.get("EGRESS_POLICY", "/addon/policy.json")


def _refusal(reason: str) -> http.Response:
    return http.Response.make(403, f"egress: refused ({reason}) by this fleet's shell egress proxy.\n".encode(),
                              {"Content-Type": "text/plain", "X-Egress-Decision": "deny", "X-Egress-Reason": reason})


class Egress:
    def __init__(self) -> None:
        with open(POLICY_FILE, encoding="utf-8") as handle:
            self.policy = rules.parse(handle.read())
        self.tunnels: dict[str, str] = {}   # client connection id -> CONNECTed host
        self.log("start", decision="allow", mode=self.policy.mode, hosts=len(self.policy.hosts))

    @staticmethod
    def log(event: str, **fields) -> None:
        row = {"ts": round(time.time(), 3), "event": event}
        row.update({key: value for key, value in fields.items() if value is not None})
        print(json.dumps(row, separators=(",", ":")), flush=True)

    def _decide(self, flow: http.HTTPFlow, event: str) -> str:
        host, port = flow.request.host, flow.request.port
        decision = rules.decide(self.policy, host, port)
        word = rules.verdict(self.policy, decision)
        self.log(event, decision=word, reason=decision.reason, rule=decision.rule or None,
                 host=rules.normalise(host)[:253], port=port, client=flow.client_conn.peername[0] if flow.client_conn.peername else None)
        if word == "deny":
            flow.response = _refusal(decision.reason)
        return word

    def http_connect(self, flow: http.HTTPFlow) -> None:
        flow.request.headers.pop("proxy-authorization", None)
        word = self._decide(flow, "connect")
        self.tunnels[flow.client_conn.id] = rules.normalise(flow.request.host)
        if word == "would_deny":
            reason = rules.decide(self.policy, flow.request.host, flow.request.port).reason
            flow.response = http.Response.make(200, b"", {"X-Egress-Decision": "would-deny", "X-Egress-Reason": reason})

    def tls_clienthello(self, data: tls.ClientHelloData) -> None:
        host = self.tunnels.get(data.context.client.id)
        if host is None:
            data.ignore_connection = True
            return
        decision = rules.sni_decision(host, data.client_hello.sni)
        if not decision.allow:
            word = rules.verdict(self.policy, decision)
            self.log("tls", decision=word, reason=decision.reason, host=host, sni=(data.client_hello.sni or "")[:253])
            if word == "deny":
                return      # not passed through: the client meets a certificate it does not trust
        data.ignore_connection = True

    def request(self, flow: http.HTTPFlow) -> None:
        if flow.client_conn.id in self.tunnels:
            # Allowed tunnels are never read, so a request inside one is a tunnel whose
            # TLS named another host (tls_clienthello): refused, even from a client that
            # accepted mitmproxy's certificate.
            flow.response = _refusal("sni")
            return
        flow.request.headers.pop("proxy-authorization", None)
        if self._decide(flow, "request") == "would_deny":
            flow.metadata["egress_would_deny"] = rules.decide(self.policy, flow.request.host, flow.request.port).reason

    def response(self, flow: http.HTTPFlow) -> None:
        reason = flow.metadata.get("egress_would_deny")
        if reason and flow.response is not None:
            flow.response.headers["X-Egress-Decision"] = "would-deny"
            flow.response.headers["X-Egress-Reason"] = reason

    def client_disconnected(self, client) -> None:
        self.tunnels.pop(client.id, None)


addons = [Egress()]
