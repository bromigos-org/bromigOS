"""The events relay's core, with the standard library only (unittest; pytest runs it too).

tests/test_fleet_relay.py covers the command line, the chart (real helm) and status end to end;
this file covers what those build on, so it also runs where pytest, helm and jsonschema are not
installed. The relay protocol is the public runtime's (ghost-shift docs/events.md, "The relay",
and broker/relay.py at commit d8328f0c): `GET <relay>/pull/<company>` with a bearer token, a
missing or wrong token refused with 401 or 403, and only `https://<host>` taken as an address.
"""
import contextlib
import io
import json
import tempfile
import unittest
import urllib.error
import urllib.parse
from pathlib import Path

from bromigos_homelab.fleetsetup import relay
from bromigos_homelab.fleetsetup.config import SetupConfig, SetupError, identity, load, relay_address, save

RELAY = "https://relay.example.invalid"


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
        return contextlib.closing(io.BytesIO(b'{"events": [], "cursor": 0, "dropped": 0}'))


def offline(*_args, **_kwargs):
    raise urllib.error.URLError("no route to host")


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

    def test_fingerprint_fields_include_the_relay_only_when_set(self) -> None:
        plain = SetupConfig(self.root / "company.yaml", self.root / "runtime")
        self.assertNotIn("events_relay", identity(plain))
        self.assertEqual(identity(SetupConfig(plain.company_manifest, plain.runtime_bundle, events_relay=RELAY))["events_relay"], RELAY)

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
        self.assertEqual(relay.probe(RELAY, "example-co", opener=StandInRelay(company="other-co")), "unreachable")
        page = lambda request, timeout: contextlib.closing(io.BytesIO(b"<html>parked domain</html>"))  # noqa: E731
        self.assertEqual(relay.probe(RELAY, "example-co", opener=page), "unreachable")
        served = lambda request, timeout: contextlib.closing(io.BytesIO(b'{"events": [], "cursor": 7, "dropped": 0}'))  # noqa: E731
        self.assertEqual(relay.probe(RELAY, "example-co", opener=served), "connected")
        self.assertEqual(relay.probe(RELAY, "example-co", opener=offline), "unreachable")


if __name__ == "__main__":
    unittest.main()
