"""`bromigos power wifi`: Wi-Fi saves power only on battery, never on mains power and never on
a radio known to freeze with it, and Settings › Power's switch turns it off on battery too.
Against a laptop that isn't there: a copy of fixtures/sysfs (a battery, the charger, an Intel
AX211 as wlan0) in a temp dir, the stand-in iw (fixtures/bin/iw: it refuses `set` unless its
state pretends root, as nl80211 does), the machine's setting in a temp /etc, and a pkexec
that refuses. Nothing touches a real Wi-Fi card."""
import json
import os
import shutil
import subprocess
import unittest

from cmdtest import CmdTest, DESKTOP, FIXTURES, REPO

RULE = os.path.join(DESKTOP, "udev", "82-bromigos-wifi-power-save.rules")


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
        d = self.cmd("power", "wifi", "on")
        self.assertTrue(d["wifi"]["on_battery_allowed"])
        self.assertEqual(self.state("iw")["devices"]["wlan0"]["power_save"], "on")
        self.assertEqual(self.calls("pkexec"), [])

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
        self.assertIn('ATTR{type}=="Mains|USB"', charger[0])
        self.assertTrue(charger[0].endswith(run))
        self.assertIn('ACTION=="add"', card[0])
        self.assertIn('ENV{DEVTYPE}=="wlan"', card[0])
        self.assertTrue(card[0].endswith(run))

    def test_the_package_installs_the_rule_and_needs_iw(self):
        with open(os.path.join(REPO, "packaging", "bromigos-desktop", "PKGBUILD")) as f:
            pkgbuild = f.read()
        self.assertIn('"$pkgdir/usr/lib/udev/rules.d/82-bromigos-wifi-power-save.rules"', pkgbuild)
        # the depends array as makepkg reads it: bash sources the PKGBUILD
        pkg = os.path.join(REPO, "packaging", "bromigos-desktop", "PKGBUILD")
        out = subprocess.run(["bash", "-c", 'source "$1"; printf "%s\\n" "${depends[@]}"', "_", pkg],
                             capture_output=True, text=True, check=True).stdout.split()
        self.assertIn("iw", out)
        # the rule runs the command where the package puts it
        self.assertRegex(pkgbuild, r"_settings_cmds=\([^)]*\bpower\b")


if __name__ == "__main__":
    unittest.main()
