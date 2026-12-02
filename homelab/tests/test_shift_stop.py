"""What a screen that can't stop a ghost itself is told about Stop (shift.stop_of, issue #300):
the store's control capability, passed through as it is, never made up from the issue link."""
import unittest

from bromigos_homelab import shift as S

ISSUE = {"provider": "github", "display": "example-co/app#9", "url": "https://github.com/example-co/app/issues/9"}


class StopOf(unittest.TestCase):
    def test_a_web_place_is_named_and_linked(self):
        s = {"capabilities": {"control": {"state": "elsewhere", "say": "Take agent-ready off to stop.",
                                          "open": "https://github.com/example-co/app/issues/9"}}}
        self.assertEqual(S.stop_of(s), {"state": "elsewhere", "say": "Take agent-ready off to stop.", "place": "GitHub",
                                        "open": "https://github.com/example-co/app/issues/9"})

    def test_a_desktop_place_is_named_but_never_linked(self):
        s = {"capabilities": {"control": {"state": "elsewhere", "say": "Stop it in BRODEC (signed).", "open": "brodec:job/1"}}}
        self.assertEqual(S.stop_of(s), {"state": "elsewhere", "say": "Stop it in BRODEC (signed).", "place": "BRODEC", "open": ""})

    def test_control_decides_when_it_is_there_whatever_steer_says(self):
        # steer offers Stop, control doesn't: the store's control capability wins
        s = {"provider_refs": [ISSUE], "capabilities": {
            "steer": {"state": "elsewhere", "say": "Take agent-ready off to stop.", "open": ISSUE["url"]},
            "control": {"state": "not_enabled", "say": "Type in the pane yourself.", "open": None}}}
        got = S.stop_of(s)
        self.assertEqual((got["state"], got["place"], got["open"]), ("not_enabled", "", ""))

    def test_another_capability_somewhere_is_no_stop(self):
        # a session whose transcript and messages live on GitHub, and no control: no Stop there
        s = {"provider_refs": [ISSUE], "capabilities": {
            "transcript": {"state": "elsewhere", "say": "On GitHub.", "open": ISSUE["url"]},
            "message": {"state": "available", "say": "Comment on the issue.", "open": ISSUE["url"]}}}
        got = S.stop_of(s)
        self.assertEqual((got["state"], got["place"], got["open"]), ("not_enabled", "", ""))

    def test_steer_is_read_only_as_an_older_writers_name_for_control(self):
        # the store contract (docs/shift.md, `capabilities.control`): an older writer named the
        # control capability `steer`, and it is read only when `control` is absent (shift.CAP_FALLBACK)
        s = {"capabilities": {"steer": {"state": "elsewhere", "say": "Stop it in BRODEC (signed).", "open": "brodec:job/1"}}}
        self.assertEqual(S.stop_of(s)["place"], "BRODEC")

    def test_an_issue_link_is_no_stop(self):
        for caps in ({}, {"control": {"state": "not_enabled", "say": "Type in the pane yourself.", "open": None}},
                     {"control": {"state": "unavailable", "say": "", "open": None}}):
            got = S.stop_of({"provider_refs": [ISSUE], "capabilities": caps})
            self.assertEqual((got["place"], got["open"]), ("", ""))
            self.assertNotIn(got["state"], ("available", "elsewhere"))

    def test_a_state_the_store_doesnt_name_is_unavailable(self):
        s = {"capabilities": {"control": {"state": "yes", "open": "https://github.com/example-co/app/issues/9"}}}
        self.assertEqual(S.stop_of(s)["state"], "unavailable")


if __name__ == "__main__":
    unittest.main()
