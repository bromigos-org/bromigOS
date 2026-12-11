"""What an outside fleet's shell egress proxy lets through (egress_addon.py runs it).

Pure functions over the policy the chart renders, so the tests run without mitmproxy.
A host rule is `name` (exactly), `.suffix` (any name under it, never the suffix itself)
or `re:<regex>` (the whole name). Private and in-cluster destinations are refused in both
modes: the proxy is the shells' way to the internet, never a way into the home network or
the cluster. Anything else that is not listed is refused in enforce mode and logged as
`would_deny` and let through in observe mode.
"""
from __future__ import annotations

import ipaddress
import json
import re
from dataclasses import dataclass

MODES = ("observe", "enforce")
# Refused in both modes, whatever the mode or the list says.
HARD = frozenset({"private", "bad-host"})
INTERNAL_SUFFIXES = (".local", ".internal", ".localdomain", ".svc", ".cluster.local", ".home.arpa", ".lan")
_NAME = re.compile(r"^[a-z0-9_]([a-z0-9_-]{0,62})(\.[a-z0-9_]([a-z0-9_-]{0,62}))*$")


@dataclass(frozen=True, slots=True)
class Decision:
    allow: bool
    reason: str          # listed, not-listed, port, private, bad-host
    rule: str = ""       # the host rule that allowed it


@dataclass(frozen=True, slots=True)
class Policy:
    mode: str
    hosts: tuple[str, ...]
    ports: frozenset[int]


def parse(text: str) -> Policy:
    data = json.loads(text)
    if not isinstance(data, dict) or data.get("mode") not in MODES:
        raise ValueError("policy mode must be observe or enforce")
    hosts = data.get("hosts")
    if not isinstance(hosts, list) or not all(isinstance(h, dict) and isinstance(h.get("match"), str) and h["match"] for h in hosts):
        raise ValueError("policy hosts must be a list of {match, why}")
    for host in hosts:
        if host["match"].startswith("re:"):
            re.compile(host["match"][3:])
    ports = data.get("ports")
    if not isinstance(ports, list) or not ports or not all(type(p) is int and 0 < p < 65536 for p in ports):
        raise ValueError("policy ports must list TCP ports")
    return Policy(data["mode"], tuple(h["match"].lower() for h in hosts), frozenset(ports))


def normalise(host: str | None) -> str:
    host = (host or "").strip().lower().rstrip(".")
    if host.startswith("[") and host.endswith("]"):
        host = host[1:-1]
    return host


def _address(host: str):
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        return None


def private(host: str) -> bool:
    """A destination inside: an address that is not global, or a name that only means one."""
    address = _address(host)
    if address is not None:
        mapped = getattr(address, "ipv4_mapped", None)
        return not (mapped or address).is_global
    return host == "localhost" or host.endswith(INTERNAL_SUFFIXES) or "." not in host


def matches(rule: str, host: str) -> bool:
    if rule.startswith("re:"):
        return re.fullmatch(rule[3:], host) is not None
    if rule.startswith("."):
        return host.endswith(rule) and len(host) > len(rule)
    return host == rule


def decide(policy: Policy, host: str | None, port: int) -> Decision:
    h = normalise(host)
    if not h or (_address(h) is None and not _NAME.match(h)):
        return Decision(False, "bad-host")
    if private(h):
        return Decision(False, "private")
    if port not in policy.ports:
        return Decision(False, "port")
    for rule in policy.hosts:
        if matches(rule, h):
            return Decision(True, "listed", rule)
    return Decision(False, "not-listed")


def sni_decision(host: str, sni: str | None) -> Decision:
    """A tunnel's TLS must name the host it CONNECTed to (no domain fronting)."""
    if sni and normalise(sni) != host:
        return Decision(False, "sni")
    return Decision(True, "listed")


def verdict(policy: Policy, decision: Decision) -> str:
    """allow, deny or would_deny."""
    if decision.allow:
        return "allow"
    if decision.reason in HARD or policy.mode == "enforce":
        return "deny"
    return "would_deny"
