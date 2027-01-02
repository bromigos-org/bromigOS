"""`bromigos power wifi`: Wi-Fi saves power only on battery, never on mains power and never on
a radio known to freeze with it, and Settings › Power's switch turns it off on battery too.
Against a laptop that isn't there: a copy of fixtures/sysfs (a battery, the charger, an Intel
AX211 as wlan0) in a temp dir, the stand-in iw (fixtures/bin/iw: it refuses `set` unless its
state pretends root, as nl80211 does), the machine's setting in a temp /etc, and a pkexec
that refuses. Nothing touches a real Wi-Fi card."""
import fnmatch
import json
import os
import re
import shutil
import subprocess
import unittest

from cmdtest import CmdTest, DESKTOP, FIXTURES, REPO

RULE = os.path.join(DESKTOP, "udev", "82-bromigos-wifi-power-save.rules")
DISPATCHER = os.path.join(DESKTOP, "NetworkManager", "dispatcher.d", "90-bromigos-wifi-power-save")
# The kernel's names for a power supply that can feed a laptop besides Mains
# (drivers/power/supply/power_supply_sysfs.c, POWER_SUPPLY_TYPE_TEXT): USB-C and USB-PD ports
# of a UCSI or Type-C controller report USB_C, USB_PD or USB_PD_DRP; older ones USB, USB_DCP,
# USB_CDP, USB_ACA; a charging pad Wireless.
CHARGER_TYPES = ("USB", "USB_DCP", "USB_CDP", "USB_ACA", "USB_C", "USB_PD", "USB_PD_DRP", "Wireless")


class WifiPowerSave(CmdTest):
    def setUp(self):
        super().setUp()
        self.sys = os.path.join(self.tmp, "sys")
        shutil.copytree(os.path.join(FIXTURES, "sysfs", "sys"), self.sys)
        self.etc = os.path.join(self.tmp, "etc")
        os.makedirs(self.etc)
        self.env.update(BROMIGOS_SYSFS=self.sys, BROMIGOS_PROC=os.path.join(FIXTURES, "sysfs", "proc"),
                        BROMIGOS_ETC=self.etc, BROMIGOS_USRLIB=os.path.join(self.tmp, "usrlib"))

    def iw(self, **change):
        st = self.state("iw")
        st.update(change)
        with open(os.path.join(self.fx, "iw.json"), "w") as f:
            json.dump(st, f)

    def charger(self, online):
        with open(os.path.join(self.sys, "class", "power_supply", "AC", "online"), "w") as f:
            f.write("1\n" if online else "0\n")

    def radio(self, vendor, device, sub_vendor, sub_device):
        d = os.path.join(self.sys, "class", "net", "wlan0", "device")
        for name, v in (("vendor", vendor), ("device", device), ("subsystem_vendor", sub_vendor),
                        ("subsystem_device", sub_device)):
            with open(os.path.join(d, name), "w") as f:
                f.write(v + "\n")

    def wlan0(self, doc):
        return next(r for r in doc["wifi"]["radios"] if r["name"] == "wlan0")

    def test_on_battery_it_saves(self):
        self.iw(root=True, devices={"wlan0": {"power_save": "off"}})
        r = self.wlan0(self.cmd("power"))
        self.assertEqual((r["want"], r["now"], r["bad"]), ("on", "off", None))
        self.assertTrue(self.cmd("power")["wifi"]["on_battery"])
        d = self.cmd("power", "wifi", "apply")
        self.assertEqual(self.state("iw")["devices"]["wlan0"]["power_save"], "on")
        self.assertEqual(self.wlan0(d)["now"], "on")
        self.assertIn(["dev", "wlan0", "set", "power_save", "on"], self.calls("iw"))

    def test_on_mains_it_never_saves(self):
        self.charger(True)
        self.iw(root=True)                                   # the fixture's card saves power now
        r = self.wlan0(self.cmd("power"))
        self.assertEqual((r["want"], r["now"]), ("off", "on"))
        self.assertIn("mains", r["why"])
        self.cmd("power", "wifi", "apply")
        self.assertEqual(self.state("iw")["devices"]["wlan0"]["power_save"], "off")

    def test_apply_leaves_a_card_that_is_already_right(self):
        self.iw(root=True)
        self.cmd("power", "wifi", "apply")
        self.assertEqual([c for c in self.calls("iw") if "set" in c], [])

    def test_known_bad_radios_never_save(self):
        self.iw(root=True)
        for ids, name in ((("0x17cb", "0x1112", "0x17cb", "0x0100"), "Qualcomm QCC2072"),
                          (("0x8086", "0xe440", "0x8086", "0x0114"), "Intel BE211"),
                          (("0x8086", "0xe440", "0x8086", "0x0314"), "Intel BE211")):
            self.radio(*ids)
            self.iw(devices={"wlan0": {"power_save": "on"}})
            r = self.wlan0(self.cmd("power"))                # on battery: the fixture's charger is out
            self.assertEqual((r["bad"], r["want"]), (name, "off"), ids)
            self.assertIn("freeze", r["why"])
            self.cmd("power", "wifi", "apply")
            self.assertEqual(self.state("iw")["devices"]["wlan0"]["power_save"], "off", ids)

    def test_a_neighbour_of_a_bad_radio_still_saves(self):
        # the same CNVi with another module behind it (iwlwifi, pcie/drv.c: subsystem 0x0514 is an AX221)
        self.radio("0x8086", "0xe440", "0x8086", "0x0514")
        r = self.wlan0(self.cmd("power"))
        self.assertEqual((r["bad"], r["want"]), (None, "on"))

    def test_the_switch_off_keeps_it_off_on_battery(self):
        self.iw(root=True)
        d = self.cmd("power", "wifi", "off")
        with open(os.path.join(self.etc, "bromigos", "wifi-power-save.conf")) as f:
            self.assertIn("on_battery = no", f.read())
        self.assertFalse(d["wifi"]["on_battery_allowed"])
        self.assertEqual(self.state("iw")["devices"]["wlan0"]["power_save"], "off")
        self.assertIn("Settings", self.wlan0(d)["why"])
        self.assertEqual(self.wlan0(d)["now"], "off")           # the answer shows the card after the change
        self.assertTrue(d["applied"])
        d = self.cmd("power", "wifi", "on")
        self.assertTrue(d["wifi"]["on_battery_allowed"])
        self.assertEqual(self.state("iw")["devices"]["wlan0"]["power_save"], "on")
        self.assertEqual(self.wlan0(d)["now"], "on")
        self.assertTrue(d["applied"])
        self.assertEqual(self.calls("pkexec"), [])

    def pkexec_that_authorises(self):
        """A pkexec whose password prompt was answered: it runs the command and hands back its
        output and exit status, as pkexec(1) does. Root may write the read-only /etc; the stand-in
        lets the command do so by making the temp /etc writable while it runs. It keeps the
        environment (the real one sets a minimal one), so the command sees this test's temp /etc,
        /sys and the stand-in iw."""
        d = os.path.join(self.tmp, "pkexec-bin")
        os.makedirs(d)
        with open(os.path.join(d, "pkexec"), "w") as f:
            f.write("#!/bin/sh\n"
                    f"chmod u+w '{self.etc}'\n"
                    '"$@"; rc=$?\n'
                    f"chmod u-w '{self.etc}'\n"
                    "exit $rc\n")
        os.chmod(os.path.join(d, "pkexec"), 0o755)
        self.env["PATH"] = d + ":" + self.env["PATH"]

    def test_the_switch_through_pkexec_passes_on_what_iw_refused(self):
        self.pkexec_that_authorises()
        self.iw(devices={"wlan0": {"power_save": "on"}})      # iw refuses the change (see fixtures/bin/iw)
        os.chmod(self.etc, 0o555)
        try:
            d = self.cmd("power", "wifi", "off")
        finally:
            os.chmod(self.etc, 0o755)
        with open(os.path.join(self.etc, "bromigos", "wifi-power-save.conf")) as f:
            self.assertIn("on_battery = no", f.read())
        self.assertFalse(d["applied"])
        self.assertIn("Operation not permitted", d["warning"])
        self.assertIn("wlan0", d["warning"])

    def test_the_switch_through_pkexec_shows_the_card_changed(self):
        self.pkexec_that_authorises()
        self.iw(root=True, devices={"wlan0": {"power_save": "on"}})
        os.chmod(self.etc, 0o555)
        try:
            d = self.cmd("power", "wifi", "off")
        finally:
            os.chmod(self.etc, 0o755)
        self.assertTrue(d["applied"])
        self.assertNotIn("warning", {k for k, v in d.items() if v})
        self.assertEqual(self.wlan0(d)["now"], "off")

    def test_the_switch_elsewhere_asks_through_pkexec(self):
        os.chmod(self.etc, 0o555)
        try:
            d = self.cmd("power", "wifi", "off", ok=False)
        finally:
            os.chmod(self.etc, 0o755)
        self.assertIn("password prompt", d["error"])
        call = self.calls("pkexec")[0]
        self.assertTrue(call[0].endswith("bromigos-power"))
        self.assertEqual(call[1:], ["wifi", "off", "--json"])
        self.assertFalse(os.path.exists(os.path.join(self.etc, "bromigos")))

    def test_apply_says_when_iw_refuses(self):
        self.iw(devices={"wlan0": {"power_save": "off"}})    # not root: nl80211 refuses the change
        d = self.cmd("power", "wifi", "apply", ok=False)
        self.assertIn("Operation not permitted", d["error"])
        self.assertIn("wlan0", d["error"])

    def test_a_machine_without_wifi(self):
        shutil.rmtree(os.path.join(self.sys, "class", "net"))
        d = self.cmd("power")
        self.assertEqual(d["wifi"]["radios"], [])
        self.assertIn("No Wi-Fi", self.cmd("power", "wifi", "apply")["said"])

    def usb_charger(self, kind, online):
        """The mains adapter gone; a USB-C port's supply (as ucsi_acpi names it) instead."""
        shutil.rmtree(os.path.join(self.sys, "class", "power_supply", "AC"), ignore_errors=True)
        d = os.path.join(self.sys, "class", "power_supply", "ucsi-source-psy-USBC000:001")
        os.makedirs(d, exist_ok=True)
        for name, v in (("type", kind), ("online", "1" if online else "0")):
            with open(os.path.join(d, name), "w") as f:
                f.write(v + "\n")

    def test_a_usb_c_charger_is_mains_power(self):
        self.iw(root=True)
        for kind in CHARGER_TYPES:
            self.usb_charger(kind, True)
            self.iw(devices={"wlan0": {"power_save": "on"}})
            d = self.cmd("power")
            self.assertFalse(d["wifi"]["on_battery"], kind)
            self.assertEqual(self.wlan0(d)["want"], "off", kind)
            self.cmd("power", "wifi", "apply")
            self.assertEqual(self.state("iw")["devices"]["wlan0"]["power_save"], "off", kind)
            self.usb_charger(kind, False)                       # pulled out: on battery again
            self.cmd("power", "wifi", "apply")
            self.assertEqual(self.state("iw")["devices"]["wlan0"]["power_save"], "on", kind)

    def dispatch(self, *args):
        return subprocess.run([DISPATCHER, *args], capture_output=True, text=True, timeout=60,
                              env=dict(self.env, BROMIGOS_POWER=os.path.join(DESKTOP, "bin", "bromigos-power")))

    def test_a_connection_coming_up_cannot_turn_a_bad_radio_back_on(self):
        # NetworkManager sets a connection's wifi.powersave while it activates it, before it
        # tells its dispatcher the device is up: here it turned the QCC2072's power save on
        self.radio("0x17cb", "0x1112", "0x17cb", "0x0100")
        self.iw(root=True, devices={"wlan0": {"power_save": "on"}})
        r = self.dispatch("wlan0", "up")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.state("iw")["devices"]["wlan0"]["power_save"], "off")

    def test_the_dispatcher_ignores_other_events(self):
        self.iw(root=True, devices={"wlan0": {"power_save": "off"}})
        for action in ("down", "pre-up", "hostname", "connectivity-change"):
            r = self.dispatch("wlan0", action)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.calls("iw"), [])

    def test_the_switch_saved_but_not_applied_says_so(self):
        self.iw(devices={"wlan0": {"power_save": "on"}})     # not root: nl80211 refuses the change
        d = self.cmd("power", "wifi", "off")
        with open(os.path.join(self.etc, "bromigos", "wifi-power-save.conf")) as f:
            self.assertIn("on_battery = no", f.read())       # the setting is saved
        self.assertFalse(d["applied"])
        self.assertIn("wlan0", d["warning"])
        self.assertIn("Operation not permitted", d["warning"])
        self.assertEqual(self.wlan0(d)["now"], "on")         # and the card still saves power

    def test_refusals(self):
        self.cmd("power", "wifi", "maybe", ok=False)
        self.cmd("power", "wifi", "on", "off", ok=False)


class Shipped(unittest.TestCase):
    def test_the_rule_runs_apply_on_the_charger_and_a_new_card(self):
        with open(RULE) as f:
            lines = [x for x in f.read().splitlines() if x and not x.startswith("#")]
        run = 'RUN+="/usr/lib/bromigos/bin/bromigos-power wifi apply"'
        charger = [x for x in lines if 'SUBSYSTEM=="power_supply"' in x]
        card = [x for x in lines if 'SUBSYSTEM=="net"' in x]
        self.assertEqual(len(charger), 1)
        self.assertEqual(len(card), 1)
        self.assertIn('ACTION=="change"', charger[0])
        types = re.search(r'ATTR\{type\}=="([^"]+)"', charger[0]).group(1).split("|")
        for kind in ("Mains",) + CHARGER_TYPES:               # udev matches each alternative as a glob
            self.assertTrue(any(fnmatch.fnmatchcase(kind, t) for t in types), kind)
        self.assertFalse(any(fnmatch.fnmatchcase("Battery", t) for t in types))
        self.assertTrue(charger[0].endswith(run))
        self.assertIn('ACTION=="add"', card[0])
        self.assertIn('ENV{DEVTYPE}=="wlan"', card[0])
        self.assertTrue(card[0].endswith(run))

    def test_the_package_installs_the_rule_and_needs_iw(self):
        with open(os.path.join(REPO, "packaging", "bromigos-desktop", "PKGBUILD")) as f:
            pkgbuild = f.read()
        self.assertIn('"$pkgdir/usr/lib/udev/rules.d/82-bromigos-wifi-power-save.rules"', pkgbuild)
        # NetworkManager's dispatcher runs it after a connection comes up; the dispatcher starts
        # on D-Bus only through its unit's alias (NetworkManager-dispatcher.service, [Install]
        # Alias=dbus-org.freedesktop.nm-dispatcher.service; org.freedesktop.nm_dispatcher.service
        # names that alias as its SystemdService)
        self.assertIn('"$pkgdir/usr/lib/NetworkManager/dispatcher.d/90-bromigos-wifi-power-save"', pkgbuild)
        self.assertIn('ln -s NetworkManager-dispatcher.service '
                      '"$pkgdir/usr/lib/systemd/system/dbus-org.freedesktop.nm-dispatcher.service"', pkgbuild)
        with open(DISPATCHER) as f:
            self.assertIn("/usr/lib/bromigos/bin/bromigos-power", f.read())
        self.assertTrue(os.access(DISPATCHER, os.X_OK))
        # the depends array as makepkg reads it: bash sources the PKGBUILD
        pkg = os.path.join(REPO, "packaging", "bromigos-desktop", "PKGBUILD")
        out = subprocess.run(["bash", "-c", 'source "$1"; printf "%s\\n" "${depends[@]}"', "_", pkg],
                             capture_output=True, text=True, check=True).stdout.split()
        self.assertIn("iw", out)
        # the rule runs the command where the package puts it
        self.assertRegex(pkgbuild, r"_settings_cmds=\([^)]*\bpower\b")


try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # noqa: F401
    HAVE_GTK = True
except (ImportError, ValueError):
    HAVE_GTK = False


class _Ctx:
    """Stands in for Settings' context: records the notes, toasts and changes the page makes."""
    def __init__(self):
        self.notes, self.toasts, self.changes = [], [], []

    def row(self, group, title, subtitle="", **_kw):
        return ("row", title, subtitle)

    def note(self, group, text, level="note", hint=None):
        self.notes.append((level, text))
        return ("note", level, text)

    def clear_group(self, group, rows):
        rows.clear()

    def toast(self, text, timeout=None, undo=None):
        self.toasts.append(text)

    def change(self, argv, said, undo=None, done=None, failed=None):
        self.changes.append((argv, said, done))


@unittest.skipUnless(HAVE_GTK, "GTK 4 and libadwaita (Settings' own)")
class SettingsPage(unittest.TestCase):
    def page(self):
        import importlib.util
        import sys
        sys.path[:0] = [os.path.join(DESKTOP, "settings"), os.path.join(DESKTOP, "lib")]
        spec = importlib.util.spec_from_file_location("power_page", os.path.join(DESKTOP, "settings", "pages", "power.py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        p = m.PowerPage.__new__(m.PowerPage)
        p.ctx, p.doc, p.wifi_group, p.wifi_rows = _Ctx(), None, object(), []
        p.wifi_switch = type("S", (), {"set_quiet": lambda self, v: None})()
        p.sync = lambda d: None
        return p

    def radio(self, now, want):
        return {"wifi": {"on_battery_allowed": False, "radios": [
            {"name": "wlan0", "driver": "iwlwifi", "pci": "8086:51f0", "bad": None, "want": want,
             "why": "switched off for battery in Settings › Power", "now": now}]}}

    def test_a_card_that_did_not_change_is_a_warning(self):
        p = self.page()
        p._wifi(self.radio("on", "off"))
        warns = [t for lvl, t in p.ctx.notes if lvl == "warn"]
        self.assertEqual(len(warns), 1, p.ctx.notes)
        self.assertIn("wlan0", warns[0])
        self.assertIn("still saving power", warns[0])
        p = self.page()
        p._wifi(self.radio("off", "off"))
        self.assertEqual([t for lvl, t in p.ctx.notes if lvl == "warn"], [])

    def test_the_switch_toasts_a_change_that_was_saved_but_not_applied(self):
        p = self.page()
        p._wifi_change(False)
        argv, said, done = p.ctx.changes[0]
        self.assertEqual(argv[-2:], ["off", "--json"])
        doc = dict(self.radio("on", "off"), said="Wi-Fi power save on battery: off", applied=False,
                   warning="saved, but not applied now: wlan0: command failed: Operation not permitted (-1)")
        done(doc)
        self.assertTrue(any("Operation not permitted" in t for t in p.ctx.toasts), p.ctx.toasts)


if __name__ == "__main__":
    unittest.main()
