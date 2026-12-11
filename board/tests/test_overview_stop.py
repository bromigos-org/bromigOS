"""Going on now's Stop on the Lab board (docs/shift.md, "The Command Center on the Lab board";
bromigOS#506): a running session's line keeps where the store says it is stopped, its control
capability (the same one the shift window's Stop opens, docs/shift.md "Some fields the screens
use"), and nothing else. The store's rows here are the shared two-company fixture's
(homelab/tests/fixtures/shift/overview.json) with a capability added, in the shape the store gives
a session (lib/bromigos_ghostwords.py can_stop). The board never stops a run itself."""
import copy
import json
import sys
import unittest

from common import REPO

from bromigos_homelab import overview as O  # noqa: E402

FIXTURE = json.loads((REPO / "homelab/tests/fixtures/shift/overview.json").read_text())
ISSUE = "https://github.com/example-labs/game/issues/31"
SAY = "Take the ghost label off the issue to stop it."


def now_rows(control=None, key="control"):
    """The Command Center's Going on now after the service cleans it, with `control` on its first row."""
    doc = copy.deepcopy(FIXTURE["command"])
    if control is not None:
        doc["now"][0]["capabilities"] = {key: control}
    return O.clean_command(doc)["now"]


class StopDestination(unittest.TestCase):
    def test_a_row_the_store_names_a_stop_place_for_keeps_it(self):
        rows = now_rows({"state": "elsewhere", "say": SAY, "open": ISSUE})
        self.assertEqual(rows[0]["stop"], {"open": ISSUE, "say": SAY})
        # the other rows name none, so they carry none
        self.assertTrue(all("stop" not in r for r in rows[1:]))

    def test_an_older_writers_steer_capability_counts(self):
        rows = now_rows({"state": "available", "say": SAY, "open": ISSUE}, key="steer")
        self.assertEqual(rows[0]["stop"], {"open": ISSUE, "say": SAY})

    def test_no_stop_without_a_usable_web_address_or_state(self):
        for control in ({"state": "unavailable", "say": SAY, "open": ISSUE},
                        {"state": "not_enabled", "open": ISSUE},
                        {"state": "available", "say": SAY, "open": ""},
                        {"state": "available", "open": "javascript:alert(1)"},
                        # a desktop's own places: a web page can't open a Herdr pane or BRODEC
                        {"state": "available", "open": "herdr:pane/3"},
                        {"state": "elsewhere", "open": "brodec:job/9"}):
            with self.subTest(control=control):
                self.assertNotIn("stop", now_rows(control)[0])
        self.assertNotIn("stop", now_rows(None)[0])
        doc = copy.deepcopy(FIXTURE["command"])
        doc["now"][0]["capabilities"] = ["control"]
        self.assertNotIn("stop", O.clean_command(doc)["now"][0])

    def test_the_stores_words_are_cleaned(self):
        rows = now_rows({"state": "available", "say": "Stop it\x1b[31m on the\nissue", "open": ISSUE})
        self.assertNotIn("\x1b", rows[0]["stop"]["say"])
        self.assertNotIn("\n", rows[0]["stop"]["say"])

    def test_the_page_fixture_is_what_the_service_makes(self):
        """The page's Command Center fixture (scripts/make-fixtures.mjs) puts the stop of
        tests/contract/now-stop.json on that run's Going on now line: what this code makes of that
        capability on that run, never more."""
        stop = json.loads((REPO / "board/web/tests/contract/now-stop.json").read_text())
        rows = now_rows(stop["capability"])
        self.assertEqual(rows[0]["short_id"], stop["short_id"])
        self.assertEqual(rows[0]["stop"], stop["row"])


if __name__ == "__main__":
    sys.exit(unittest.main())
