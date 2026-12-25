"""The salvage scan's parts known to cause trouble (share/known-trouble-parts.toml;
bromigos_homelab/salvage.py, known_trouble; docs/salvage.md, "Parts known to cause trouble").

A listed part "can cause problems"; when the kernel's log has the lines its trouble leaves, it
"is causing problems". Stand-in machines are salvagefake.py's, with a listed part put in. The
sysfs files are as the kernel documents them: /sys/class/net/NAME/device links to the port's PCI
device, whose `vendor` and `device` read "0x10ec" and "0x8125" (Documentation/ABI/testing/
sysfs-bus-pci). The log lines are the ones Linux's drivers print, with the prefix netdev_err and
netdev_crit put in front ("<driver> <PCI address> <port>: "): r8169's rtl_loop_wait
("%s == %d (loop: %d, delay: %lu).") and "ASPM disabled on Tx timeout" in
drivers/net/ethernet/realtek/r8169_main.c, the watchdog's "NETDEV WATCHDOG: CPU: %d: transmit
queue %u timed out %u ms" in net/sched/sch_generic.c, and the machine-check line
"mce: [Hardware Error]: ..." of arch/x86/kernel/cpu/mce/core.c. `journalctl --output=cat`
prints the message alone, one per line.

Nothing here reads the machine the tests run on: a real subprocess fails the test.
"""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from bromigos_homelab import provcatalog as PC, salvage as S
import salvagefake as F

REPO = Path(__file__).resolve().parents[2]
LIST = REPO / "homelab/share/known-trouble-parts.toml"
_PATCHES = []
_ENV = {}

RTL_LINES = ("r8169 0000:01:00.0 enp1s0: rtl_rxtx_empty_cond == 1 (loop: 42, delay: 100).\n"
             "r8169 0000:01:00.0 enp1s0: NETDEV WATCHDOG: CPU: 2: transmit queue 0 timed out 5440 ms (n:3)\n")
QUIET_LINES = ("r8169 0000:01:00.0 enp1s0: Link is Up - 2.5Gbps/Full - flow control rx/tx\n"
               "EXT4-fs (nvme0n1p2): mounted filesystem with ordered data mode.\n")


def setUpModule():
    for k in ("BROMIGOS_PROVISION_CATALOGUE", "BROMIGOS_KNOWN_TROUBLE"):
        _ENV[k] = os.environ.pop(k, None)
    PC._cache.clear()
    for p in (mock.patch.object(PC, "SHARE", "/nonexistent"),
              mock.patch("subprocess.run", side_effect=AssertionError("a test ran a real tool")),
              mock.patch("shutil.which", side_effect=AssertionError("a test looked for a real tool"))):
        p.start()
        _PATCHES.append(p)


def tearDownModule():
    for p in _PATCHES:
        p.stop()
    for k, v in _ENV.items():
        if v is not None:
            os.environ[k] = v
    PC._cache.clear()


def with_rtl8125(log=None, dmesg=None, port="enp1s0"):
    """The mini PC, its wired port a Realtek RTL8125, and the kernel's log as given."""
    files, links, tools = F.mini_pc()
    files = {**files, f"sys/class/net/{port}/device/vendor": "0x10ec\n", f"sys/class/net/{port}/device/device": "0x8125\n"}
    if port != "enp1s0":
        files.update(F.nic(port, "02:00:00:fa:ce:09", "2500"))
    tools = dict(tools)
    if log is not None:
        tools["journalctl"] = log
    if dmesg is not None:
        tools["dmesg"] = dmesg
    return files, links, tools


def with_raptor_and_smr(log=None):
    """The office PC with a 13th generation Core i9 and a WD Red EFAX disk beside its SSD."""
    files, links, tools = F.office_pc()
    files = {**files, **F.block("sdb", 1),
             "proc/cpuinfo": F.cpuinfo("13th Gen Intel(R) Core(TM) i9-13900K", "GenuineIntel", F.V3 + " vmx", cores=8, threads=16)}
    tools = dict(tools, lsblk=json.dumps({"blockdevices": [
        F.disk("sda", 256_060_514_304, False, "sata", "EXAMPLE SSD 256G"),
        F.disk("sdb", 4_000_787_030_016, True, "sata", "WDC WD40EFAX-68JH4N0")]}),
        smartctl={"/dev/sda": F.SMART_OK, "/dev/sdb": F.SMART_OK})
    if log is not None:
        tools["journalctl"] = log
    return files, links, tools


def scan(machine, euid=0, trouble_path=None):
    with tempfile.TemporaryDirectory() as tmp:
        root, run = F.build(tmp, machine)
        return S.scan(root=root, run=run, euid=euid, sleep=lambda s: None, trouble_path=trouble_path), run


def trouble(doc):
    return [c for c in doc["verdict"]["cautions"] if c["id"] == "known-trouble"]


class TheList(unittest.TestCase):
    def test_it_loads_and_every_part_has_a_tier_a_match_and_a_source(self):
        parts = S.trouble_parts(str(LIST))
        self.assertGreaterEqual(len(parts), 5)
        self.assertEqual(len({p["id"] for p in parts}), len(parts))
        for p in parts:
            with self.subTest(part=p["id"]):
                self.assertIn(p["tier"], ("avoid", "caution"))
                self.assertIn(p["kind"], ("processor", "disk", "network"))
                self.assertTrue(p["source"] and p["trouble"] and p["advice"])
        self.assertEqual({p["tier"] for p in parts}, {"avoid", "caution"})       # both tiers are used

    def test_the_checkout_copy_is_found_without_an_installed_one(self):
        self.assertEqual([p["id"] for p in S.trouble_parts()], [p["id"] for p in S.trouble_parts(str(LIST))])

    def test_models_match_the_parts_they_name_and_no_others(self):
        parts = {p["id"]: p for p in S.trouble_parts(str(LIST))}
        cases = {"intel-raptor-lake-vmin": (["13th Gen Intel(R) Core(TM) i9-13900K", "Intel(R) Core(TM) i7-14700",
                                             "13th Gen Intel(R) Core(TM) i5-13600KF", "Intel(R) Core(TM) i9-14900KS"],
                                            ["13th Gen Intel(R) Core(TM) i5-13400", "13th Gen Intel(R) Core(TM) i7-13700H",
                                             "13th Gen Intel(R) Core(TM) i7-13700T", "Intel(R) Core(TM) i5-8500 CPU @ 3.00GHz",
                                             "13th Gen Intel(R) Core(TM) i3-13100"]),
                 "intel-atom-c2000": (["Intel(R) Atom(TM) CPU  C2758  @ 2.40GHz", "Intel(R) Atom(TM) CPU  C2338  @ 1.70GHz"],
                                      ["Intel(R) Atom(TM) CPU  C3758 @ 2.20GHz", "Intel(R) Atom(TM) CPU D525   @ 1.80GHz"]),
                 "intel-atom-e3800": (["Intel(R) Atom(TM) CPU  E3845  @ 1.91GHz"], ["Intel(R) Atom(TM) x5-E3940 CPU @ 1.60GHz"]),
                 "wd-red-smr": (["WDC WD40EFAX-68JH4N0", "WDC WD20EFAX-68FB5N0"], ["WDC WD40EFRX-68N32N0", "WDC WD40EFZX-68AWUN0"])}
        for pid, (yes, no) in cases.items():
            for model in yes:
                with self.subTest(part=pid, model=model):
                    self.assertRegex(model, parts[pid]["match"]["model"])
            for model in no:
                with self.subTest(part=pid, model=model):
                    self.assertNotRegex(model, parts[pid]["match"]["model"])

    def test_a_wrong_entry_is_refused_by_name(self):
        good = ('[[part]]\nid = "x"\nkind = "disk"\nname = "X"\ntier = "caution"\nmatch = { model = "X" }\n'
                'trouble = "t"\nadvice = "a"\nlog = []\nsource = "s"\n')
        bad = {'tier = "caution"': ('tier = "maybe"', "tier"), 'kind = "disk"': ('kind = "fan"', "kind"),
               'match = { model = "X" }': ('match = { pci = ["10ec:8125"] }', "matched by model"),
               'log = []': ("log = ['(']", "doesn't compile"), 'source = "s"\n': ("", "missing source")}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "list.toml")
            path.write_text(good)
            self.assertEqual(len(S.trouble_parts(str(path))), 1)
            for old, (new, words) in bad.items():
                path.write_text(good.replace(old, new))
                with self.subTest(change=new):
                    with self.assertRaisesRegex(S.TroubleListError, words):
                        S.trouble_parts(str(path))
            path.write_text(good + good)
            with self.assertRaisesRegex(S.TroubleListError, "used twice"):
                S.trouble_parts(str(path))


class CausingOrCan(unittest.TestCase):
    def test_its_trouble_in_the_log_means_it_is_causing_problems(self):
        d, run = scan(with_rtl8125(log=QUIET_LINES + RTL_LINES))
        [c] = trouble(d)
        self.assertEqual((c["part"], c["where"], c["tier"], c["status"]), ("realtek-rtl8125", "enp1s0", "caution", "causing"))
        self.assertEqual((c["log"]["checked"], c["log"]["count"]), (True, 2))
        self.assertIn("journalctl", c["log"]["from"])
        self.assertIn("NETDEV WATCHDOG", c["log"]["example"])
        self.assertIn("is causing problems", c["text"])
        journal = [x for x in run.calls if x[0] == "journalctl"]
        self.assertEqual(journal, [["journalctl", "_TRANSPORT=kernel", "--since=-7d", "--quiet", "--no-pager", "--output=cat"]])

    def test_a_clean_log_means_it_can_cause_problems(self):
        d, _ = scan(with_rtl8125(log=QUIET_LINES))
        [c] = trouble(d)
        self.assertEqual((c["status"], c["log"]["checked"], c["log"]["count"], c["log"]["example"]), ("can-cause", True, 0, None))
        self.assertIn("can cause problems", c["text"])

    def test_dmesg_stands_in_when_the_journal_has_nothing(self):
        d, _ = scan(with_rtl8125(log="", dmesg=RTL_LINES))
        [c] = trouble(d)
        self.assertEqual(c["status"], "causing")
        self.assertIn("dmesg", c["log"]["from"])

    def test_a_log_it_cannot_read_leaves_it_can_cause_and_says_so(self):
        d, _ = scan(with_rtl8125(), euid=1000)
        [c] = trouble(d)
        self.assertEqual((c["status"], c["log"]["checked"]), ("can-cause", False))
        self.assertIn("administrator rights", c["log"]["why"])
        unread = {u["what"]: u["why"] for u in d["machine"]["unread"]}
        self.assertIn("administrator rights", unread["whether the parts known to cause trouble are causing problems now"])

    def test_another_ports_trouble_is_not_this_ones(self):
        d, _ = scan(with_rtl8125(log=RTL_LINES.replace("enp1s0", "enp9s0"), port="enp1s0"))
        self.assertEqual(trouble(d)[0]["status"], "can-cause")

    def test_a_processor_and_a_disk_on_the_list(self):
        d, _ = scan(with_raptor_and_smr(log="mce: [Hardware Error]: Machine check events logged\n" + QUIET_LINES))
        got = {c["part"]: c for c in trouble(d)}
        self.assertEqual(sorted(got), ["intel-raptor-lake-vmin", "wd-red-smr"])
        cpu, disk = got["intel-raptor-lake-vmin"], got["wd-red-smr"]
        self.assertEqual((cpu["where"], cpu["tier"], cpu["status"], cpu["log"]["count"]), (None, "caution", "causing", 1))
        # an SMR disk's trouble leaves no line of its own: it can cause problems, and the log isn't held against it
        self.assertEqual((disk["where"], disk["tier"], disk["status"], disk["log"]["checked"]), ("sdb", "avoid", "can-cause", False))
        self.assertEqual(disk["log"]["why"], "its trouble leaves no line in the log")

    def test_no_listed_part_reads_no_log_and_changes_nothing(self):
        for name in F.MACHINES:
            with self.subTest(machine=name):
                d, run = scan(F.MACHINES[name])
                self.assertEqual(trouble(d), [])
                self.assertFalse([x for x in run.calls if x[0] in ("journalctl", "dmesg")])
                with tempfile.TemporaryDirectory() as tmp:
                    root, run2 = F.build(tmp, F.MACHINES[name])
                    plain = S.assemble(S.parse(S.collect(root, run=run2, euid=0, sleep=lambda s: None)))
                self.assertEqual(json.dumps(d, sort_keys=True), json.dumps(plain, sort_keys=True))

    def test_a_missing_list_is_said_and_judges_nothing(self):
        d, _ = scan(with_rtl8125(log=RTL_LINES), trouble_path="/nonexistent/known-trouble-parts.toml")
        self.assertEqual(trouble(d), [])
        self.assertIn("parts known to cause trouble", [u["what"] for u in d["machine"]["unread"]])


class Report(unittest.TestCase):
    def test_the_report_has_its_own_part_with_status_and_tier(self):
        d, _ = scan(with_raptor_and_smr(log="mce: [Hardware Error]: CPU 3: Machine Check: 0 Bank 0: b200000000070005\n"))
        text = "\n".join(S.report(d))
        part = text.split("PARTS KNOWN TO CAUSE TROUBLE", 1)[1].split("WHAT IT'S GOOD FOR", 1)[0]
        flat = " ".join(part.split())
        self.assertIn("(i7, i9, and i5 K): IS CAUSING PROBLEMS. Tier: caution (it works, with care).", flat)
        self.assertIn("The kernel logged its trouble 1 time in the kernel's messages of the last 7 days (journalctl)", flat)
        self.assertIn("(EFAX) (sdb): can cause problems. Tier: avoid (don't build a server on it).", flat)
        self.assertIn("Its trouble leaves no line in the kernel's log, so the scan can't tell whether it is happening.", flat)
        self.assertLess(flat.index("IS CAUSING"), flat.index("can cause problems"))       # what is happening comes first
        self.assertEqual(" ".join(text.split()).count("(EFAX)"), 1)                      # not said again under "Whatever it runs"

    def test_a_clean_log_is_said(self):
        d, _ = scan(with_rtl8125(log=QUIET_LINES))
        flat = " ".join("\n".join(S.report(d)).split())
        self.assertIn("Realtek RTL8125 2.5 Gb/s network port (enp1s0): can cause problems. Tier: caution", flat)
        self.assertIn("None of its trouble is in the kernel's messages of the last 7 days (journalctl).", flat)

    def test_no_listed_part_no_part_in_the_report(self):
        for name in F.MACHINES:
            d, _ = scan(F.MACHINES[name])
            with self.subTest(machine=name):
                self.assertNotIn("PARTS KNOWN TO CAUSE TROUBLE", "\n".join(S.report(d)))

    def test_a_saved_report_cuts_a_mac_address_from_a_log_line(self):
        mac = "02:00:00:fa:ce:42"
        d, _ = scan(with_rtl8125(log=f"r8169 0000:01:00.0 enp1s0: NETDEV WATCHDOG: CPU: 1: transmit queue 0 timed out ({mac})\n"))
        self.assertNotIn(mac, json.dumps(d))
        with tempfile.TemporaryDirectory() as tmp:
            S.save(d, os.path.join(tmp, "r.txt"))
            self.assertNotIn(mac, Path(tmp, "r.txt").read_text())


if __name__ == "__main__":
    unittest.main()
