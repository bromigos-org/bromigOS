"""A company's shift on the board (docs/shift.md, "On the Lab board"): GET /api/shift, the room
the real follower (bromigos_labjobs.Follower) writes from a [[shift]] source. The session store
is the example-co fixture (homelab/tests/fixtures/shift/example-co.json) standing in for the
store's HTTP reader; the fleet report is the recorded mirror answer, so the room's account
windows and schedules are the fleet's. The API never reads the store itself: no network."""
import json
import os
import sys
import unittest
from datetime import datetime, timezone
from unittest import mock

from common import REPO, mock_env

sys.path.insert(0, str(REPO / "tests" / "activity"))

from test_api import Base  # noqa: E402

import bromigos_activity as A  # noqa: E402
import bromigos_labjobs as L  # noqa: E402
from bromigos_homelab import shift as S  # noqa: E402

MIRROR = json.loads((REPO / "homelab/tests/fixtures/fleet-mirror.json").read_text())
STORE = json.loads((REPO / "homelab/tests/fixtures/shift/example-co.json").read_text())
NOW = int(datetime(2026, 11, 28, 11, 52, tzinfo=timezone.utc).timestamp() * 1000)


class Shift(Base):
    def setUp(self):
        super().setUp()
        clock = mock_env({"BROMIGOS_ACTIVITY_NOW_MS": str(NOW), "BROMIGOS_BOARD_NOW_MS": str(NOW)})
        clock.start()
        self.addCleanup(clock.stop)
        folder = self.root / "srv/fleet"
        folder.mkdir(parents=True)
        (folder / "feed.json").write_text(json.dumps(MIRROR))
        # the fixture's company, named as the fleet report's business, so the two meet
        store = json.loads(json.dumps(STORE).replace('"example-co"', '"example"').replace("example-co/", "example/"))
        self.store = folder / "store.json"
        self.store.write_text(json.dumps(store))
        self.token = folder / "token"
        self.token.write_text("a-token\n")
        self.config = self.root / "etc/bromigos/labjobs.toml"
        self.config.write_text(f'[[fleet]]\nname = "tasks"\nfile = "{folder / "feed.json"}"\n\n'
                               f'[[shift]]\nurl = "https://store.example.com"\ncompany = "example"\n'
                               f'token_file = "{self.token}"\n')
        self.tokens = []

        def store_source(url, token=None, opener=None):
            self.tokens.append((url, token))
            return S.FixtureSource(str(self.store))
        patch = mock.patch.object(S, "StoreSource", store_source)
        patch.start()
        self.addCleanup(patch.stop)

    def follow(self):
        L.Follower(L.Where(A.Env(), system=True), websocket=False, log=lambda w: None).pass_once()

    def shift(self):
        r = self.c.get("/api/shift")
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_signed_out_no_shift(self):
        self.follow()
        r = self.c.get("/api/shift")
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (401, "signed-out"))

    def test_the_room(self):
        self.follow()
        self.sign_in()
        doc = self.shift()
        self.assertEqual(self.tokens, [("https://store.example.com", "a-token")])
        self.assertEqual(set(doc), {"schema", "configured", "companies", "errors", "following"})
        self.assertEqual(doc["errors"], {})
        (room,) = doc["companies"]
        self.assertEqual((room["tenant"], room["state"], room["read_at"]), ("example", "ok", NOW))
        self.assertTrue(room["headline"].startswith("1 needs you · 3 working"))
        self.assertEqual([lane["id"] for lane in room["lanes"]], ["needs_you", "working", "waiting", "finished"])
        work = {r["short"]: r for lane in room["lanes"] for r in lane["rows"]}
        self.assertEqual(work["GS-226"]["finding"]["verb"], "Blocking finding · risk high")
        self.assertEqual(room["stopped"], ["gh-ledger stopped reporting 50m ago"])     # the fixture's stale writer
        self.assertEqual(work["GS-226"]["route"], "/c/example/s/ses_" + "b" * 26)
        # the proof shelf: finished work with evidence the store recorded, and who answered
        (shelf,) = room["shelf"]
        self.assertEqual(shelf["short"], "GS-214")
        self.assertIn("merged #205", [p["label"] for p in shelf["proof"]])
        self.assertEqual(room["answered"][0]["who"], "cofounder")
        self.assertEqual(room["answered"][0]["what"], "Use the house track")
        # account windows and schedules: the fleet report's, never a percentage
        self.assertEqual([a["words"] for a in room["accounts"]], ["available", room["accounts"][1]["words"]])
        self.assertTrue(room["accounts"][1]["words"].startswith("resting · resets "))
        self.assertFalse(any("%" in a["words"] for a in room["accounts"]))
        self.assertEqual(room["schedules"][0]["outcome"], "filed a digest and 1 ticket")

    def test_a_store_that_doesnt_answer_keeps_the_last_room(self):
        self.follow()
        os.environ["BROMIGOS_ACTIVITY_NOW_MS"] = str(NOW + L.SHIFT_POLL_MS + 1)
        with mock.patch.object(L, "shift_read", lambda src, now=None: ("down", "Can't reach the session store (refused).")):
            self.follow()
        self.sign_in()
        doc = self.shift()
        self.assertEqual(doc["companies"][0]["state"], "down")
        self.assertIn("refused", doc["errors"]["example"])
        self.assertIn("last it gave", doc["errors"]["example"])

    def test_no_shift_in_the_settings(self):
        self.config.write_text('[[comfyui]]\nname = "studio"\nurl = "http://127.0.0.1:8188"\n')
        self.follow()
        self.sign_in()
        doc = self.shift()
        self.assertEqual((doc["configured"], doc["companies"], doc["errors"]), (False, [], {}))

    def test_the_pages_contract_is_current(self):
        """board/web/tests/contract/shift.json, the page's fixtures' source, is what this code makes."""
        import subprocess
        r = subprocess.run([sys.executable, str(REPO / "board/web/scripts/make-shift-contract.py"), "--check"],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_bad_tables_are_passed_over(self):
        self.config.write_text('[[shift]]\nurl = "file:///etc/passwd"\ncompany = "example"\n\n'
                               '[[shift]]\nurl = "https://store.example.com"\ncompany = "Not A Slug"\n')
        self.assertEqual(L.shifts(L.Where(A.Env(), system=True)), [])


if __name__ == "__main__":
    unittest.main()
