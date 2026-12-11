"""The ghost shells' walls in an outside fleet's workers chart (BROMI-1521)."""
import importlib.util
import ipaddress
import json
import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest
import yaml
from bromigos_homelab.business import manifest
from bromigos_homelab.fleetsetup import workers
from bromigos_homelab.fleetsetup.config import SetupError

CHART = Path(__file__).resolve().parents[1] / "share/fleet-runtime/charts/workers"
NAMESPACE = "fleet-example-co-workers"
HOME = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "169.254.0.0/16")


def _module(name: str):
    spec = importlib.util.spec_from_file_location(name, CHART / "files" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode, before = True, sys.dont_write_bytecode
    try:
        sys.modules[name] = module
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = before
    return module


rules = _module("egress_rules")


@pytest.fixture
def company(tmp_path: Path) -> Path:
    document = yaml.safe_load((Path(__file__).parent / "fixtures/business/example-co.yaml").read_text())
    document.pop("tickets")
    document["github"]["runner_app"] = {
        "slug": "example-runner", "app_id": 4, "installation_id": 5,
        "secret": "local:fleet/example-co-runner-app",
    }
    target = tmp_path / "company.yaml"
    target.write_text(yaml.safe_dump(document))
    return target


def _render(values: dict, tmp_path: Path, *extra: str) -> subprocess.CompletedProcess:
    settings = tmp_path / "workers.json"
    settings.write_text(json.dumps(values))
    return subprocess.run(["helm", "template", "fleet-workers", str(CHART), "--namespace", NAMESPACE,
                           "-f", str(settings), *extra], capture_output=True, text=True, timeout=30, check=False)


def _resources(values: dict, tmp_path: Path) -> dict:
    result = _render(values, tmp_path)
    assert result.returncode == 0, result.stderr
    return {(row["kind"], row["metadata"]["name"]): row for row in yaml.safe_load_all(result.stdout) if row}


def _pods(resources: dict) -> dict:
    return {row["spec"]["runnerScaleSetName"]: row["spec"]["template"]
            for (kind, _), row in resources.items() if kind == "AutoscalingRunnerSet"}


def _walls_out(rule: dict) -> bool:
    """An ipBlock rule leaves out every home and cluster range."""
    return all(any(ipaddress.ip_network(cidr).subnet_of(ipaddress.ip_network(gone)) or cidr == gone
                   for gone in block["ipBlock"]["except"]) for block in rule["to"] for cidr in HOME)


def test_shells_go_out_through_the_proxy_and_observe_by_default(company: Path, tmp_path: Path) -> None:
    resources = _resources(workers.values(company), tmp_path)
    pods = _pods(resources)
    shell = pods["example-co-agents-shell"]
    assert shell["metadata"]["labels"] == {workers.SHELL_LABEL: "true"}
    env = {row["name"]: row["value"] for row in shell["spec"]["containers"][0]["env"]}
    assert env["HTTPS_PROXY"] == env["https_proxy"] == "http://fleet-egress-proxy:3128"
    assert env["FLEET_EGRESS_MODE"] == "observe"
    assert env["FLEET_GATEWAY_URL"] == "http://fleet-gateway.fleet-example-co.svc.cluster.local:4000"
    assert {"name": "shell-check", "mountPath": "/etc/bromigos/fleet", "readOnly": True} in shell["spec"]["containers"][0]["volumeMounts"]
    for other in ("example-co-agents", "example-co-agents-timer"):
        assert "metadata" not in pods[other] or workers.SHELL_LABEL not in pods[other]["metadata"].get("labels", {})
        assert "env" not in pods[other]["spec"]["containers"][0]

    policy = resources[("NetworkPolicy", "fleet-shell")]["spec"]
    assert policy["podSelector"] == {"matchLabels": {workers.SHELL_LABEL: "true"}}
    assert policy["policyTypes"] == ["Ingress", "Egress"] and "ingress" not in policy
    selected = [rule for rule in policy["egress"] if "podSelector" in rule["to"][0]]
    targets = {(rule["to"][0].get("namespaceSelector", {}).get("matchLabels", {}).get("kubernetes.io/metadata.name"),
                tuple(sorted(rule["to"][0]["podSelector"]["matchLabels"].items())),
                tuple(port["port"] for port in rule["ports"])) for rule in selected}
    assert targets == {
        ("kube-system", (("k8s-app", "kube-dns"),), (53, 53)),
        (None, (("app", "fleet-egress-proxy"),), (3128,)),
        ("fleet-example-co", (("app", "fleet-gateway"),), (4000,)),
        ("fleet-example-co", (("app", "fleet-broker"),), (8080, 8084, 8087)),
    }
    internet = [rule for rule in policy["egress"] if "ipBlock" in rule["to"][0]]
    assert len(internet) == 1 and internet[0]["to"][0]["ipBlock"]["cidr"] == "0.0.0.0/0"
    assert _walls_out(internet[0])

    config = resources[("ConfigMap", "fleet-egress-proxy")]["data"]
    loaded = rules.parse(config["policy.json"])
    assert loaded.mode == "observe"
    assert {"github.com", "api.github.com"} <= set(loaded.hosts)
    assert config["egress_rules.py"] == (CHART / "files/egress_rules.py").read_text()
    proxy = resources[("Deployment", "fleet-egress-proxy")]["spec"]["template"]["spec"]
    assert proxy["containers"][0]["image"] == workers.EGRESS_IMAGE
    assert proxy["automountServiceAccountToken"] is False
    assert proxy["containers"][0]["securityContext"]["capabilities"] == {"drop": ["ALL"]}
    walls = resources[("NetworkPolicy", "fleet-egress-proxy")]["spec"]
    assert walls["ingress"] == [{"from": [{"podSelector": {"matchLabels": {workers.SHELL_LABEL: "true"}}}],
                                 "ports": [{"protocol": "TCP", "port": 3128}]}]
    out = [rule for rule in walls["egress"] if "ipBlock" in rule["to"][0]]
    assert len(out) == 1 and _walls_out(out[0])
    assert sorted(port["port"] for port in out[0]["ports"]) == [80, 443]
    check = resources[("ConfigMap", "fleet-shell-check")]["data"]["shell-check.sh"]
    assert check == (CHART / "files/shell-check.sh").read_text()


def test_enforce_leaves_the_proxy_as_the_only_way_out(company: Path, tmp_path: Path) -> None:
    document = yaml.safe_load(company.read_text())
    document["lab"]["egress"] = "enforce"
    company.write_text(yaml.safe_dump(document))
    resources = _resources(workers.values(company), tmp_path)
    policy = resources[("NetworkPolicy", "fleet-shell")]["spec"]
    assert not [rule for rule in policy["egress"] if "ipBlock" in rule["to"][0]]
    assert rules.parse(resources[("ConfigMap", "fleet-egress-proxy")]["data"]["policy.json"]).mode == "enforce"
    env = {row["name"]: row["value"] for row in _pods(resources)["example-co-agents-shell"]["spec"]["containers"][0]["env"]}
    assert env["FLEET_EGRESS_MODE"] == "enforce"


def test_blocked_addresses_join_the_walls(company: Path, tmp_path: Path) -> None:
    values = workers.values(company)
    values["egress"]["blockedAddresses"] = ["203.0.113.7"]
    resources = _resources(values, tmp_path)
    for name in ("fleet-shell", "fleet-egress-proxy"):
        blocks = [rule["to"][0]["ipBlock"] for rule in resources[("NetworkPolicy", name)]["spec"]["egress"] if "ipBlock" in rule["to"][0]]
        assert all("203.0.113.7/32" in block["except"] for block in blocks) and blocks


def test_unknown_egress_mode_is_refused(company: Path, tmp_path: Path) -> None:
    document = yaml.safe_load(company.read_text())
    document["lab"]["egress"] = "off"
    company.write_text(yaml.safe_dump(document))
    with pytest.raises((SetupError, manifest.ManifestError)):
        workers.values(company)


@pytest.mark.parametrize("override", [["--set", "egress.mode=off"], ["--set", "egress.image=docker.io/mitmproxy/mitmproxy:12.3.1"],
                                      ["--set", "egress.controlNamespace="]])
def test_chart_refuses_unsafe_egress_values(company: Path, tmp_path: Path, override: list[str]) -> None:
    result = _render(workers.values(company), tmp_path, *override)
    assert result.returncode != 0 and "egress" in result.stderr


POLICY = rules.parse(json.dumps({"mode": "observe", "ports": [443, 80], "hosts": [
    {"match": "github.com"}, {"match": ".githubusercontent.com"},
    {"match": "re:^productionresultssa[0-9]{1,2}\\.blob\\.core\\.windows\\.net$"}]}))
ENFORCE = rules.Policy("enforce", POLICY.hosts, POLICY.ports)


@pytest.mark.parametrize(("host", "port", "observe", "enforce", "reason"), [
    ("github.com", 443, "allow", "allow", "listed"),
    ("GitHub.com.", 443, "allow", "allow", "listed"),
    ("objects.githubusercontent.com", 443, "allow", "allow", "listed"),
    ("productionresultssa12.blob.core.windows.net", 443, "allow", "allow", "listed"),
    ("githubusercontent.com", 443, "would_deny", "deny", "not-listed"),
    ("github.com.example.net", 443, "would_deny", "deny", "not-listed"),
    ("example.com", 443, "would_deny", "deny", "not-listed"),
    ("github.com", 22, "would_deny", "deny", "port"),
    ("10.43.0.1", 443, "deny", "deny", "private"),
    ("192.168.1.1", 80, "deny", "deny", "private"),
    ("169.254.169.254", 80, "deny", "deny", "private"),
    ("[::ffff:10.0.0.1]", 443, "deny", "deny", "private"),
    ("::1", 443, "deny", "deny", "private"),
    ("kubernetes.default.svc", 443, "deny", "deny", "private"),
    ("fleet-gateway.fleet-example-co.svc.cluster.local", 4000, "deny", "deny", "private"),
    ("fleet-gateway", 4000, "deny", "deny", "private"),
    ("router.lan", 80, "deny", "deny", "private"),
    ("bad host", 443, "deny", "deny", "bad-host"),
])
def test_proxy_rules(host: str, port: int, observe: str, enforce: str, reason: str) -> None:
    decision = rules.decide(POLICY, host, port)
    assert decision.reason == reason
    assert rules.verdict(POLICY, decision) == observe
    assert rules.verdict(ENFORCE, rules.decide(ENFORCE, host, port)) == enforce


def test_tls_must_name_the_connected_host() -> None:
    assert rules.sni_decision("github.com", "github.com").allow
    assert rules.sni_decision("github.com", None).allow
    fronted = rules.sni_decision("github.com", "example.com")
    assert rules.verdict(ENFORCE, fronted) == "deny" and rules.verdict(POLICY, fronted) == "would_deny"


@pytest.fixture
def addon(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """The mitmproxy addon over a stand-in for mitmproxy's types."""
    class Response:
        def __init__(self, status, body, headers):
            self.status_code, self.content, self.headers = status, body, dict(headers)

        @classmethod
        def make(cls, status, body, headers):
            return cls(status, body, headers)

    fake = types.ModuleType("mitmproxy")
    fake.http = types.SimpleNamespace(Response=Response, HTTPFlow=object)
    fake.tls = types.SimpleNamespace(ClientHelloData=object)
    monkeypatch.setitem(sys.modules, "mitmproxy", fake)

    def load(mode: str):
        policy = tmp_path / f"{mode}.json"
        policy.write_text(json.dumps({"mode": mode, "ports": [443, 80], "hosts": [{"match": "github.com"}]}))
        monkeypatch.setenv("EGRESS_POLICY", str(policy))
        return _module("egress_addon").addons[0]
    return load


def _flow(host: str, port: int, client: str = "c1"):
    request = types.SimpleNamespace(host=host, port=port, headers={"proxy-authorization": "Basic eDp5"})
    return types.SimpleNamespace(request=request, response=None, metadata={},
                                 client_conn=types.SimpleNamespace(id=client, peername=("10.42.0.9", 5000)))


def _hello(client: str, sni: str):
    return types.SimpleNamespace(context=types.SimpleNamespace(client=types.SimpleNamespace(id=client)),
                                 client_hello=types.SimpleNamespace(sni=sni), ignore_connection=False)


def test_addon_marks_in_observe_and_refuses_in_enforce(addon, capsys: pytest.CaptureFixture[str]) -> None:
    observe = addon("observe")
    allowed, offlist, inside = _flow("github.com", 443), _flow("example.com", 443, "c2"), _flow("10.43.0.1", 443, "c3")
    for flow in (allowed, offlist, inside):
        observe.http_connect(flow)
        assert "proxy-authorization" not in flow.request.headers
    assert allowed.response is None
    assert offlist.response.status_code == 200 and offlist.response.headers["X-Egress-Decision"] == "would-deny"
    assert inside.response.status_code == 403 and inside.response.headers["X-Egress-Reason"] == "private"
    hello = _hello("c1", "github.com")
    observe.tls_clienthello(hello)
    assert hello.ignore_connection is True
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [row["decision"] for row in lines] == ["allow", "allow", "would_deny", "deny"]
    assert all("Basic" not in json.dumps(row) for row in lines)

    enforce = addon("enforce")
    offlist = _flow("example.com", 443, "c4")
    enforce.http_connect(offlist)
    assert offlist.response.status_code == 403 and offlist.response.headers["X-Egress-Decision"] == "deny"
    tunnel = _flow("github.com", 443, "c5")
    enforce.http_connect(tunnel)
    fronted = _hello("c5", "example.com")
    enforce.tls_clienthello(fronted)
    assert fronted.ignore_connection is False
    inner = _flow("example.com", 443, "c5")
    enforce.request(inner)
    assert inner.response.status_code == 403 and inner.response.headers["X-Egress-Reason"] == "sni"
    plain = _flow("example.com", 80, "c6")
    enforce.request(plain)
    assert plain.response.status_code == 403


def test_shell_check_parses() -> None:
    script = CHART / "files/shell-check.sh"
    subprocess.run(["bash", "-n", str(script)], check=True, timeout=10)
    if shutil.which("shellcheck"):
        subprocess.run(["shellcheck", "-S", "warning", str(script)], check=True, timeout=30)
    text = script.read_text()
    for wall in ("the cluster's API", "the home network", "the node's cluster API", "GitHub's API", "the fleet's gateway"):
        assert wall in text
