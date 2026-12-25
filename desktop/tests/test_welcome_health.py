"""The welcome tour's first look (lib/bromigos_firstlook.py): four health cards, System,
Storage, Apps and Virtual machines, each with a state and one line, and the people who use this
computer. The readings are stand-ins shaped like the real ones:

  /proc/meminfo, /proc/loadavg, /proc/uptime, /proc/cpuinfo   proc(5)
  systemctl --failed --no-legend --plain                     systemctl(1): UNIT LOAD ACTIVE SUB DESCRIPTION
  the drive history                                          written to a stand-in root and read by the
                                                             real bromigos_drives.report (BROMIGOS_ALERTS_ROOT)
  bromigos lab apps --json                                   docs/lab.md, "The tile JSON" (its example tile)
  virsh list --all --name                                    virsh(1): one name a line, a blank line last
  /etc/passwd, /etc/group                                    passwd(5), group(5)

A stand-in command answers only the exact argv the real tool is called with; anything else
fails the way a missing command does (127), so a changed call can't pass by accident."""
import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "../../lib"))
import bromigos_firstlook as F  # noqa: E402

GIB = 1024 ** 3
MEMINFO = "MemTotal:       16303848 kB\nMemFree:         1203848 kB\nMemAvailable:   {avail} kB\nBuffers:          123456 kB\n"
CPUINFO = "processor\t: 0\nflags\t\t: fpu vme de pse {virt}\n\nprocessor\t: 1\nflags\t\t: fpu vme de pse {virt}\n"
PASSWD = ("root:x:0:0::/root:/usr/bin/bash\n"
          "bin:x:1:1::/:/usr/bin/nologin\n"
          "alex:x:1000:1000:Alex Rivera:/home/alex:/usr/bin/zsh\n"
          "sam:x:1001:1001::/home/sam:/usr/bin/bash\n"
          "lab:x:1002:1002::/home/lab:/usr/bin/bash\n"
          "ollama:x:961:961::/var/lib/ollama:/usr/bin/nologin\n"
          "nobody:x:65534:65534:Kernel Overflow User:/:/usr/bin/nologin\n"
          "backup:x:1003:1003::/home/backup:/usr/bin/nologin\n")
GROUP = "root:x:0:root\nwheel:x:998:alex\nusers:x:984:alex,sam\n"
TILE_OK = {"id": "photos", "job": "Photos", "app": "Immich", "holo": "photos", "group": "home",
           "installed": True, "version": "v3.3.5", "recipe": 1, "household": None,
           "state": "ok", "state_word": "Running", "since": 1794200000000, "reading": None,
           "open": {"url": "https://photos-myserver.local", "port": 2283}, "update": None,
           "measured": {"ram_bytes": 1000000000, "disk_bytes": 356352},
           "requires": {"cpu": 2, "ram_gb": 4, "disk_gb": 20},
           "can": ["open", "restart", "logs", "remove"], "needed_by": []}
TILE_OFF = {"id": "jellyfin", "job": "Films and shows", "app": "Jellyfin", "holo": "films", "group": "media",
            "installed": False, "version": "12.4ubu2604-ls57", "recipe": 1, "household": None,
            "state": None, "state_word": None, "since": None, "reading": None, "open": None,
            "update": None, "measured": None, "requires": {"cpu": 2, "ram_gb": 2, "disk_gb": 10},
            "can": ["add"], "needed_by": []}


def tile(**kw):
    return dict(TILE_OK, **kw)


class Commands:
    """Answers the exact argv only: everything else is a command that isn't here."""

    def __init__(self, answers):
        self.answers = {tuple(k): v for k, v in answers}
        self.asked = []

    def __call__(self, argv, timeout=20):
        self.asked.append(tuple(argv))
        return self.answers.get(tuple(argv), (127, ""))


FAILED = ("systemctl", "--failed", "--no-legend", "--plain")
APPS = ("bromigos", "lab", "apps", "--json")
VIRSH = ("virsh", "-c", "qemu:///system", "list")


class Look(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(tempfile.TemporaryDirectory())
        self.write("proc/meminfo", MEMINFO.format(avail=9000000))
        self.write("proc/loadavg", "0.52 0.48 0.40 1/812 4242\n")
        self.write("proc/uptime", "273600.12 1000000.00\n")
        self.write("proc/cpuinfo", CPUINFO.format(virt="vmx"))
        self.write("dev/kvm", "")
        self.write("etc/passwd", PASSWD)
        self.write("etc/group", GROUP)
        self.answers = [(FAILED, (0, "")), (APPS, (0, json.dumps([TILE_OK, TILE_OFF], indent=1))),
                        ((*VIRSH, "--all", "--name"), (0, "win11\narch-test\n\n")),
                        ((*VIRSH, "--state-running", "--name"), (0, "win11\n\n")),
                        ((*VIRSH, "--state-other", "--name"), (0, "\n"))]
        self.space = {"/": (500 * 10 ** 9, 300 * 10 ** 9, 1), "/home": (500 * 10 ** 9, 300 * 10 ** 9, 1)}
        self.history = None

    def write(self, rel, text):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)

    def drives(self):
        """The real report over a history in a stand-in root (bromigos_drives.load keeps only
        records shaped as its own)."""
        import bromigos_alerts as alerts
        import bromigos_drives as drives
        if self.history is not None:
            self.write("var/lib/bromigos/drives/history.json", json.dumps({"schema": drives.SCHEMA, "drives": self.history}))
        return drives.report(alerts.Env({"BROMIGOS_ALERTS_ROOT": self.root, "HOME": self.root}))

    def drive(self, key, verdict, model="Samsung SSD 990 PRO 2TB", present=True):
        import bromigos_drives as drives
        return {"key": key, "device": "nvme0", "model": model, "present": present, "reports": True, "trend": {},
                "samples": [], "events": [],
                "verdict": {"verdict": verdict, "words": drives.WORDS[verdict], "severity": None, "summary": "", "reasons": []}}

    def look(self):
        self.commands = Commands(self.answers)
        m = F.Machine(root=self.root, run=self.commands, usage=lambda p: self.space.get(p), drives=self.drives, user="alex")
        doc = F.read(m)
        return {c["id"]: c for c in doc["cards"]}, doc

    def answer(self, argv, value):
        self.answers = [(k, v) for k, v in self.answers if tuple(k) != tuple(argv)] + [(argv, value)]

    # ---- all is well

    def test_four_cards_in_order_each_with_one_line(self):
        cards, doc = self.look()
        self.assertEqual([c["title"] for c in doc["cards"]], ["System", "Storage", "Apps", "Virtual machines"])
        for c in doc["cards"]:
            self.assertEqual(c["state"], "ok", c)
            self.assertEqual(c["word"], "Fine")
            self.assertTrue(c["line"].endswith(".") and "\n" not in c["line"], c)
            self.assertTrue(c["command"])
        self.assertIn("up 3 days", cards["system"]["line"])
        self.assertIn("300 GB free of 500 GB", cards["storage"]["line"])
        self.assertEqual(cards["apps"]["line"], "1 app running: Immich.")
        self.assertEqual(cards["vms"]["line"], "1 of 2 virtual machines running.")

    def test_storage_names_healthy_drives(self):
        self.history = {"k1": self.drive("k1", "healthy"), "k2": self.drive("k2", "healthy", model="WD Red 8TB")}
        cards, _ = self.look()
        self.assertEqual(cards["storage"]["state"], "ok")
        self.assertIn("2 drives healthy", cards["storage"]["line"])

    # ---- needs you

    def test_needs_you_failed_service(self):
        self.answer(FAILED, (0, "ollama.service loaded failed failed Ollama\nsmb.service loaded failed failed Samba\n"))
        cards, _ = self.look()
        self.assertEqual(cards["system"]["state"], "problem")
        self.assertEqual(cards["system"]["word"], "Needs you")
        self.assertIn("2 services stopped with an error: ollama.service, smb.service", cards["system"]["line"])

    def test_needs_you_memory_almost_full(self):
        self.write("proc/meminfo", MEMINFO.format(avail=300000))
        cards, _ = self.look()
        self.assertEqual(cards["system"]["state"], "problem")
        self.assertIn("Memory is almost full", cards["system"]["line"])

    def test_needs_you_disk_almost_full(self):
        self.space["/home"] = (1000 * 10 ** 9, 20 * 10 ** 9, 2)
        cards, _ = self.look()
        self.assertEqual(cards["storage"]["state"], "problem")
        self.assertIn("Almost full: 20 GB free of 1.0 TB in your home folder", cards["storage"]["line"])

    def test_needs_you_drive_to_replace(self):
        self.history = {"k1": self.drive("k1", "healthy", model="WD Red 8TB"), "k2": self.drive("k2", "replace")}
        cards, _ = self.look()
        self.assertEqual(cards["storage"]["state"], "problem")
        self.assertIn("Samsung SSD 990 PRO 2TB: replace soon", cards["storage"]["line"])

    def test_needs_you_ignores_a_drive_that_is_gone(self):
        self.history = {"k2": self.drive("k2", "replace", present=False)}
        cards, _ = self.look()
        self.assertEqual(cards["storage"]["state"], "ok")

    def test_needs_you_app_down(self):
        self.answer(APPS, (0, json.dumps([TILE_OK, tile(id="jellyfin", app="Jellyfin", state="down", state_word="Stopped")])))
        cards, _ = self.look()
        self.assertEqual(cards["apps"]["state"], "problem")
        self.assertEqual(cards["apps"]["line"], "Jellyfin is down; 1 of 2 running.")

    def test_app_not_answering_is_look_at_this(self):
        self.answer(APPS, (0, json.dumps([tile(state="degraded", state_word="Not answering")])))
        cards, _ = self.look()
        self.assertEqual(cards["apps"]["state"], "attention")

    def test_needs_you_crashed_virtual_machine(self):
        self.answer((*VIRSH, "--state-other", "--name"), (0, "arch-test\n\n"))
        cards, _ = self.look()
        self.assertEqual(cards["vms"]["state"], "problem")
        self.assertIn("arch-test", cards["vms"]["line"])

    # ---- can't tell, or not here: never Fine

    def test_cant_tell_without_the_service_manager(self):
        self.answer(FAILED, (1, ""))
        cards, _ = self.look()
        self.assertEqual(cards["system"]["state"], "unknown")
        self.assertEqual(cards["system"]["word"], "Can't tell")

    def test_cant_tell_without_memory(self):
        os.unlink(os.path.join(self.root, "proc/meminfo"))
        cards, _ = self.look()
        self.assertEqual(cards["system"]["state"], "unknown")

    def test_cant_tell_apps_when_the_answer_is_not_tiles(self):
        self.answer(APPS, (0, '{"schema": 1, "ok": false, "error": "no lab here"}'))
        cards, _ = self.look()
        self.assertEqual(cards["apps"]["state"], "unknown")
        self.answer(APPS, (2, ""))
        cards, _ = self.look()
        self.assertEqual(cards["apps"]["state"], "unknown")

    def test_cant_tell_storage_without_statvfs(self):
        self.space = {}
        cards, _ = self.look()
        self.assertEqual(cards["storage"]["state"], "unknown")

    def test_not_here_without_the_lab_command_or_apps(self):
        self.answers = [(k, v) for k, v in self.answers if tuple(k) != APPS]
        cards, _ = self.look()
        self.assertEqual(cards["apps"]["state"], "none")
        self.answer(APPS, (0, json.dumps([TILE_OFF])))
        cards, _ = self.look()
        self.assertEqual(cards["apps"]["state"], "none")
        self.assertIn("bromigos lab apps add", cards["apps"]["line"])

    def test_virtualisation_off_or_missing(self):
        os.unlink(os.path.join(self.root, "dev/kvm"))
        cards, _ = self.look()
        self.assertEqual(cards["vms"]["state"], "attention")
        self.assertIn("firmware", cards["vms"]["line"])
        self.write("proc/cpuinfo", CPUINFO.format(virt=""))
        cards, _ = self.look()
        self.assertEqual(cards["vms"]["state"], "none")
        self.write("proc/cpuinfo", CPUINFO.format(virt="hypervisor"))
        cards, _ = self.look()
        self.assertEqual(cards["vms"]["state"], "none")

    def test_kvm_without_libvirt_is_ready(self):
        self.answers = [(k, v) for k, v in self.answers if tuple(k[:4]) != VIRSH]
        cards, _ = self.look()
        self.assertEqual(cards["vms"]["state"], "none")
        self.assertIn("libvirt", cards["vms"]["line"])

    def test_one_reading_crashing_hides_no_other(self):
        def boom(_p):
            raise RuntimeError("statvfs blew up")
        self.commands = Commands(self.answers)
        m = F.Machine(root=self.root, run=self.commands, usage=boom, drives=self.drives, user="alex")
        doc = F.read(m)
        states = [c["state"] for c in doc["cards"]]
        self.assertEqual(states, ["ok", "unknown", "ok", "ok"])

    # ---- the people

    def test_people_are_the_sign_in_accounts_with_roles(self):
        _, doc = self.look()
        got = [(p["user"], p["name"], p["role"], p["you"]) for p in doc["people"]]
        self.assertEqual(got, [("alex", "Alex Rivera", "admin", True), ("sam", "sam", "person", False),
                               ("lab", "lab", "lab", False)])
        for p in doc["people"]:
            self.assertTrue(p["words"])

    def test_people_leave_out_system_and_no_login_accounts(self):
        _, doc = self.look()
        users = {p["user"] for p in doc["people"]}
        self.assertFalse(users & {"root", "bin", "ollama", "nobody", "backup"})

    def test_people_without_files_is_empty(self):
        os.unlink(os.path.join(self.root, "etc/passwd"))
        _, doc = self.look()
        self.assertEqual(doc["people"], [])


class WelcomeOpensOnIt(unittest.TestCase):
    """bromigos welcome --health opens the tour on its first-look page, the last one."""

    def load(self):
        bin_ = os.path.join(HERE, "../bin/bromigos-welcome")
        loader = importlib.machinery.SourceFileLoader("bromigos_welcome_h", bin_)
        spec = importlib.util.spec_from_loader("bromigos_welcome_h", loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
        return mod

    def test_health_flag_starts_on_the_last_page(self):
        mod = self.load()
        self.assertEqual(mod.start_step(["--health"]), "done")
        self.assertEqual(mod.start_step(["--step", "world"]), "world")
        self.assertEqual(mod.start_step([]), "network")
        self.assertIn("--health", mod.__doc__)

    def test_the_sample_look_is_four_cards_and_people(self):
        mod = self.load()
        self.assertEqual([c["id"] for c in mod.SAMPLE_LOOK["cards"]], list(F.ORDER))
        for c in mod.SAMPLE_LOOK["cards"]:
            self.assertIn(c["state"], F.WORDS)
            self.assertEqual(c["word"], F.WORDS[c["state"]])
        self.assertTrue(mod.SAMPLE_LOOK["people"])


if __name__ == "__main__":
    unittest.main()
