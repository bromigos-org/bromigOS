"""`bromigos notifications` against the stand-ins (fixtures/bin/dunstctl and notify-send: a
dunst with five notifications in its history)."""
import os
import time
import unittest
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader

from cmdtest import DESKTOP, CmdTest

DROPIN = (".config", "dunst", "dunstrc.d", "80-settings.conf")


class NotificationsTest(CmdTest):
    def test_status(self):
        d = self.cmd("notifications")
        self.assertTrue(d["running"])
        self.assertFalse(d["dnd"])
        self.assertEqual(d["counts"], {"waiting": 0, "displayed": 1, "history": 5})
        self.assertEqual((d["position"], d["offset"]), ("top-right", [16, 16]))
        self.assertEqual(d["timeout"], {"low": 5, "normal": 8, "critical": 0})
        self.assertEqual([(a["name"], a["count"], a["rule"]) for a in d["apps"]][:2], [("Spotify", 2, "banner"), ("Firefox", 1, "banner")])
        self.assertIsNone(self.read(*DROPIN))

    def test_dnd(self):
        self.assertTrue(self.cmd("notifications", "dnd", "on")["dnd"])
        self.assertFalse(self.cmd("notifications", "dnd", "toggle")["dnd"])
        self.assertIn(["set-paused", "true"], self.calls("dunstctl"))
        self.cmd("notifications", "dnd", "maybe", ok=False)

    def test_a_pause_ends_by_itself(self):
        before = time.time()
        d = self.cmd("notifications", "pause", "30m")
        self.assertTrue(d["dnd"])
        self.assertAlmostEqual(d["until"], before + 1800, delta=30)
        self.assertEqual(d["said"], "Notifications: paused until " + d["until_words"])
        run = self.calls("systemd-run")[-1]
        self.assertIn("--on-calendar=" + time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(d["until"])), run)
        self.assertEqual(run[-3:], ["pause", "ended", str(d["until"])])
        # what the timer runs, when it is due
        self.assertTrue(self.cmd("notifications", "pause", "ended", "12")["dnd"], "another pause's timer ends nothing")
        d = self.cmd(*(["notifications"] + run[-3:]))
        self.assertEqual((d["dnd"], d["until"], d["said"]), (False, None, "Notifications: back on"))

    def test_a_newer_choice_replaces_the_end(self):
        first = self.cmd("notifications", "pause", "1h")["until"]
        d = self.cmd("notifications", "pause", "open")
        self.assertEqual((d["dnd"], d["until"]), (True, None))
        self.assertIn(["--user", "stop", "bromigos-notifications-resume.timer"], self.calls("systemctl"))
        self.assertTrue(self.cmd("notifications", "pause", "ended", str(first))["dnd"], "the old end is void")
        self.cmd("notifications", "pause", "1h")
        self.assertIsNone(self.cmd("notifications", "dnd", "off")["until"])
        self.assertIsNone(self.cmd("notifications", "dnd", "on")["until"], "turned on again: no end left over")
        self.cmd("notifications", "pause", "later", ok=False)
        self.cmd("notifications", "pause", ok=False)

    def test_a_pause_that_could_not_end_never_starts(self):
        r = self.cmd("notifications", "pause", "1h", ok=False, env={"BROMIGOS_FIXTURE_SYSTEMD_RUN": "fail"})
        self.assertIn("setting the pause's end", r["error"])
        self.assertFalse(self.cmd("notifications")["dnd"])

    def test_morning_is_the_next_one(self):
        loader = SourceFileLoader("notif", os.path.join(DESKTOP, "bin", "bromigos-notifications"))
        N = module_from_spec(spec_from_loader("notif", loader))
        loader.exec_module(N)
        at = lambda h, m=0, d=24: time.mktime((2026, 12, d, h, m, 0, 0, 0, -1))
        self.assertEqual(N.end_of("morning", at(22)), at(8, d=25))
        self.assertEqual(N.end_of("morning", at(1, 30)), at(8), "after midnight: this morning")
        self.assertEqual(N.end_of("morning", at(9, d=31)), at(8, d=32), "over the year's end")
        self.assertEqual(N.end_of("1h", at(9)), at(10))
        self.assertEqual((N.when(at(10), at(9)), N.when(at(8, d=25), at(22))), ("10:00", "tomorrow 08:00"))

    def test_settings_go_in_the_dropin_and_reload(self):
        self.cmd("notifications", "position", "bottom-left")
        self.cmd("notifications", "timeout", "normal", "12")
        self.cmd("notifications", "timeout", "critical", "0")          # the default: not written
        d = self.cmd("notifications", "offset", "20", "40")
        self.assertEqual((d["position"], d["offset"], d["timeout"]["normal"]), ("bottom-left", [20, 40], 12))
        text = self.read(*DROPIN)
        self.assertIn("[global]\n    origin = bottom-left\n    offset = (20, 40)", text)
        self.assertIn("[urgency_normal]\n    timeout = 12", text)
        self.assertNotIn("urgency_critical", text)
        self.assertEqual(self.state("dunstctl")["reloads"], 4)
        self.cmd("notifications", "position", "middle", ok=False)
        self.cmd("notifications", "timeout", "normal", "-3", ok=False)
        self.cmd("notifications", "timeout", "urgent", "3", ok=False)

    def test_app_rules(self):
        self.cmd("notifications", "app", "Spotify", "brief")
        self.cmd("notifications", "app", "Slack", "off")
        d = self.cmd("notifications", "app", "discord", "quiet")
        rules = {a["name"]: a["rule"] for a in d["apps"]}
        self.assertEqual((rules["Spotify"], rules["discord"], rules["Slack"], rules["Firefox"]), ("brief", "quiet", "off", "banner"))
        text = self.read(*DROPIN)
        self.assertIn('[bromigos_app_spotify]\n    appname = "Spotify"\n    urgency = low', text)
        self.assertIn('[bromigos_app_discord]\n    appname = "discord"\n    skip_display = true\n\n', text + "\n")
        self.assertIn('[bromigos_app_slack]\n    appname = "Slack"\n    skip_display = true\n    history_ignore = true', text)
        d = self.cmd("notifications", "app", "Spotify", "show")            # the older word for a banner
        self.assertNotIn("Spotify", self.read(*DROPIN))
        self.cmd("notifications", "app", "Spotify", "loud", ok=False)
        # a rule for an app not in the history is still listed
        d = self.cmd("notifications", "app", "Steam", "quiet")
        self.assertIn(("Steam", "quiet"), [(a["name"], a["rule"]) for a in d["apps"]])

    def test_rules_an_older_settings_wrote_keep_doing_what_they_did(self):
        path = self.path(*DROPIN)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write('[bromigos_app_a]\n    appname = "Spotify"\n    urgency = low\n\n'
                    '[bromigos_app_b]\n    appname = "Firefox"\n    skip_display = true\n')
        rules = {a["name"]: a["rule"] for a in self.cmd("notifications")["apps"]}
        self.assertEqual((rules["Spotify"], rules["Firefox"]), ("brief", "quiet"))
        self.cmd("notifications", "app", "discord", "hide")
        text = self.read(*DROPIN)
        self.assertIn('"Spotify"\n    urgency = low', text)
        self.assertIn('"Firefox"\n    skip_display = true\n\n', text + "\n")

    def test_globs_in_a_name_match_only_themselves(self):
        self.cmd("notifications", "app", "weird*app", "hide")
        self.assertIn('appname = "weird?app"', self.read(*DROPIN))

    def test_reset_removes_the_dropin(self):
        self.cmd("notifications", "position", "top-left")
        d = self.cmd("notifications", "reset")
        self.assertIsNone(self.read(*DROPIN))
        self.assertEqual(d["position"], "top-right")

    def test_history_and_test(self):
        d = self.cmd("notifications", "test")
        self.assertEqual(d["counts"]["history"], 6)
        self.assertEqual(self.calls("notify-send")[0][:3], ["-a", "Settings", "-u"])
        self.assertEqual(self.cmd("notifications", "clear-history")["counts"]["history"], 0)

    def test_dunst_not_running(self):
        import json
        st = self.state("dunstctl")
        st["running"] = False
        with open(os.path.join(self.fx, "dunstctl.json"), "w") as f:
            json.dump(st, f)
        d = self.cmd("notifications")
        self.assertFalse(d["running"])
        d = self.cmd("notifications", "position", "bottom-right")
        self.assertIn("isn't running", d["note"])
        self.cmd("notifications", "dnd", "on", ok=False)


if __name__ == "__main__":
    unittest.main()
