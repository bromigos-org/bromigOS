"""The events relay's core, with the standard library only (unittest; pytest runs it too).

tests/test_fleet_relay.py covers the command line, the chart (real helm) and status end to end;
this file covers what those build on, so it also runs where pytest, helm and jsonschema are not
installed. The relay protocol is the public runtime's (ghost-shift docs/events.md, "The relay",
and broker/relay.py at commit d8328f0c): `GET <relay>/pull/<company>` with a bearer token, a
missing or wrong token refused with 401 or 403, and only `https://<host>` taken as an address.
"""
import contextlib
import email.message
import hashlib
import http.client
import io
import json
import tempfile
import unittest
import urllib.error
import urllib.parse
import urllib.request
import urllib.response
from pathlib import Path

from bromigos_homelab.fleetsetup import relay, snapshot
from bromigos_homelab.fleetsetup.config import SetupConfig, SetupError, load, relay_address, save

RELAY = "https://relay.example.invalid"


class StandInRelay:
    """The relay's pull route, as far as a tokenless probe can reach it.

    What it mirrors, read 2026-12-24 in bromigos-org/ghost-shift at commit d8328f0c (MIT OR Apache-2.0):
    - docs/events.md:172 ("Out, to the lab only"): the route is `GET /pull/<company>?after=<seq>&wait=<s>`
      and it takes `Authorization: Bearer <pull token>`; nothing else is served to the lab.
    - broker/tests/test_relay.py:67-81, the engine's own stand-in for the relay's pull: a request without
      the company's pull token is answered `401` with the body `{}`.
    - broker/relay.py:1004, the broker's follower: `401` or `403` from the relay means "the token is refused".
    The Worker's own source is in the lab's private repository and could not be read here. Its answer
    to a route other than the pull is not documented: this stand-in answers 404 there, which the probe
    counts as unreachable, so any other refusal there reads as unreachable too. It never serves a pull
    without a token, because the relay never does.
    """

    def __init__(self, company: str = "example-co") -> None:
        self.company = company
        self.seen: list = []

    def __call__(self, request, timeout):
        self.seen.append(request)
        url = urllib.parse.urlsplit(request.full_url)
        query = urllib.parse.parse_qs(url.query)
        if request.get_method() != "GET" or url.path != f"/pull/{self.company}" or set(query) - {"after", "wait"} or "after" not in query:
            raise urllib.error.HTTPError(request.full_url, 404, "Not Found", {}, io.BytesIO(b""))
        if request.get_header("Authorization") is None or not request.get_header("Authorization").startswith("Bearer "):
            raise urllib.error.HTTPError(request.full_url, 401, "Unauthorized", {}, io.BytesIO(b"{}"))
        raise AssertionError("the probe must never send a token")


# A pull's answer in the shape docs/events.md:172 gives (`{"events": [...], "cursor": <seq>, "dropped": <n>}`),
# for a relay that serves the pull without a token (none is documented; the probe still reads it as the relay).
PULL_ANSWER = b'{"events": [], "cursor": 7, "dropped": 0}'


def offline(*_args, **_kwargs):
    raise urllib.error.URLError("no route to host")


def answer(url: str, code: int, body: bytes, **headers: str):
    """A response as urllib's own handlers hand it on (status, reason, headers, body)."""
    message = email.message.Message()
    for name, value in headers.items():
        message[name] = value
    response = urllib.response.addinfourl(io.BytesIO(body), message, url, code)
    response.msg = http.client.responses.get(code, "")
    return response


class RedirectingHost(urllib.request.BaseHandler):
    """Transport for the probe's real opener: the relay's address answers 302 to a plain-HTTP host,
    and that host answers in the pull's shape. A redirect may name any host or scheme (RFC 9110, 15.4)."""

    handler_order = 100  # ahead of urllib's own HTTP(S)Handler, so nothing goes to the network

    def https_open(self, request):
        return answer(request.full_url, 302, b"", Location="http://elsewhere.example.invalid/pull/example-co?after=0&wait=0")

    def http_open(self, request):
        return answer(request.full_url, 200, PULL_ANSWER)


class RefusingHost(urllib.request.BaseHandler):
    """Transport: the relay's address refuses a tokenless pull with 401, as the relay does (see StandInRelay)."""

    handler_order = 100  # ahead of urllib's own HTTP(S)Handler, so nothing goes to the network

    def https_open(self, request):
        return answer(request.full_url, 401, b"{}")


class BrokenHost(urllib.request.BaseHandler):
    """Transport: what answers is not HTTP at all (http.client raises BadStatusLine)."""

    handler_order = 100  # ahead of urllib's own HTTP(S)Handler, so nothing goes to the network

    def https_open(self, request):
        raise http.client.BadStatusLine("SSH-2.0-OpenSSH_9.6")


def runtime_bundle(root: Path) -> Path:
    """A minimal reviewed runtime the release loader takes: the shape of test_fleetsetup.py's runtime_bundle."""
    bundle = root / "runtime"
    chart = bundle / "charts" / "services"
    (chart / "templates").mkdir(parents=True)
    (chart / "Chart.yaml").write_text("apiVersion: v2\nname: fleet-test\nversion: 1.0.0\n")
    (bundle / "values.yaml").write_text("{}\n")
    image = "example.invalid/runtime@sha256:" + "b" * 64
    roles = ("postgres", "session-store", "broker", "gateway", "worker-controller")
    (chart / "templates" / "services.yaml").write_text("".join(
        f"---\napiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: {role}\nspec:\n  template:\n    spec:\n"
        f"      containers:\n        - name: service\n          image: {image}\n" for role in roles))
    data = {"schema": 1, "source_commit": "a" * 40,
            "files": {f.relative_to(bundle).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest() for f in bundle.rglob("*") if f.is_file()},
            "images": [image], "charts": [{"name": "fleet-test", "namespace": "fleet-system", "path": "charts/services", "values": "values.yaml"}],
            "secrets": [], "generated_secrets": [],
            "workloads": [{"name": role, "namespace": "fleet-system", "kind": "deployment", "role": role} for role in roles],
            "persistent_claims": [{"name": "database", "namespace": "fleet-system"}],
            "runner_namespace": "workers", "control_repo": "example-org/agents", "workflows": ["tick.yml"]}
    (bundle / "release.json").write_text(json.dumps(data))
    return bundle


class SetupRelay(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.request = self.root / "fleet.json"
        save(self.request, SetupConfig(self.root / "company.yaml", self.root / "runtime"))

    def tearDown(self) -> None:
        self.directory.cleanup()

    def test_setup_relay_url_sets_the_event_endpoint(self) -> None:
        result = relay.point_relay(self.request, "https://Relay.Example.Invalid/")
        self.assertTrue(result.ok)
        self.assertEqual(result.state, "configured")
        self.assertIn(f"Event endpoint: {RELAY}.", result.actions)
        self.assertEqual(json.loads(self.request.read_text())["events_relay"], RELAY)
        self.assertEqual(load(self.request).events_relay, RELAY)
        self.assertEqual(load(self.request).company_manifest, (self.root / "company.yaml").resolve())
        self.assertEqual(self.request.stat().st_mode & 0o777, 0o600)

    def test_setup_refuses_an_address_the_broker_refuses(self) -> None:
        before = self.request.read_bytes()
        for address in ("http://relay.example.invalid", "https://relay.example.invalid/in/example-co",
                        "https://relay.example.invalid:8443", "https://user@relay.example.invalid",
                        "https://relay.example.invalid?x=1", ""):
            with self.subTest(address=address), self.assertRaises(SetupError):
                relay.point_relay(self.request, address)
        self.assertEqual(self.request.read_bytes(), before)

    def test_setup_needs_an_existing_request(self) -> None:
        missing = self.root / "missing.json"
        result = relay.point_relay(missing, RELAY)
        self.assertEqual(result.state, "not-configured")
        self.assertFalse(missing.exists())

    def test_setup_request_with_a_bad_relay_is_refused_on_load(self) -> None:
        document = json.loads(self.request.read_text())
        self.request.write_text(json.dumps(dict(document, events_relay="https://relay.example.invalid/pull")))
        with self.assertRaises(SetupError):
            load(self.request)

    def test_a_plan_reviewed_before_the_relay_was_set_no_longer_applies(self) -> None:
        bundle = runtime_bundle(self.root)
        (self.root / "company.yaml").write_text("id: example-co\n")
        (self.root / "kubeconfig").write_text("{}")
        self.request.unlink()
        save(self.request, SetupConfig(self.root / "company.yaml", bundle, self.root / "kubeconfig"))
        reviewed = snapshot.fingerprint(load(self.request))
        self.assertEqual(snapshot.fingerprint(load(self.request)), reviewed)
        relay.point_relay(self.request, RELAY)
        with_relay = snapshot.fingerprint(load(self.request))
        self.assertNotEqual(with_relay, reviewed)
        with self.assertRaisesRegex(SetupError, "changed after review"):
            snapshot.stage(load(self.request), reviewed)
        relay.point_relay(self.request, "https://other.example.invalid")
        self.assertNotEqual(snapshot.fingerprint(load(self.request)), with_relay)

    def test_broker_events_config_names_the_relay(self) -> None:
        self.assertEqual(relay.events_config(RELAY + "/"), {"relay": RELAY, "businesses": {}})
        self.assertEqual(relay_address(" HTTPS://Relay.Example.Invalid/ "), RELAY)


class StatusProbe(unittest.TestCase):
    def test_status_probe_connected_sends_no_token(self) -> None:
        stand_in = StandInRelay()
        self.assertEqual(relay.probe(RELAY, "example-co", opener=stand_in), "connected")
        self.assertEqual(stand_in.seen[0].full_url, f"{RELAY}/pull/example-co?after=0&wait=0")
        self.assertIsNone(stand_in.seen[0].get_header("Authorization"))

    def test_status_probe_tells_a_relay_from_another_server(self) -> None:
        not_a_relay = lambda request, timeout: (_ for _ in ()).throw(  # noqa: E731
            urllib.error.HTTPError(request.full_url, 404, "Not Found", {}, io.BytesIO(b"<html>Not Found</html>")))
        self.assertEqual(relay.probe(RELAY, "example-co", opener=not_a_relay), "unreachable")
        page = lambda request, timeout: contextlib.closing(io.BytesIO(b"<html>parked domain</html>"))  # noqa: E731
        self.assertEqual(relay.probe(RELAY, "example-co", opener=page), "unreachable")
        served = lambda request, timeout: contextlib.closing(io.BytesIO(PULL_ANSWER))  # noqa: E731
        self.assertEqual(relay.probe(RELAY, "example-co", opener=served), "connected")
        self.assertEqual(relay.probe(RELAY, "example-co", opener=offline), "unreachable")

    def test_status_probe_never_follows_a_redirect(self) -> None:
        # Followed, the redirect would make another host's plain-HTTP answer read as the relay's.
        followed = urllib.request.build_opener(RedirectingHost).open
        self.assertEqual(relay.probe(RELAY, "example-co", opener=followed), "connected")
        self.assertEqual(relay.probe(RELAY, "example-co", handlers=(RedirectingHost,)), "unreachable")
        self.assertEqual(relay.probe(RELAY, "example-co", handlers=(RefusingHost,)), "connected")

    def test_status_probe_reports_a_broken_answer_as_unreachable(self) -> None:
        self.assertEqual(relay.probe(RELAY, "example-co", handlers=(BrokenHost,)), "unreachable")

        def cut_short(request, timeout):
            raise http.client.IncompleteRead(b"{\"events\": [")
        self.assertEqual(relay.probe(RELAY, "example-co", opener=cut_short), "unreachable")


if __name__ == "__main__":
    unittest.main()
