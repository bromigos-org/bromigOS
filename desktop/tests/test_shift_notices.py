"""bromigOS sends no notices for the shift: BRODEC is the one app for it (docs/shift.md,
"Notices"). Nothing here starts the old sender, an update stops the one still running and
closes the banners it left, and dunst shows nothing named "Shift". Then `bromigos shift notify`,
your notification settings on the store. Stand-ins for systemctl, loginctl and the session
bus: nothing on this computer is stopped or closed.

    cd desktop && PYTHONPATH=lib python -m unittest discover -s tests -p 'test_shift_notices.py'
"""
import configparser
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
DESKTOP = os.path.dirname(HERE)
ROOT = os.path.dirname(DESKTOP)
sys.path.insert(0, os.path.join(DESKTOP, "lib"))
FIXTURE = os.path.join(ROOT, "homelab", "tests", "fixtures", "shift", "example-co.json")
BIN = os.path.join(DESKTOP, "bin", "bromigos-shift")
MIGRATION = os.path.join(ROOT, "migrations", "20261224170000-shift-notices-gone.sh")
HOOK = os.path.join(DESKTOP, "systemd", "shift-notices-hook")
UNIT = "bromigos-shift-notices.service"

import bromigos_shiftdesk as D  # noqa: E402


class Tmp(unittest.TestCase):
    """A folder of its own, with stand-ins on PATH that write down how they were called."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.bin = os.path.join(self.tmp, "bin")
        self.log = os.path.join(self.tmp, "calls")
        os.makedirs(self.bin)
        self.env = dict(os.environ, PATH=self.bin + ":/usr/bin:/bin", HOME=self.tmp, XDG_RUNTIME_DIR=self.tmp,
                        XDG_STATE_HOME=os.path.join(self.tmp, "state"), XDG_CONFIG_HOME=os.path.join(self.tmp, "config"),
                        BROMIGOS_USER_UNITS=os.path.join(self.tmp, "units"), CALLS=self.log)
        self.env.pop("DBUS_SESSION_BUS_ADDRESS", None)

    def stand_in(self, name, body=""):
        path = os.path.join(self.bin, name)
        with open(path, "w") as f:
            f.write(f'#!/bin/sh\necho "{name} $*" >> "$CALLS"\n{body}\n')
        os.chmod(path, 0o755)

    def calls(self):
        try:
            with open(self.log) as f:
                return f.read().splitlines()
        except FileNotFoundError:
            return []


class NoSenderTest(Tmp):
    def test_the_bar_starts_nothing(self):
        for name in ("systemctl", "notify-send", "gdbus"):
            self.stand_in(name)
        with open(os.path.join(self.tmp, "ghosts.toml"), "w") as f:
            f.write('url = "https://sessions.example.com"\ncompany = "example-co"\n')     # a store is set up
        env = dict(self.env, BROMIGOS_GHOSTS_CONFIG=os.path.join(self.tmp, "ghosts.toml"), BROMIGOS_SHIFT_DEMO=FIXTURE)
        r = subprocess.run([sys.executable, BIN, "bar"], capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("text", json.loads(r.stdout))
        self.assertEqual(self.calls(), [])

    def test_an_old_service_that_starts_the_command_again_ends_well_and_says_nothing_on_screen(self):
        for name in ("systemctl", "notify-send", "gdbus"):
            self.stand_in(name)
        for argv in (["notices"], ["notices", "--once"]):
            r = subprocess.run([sys.executable, BIN, *argv], capture_output=True, text=True, env=self.env, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)        # its unit restarts on failure only
            self.assertIn("BRODEC", r.stdout)
        self.assertEqual(self.calls(), [])

    def test_the_package_has_no_sender_and_no_unit(self):
        self.assertFalse(os.path.exists(os.path.join(DESKTOP, "lib", "bromigos_shiftnotices.py")))
        self.assertFalse(os.path.exists(os.path.join(DESKTOP, "systemd", UNIT)))
        with open(os.path.join(ROOT, "packaging", "bromigos-desktop", "PKGBUILD")) as f:
            text = f.read()
        self.assertNotIn(UNIT, text)
        self.assertIn("bromigos-shift-notices.hook", text)
        self.assertIn("systemd/shift-notices-hook", text)

    def test_dunst_shows_nothing_named_shift(self):
        conf = configparser.RawConfigParser(strict=False)
        conf.read(os.path.join(DESKTOP, "dunst", "dunstrc"))
        for rule in ("bromigos_shift", "bromigos_shift_request"):
            # a theme rendered before the update still colours these rules: with no filter they'd match everything
            self.assertEqual(conf[rule]["appname"], '"Shift*"')
            self.assertEqual(conf[rule]["skip_display"], "yes")

    def test_no_notice_of_ours_goes_out_under_the_hidden_name(self):
        """What dunst's rule hides (Shift*) is the old sender's alone: a notice we still send under
        that name would never be seen. The one on BRODEC missing, as sent, then every sender's source."""
        with mock.patch.object(D, "brodec_argv", return_value=None), mock.patch.object(D, "spawn") as spawn:
            self.assertFalse(D.open_route("command"))
        name = next(a.split("=", 1)[1] for a in spawn.call_args[0][0] if a.startswith("--app-name="))
        self.assertEqual(name, "bromigOS")
        hidden = re.compile(r"""(?:--app-name|(?<![\w-])-a)["']?[=,\s]+f?["']?Shift""")
        for sent in ('--app-name=Shift"', '"-a", "Shift · x"', "-a Shift ", "'--app-name', 'Shift'"):
            self.assertRegex(sent, hidden)
        found = []
        for top in ("bin", "core", "desktop", "homelab", "lib", "live", "settings", "widgets"):
            for where, dirs, names in os.walk(os.path.join(ROOT, top)):
                dirs[:] = [d for d in dirs if d not in ("tests", "target", "__pycache__", "node_modules")]
                for n in names:
                    path = os.path.join(where, n)
                    try:
                        with open(path, encoding="utf-8") as f:
                            text = f.read()
                    except (OSError, UnicodeDecodeError):
                        continue
                    if "notify-send" in text and hidden.search(text):
                        found.append(os.path.relpath(path, ROOT))
        self.assertEqual(found, [])


class HookTest(Tmp):
    def test_each_signed_in_user_s_sender_is_stopped(self):
        self.stand_in("loginctl", "echo ' 1000 ana'; echo ' 1001 ben'")
        self.stand_in("systemctl", "exit 1")                   # one that isn't running fails: never the transaction's trouble
        r = subprocess.run(["sh", HOOK], env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
        self.assertEqual([c for c in self.calls() if c.startswith("systemctl")],
                         [f"systemctl --user --machine={u}@ stop {UNIT}" for u in ("ana", "ben")])

    def test_the_pacman_hook_runs_it_after_the_package(self):
        with open(os.path.join(ROOT, "packaging", "bromigos-desktop", "bromigos-shift-notices.hook")) as f:
            text = f.read()
        self.assertIn("Target = bromigos-desktop\n", text)
        self.assertIn("Operation = Upgrade\n", text)
        self.assertIn("When = PostTransaction\n", text)
        self.assertIn("Exec = /usr/lib/bromigos/desktop/shift-notices-hook\n", text)


class MigrationTest(Tmp):
    def setUp(self):
        super().setUp()
        self.state = os.path.join(self.tmp, "state", "bromigos", "shift-notices.json")
        os.makedirs(os.path.dirname(self.state))
        os.makedirs(os.path.join(self.tmp, "units"))
        self.stand_in("systemctl")
        self.stand_in("gdbus", 'case "$*" in *ProcessID*) echo "(uint32 4242,)";; esac')
        self.stand_in("ps", 'echo "${DUNST_AGE:-3600}"')

    def run_it(self, **env):
        return subprocess.run(["bash", MIGRATION], env=dict(self.env, **env), capture_output=True, text=True, timeout=60)

    def left(self, ids):
        with open(self.state, "w") as f:
            json.dump({"after": 9, "ids": ids, "held": {}, "locked": {}}, f)

    def closed(self):
        return [int(c.rsplit(" ", 1)[1]) for c in self.calls() if "CloseNotification" in c]

    def test_it_stops_the_sender_and_closes_what_it_left(self):
        self.left({"a": 41, "b": 57, "c": None})
        r = self.run_it()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f"systemctl --user stop {UNIT}", self.calls())
        self.assertEqual(self.closed(), [41, 57])
        self.assertIn("2 banners closed", r.stdout)
        self.assertFalse(os.path.exists(self.state))
        again = self.run_it()                                  # and once more changes nothing
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertEqual(self.closed(), [41, 57])

    def test_numbers_from_before_dunst_started_again_are_left_alone(self):
        self.left({"a": 41})
        old = time.time() - 7200
        os.utime(self.state, (old, old))
        r = self.run_it(DUNST_AGE="60")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.closed(), [])
        self.assertFalse(os.path.exists(self.state))

    def test_no_notification_daemon_and_a_broken_file_still_end_well(self):
        self.stand_in("gdbus", "exit 1")
        self.left({"a": 41})
        self.assertEqual(self.run_it().returncode, 0)
        with open(self.state, "w") as f:
            f.write("not json")
        self.assertEqual(self.run_it().returncode, 0)
        self.assertFalse(os.path.exists(self.state))

    def test_it_waits_for_the_new_package(self):
        open(os.path.join(self.tmp, "units", UNIT), "w").close()
        self.left({"a": 41})
        r = self.run_it()
        self.assertEqual(r.returncode, 75)
        self.assertEqual(self.calls(), [])
        self.assertTrue(os.path.exists(self.state))


class NotifyCommandTest(unittest.TestCase):
    def run_bin(self, *args):
        tmp = tempfile.mkdtemp()
        e = dict(os.environ, XDG_RUNTIME_DIR=tmp, XDG_STATE_HOME=tmp, XDG_CONFIG_HOME=tmp, TZ="America/Los_Angeles",
                 BROMIGOS_GHOSTS_CONFIG=os.path.join(tmp, "none.toml"), BROMIGOS_SHIFT_DEMO=FIXTURE)
        try:
            return subprocess.run([sys.executable, BIN, *args], capture_output=True, text=True, env=e, timeout=60)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    @unittest.skipIf(D.S is None, "the shift's reader isn't in this checkout")
    def test_read_and_set(self):
        r = self.run_bin("notify", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json.loads(r.stdout)
        self.assertEqual(d["tenants"]["example-co"]["completions"], "digest")
        self.assertEqual(d["zone"], "America/Los_Angeles")
        r = self.run_bin("notify", "set", "example-co", "--quiet", "23:00-06:30", "--requests-in-quiet", "on")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Saved example-co", r.stdout)
        for bad in (("--quiet", "25:00-07:00"), ("--completions", "loud"), ("--digest-at", "8am"), ("--nope", "x")):
            self.assertEqual(self.run_bin("notify", "set", "example-co", *bad).returncode, 2, bad)

    @unittest.skipIf(D.S is None, "the shift's reader isn't in this checkout")
    def test_outside_to_slack_or_discord(self):
        """--outside and --outside-every: the store's `outbound`, {what, cadence} or null for off."""
        r = self.run_bin("notify")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("to Slack or Discord: off", r.stdout, "off unless the founder turns it on")
        r = self.run_bin("notify", "set", "example-co", "--outside", "lead_decided,reserved", "--outside-every", "hourly")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("reserved, lead_decided (hourly)", r.stdout)
        self.assertIn("--name notify_slack --test", r.stdout)
        r = self.run_bin("notify", "set", "example-co", "--outside", "off")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("None of your own notices go to example-co's Slack or Discord", r.stdout)
        for bad in (("--outside", "money"), ("--outside", ""), ("--outside", "tags,nope"), ("--outside-every", "daily"),
                    ("--outside-every", "hourly"), ("--outside", "off", "--outside-every", "now")):
            r = self.run_bin("notify", "set", "example-co", *bad)
            self.assertEqual(r.returncode, 2, bad)
        self.assertIn("Add --outside KINDS", self.run_bin("notify", "set", "example-co", "--outside-every", "now").stderr)

    @unittest.skipIf(D.S is None, "the shift's reader isn't in this checkout")
    def test_must_see_is_the_companys_switch(self):
        r = self.run_bin("notify", "set", "example-co", "--must-see", "stuck", "off")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("example-co's must-see stuck notices are off, for every founder, on the record.", r.stdout)
        self.assertNotIn("Saved", r.stdout, "a company switch alone leaves your own settings as they are")
        for bad in (("--must-see", "stuck"), ("--must-see", "tags", "on"), ("--must-see", "money", "maybe")):
            self.assertEqual(self.run_bin("notify", "set", "example-co", *bad).returncode, 2, bad)


class OutsideSettingTest(unittest.TestCase):
    """What `notify set` sends the store: the founder's other settings kept, `outbound` set."""

    @classmethod
    def setUpClass(cls):
        from importlib.machinery import SourceFileLoader
        import types
        loader = SourceFileLoader("bromigos_shift_cmd", BIN)
        cls.M = types.ModuleType(loader.name)
        cls.M.__file__ = BIN
        loader.exec_module(cls.M)

    class Src:
        def __init__(self, tenants):
            self.tenants, self.put = tenants, None

        def notify_prefs(self):
            return {"tenants": json.loads(json.dumps(self.tenants))}

        def set_notify_prefs(self, tenants):
            self.put = tenants

        def set_must_see(self, tenant, kind, on):
            self.switched = (tenant, kind, on)
            return {"status": "switched"}

    def set(self, tenants, *args):
        src = self.Src(tenants)
        with mock.patch("sys.stdout"), mock.patch("sys.stderr"):
            code = self.M.notify_set(src, ["example-co", *args])
        return code, src.put

    def test_kinds_in_the_stores_order_and_now_by_default(self):
        code, put = self.set({"example-co": {"completions": "digest"}}, "--outside", "tags,reserved")
        self.assertEqual(code, 0)
        self.assertEqual(put["example-co"], {"completions": "digest", "outbound": {"what": ["reserved", "tags"], "cadence": "now"}})

    def test_all_and_every(self):
        code, put = self.set({}, "--outside", "all", "--outside-every", "digest")
        self.assertEqual(put["example-co"]["outbound"], {"what": ["reserved", "tags", "lead_decided", "digest"], "cadence": "digest"})

    def test_every_alone_keeps_the_kinds_and_kinds_alone_keep_the_cadence(self):
        was = {"example-co": {"outbound": {"what": ["tags"], "cadence": "hourly"}}}
        self.assertEqual(self.set(was, "--outside-every", "now")[1]["example-co"]["outbound"], {"what": ["tags"], "cadence": "now"})
        self.assertEqual(self.set(was, "--outside", "digest")[1]["example-co"]["outbound"], {"what": ["digest"], "cadence": "hourly"})

    def test_off_is_null_and_nothing_is_sent_on_a_bad_value(self):
        was = {"example-co": {"outbound": {"what": ["tags"], "cadence": "hourly"}}, "other-co": {"completions": "off"}}
        code, put = self.set(was, "--outside", "off")
        self.assertIsNone(put["example-co"]["outbound"])
        self.assertEqual(put["other-co"], {"completions": "off"}, "other companies' settings go back as they were")
        self.assertEqual(self.set(was, "--outside", "money"), (2, None))
        self.assertEqual(self.set({}, "--outside-every", "now"), (2, None))

    def test_must_see_with_your_own_setting(self):
        src = self.Src({})
        with mock.patch("sys.stdout"), mock.patch("sys.stderr"):
            code = self.M.notify_set(src, ["example-co", "--must-see", "money", "on", "--outside", "tags"])
        self.assertEqual(code, 0)
        self.assertEqual(src.switched, ("example-co", "money", True))
        self.assertEqual(src.put["example-co"]["outbound"], {"what": ["tags"], "cadence": "now"})

    def test_listing_words(self):
        self.assertEqual(self.M.outside_words(None), "off")
        self.assertEqual(self.M.outside_words({"what": ["lead_decided", "reserved"], "cadence": "hourly"}),
                         "reserved, lead_decided (hourly)")


if __name__ == "__main__":
    unittest.main()
