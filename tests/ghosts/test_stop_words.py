"""The CLI's human session view using the same fixture as the shift window."""
from pathlib import Path
import sys
import unittest

from bromigos_ghosts import capability_lines, render_show

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "homelab/lib"))
from bromigos_homelab.shift import FixtureSource

WORDS = "Stop ends the run now. The work goes to checks and review. Restart the ticket manually."


class CliStopWords(unittest.TestCase):
    def test_control_takes_precedence_over_legacy_steer(self):
        caps = {
            "control": {"state": "unavailable", "say": "Stop is not offered."},
            "steer": {"state": "elsewhere", "open": "https://github.com/example-co/app/issues/211"},
        }
        self.assertNotIn(WORDS, " ".join(" ".join(capability_lines(caps)).split()))

    def test_show_follows_the_stop_capability(self):
        source = FixtureSource(ROOT / "homelab/tests/fixtures/shift/example-co.json")
        tenant = "example-co"
        session = source.session(tenant, source.resolve(tenant, "GS-226"))
        url = "https://github.com/example-co/app/issues/211"

        def control_text():
            out = render_show(tenant, session, [], 1796169600)
            return out.split("What you can do, and where\n", 1)[1]

        for key in ("control", "steer"):
            with self.subTest(key=key):
                caps = session["capabilities"]
                caps[key] = {"state": "elsewhere", "open": url,
                             "say": "Queue, steer and stop are GitHub labels: take agent-ready off to stop."}
                out = control_text()
                self.assertIn(WORDS, " ".join(out.split()))
                self.assertRegex(out, rf"(?m)^ +{url}$")
                self.assertIn("agent-ready", out)
                caps[key] = {"state": "not_enabled", "open": url, "say": "Stop is not offered."}
                self.assertNotIn(WORDS, " ".join(control_text().split()))
                caps[key] = {"state": "available", "open": None, "say": "No destination."}
                self.assertNotIn(WORDS, " ".join(control_text().split()))
                del caps[key]
