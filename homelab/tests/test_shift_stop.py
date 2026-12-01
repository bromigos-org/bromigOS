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
        s = {"capabilities": {"steer": {"state": "elsewhere", "say": "Stop it in BRODEC (signed).", "open": "brodec:job/1"}}}
        self.assertEqual(S.stop_of(s), {"state": "elsewhere", "say": "Stop it in BRODEC (signed).", "place": "BRODEC", "open": ""})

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
