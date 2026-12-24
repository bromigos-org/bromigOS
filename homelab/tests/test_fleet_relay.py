"""`bromigos fleet setup --relay-url`: the fleet's event endpoint, carried to the broker and shown by status.

The relay protocol is the public runtime's (ghost-shift docs/events.md, "The relay", read at
commit d8328f0c): the broker pulls `GET <relay>/pull/<company>?after=<seq>&wait=<s>` with a
bearer token, and reads 401 or 403 as a refused token (ghost-shift broker/relay.py,
`RelayFollower`). The broker refuses any relay address but `https://<host>` with nothing after
it (broker/relay.py, `parse_events_config`). The stand-in relay below answers that route only,
refuses a missing token with 401, and serves nothing else.
"""
import contextlib
import io
import json
import subprocess
import urllib.error
import urllib.parse
from pathlib import Path

import pytest
import yaml
from bromigos_homelab.fleetsetup import cli, health, relay, snapshot
from bromigos_homelab.fleetsetup.config import SetupConfig, SetupError, identity, load, save
from bromigos_homelab.fleetsetup.result import Result
from bromigos_homelab.fleetsetup.scheduler import Scheduler
from test_fleetsetup import runtime_bundle

HERE = Path(__file__).resolve().parent
BINARY = HERE.parent / "bin" / "bromigos-fleet"
COMPANY = HERE / "fixtures" / "business" / "example-co.yaml"
RELAY = "https://relay.example.invalid"


def request(tmp_path: Path) -> Path:
    target = tmp_path / "fleet.json"
    save(target, SetupConfig(COMPANY, tmp_path / "runtime"))
    return target


def fleet(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([str(BINARY), *args], capture_output=True, text=True, check=False)


# ── setup ──────────────────────────────────────────────────────────────────────────────

def test_setup_relay_url_sets_the_event_endpoint_without_a_terminal(tmp_path: Path) -> None:
    target = request(tmp_path)
    done = fleet("setup", "--relay-url", "https://Relay.Example.Invalid/", "--request", str(target), "--json")
    result = json.loads(done.stdout)
    assert done.returncode == 0, done.stdout + done.stderr
    assert result["state"] == "configured"
    assert f"Event endpoint: {RELAY}." in result["actions"]
    assert json.loads(target.read_text())["events_relay"] == RELAY
    assert load(target) == SetupConfig(COMPANY.resolve(), (tmp_path / "runtime").resolve(), events_relay=RELAY)
    assert target.stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("address", ["http://relay.example.invalid", "https://relay.example.invalid/in/example-co",
                                     "https://relay.example.invalid:8443", "https://user@relay.example.invalid",
                                     "https://relay.example.invalid?x=1", ""])
def test_setup_refuses_an_address_the_broker_refuses(tmp_path: Path, address: str) -> None:
    target = request(tmp_path)
    before = target.read_bytes()
    done = fleet("setup", "--relay-url", address, "--request", str(target), "--json")
    assert done.returncode == 1
    assert json.loads(done.stdout)["state"] == "blocked"
    assert target.read_bytes() == before


def test_setup_relay_url_needs_an_existing_request(tmp_path: Path) -> None:
    done = fleet("setup", "--relay-url", RELAY, "--request", str(tmp_path / "missing.json"), "--json")
    assert done.returncode == 1
    assert json.loads(done.stdout)["state"] == "not-configured"
    assert not (tmp_path / "missing.json").exists()


def test_setup_init_takes_the_relay_too(tmp_path: Path) -> None:
    target = tmp_path / "fleet.json"
    done = fleet("init", str(target), "--company-manifest", str(COMPANY), "--runtime-bundle", str(tmp_path / "runtime"),
                 "--relay-url", RELAY, "--json")
    assert done.returncode == 0, done.stdout + done.stderr
    assert load(target).events_relay == RELAY


def test_setup_request_with_a_bad_relay_is_refused_on_load(tmp_path: Path) -> None:
    target = request(tmp_path)
    document = json.loads(target.read_text())
    target.write_text(json.dumps(dict(document, events_relay="https://relay.example.invalid/pull")))
    with pytest.raises(SetupError, match="https://<host>"):
        load(target)


# ── the chart and the reviewed plan ─────────────────────────────────────────────────────

class Chart:
    class resource:
        name = "fleet-control-plane"


def compiled(tmp_path: Path) -> Path:
    from bromigos_homelab.fleetsetup.controlplane import ControlPlane, Identity, Images, compile_chart
    image = "example.invalid/service@sha256:" + "a" * 64
    return compile_chart(ControlPlane(COMPANY, Identity("https://identity.example.invalid/", "https://identity.example.invalid/jwks", "owner-42"),
                                      Images(image, image, image)), tmp_path / "compiled")


def render(values: Path, extra: list[str]) -> str:
    return subprocess.run(["helm", "template", "fleet-control-plane", str(values.parent / "charts" / "control-plane"),
                           "--namespace", "fleet-example-co", "-f", str(values), *extra], check=True, capture_output=True, text=True).stdout


def test_chart_gives_the_broker_the_relay_as_its_events_config(tmp_path: Path) -> None:
    from bromigos_homelab.fleetsetup.runtime import inspect_relay, relay_values
    values = compiled(tmp_path)
    config = SetupConfig(COMPANY, tmp_path / "runtime", events_relay=RELAY)
    rendered = render(values, relay_values(config, Chart))
    inspect_relay(rendered, RELAY)
    docs = [d for d in yaml.safe_load_all(rendered) if d]
    config_map = next(d for d in docs if d["kind"] == "ConfigMap" and d["metadata"]["name"] == "fleet-service-config")
    assert json.loads(config_map["data"]["events.json"]) == {"relay": RELAY, "businesses": {}}
    broker = next(d for d in docs if d["kind"] == "Deployment" and d["metadata"]["name"] == "fleet-broker")
    env = {e["name"]: e["value"] for e in broker["spec"]["template"]["spec"]["containers"][0]["env"]}
    assert env["BROKER_EVENTS_CONFIG"] == "/config/events.json"


def test_chart_without_a_relay_has_no_events_config(tmp_path: Path) -> None:
    from bromigos_homelab.fleetsetup.runtime import inspect_relay, relay_values
    values = compiled(tmp_path)
    assert relay_values(SetupConfig(COMPANY, tmp_path / "runtime"), Chart) == []
    rendered = render(values, [])
    config_map = next(d for d in yaml.safe_load_all(rendered) if d and d["kind"] == "ConfigMap" and d["metadata"]["name"] == "fleet-service-config")
    assert "events.json" not in config_map["data"]
    with pytest.raises(SetupError, match="prepare the runtime again"):
        inspect_relay(rendered, RELAY)


def test_chart_refuses_a_relay_address_with_a_path(tmp_path: Path) -> None:
    values = compiled(tmp_path)
    with pytest.raises(subprocess.CalledProcessError):
        render(values, ["--set-json", 'eventsConfig={"relay":"https://relay.example.invalid/x","businesses":{}}'])


def test_fingerprint_reviews_the_relay_and_keeps_old_plans_without_one(tmp_path: Path) -> None:
    bundle = runtime_bundle(tmp_path)
    kubeconfig = tmp_path / "kubeconfig"
    kubeconfig.write_text("{}")
    plain = SetupConfig(COMPANY, bundle, kubeconfig)
    assert "events_relay" not in identity(plain)
    assert snapshot.fingerprint(plain) != snapshot.fingerprint(SetupConfig(COMPANY, bundle, kubeconfig, events_relay=RELAY))
    assert snapshot.fingerprint(SetupConfig(COMPANY, bundle, kubeconfig, events_relay=RELAY)) != snapshot.fingerprint(
        SetupConfig(COMPANY, bundle, kubeconfig, events_relay="https://other.example.invalid"))


def test_stage_carries_the_relay_into_the_installed_copy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bundle = runtime_bundle(tmp_path)
    kubeconfig = tmp_path / "kubeconfig"
    kubeconfig.write_text("{}")
    company = tmp_path / "company.yaml"
    company.write_bytes(COMPANY.read_bytes())
    monkeypatch.setattr(snapshot, "STATE", tmp_path / "installed")
    config = SetupConfig(company, bundle, kubeconfig, events_relay=RELAY)
    assert snapshot.stage(config, snapshot.fingerprint(config)).events_relay == RELAY


# ── status ─────────────────────────────────────────────────────────────────────────────

class StandInRelay:
    """Answers only `GET /pull/<company>`, refusing a missing or wrong token with 401, as the relay does."""

    def __init__(self, company: str = "example-co") -> None:
        self.company = company
        self.seen: list = []

    def __call__(self, request, timeout):
        self.seen.append(request)
        url = urllib.parse.urlsplit(request.full_url)
        if request.get_method() != "GET" or url.path != f"/pull/{self.company}":
            raise urllib.error.HTTPError(request.full_url, 404, "Not Found", {}, io.BytesIO(b""))
        if request.get_header("Authorization") != "Bearer right-token":
            raise urllib.error.HTTPError(request.full_url, 401, "Unauthorized", {}, io.BytesIO(b""))
        return contextlib.closing(io.BytesIO(b'{"events": [], "cursor": 0, "dropped": 0}'))  # pragma: no cover


def offline(*_args, **_kwargs):
    raise urllib.error.URLError("no route to host")


def status_json(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, events_relay: str, opener) -> dict:
    bundle = runtime_bundle(tmp_path)
    kubeconfig = tmp_path / "kubeconfig"
    kubeconfig.write_text("{}")
    target = tmp_path / "fleet.json"
    save(target, SetupConfig(COMPANY, bundle, kubeconfig, events_relay=events_relay))
    monkeypatch.setattr(health, "CACHE", tmp_path / "health")
    monkeypatch.setattr(health, "run", lambda *_a, **_k: (_ for _ in ()).throw(SetupError("offline")))
    monkeypatch.setattr(health.providers, "status", lambda config: Result(True, "configured"))
    monkeypatch.setattr("bromigos_homelab.fleetsetup.scheduler.inspect", lambda config: Scheduler("example-org/agents", (), False, False, ""))
    monkeypatch.setattr(health, "relay_probe", lambda address, company: relay.probe(address, company, opener=opener))
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        cli.main(["status", str(target), "--json"])
    return json.loads(out.getvalue())


def test_status_shows_the_relay_connected_at_its_address(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    stand_in = StandInRelay()
    result = status_json(tmp_path, monkeypatch, RELAY, stand_in)
    assert result["relay"] == {"url": RELAY, "state": "connected"}
    assert {"name": "events-relay", "state": "connected"} in result["services"]
    sent = stand_in.seen[0]
    assert sent.full_url == f"{RELAY}/pull/example-co?after=0&wait=0"
    assert sent.get_header("Authorization") is None


def test_status_shows_an_unreachable_relay(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    result = status_json(tmp_path, monkeypatch, RELAY, offline)
    assert result["relay"] == {"url": RELAY, "state": "unreachable"}


def test_status_without_a_relay_shows_none(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    result = status_json(tmp_path, monkeypatch, "", offline)
    assert result["relay"] is None
    assert all(service["name"] != "events-relay" for service in result["services"])


def test_status_probe_tells_a_relay_from_another_server() -> None:
    assert relay.probe(RELAY, "example-co", opener=StandInRelay()) == "connected"
    assert relay.probe(RELAY, "example-co", opener=StandInRelay(company="other-co")) == "unreachable"   # 404: no such route
    html = lambda request, timeout: contextlib.closing(io.BytesIO(b"<html>parked domain</html>"))  # noqa: E731
    assert relay.probe(RELAY, "example-co", opener=html) == "unreachable"
    served = lambda request, timeout: contextlib.closing(io.BytesIO(b'{"events": [], "cursor": 7, "dropped": 0}'))  # noqa: E731
    assert relay.probe(RELAY, "example-co", opener=served) == "connected"
    assert relay.probe(RELAY, "example-co", opener=offline) == "unreachable"
