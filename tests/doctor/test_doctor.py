"""`bromigos doctor` on a stand-in computer: each named failure and the healthy case, as text and as JSON; what
--fix runs and doesn't; and that looking changes nothing."""
import contextlib
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[2] / "lib")]
import bromigos_doctor as D  # noqa: E402
from fake_computer import NOW, Computer  # noqa: E402

FIELDS = {"id", "check", "source", "status", "what", "where", "since", "confidence", "detail", "fix", "safe_to_automate", "proof"}
HOUR = 3600_000


class Doctor(unittest.TestCase):
    def setUp(self):
        self.pc = Computer()
        self.addCleanup(self.pc.close)
        for quick in (mock.patch.object(D, "SETTLE_S", 0), mock.patch.object(D, "lab_names", lambda env: [])):
            quick.start()
            self.addCleanup(quick.stop)

    def ask(self, *args):
        """(exit status, what it printed)."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = D.main(list(args), env=self.pc.env())
        return code, out.getvalue()

    def doc(self, *args):
        code, out = self.ask("--json", *args)
        return code, json.loads(out)

    def only(self, id, *args):
        """The one finding that isn't ok, checked for its form, and said the same as text."""
        code, doc = self.doc(*args)
        rows = [f for f in doc["findings"] if f["status"] != "ok"]
        self.assertEqual([f["id"] for f in rows], [id])
        f = rows[0]
        self.assertEqual(set(f), FIELDS)
        self.assertTrue(f["fix"]["say"] and f["proof"]["look"], f)
        self.assertEqual(code, 0 if f["status"] == "unknown" else 1)
        _, text = self.ask(*args)
        for words in (f["what"], f["where"], f["fix"]["say"], *f["fix"]["commands"], f["proof"]["look"]):
            self.assertIn(words, text)
        self.assertIn("Since: " + ("not known" if f["since"] is None else D.A.ago(NOW - f["since"])), text)
        self.assertIn("Safe to automate: " + ("yes" if f["safe_to_automate"] else "no"), text)
        return f


class Healthy(Doctor):
    def test_nothing_is_wrong(self):
        code, doc = self.doc()
        self.assertEqual((code, doc["summary"]), (0, {"fail": 0, "warn": 0, "unknown": 0, "ok": 9}), doc["findings"])
        self.assertEqual({c["check"] for c in doc["checks"] if c["state"] == "ran"}, set(D.NAMES))
        for f in doc["findings"]:
            self.assertEqual(set(f), FIELDS)
            self.assertEqual((f["fix"], f["proof"], f["safe_to_automate"]), (None, None, False))
        code, text = self.ask()
        self.assertEqual(code, 0)
        self.assertTrue(text.endswith("Nothing to look at.\n"), text)
        self.assertEqual(text.count("ok  "), 9)

    def test_looking_changes_nothing(self):
        self.pc.write("failed.user", "pipewire.service loaded failed failed Sound\n")
        self.pc.write("show/pipewire.service", "LoadState=loaded\nActiveState=failed\nDescription=Sound\n")
        before = self.pc.files()
        self.ask()
        self.assertEqual(self.pc.files(), before)
        asked = [x for x in self.pc.log() if x.startswith("systemctl")]
        self.assertTrue(asked)
        self.assertEqual([x for x in asked if not {"show", "status", "list-units"} & set(x.split())], [])

    def test_no_network_no_lab_and_no_account(self):
        (self.pc.home / ".local/state/bromigos/sign-ins.json").unlink()
        self.pc.rootfile("/proc/net/route", "Iface\n")
        code, doc = self.doc()
        self.assertEqual({f["id"]: f["status"] for f in doc["findings"] if f["status"] != "ok"},
                         {"network.route": "warn", "network.names": "unknown", "sign-ins.all": "unknown"})
        self.assertEqual([x for x in self.pc.log() if x.startswith("getent")], [])


class EachFailure(Doctor):
    def test_a_full_disk(self):
        self.pc.disk_space(93)
        f = self.only("disk./")
        self.assertEqual((f["status"], f["where"], f["safe_to_automate"], f["since"]), ("warn", "/", False, None))
        self.pc.run("system")                                # the alerts saw it first, and keep since when
        self.pc.now += 2 * HOUR
        self.assertEqual(self.doc("--only", "disk")[1]["findings"][0]["since"], NOW)
        self.pc.disk_space(98)
        self.assertEqual(self.doc("--only", "disk")[1]["findings"][0]["status"], "fail")

    def test_a_failed_service(self):
        self.pc.write("failed", "nginx.service loaded failed failed A web server\n")
        self.pc.write("show/nginx.service", f"Description=A web server\nResult=exit-code\nInactiveEnterTimestamp=@{NOW // 1000 - 7200}\n")
        f = self.only("services.system.nginx.service")
        self.assertEqual((f["status"], f["where"], f["since"], f["safe_to_automate"]), ("fail", "nginx.service", NOW - 2 * HOUR, False))

    def test_a_services_name_cant_steer_the_terminal(self):
        self.pc.write("failed", "nginx.service loaded failed failed x\n")
        self.pc.write("show/nginx.service", "Description=\x1b[2Jevil\nResult=exit-code\n")
        self.assertNotIn("\x1b", self.ask()[1])

    def test_an_update_that_stopped_half_way(self):
        began = "[2026-10-30T10:00:00+0000] [ALPM] transaction started\n"
        at = 1793354400000
        for end, words in (("", "log stops in the middle"), ("[2026-10-30T10:00:09+0000] [ALPM] transaction failed\n", "it failed"),
                           ("[2026-10-30T10:00:09+0000] [ALPM] transaction interrupted\n", "it was interrupted")):
            self.pc.rootfile("/var/log/pacman.log", began + end)
            f = self.only("updates.packages")
            self.assertEqual((f["status"], f["since"]), ("fail", at))
            self.assertIn(words, f["detail"])
        self.pc.rootfile("/var/log/pacman.log", began + "[2026-10-30T10:01:00+0000] [ALPM] transaction completed\n")
        self.assertEqual(self.ask()[0], 0)

    def test_logs_that_cant_be_read_are_not_a_finished_update(self):
        (self.pc.root / "var/log/pacman.log").unlink()
        f = self.only("updates.log")
        self.assertEqual((f["status"], f["where"]), ("unknown", "/var/log/pacman.log"))
        self.pc.rootfile("/var/log/pacman.log", "")           # there, and it says nothing of a package change
        self.assertIn("names no package change", self.only("updates.log")["detail"])
        self.pc.rootfile("/var/log/pacman.log", "[2026-10-29T10:01:00+0000] [ALPM] transaction completed\n")
        self.pc.rootfile("/usr/share/bromigos/migrations/20261001000000-first.sh", "")
        state = self.pc.home / ".local/state/bromigos/migrations"
        (state / "log").mkdir(parents=True)                   # there, and no file that can be read
        f = self.only("updates.steps")
        self.assertEqual(f["status"], "unknown")
        self.assertIn("can't be read", f["detail"])
        (state / "20261001000000-first").write_text("x")      # no step is left: what the log says doesn't matter
        self.assertEqual(self.ask()[0], 0)

    def test_a_lock_left_behind_and_one_in_use(self):
        lock = self.pc.rootfile("/var/lib/pacman/db.lck", "")
        os.utime(lock, (NOW // 1000 - 3600,) * 2)
        f = self.only("updates.lock")
        self.assertEqual((f["confidence"], f["since"], f["safe_to_automate"]), ("likely", NOW - HOUR, False))
        self.pc.rootfile("/proc/812/comm", "pacman\n")
        self.assertEqual(self.only("updates.running")["status"], "unknown")

    def test_steps_of_an_update(self):
        for id in ("20261001000000-first", "20261002000000-second", "20261003000000-not-yet"):
            self.pc.rootfile(f"/usr/share/bromigos/migrations/{id}.sh", "")
        state = self.pc.home / ".local/state/bromigos/migrations"
        state.mkdir(parents=True)
        (state / "20261001000000-first").write_text("x")
        (state / "log").write_text("== 20261003000000-not-yet 2026-10-30T10:00:00+00:00 Deferred (exit 75)\n")
        self.assertEqual(self.only("updates.steps")["what"], "1 step of an update didn't run yet")
        with open(state / "log", "a") as log:
            log.write("== 20261002000000-second 2026-10-30T10:00:00+00:00 Failed (exit 3)\nboom\n")
        f = self.only("updates.steps")
        self.assertEqual((f["status"], f["what"], f["since"]), ("fail", "A step of the update failed: second", 1793354400000))

    def test_a_restart_that_is_due(self):
        self.pc.rootfile("/usr/lib/modules/7.2.12-arch1-1/vmlinuz", "")
        os.remove(self.pc.root / "usr/lib/modules/7.2.11-arch1-1/vmlinuz")
        self.assertEqual(self.only("updates.restart")["status"], "warn")

    def test_packages_held_back(self):
        self.pc.write("conf-IgnorePkg", "linux\nmesa\n")
        self.pc.write("conf-IgnoreGroup", "gnome\n")
        f = self.only("held.packages")
        self.assertEqual(f["what"], "3 packages are held back from updates: linux, mesa, gnome (a group)")
        self.assertEqual((f["where"], f["since"]), ("/etc/pacman.conf", None))

    def test_names_that_arent_found(self):
        self.pc.write("names", "")
        f = self.only("network.names")
        self.assertEqual((f["status"], f["confidence"]), ("fail", "likely"))
        self.pc.write("names", "archlinux.org\n")             # the other one doesn't speak for bromigOS' own
        f = self.only("network.names")
        self.assertEqual((f["status"], f["what"]), ("warn", "pkgs.bromigos.org isn't found, and other names are"))
        self.pc.write("names", "")
        self.pc.write("connectivity", "portal\n")
        self.assertIn("sign in on a page", self.only("network.names")["what"])

    def late(self, *names):
        """getent, where these names get no answer in time (Env.run says 124)."""
        was = D.A.Env.run

        def run(env, argv, **more):
            return (124, "", "getent: no answer within 8 s") if argv[0] == "getent" and argv[-1] in names else was(env, argv, **more)
        return mock.patch.object(D.A.Env, "run", run)

    def test_no_answer_in_time_is_not_a_no(self):
        with self.late(*D.LOOKUPS):
            f = self.only("network.names")
            self.assertEqual((f["status"], "answered in time" in f["detail"]), ("unknown", True))
            self.pc.write("connectivity", "portal\n")                  # that is known all the same
            self.assertEqual(self.only("network.names")["status"], "warn")
        self.pc.write("connectivity", "full\n")
        with self.late(D.LOOKUPS[0]):                                  # the other is found
            f = self.only("network.names")
            self.assertEqual((f["status"], f["what"]), ("unknown", "Whether pkgs.bromigos.org is found can't be told"))
        self.pc.write("names", "")
        for name in D.LOOKUPS:                                         # one no, and one without an answer
            with self.late(name):
                self.assertEqual(self.only("network.names")["status"], "unknown", name)

    def test_nobody_to_ask_for_names(self):
        conf = self.pc.rootfile("/etc/resolv.conf", "# nothing\n")
        self.assertIn("NetworkManager", self.only("network.resolver")["fix"]["commands"][0])
        conf.unlink()
        conf.symlink_to("../run/systemd/resolve/stub-resolv.conf")
        self.assertIn("systemd-resolved", self.only("network.resolver")["fix"]["commands"][0])
        self.pc.rootfile("/run/systemd/resolve/stub-resolv.conf", "nameserver 127.0.0.53\n")
        self.assertEqual(self.ask()[0], 0)

    def test_networking_turned_off(self):
        self.pc.rootfile("/proc/net/route", "Iface\n")
        self.pc.write("nm-state", "asleep\n")
        f = self.doc("--only", "network")[1]["findings"][0]
        self.assertEqual((f["what"], f["safe_to_automate"]), ("Networking is turned off", False))

    def test_ipv6_alone_is_a_way_out(self):
        self.pc.rootfile("/proc/net/route", "Iface\n")
        zero = "0" * 32
        self.pc.rootfile("/proc/net/ipv6_route", f"{zero} 00 {zero} 00 {zero} ffffffff 00000001 00000000 00200200       lo\n")
        self.assertFalse(D.default_route(self.pc.env()))
        self.pc.rootfile("/proc/net/ipv6_route", f"{zero} 00 {zero} 00 fe80{'0' * 27}1 00000064 00000001 00000000 00000003     eth0\n")
        self.assertTrue(D.default_route(self.pc.env()))

    def test_sound(self):
        self.pc.unit("wireplumber.service", "failed")
        self.assertTrue(self.only("sound.manager")["safe_to_automate"])
        self.pc.unit("wireplumber.service")
        self.pc.unit("pipewire.service", "failed", InactiveEnterTimestamp=f"@{NOW // 1000 - 60}")
        self.assertEqual(self.only("sound.server")["since"], NOW - 60_000)
        self.pc.unit("pipewire.service", "inactive")          # it starts when something plays
        self.assertEqual(self.ask()[0], 0)
        self.pc.unit("pipewire.socket", "inactive")
        self.only("sound.server")

    def test_sound_with_nowhere_to_play(self):
        self.pc.write("sinks", "47\tauto_null\tPipeWire\ts16le 2ch 48000Hz\tIDLE\n")
        self.assertEqual(self.only("sound.output")["confidence"], "likely")
        self.pc.rootfile("/proc/asound/cards", "--- no soundcards ---\n")
        self.assertFalse(self.only("sound.card")["safe_to_automate"])
        cards = self.pc.root / "proc/asound/cards"
        cards.unlink()
        self.assertIn("can't be read", self.only("sound.check")["detail"])    # no answer isn't "no card"
        cards.parent.rmdir()                                                  # the kernel's sound part isn't loaded at all
        self.only("sound.card")

    def test_a_card_without_a_driver(self):
        self.pc.card("0000:01:00.0", "0x10de", driver=None)
        f = self.only("graphics.0000:01:00.0")
        self.assertEqual((f["what"], f["where"]), ("An NVIDIA graphics card has no driver", "0000:01:00.0"))

    def test_sign_ins_that_ran_out(self):
        self.pc.sign_ins({"bromigos": {"default": {"state": "ended", "at": NOW / 1000 - 3600, "title": "Bromigos"}}})
        f = self.only("sign-ins.bromigos.default")
        self.assertEqual((f["since"], f["fix"]["commands"]), (NOW - HOUR, ["bromigos login"]))
        self.pc.sign_ins({"gitlab": {"work": {"state": "ended", "at": None, "title": "GitLab"}}})
        f = self.only("sign-ins.gitlab.work")
        self.assertEqual((f["what"], f["since"], f["fix"]["commands"]),
                         ("Your GitLab (work) sign-in ran out", None, ["bromigos account login gitlab --as work"]))

    def test_tailscales_sign_in(self):
        def says(state, ends=None):
            self.pc.write("tailscale.json", {"BackendState": state, "AuthURL": "https://login.example/secret", "Self": {"KeyExpiry": ends}})
        says("Running", "2027-03-01T00:00:00Z")
        self.assertEqual(self.ask()[0], 0)
        says("Running", "2026-11-02T00:00:00Z")
        self.assertIn("runs out in 2 days", self.only("sign-ins.tailscale")["what"])
        says("NeedsLogin", "2026-10-29T00:00:00Z")
        self.assertIn("ran out", self.only("sign-ins.tailscale")["what"])
        self.assertNotIn("login.example", self.ask("--json")[1])

    def test_what_the_alerts_found_as_root(self):
        self.pc.write("ups/rack", "battery.charge: 18\nbattery.runtime: 240\nups.status: OB LB\n")
        self.pc.run("system")
        f = self.only("alerts.power.ups:rack")
        self.assertEqual((f["status"], f["since"], f["confidence"]), ("fail", NOW, "sure"))
        self.pc.write("ups/list", "")
        self.assertEqual(self.doc("--only", "alerts")[1]["summary"]["unknown"], 0)
        (self.pc.bin / "upsc").write_text("#!/bin/sh\nexit 9\n")
        self.pc.run("system")                                 # the check can't look any more: its alert stands, less sure
        self.assertEqual(self.doc("--only", "alerts")[1]["findings"][0]["confidence"], "likely")
        self.pc.now += 3 * 24 * HOUR                          # and so is one that old
        self.assertEqual(self.doc("--only", "alerts")[1]["findings"][0]["confidence"], "likely")


class Unknown(Doctor):
    def test_a_system_check_that_couldnt_look(self):
        """Nothing was found, and yet the drives and backups may need something: one of the looks failed."""
        system = self.pc.root / "var/lib/bromigos/alerts/system.json"
        doc = json.loads(system.read_text())
        for row in doc["checks"]:
            if row["check"] in ("backup.restic", "disk.smart"):
                row.update(state="failed", error="smartctl: no answer")
        system.write_text(json.dumps(doc))
        _, said = self.doc("--only", "alerts")
        self.assertEqual({f["id"]: (f["status"], f["detail"]) for f in said["findings"]},
                         {"alerts.disk.smart": ("unknown", "smartctl: no answer"), "alerts.backup.restic": ("unknown", "smartctl: no answer")})
        self.assertIn("Whether the drives are healthy can't be told", self.ask("--only", "alerts")[1])

    def test_a_fresh_pass_with_an_old_look_in_it(self):
        """A pass of one check leaves the others' lines as they were: how old each is counts, not the pass."""
        system = self.pc.root / "var/lib/bromigos/alerts/system.json"
        doc = json.loads(system.read_text())
        rows = {row["check"]: row for row in doc["checks"]}
        rows["disk.smart"].update(state="ran", ran_at=NOW - 3 * 24 * HOUR)
        rows["backup.restic"].update(state="ran", ran_at=None)
        rows["power.ups"].update(state="ran", ran_at=NOW - HOUR)
        doc["checks"] = [row for name, row in rows.items() if name != "disk.scrub"]
        system.write_text(json.dumps(doc))
        _, said = self.doc("--only", "alerts")
        self.assertEqual({f["id"]: (f["status"], f["detail"]) for f in said["findings"]},
                         {"alerts.disk.smart": ("unknown", "It was last looked at 3 d ago."),
                          "alerts.disk.scrub": ("unknown", "Nothing says when it was last looked at."),
                          "alerts.backup.restic": ("unknown", "Nothing says when it was last looked at.")})

    def test_a_system_pass_that_stopped_coming(self):
        self.pc.now += 3 * 24 * HOUR
        self.assertIn("last checked 3 d ago", self.only("alerts.system")["what"])

    def test_a_note_of_the_sign_ins_that_cant_be_read(self):
        note = self.pc.home / ".local/state/bromigos/sign-ins.json"
        note.write_text("{half")
        self.assertEqual(self.only("sign-ins.notes")["where"], str(note))

    def test_a_line_of_the_note_that_says_nothing(self):
        fine = {"default": self.pc.signed_in()}
        for broken in ({"work": {"state": "half"}}, {"work": "x"}, {"work": {}}):
            self.pc.sign_ins({"bromigos": fine, "gitlab": broken})
            self.assertEqual(self.only("sign-ins.gitlab.work")["status"], "unknown")
        self.pc.sign_ins({"bromigos": fine, "gitlab": []})
        self.only("sign-ins.gitlab.default")

    def test_tailscale_that_doesnt_say(self):
        """The Bromigos sign-in is fine, and doesn't speak for Tailscale's."""
        self.assertEqual(self.ask()[0], 0)                    # its service isn't there
        self.pc.unit("tailscaled.service")
        self.assertEqual(self.only("sign-ins.tailscale")["status"], "unknown")       # it runs, and `status` ends with 1
        for said in ("{half", "[]", "{}", '{"BackendState": "NeedsMachineAuth"}'):
            self.pc.write("tailscale.json", said)
            self.assertEqual(self.only("sign-ins.tailscale")["status"], "unknown")
        self.pc.write("tailscale.json", '{"BackendState": "Stopped"}')               # turned off by the person
        self.assertEqual(self.doc()[1]["summary"]["unknown"], 0)

    def test_outside_a_session(self):
        self.pc.write("no-session", "")
        _, doc = self.doc()
        self.assertEqual({f["id"] for f in doc["findings"] if f["status"] == "unknown"}, {"services.user", "sound.check"})

    def test_a_check_that_breaks_hides_nothing(self):
        def boom(look):
            raise KeyError("x")
        checks = [(i, n, boom if i == "disk" else fn) for i, n, fn in D.CHECKS]
        with mock.patch.object(D, "CHECKS", checks):
            _, doc = self.doc()
        self.assertEqual(doc["summary"], {"fail": 0, "warn": 0, "unknown": 1, "ok": 8})
        self.assertEqual(doc["findings"][0]["id"], "disk.check")

    def test_what_isnt_here_isnt_listed(self):
        self.pc.unit("pipewire.service", load="not-found")
        (self.pc.root / "etc/pacman.conf").unlink()
        _, doc = self.doc()
        self.assertEqual({c["check"]: c["state"] for c in doc["checks"] if c["state"] != "ran"}, {"sound": "skipped", "held": "skipped"})
        self.assertEqual(doc["summary"]["unknown"], 0)

    def test_the_system_pass_never_ran(self):
        (self.pc.root / "var/lib/bromigos/alerts/system.json").unlink()
        self.assertEqual(self.only("alerts.system")["fix"]["commands"], ["sudo bromigos alerts check --system"])


class ThreeOutcomes(Doctor):
    """Each check is well, broken or not known. For each: no answer, an old answer, and a good line beside a bad one. What
    looks at the computer as it is now keeps no answer that could grow old; test_an_old_pass_speaks_for_nothing_else says so."""

    def rows(self, check):
        """{id: status} of what one check says, the lines that are well too."""
        return {f["id"]: f["status"] for f in self.doc("--only", check)[1]["findings"]}

    def system(self, change):
        """Change the file the alerts' pass wrote."""
        p = self.pc.root / "var/lib/bromigos/alerts/system.json"
        doc = json.loads(p.read_text())
        change(doc)
        p.write_text(json.dumps(doc))

    def test_an_old_pass_speaks_for_nothing_else(self):
        """The alerts' last pass is three days old and found nothing. Every live check looks for itself."""
        self.pc.now += 3 * 24 * HOUR
        self.pc.disk_space(98)
        self.pc.write("failed", "nginx.service loaded failed failed x\n")
        self.pc.rootfile("/usr/lib/modules/7.2.12-arch1-1/vmlinuz", "")
        os.remove(self.pc.root / "usr/lib/modules/7.2.11-arch1-1/vmlinuz")
        self.pc.write("conf-IgnorePkg", "linux\n")
        self.pc.write("names", "")
        self.pc.unit("pipewire.service", "failed")
        self.pc.card("0000:01:00.0", "0x10de", driver=None)
        _, doc = self.doc()
        self.assertEqual({f["check"] for f in doc["findings"] if f["status"] in ("fail", "warn")},
                         {"disk", "services", "updates", "held", "network", "sound", "graphics"})

    def test_disk(self):
        self.pc.rootfile("/proc/self/mounts", "")
        self.assertEqual(self.rows("disk"), {"disk.check": "unknown"})
        self.pc.mounts()
        sizes = json.loads((self.pc.fake / "statvfs.json").read_text())
        self.pc.write("statvfs.json", {k: v for k, v in sizes.items() if k != "/mnt/Media"})
        self.assertEqual(self.rows("disk"), {"disk./mnt/Media": "unknown"})             # the others have room
        sizes["/"].update(free=10**9, avail=10**9)
        self.pc.write("statvfs.json", {k: v for k, v in sizes.items() if k != "/mnt/Media"})
        self.assertEqual(self.rows("disk"), {"disk./": "fail", "disk./mnt/Media": "unknown"})

    def test_services(self):
        self.pc.write("no-session", "")
        self.assertEqual(self.rows("services"), {"services.user": "unknown"})
        self.pc.write("failed", "nginx.service loaded failed failed x\n")
        self.assertEqual(self.rows("services"), {"services.system.nginx.service": "fail", "services.user": "unknown"})

    def test_updates(self):
        healthy = {"updates.all": "ok"}
        self.assertEqual(self.rows("updates"), healthy)
        kernel = self.pc.root / "proc/sys/kernel/osrelease"
        runs = kernel.read_text()
        kernel.unlink()
        self.assertEqual(self.rows("updates"), {"updates.restart": "unknown"})
        kernel.write_text(runs)
        os.rename(self.pc.root / "usr/lib/modules", self.pc.root / "usr/lib/elsewhere")
        self.assertEqual(self.rows("updates"), {"updates.restart": "unknown"})
        os.rename(self.pc.root / "usr/lib/elsewhere", self.pc.root / "usr/lib/modules")
        self.pc.rootfile("/sys/module/nvidia/version", "580.1.2\n")                     # it runs, and what is installed isn't found
        self.assertEqual(self.rows("updates"), {"updates.restart": "unknown"})
        self.pc.rootfile("/usr/lib/libEGL_nvidia.so.580.1.2", "")
        self.assertEqual(self.rows("updates"), healthy)
        (self.pc.root / "usr/share/bromigos/migrations").rmdir()
        self.pc.rootfile("/var/lib/pacman/db.lck", "")
        self.assertEqual(self.rows("updates"), {"updates.lock": "fail", "updates.steps": "unknown"})
        (self.pc.root / "proc/1/comm").unlink()                                         # whether an update runs can't be seen
        self.assertEqual(self.rows("updates"), {"updates.running": "unknown", "updates.steps": "unknown"})

    def test_a_servers_own_update(self):
        pc = self.pc = Computer("server")
        self.addCleanup(pc.close)
        self.assertEqual(self.rows("updates"), {"updates.server": "unknown"})           # nothing written yet
        now = NOW / 1000
        for said, is_known in (("{half", False), ("[]", False), ('{"phase": "sideways"}', False), ('{"phase": "ok"}', True),
                               (json.dumps({"phase": "updating", "started_ts": now - 60}), True),
                               (json.dumps({"phase": "verify", "started_ts": now - 3 * 86400}), False), ('{"phase": "verify"}', False)):
            pc.rootfile("/var/lib/bromigos/server/update.json", said)
            self.assertEqual(self.rows("updates"), {"updates.all": "ok"} if is_known else {"updates.server": "unknown"}, said)
        pc.rootfile("/var/lib/bromigos/server/update.json", "{half")
        pc.rootfile("/var/lib/pacman/db.lck", "")
        self.assertEqual(self.rows("updates"), {"updates.lock": "fail", "updates.server": "unknown"})

    def test_held(self):
        ask = self.pc.bin / "pacman-conf"
        ask.write_text('#!/bin/sh\n[ "$1" = IgnorePkg ] && { echo linux; exit 0; }\necho "no" >&2; exit 1\n')
        self.assertEqual(self.rows("held"), {"held.packages": "warn", "held.IgnoreGroup": "unknown"})
        ask.write_text('#!/bin/sh\n[ "$1" = IgnorePkg ] && exit 0\nexit 1\n')
        self.assertEqual(self.rows("held"), {"held.IgnoreGroup": "unknown"})
        ask.write_text("#!/bin/sh\nexit 1\n")
        self.assertEqual(self.rows("held"), {"held.IgnorePkg": "unknown", "held.IgnoreGroup": "unknown"})

    def test_network(self):
        route = self.pc.root / "proc/net/route"
        text = route.read_text()
        route.unlink()
        self.assertEqual(self.rows("network"), {"network.route": "unknown"})
        self.pc.rootfile("/proc/net/ipv6_route", "")                                    # no way out there, and the other isn't known
        self.assertEqual(self.rows("network"), {"network.route": "unknown"})
        route.write_text(text)
        conf = self.pc.root / "etc/resolv.conf"
        conf.unlink()
        conf.mkdir()                                                                    # there, and it can't be read
        self.assertEqual(self.rows("network"), {"network.resolver": "unknown"})         # names are found all the same
        self.pc.write("names", "")
        self.assertEqual(self.rows("network"), {"network.resolver": "unknown", "network.names": "fail"})
        (self.pc.bin / "getent").unlink()
        self.assertEqual(self.rows("network"), {"network.resolver": "unknown", "network.names": "unknown"})

    def test_sound(self):
        show = (self.pc.bin / "systemctl").read_text()
        for unit in ("pipewire.service", "wireplumber.service"):                        # one of them gives no answer
            (self.pc.bin / "systemctl").write_text(show.replace("#!/bin/sh\n", f'#!/bin/sh\n[ "$3" = {unit} ] && exit 1\n', 1))
            self.assertEqual(self.rows("sound"), {"sound.check": "unknown"}, unit)
        (self.pc.bin / "systemctl").write_text(show)
        (self.pc.bin / "pactl").write_text("#!/bin/sh\nexit 1\n")
        self.assertEqual(self.rows("sound"), {"sound.check": "unknown"})
        self.pc.unit("pipewire.service", load="bad-setting")                            # there and broken isn't "not installed"
        self.assertEqual(self.rows("sound"), {"sound.check": "unknown"})
        self.pc.unit("pipewire.service", "inactive")                                    # waiting is well, and doesn't hide the other
        self.pc.unit("wireplumber.service", "failed")
        self.assertEqual(self.rows("sound"), {"sound.manager": "fail"})

    def test_looking_starts_no_part_of_the_sound(self):
        """pactl's question starts pipewire-pulse when it doesn't run, so it is only asked when it does."""
        (self.pc.bin / "pactl").write_text('#!/bin/sh\necho pactl >> "$FAKE/log"\ncat "$FAKE/sinks"\n')
        for state, socket, said in (("inactive", "active", {"sound.server": "ok"}), ("inactive", "inactive", {"sound.check": "unknown"}),
                                    ("failed", "active", {"sound.check": "unknown"}), ("activating", "active", {"sound.check": "unknown"})):
            self.pc.unit("pipewire-pulse.service", state)
            self.pc.unit("pipewire-pulse.socket", socket)
            self.assertEqual(self.rows("sound"), said, (state, socket))
        self.assertNotIn("pactl", self.pc.log())
        self.pc.unit("pipewire-pulse.service")
        self.assertEqual(self.rows("sound"), {"sound.output": "ok"})
        self.assertIn("pactl", self.pc.log())

    def test_a_broken_part_of_the_sound_is_said_whatever_gives_no_answer_beside_it(self):
        show = (self.pc.bin / "systemctl").read_text()

        def silent(unit):
            (self.pc.bin / "systemctl").write_text(show.replace("#!/bin/sh\n", f'#!/bin/sh\n[ "$3" = {unit} ] && exit 1\n', 1))
        silent("wireplumber.service")
        self.pc.unit("pipewire.service", "failed")
        self.assertEqual(self.rows("sound"), {"sound.server": "fail", "sound.check": "unknown"})
        self.pc.unit("pipewire.service", "inactive")
        self.pc.unit("pipewire.socket", "inactive")
        self.assertEqual(self.rows("sound"), {"sound.server": "fail", "sound.check": "unknown"})
        silent("pipewire.socket")
        self.assertEqual(self.rows("sound"), {"sound.check": "unknown"})                # waiting, or off: nobody says
        self.pc.unit("wireplumber.service", "failed")
        self.assertEqual(self.rows("sound"), {"sound.manager": "fail", "sound.check": "unknown"})

    def test_outputs_that_cant_be_read_are_not_no_outputs(self):
        good = "47\talsa_output.usb\tPipeWire\ts32le 2ch 48000Hz\tSUSPENDED\n"
        for said in ("Connection failure\n", "47 alsa_output.usb PipeWire\n", "47\t\tPipeWire\n", "x\talsa\tPipeWire\n", good + "half"):
            self.pc.write("sinks", said)
            (self.pc.fake / "log").unlink(missing_ok=True)
            _, doc = self.doc("--only", "sound", "--fix")
            self.assertEqual({f["id"]: f["status"] for f in doc["findings"]}, {"sound.check": "unknown"}, said)
            self.assertFalse([x for x in self.pc.log() if "restart" in x.split()], said)
        self.pc.write("sinks", "")                                                       # an answer, and no output in it
        self.assertEqual(self.rows("sound"), {"sound.output": "warn"})

    def test_graphics(self):
        self.pc.rootfile("/sys/bus/pci/devices/0000:02:00.0/vendor", "0x1002\n")        # what it is can't be read
        self.assertEqual(self.rows("graphics"), {"graphics.0000:02:00.0": "unknown"})
        for kind in ("0x03", "0x0300zz", "0x0300001"):                                  # begins as a graphics card's, and is no kind
            self.pc.rootfile("/sys/bus/pci/devices/0000:02:00.0/class", kind + "\n")
            doc = self.doc("--only", "graphics")[1]
            self.assertEqual([(f["id"], f["status"]) for f in doc["findings"]], [("graphics.0000:02:00.0", "unknown")], kind)
        self.pc.card("0000:03:00.0", "0x1002", driver=None)
        self.assertEqual(self.rows("graphics"), {"graphics.0000:03:00.0": "fail", "graphics.0000:02:00.0": "unknown"})
        with mock.patch.object(D.os, "listdir", side_effect=PermissionError(13, "Permission denied")):
            with self.assertRaises(D.Failed):
                D.graphics(D.Look(self.pc.env()))

    def test_only_the_kernels_link_to_a_driver_is_a_driver(self):
        slot = self.pc.root / "sys/bus/pci/devices/0000:01:00.0"
        (slot / "other").mkdir()
        for to in ("../../../../bus/pci/drivers/gone", "other", "class", "driver"):     # leads nowhere, to no driver, to a file, to itself
            (slot / "driver").unlink()
            (slot / "driver").symlink_to(to)
            self.assertEqual(self.rows("graphics"), {"graphics.0000:01:00.0": "unknown"}, to)
        (slot / "driver").unlink()
        (slot / "driver").write_text("")
        self.assertEqual(self.rows("graphics"), {"graphics.0000:01:00.0": "unknown"})
        (slot / "driver").unlink()
        (slot / "driver").mkdir()
        self.assertEqual(self.rows("graphics"), {"graphics.0000:01:00.0": "unknown"})
        (slot / "driver").rmdir()
        self.assertEqual(self.rows("graphics"), {"graphics.0000:01:00.0": "fail"})

    def test_sign_ins(self):
        good = self.pc.signed_in
        self.pc.sign_ins({})
        self.pc.write("tailscale.json", {"BackendState": "Running", "Self": {"Online": True}})
        self.assertEqual(self.rows("sign-ins"), {"sign-ins.all": "unknown"})            # Tailscale's doesn't speak for bromigOS'
        for old in (good(ago_h=24 * 40), good(at=None), good(ago_h=-48)):               # long ago, no time, a time that lies ahead
            self.pc.sign_ins({"bromigos": {"default": good(), "work": old}})
            self.assertEqual(self.rows("sign-ins"), {"sign-ins.bromigos.work": "unknown"})
        self.pc.sign_ins({"bromigos": {"default": good(), "work": good(until=NOW / 1000 - 60)}})
        f = self.only("sign-ins.bromigos.work")                                         # it can't renew itself, and its day is past
        self.assertEqual((f["status"], f["since"]), ("warn", NOW - 60_000))
        self.pc.sign_ins({"bromigos": {"default": good()}})
        self.pc.write("tailscale.json", {"BackendState": "Running", "Self": {"KeyExpiry": "soon"}})
        self.assertEqual(self.rows("sign-ins"), {"sign-ins.tailscale": "unknown"})

    def test_alerts(self):
        self.system(lambda d: d.update(checked_at=NOW + 3 * 24 * HOUR))                 # the clock was set back since
        self.assertEqual(self.rows("alerts"), {"alerts.system": "unknown"})
        self.system(lambda d: d.update(checked_at=NOW, alerts=[
            "x", {"id": "power.ups:rack", "check": "power.ups", "severity": "critical", "title": "The UPS is on its battery", "since": NOW}]))
        self.assertEqual(self.rows("alerts"), {"alerts.power.ups:rack": "fail", "alerts.file.system": "unknown"})
        self.system(lambda d: d.update(alerts=[], checks=[dict(c, state="half") if c["check"] == "server.game" else c for c in d["checks"]]))
        self.assertEqual(self.rows("alerts"), {"alerts.server.game": "unknown"})
        (self.pc.root / "var/lib/bromigos/alerts/system.json").write_text("{half")
        self.assertEqual(self.rows("alerts"), {"alerts.file.system": "unknown"})

    def test_a_line_with_a_part_of_another_kind(self):
        """It is not known, and the good line beside it is still said. None of it keeps another check from looking."""
        ups = {"id": "power.ups:rack", "check": "power.ups", "severity": "critical", "title": "The UPS is on its battery", "since": NOW}
        for part, kinds in (("severity", ([], {})), ("id", ([], 7)), ("check", ([], {})), ("title", ([], {})), ("since", ("x", [])),
                            ("fix", ("x", {"commands": "rm"}, {"commands": [1]})), ("detail", ([],)), ("subject", ({},))):
            for kind in kinds:
                self.system(lambda d: d.update(alerts=[ups, dict(ups, **{"id": "power.ups:desk", part: kind})]))
                with self.subTest(part=part, kind=kind):
                    self.assertEqual(self.rows("alerts"), {"alerts.power.ups:rack": "fail", "alerts.file.system": "unknown"})
                    self.assertEqual(self.rows("disk"), {"disk.space": "ok"})
        self.system(lambda d: d.update(alerts=[], checks=d["checks"] + [{"check": [], "state": "ran"}, {"check": "x", "state": {}}]))
        self.assertEqual(self.rows("alerts"), {"alerts.file.system": "unknown"})

    def test_a_pipe_in_a_files_place_is_never_waited_for(self):
        for path in (self.pc.root / "var/lib/bromigos/alerts/system.json", self.pc.home / ".local/state/bromigos/sign-ins.json"):
            path.unlink()
            os.mkfifo(path)
        self.assertEqual(self.rows("sign-ins"), {"sign-ins.notes": "unknown"})
        self.assertEqual(self.rows("alerts"), {"alerts.file.system": "unknown"})

    def test_a_time_no_clock_has(self):
        self.pc.sign_ins({"bromigos": {"default": self.pc.signed_in(), "work": self.pc.signed_in(at=float("inf"))}})
        self.assertEqual(self.rows("sign-ins"), {"sign-ins.bromigos.work": "unknown"})

    def test_a_servers_update_file_with_a_part_of_another_kind(self):
        pc = self.pc = Computer("server")
        self.addCleanup(pc.close)
        waiting = {"phase": "waiting", "waiting": {"since": "x", "packages": ["linux"], "notify": True}}
        for said in ({}, {"phase": []}, {"phase": "ok", "hold": "x"}, {"phase": "ok", "hold": {"items": {"a": 1}}}, {"phase": "ok", "hold": {"items": ["x"]}},
                     dict(waiting, waiting=[]), dict(waiting, waiting={}), dict(waiting, waiting={"packages": "linux"}),
                     {"phase": "updating", "started_ts": 10**400}, {"phase": "updating", "started_ts": "now"}):
            pc.rootfile("/var/lib/bromigos/server/update.json", json.dumps(said))
            with self.subTest(said=str(said)[:80]):
                self.assertEqual(self.rows("updates"), {"updates.server": "unknown"})
        pc.rootfile("/var/lib/bromigos/server/update.json", "[" * 100_000)
        self.assertEqual(self.rows("updates"), {"updates.server": "unknown"})
        pc.rootfile("/var/lib/bromigos/server/update.json", json.dumps({"hold": {"items": [{"title": "Read this"}]}}))
        self.assertEqual(self.rows("updates"), {"updates.server.news": "warn"})         # held back before its first update

    def test_a_setting_of_another_kind_turns_no_check_off(self):
        self.pc.disk_space(98)
        for line in ("full_percent = 'x'", "full_percent = nan", "critical_percent = [1]", "ignore = '/'", "ignore = 5", "ignore = [['/']]"):
            self.pc.rootfile("/etc/bromigos/alerts.toml", f"[disk]\n{line}\n[units]\nignore = 'x'\n")
            with self.subTest(line=line):
                self.assertEqual((self.rows("disk"), self.rows("services")), ({"disk./": "fail"}, {"services.all": "ok"}))

    def test_half_an_answer_isnt_an_answer(self):
        """A program that ends well and says half: what it would have said isn't known, and is never guessed."""
        self.pc.unit("tailscaled.service")
        for name, said, check, rows in (
                ("getent", "half", "network", {"network.names": "unknown"}), ("getent", "", "network", {"network.names": "unknown"}),
                ("systemctl", "half", "services", {"services.system": "unknown", "services.user": "unknown"}),
                ("systemctl", "LoadState=loaded", "sound", {"sound.check": "unknown"}),
                ("tailscale", '{"BackendState": "Running"}', "sign-ins", {"sign-ins.tailscale": "unknown"}),
                ("tailscale", '{"BackendState": "Running", "Self": {"KeyExpiry": []}}', "sign-ins", {"sign-ins.tailscale": "unknown"}),
                ("tailscale", '{"BackendState": "Running", "Self": {"KeyExpiry": "0001-01-01T00:00:00"}}', "sign-ins", {"sign-ins.tailscale": "unknown"})):
            tool = self.pc.bin / name
            whole = tool.read_text()
            tool.write_text(f"#!/bin/sh\necho '{said}'\n")
            with self.subTest(name=name, said=said):
                self.assertEqual(self.rows(check), rows)
            tool.write_text(whole)

    def test_a_program_that_cant_be_used(self):
        """One that fails, is killed or can't be started is said by its own check, and no other check breaks."""
        self.pc.unit("tailscaled.service")
        self.pc.write("tailscale.json", {"BackendState": "Running", "Self": {"Online": True}})
        self.pc.write("names", "")                                                       # nmcli is asked only then
        rows = {"systemctl": {"services.system", "services.user", "sound.check"}, "pactl": {"sound.check"}, "getent": set(), "nmcli": set(),
                "pacman-conf": {"held.IgnorePkg", "held.IgnoreGroup"}, "tailscale": {"sign-ins.tailscale"}}
        for name, ids in rows.items():
            tool = self.pc.bin / name
            whole = tool.read_text()
            for said in ("#!/bin/sh\nexit 1\n", "#!/bin/sh\nkill -9 $$\n", "\x01\x02"):
                tool.write_text(said)
                with self.subTest(name=name, said=said):
                    _, doc = self.doc()
                    self.assertEqual({f["id"]: f["status"] for f in doc["findings"] if f["status"] != "ok"},
                                     {"network.names": "unknown" if name == "getent" else "fail", **dict.fromkeys(ids, "unknown")})
            tool.write_text(whole)

    def test_anything_in_a_files_place(self):
        """A pipe, a folder, a link to nowhere or an empty file where each file is read: nothing waits, no check breaks."""
        pc = self.pc
        pc.rootfile("/etc/bromigos/alerts.toml", "[disk]\nfull_percent = 90\n")
        pc.rootfile("/usr/share/bromigos/migrations/20261001000000-first.sh", "")
        state = pc.home / ".local/state/bromigos/migrations"
        state.mkdir(parents=True)
        (state / "log").write_text("== 20261001000000-first 2026-10-30T10:00:00+00:00 Deferred (exit 75)\n")
        pc.rootfile("/sys/module/nvidia/version", "580.1.2\n")
        pc.rootfile("/usr/lib/libEGL_nvidia.so.580.1.2", "")
        pc.sign_ins({"bromigos": {"default": pc.signed_in()}})
        self.assertEqual(self.ask()[0], 0)
        files = {"proc/self/mounts": "disk.check", "proc/sys/kernel/osrelease": "updates.restart", "sys/module/nvidia/version": "updates.restart",
                 "var/log/pacman.log": "updates.log", "proc/net/route": "network.route", "etc/resolv.conf": "network.resolver",
                 "sys/bus/pci/devices/0000:01:00.0/class": "graphics.0000:01:00.0", "var/lib/bromigos/alerts/system.json": "alerts.file.system",
                 str(pc.home / ".local/state/bromigos/sign-ins.json"): "sign-ins.notes", str(state / "log"): "updates.steps",
                 "etc/bromigos/alerts.toml": None, "proc/1/comm": None, "proc/asound/cards": None, "sys/bus/pci/devices/0000:01:00.0/vendor": None}
        for path, id in files.items():
            p = pc.root / path
            whole = p.read_bytes()
            for how, put in (("pipe", os.mkfifo), ("folder", os.mkdir), ("link", lambda p: os.symlink("nowhere", p)), ("empty", lambda p: p.write_text(""))):
                p.unlink()
                put(p)
                with self.subTest(path=path, how=how):
                    _, doc = self.doc()
                    self.assertEqual({f["id"] for f in doc["findings"] if f["status"] != "ok"}, {id} - {None})
                    self.assertEqual([c["why"] for c in doc["checks"] if "the check broke" in (c["why"] or "")], [])
                p.rmdir() if how == "folder" else p.unlink()
                p.write_bytes(whole)

    def test_any_value_in_a_files_place(self):
        """Each part of each file another program writes, as every other kind of value: the doctor answers, no check
        breaks, and the good line beside it is said."""
        odd = (None, 0, -1, True, 1.5, float("nan"), float("inf"), 1e308, 10**400, "", "x", "\ud800", [], ["x"], [[]], {}, {"x": 1})
        ups = {"id": "power.ups:rack", "check": "power.ups", "severity": "critical", "title": "x", "since": NOW, "detail": "x", "subject": "rack",
               "source": "x", "fix": {"commands": ["x"], "note": "x"}}
        system = self.pc.root / "var/lib/bromigos/alerts/system.json"
        alerts = dict(json.loads(system.read_text()), alerts=[dict(ups, id="power.ups:desk"), ups])
        notes = {"gitlab": {"work": self.pc.signed_in(until=NOW / 1000 + 999)}, "bromigos": {"default": {"state": "ended", "at": None, "until": None}}}

        def parts(x, at=()):
            for k, v in x.items() if isinstance(x, dict) else enumerate(x[:1]) if isinstance(x, list) else ():
                yield (*at, k)
                yield from parts(v, (*at, k))
        for check, path, doc, good in (("alerts", system, alerts, "alerts.power.ups:rack"),
                                       ("sign-ins", self.pc.home / ".local/state/bromigos/sign-ins.json", notes, "sign-ins.bromigos.default")):
            for at in parts(doc):
                if at[0] == "bromigos" or at == ("alerts",):    # the good line itself
                    continue
                for value in odd:
                    new = json.loads(json.dumps(doc))
                    spot = new
                    for k in at[:-1]:
                        spot = spot[k]
                    spot[at[-1]] = value
                    path.write_text(json.dumps(new))
                    with self.subTest(at=at, value=str(value)[:20]):
                        said = D.run(self.pc.env(), {check})
                        self.assertEqual(said["checks"][0]["state"], "ran", said["findings"])
                        self.assertIn(good, [f["id"] for f in said["findings"]])
                        D.plain(said, NOW).encode()

    def test_a_sign_ins_line_with_a_part_missing_counts_as_no_sign_in(self):
        for part in ("state", "at", "until"):
            line = self.pc.signed_in()
            self.assertIn(part, line)
            del line[part]
            self.pc.sign_ins({"bromigos": {"default": line}})
            doc = self.doc("--only", "sign-ins")[1]
            self.assertEqual([(f["id"], f["status"]) for f in doc["findings"] if f["id"].startswith("sign-ins.bromigos")],
                             [("sign-ins.bromigos.default", "unknown")], part)

    def test_a_line_with_a_part_missing_is_still_listed_by_the_alerts(self):
        self.system(lambda d: d.update(alerts=[{"id": "power.ups:rack", "severity": "critical", "since": None, "fix": {"note": "x"}}],
                                       checks=[{"state": "failed"}]))
        self.assertIn("power.ups:rack", D.A.plain(D.A.read_merged(self.pc.env()), NOW))

    def test_half_a_character_in_a_name(self):
        self.pc.sign_ins({"bromigos": {"default": self.pc.signed_in()}, "gitlab": {"work": {"state": "ended", "title": "Git\ud800Lab"}}})
        for args in ((), ("--json",)):
            self.assertIn("sign-in ran out", self.ask(*args)[1].encode().decode())

    def test_a_name_with_a_space_is_one_word_of_the_command(self):
        self.pc.sign_ins({"bromigos": {"default": self.pc.signed_in()}, "gitlab": {"my work": {"state": "ended"}}})
        self.assertEqual(self.only("sign-ins.gitlab.my work")["fix"]["commands"], ["bromigos account login gitlab --as 'my work'"])

    def test_your_own_pass(self):
        own = Path(self.pc.env().doc_path("user"))
        own.parent.mkdir(parents=True, exist_ok=True)
        row = {"check": "update.waiting", "state": "ran", "error": None, "ran_at": NOW}
        for change, said in (({}, {"alerts.all": "ok"}), ({"state": "failed", "error": "no network"}, {"alerts.update.waiting": "unknown"}),
                             ({"ran_at": NOW - 3 * 24 * HOUR}, {"alerts.update.waiting": "unknown"})):
            own.write_text(json.dumps({"schema": 1, "checked_at": NOW, "checks": [dict(row, **change)], "alerts": []}))
            self.assertEqual(self.rows("alerts"), said)


class Fix(Doctor):
    def restarts(self):
        return [x for x in self.pc.log() if "restart" in x.split()]

    def test_it_runs_the_safe_one_and_says_it_helped(self):
        self.pc.unit("pipewire.service", "failed")
        code, doc = self.doc("--fix")
        self.assertEqual(self.restarts(), [" ".join(D.SAFE["sound"])])
        self.assertEqual((code, doc["fixed"][0]["ok"], doc["fixed"][0]["helped"]), (0, True, [True]))
        self.assertEqual(doc["before"][0]["proof"]["helped"], True)
        self.pc.unit("pipewire.service", "failed")
        self.assertIn("The sound server isn't running: it helped", self.ask("--fix")[1])

    def test_it_says_when_it_didnt_help(self):
        for how in ("restart-fails", "restart-does-nothing"):
            self.pc.unit("pipewire.service", "failed")
            self.pc.write(how, "")
            code, doc = self.doc("--fix")
            self.assertEqual((code, doc["fixed"][0]["ok"], doc["fixed"][0]["helped"]), (1, how != "restart-fails", [False]))
            self.assertEqual(next(f for f in doc["findings"] if f["id"] == "sound.server")["proof"]["helped"], False)
            (self.pc.fake / how).unlink()

    def test_it_doesnt_say_it_helped_when_it_cant_look(self):
        self.pc.unit("pipewire.service", "failed")
        doc = D.run(self.pc.env())
        def blind(_):
            self.pc.write("no-session", "")
        self.assertEqual(D.fix(self.pc.env(), doc, sleep=blind)["fixed"][0]["helped"], [None])

    def test_a_service_that_falls_over_again_wasnt_helped(self):
        """It runs after the repair, and is down again by the last look, or right after it."""
        for when in ("before", "after"):
            self.pc.unit("pipewire.service", "failed")
            doc, run = D.run(self.pc.env()), D.run

            def last_look(*args):
                if when == "before":
                    self.pc.unit("pipewire.service", "failed")
                out = run(*args)
                self.pc.unit("pipewire.service", "failed")
                return out
            with mock.patch.object(D, "run", last_look):
                after = D.fix(self.pc.env(), doc, sleep=lambda s: None)
            self.assertEqual((after["fixed"][0]["helped"], after["before"][0]["proof"]["helped"]), ([False], False), when)
            self.assertNotIn("it helped", D.plain(after, NOW))
            self.assertEqual([f["proof"]["helped"] for f in after["findings"] if f["id"] == "sound.server"], [False] if when == "before" else [])

    def test_another_fault_doesnt_pass_for_a_repair(self):
        """No output before, and after it the part that connects one is down: the line about the output is gone, unmended."""
        self.pc.write("sinks", "47\tauto_null\tPipeWire\ts16le 2ch 48000Hz\tIDLE\n")
        self.pc.write("stays-down/wireplumber.service", "")
        doc = D.run(self.pc.env())
        self.pc.unit("wireplumber.service", "failed")
        after = D.fix(self.pc.env(), doc, sleep=lambda s: None)
        self.assertEqual([f["id"] for f in after["findings"] if f["status"] != "ok"], ["sound.manager"])
        self.assertEqual((after["before"][0]["id"], after["fixed"][0]["helped"]), ("sound.output", [False]))

    def test_an_output_that_came_back(self):
        sinks = (self.pc.fake / "sinks").read_text()
        self.pc.write("sinks", "47\tauto_null\tPipeWire\ts16le 2ch 48000Hz\tIDLE\n")
        self.pc.write("sinks-after", sinks)
        code, doc = self.doc("--fix")
        self.assertEqual((code, doc["fixed"][0]["helped"]), (0, [True]))

    def test_each_service_is_looked_at_by_itself(self):
        """One repair for two services: the one that stays down isn't helped because the other is."""
        for unit in ("pipewire-pulse.service", "xdg-desktop-portal.service"):
            self.pc.unit(unit, "failed")
        self.pc.write("failed.user", "".join(f"{u} loaded failed failed x\n" for u in ("pipewire-pulse.service", "xdg-desktop-portal.service", "syncthing.service")))
        self.pc.write("stays-down/xdg-desktop-portal.service", "")
        _, doc = self.doc("--fix")
        self.assertEqual({r["for"][0]: r["helped"] for r in doc["fixed"]},
                         {"services.user.pipewire-pulse.service": [True], "services.user.xdg-desktop-portal.service": [False]})
        self.assertEqual({f["id"] for f in doc["findings"] if f["status"] == "fail"},
                         {"services.user.xdg-desktop-portal.service", "services.user.syncthing.service"})

    def test_everything_else_is_left_to_the_person(self):
        self.pc.disk_space(98)
        self.pc.write("failed", "nginx.service loaded failed failed A web server\n")
        self.pc.write("failed.user", "syncthing.service loaded failed failed Syncthing\n")
        self.pc.rootfile("/var/lib/pacman/db.lck", "")
        self.pc.write("conf-IgnorePkg", "linux\n")
        self.pc.write("names", "")
        before = self.pc.files()
        code, text = self.ask("--fix")
        self.assertEqual((code, self.restarts(), self.pc.files()), (1, [], before))
        self.assertIn("Nothing found here has a fix that is safe to run by itself.", text)

    def test_a_safe_repair_is_a_start_of_your_own_session_and_nothing_else(self):
        for argv in D.SAFE.values():
            self.assertEqual(argv[:3], ["systemctl", "--user", "restart"])
            self.assertTrue(all(u.endswith(".service") for u in argv[3:]))


class TheStandIn(Doctor):
    def test_it_refuses_a_call_the_real_systemctl_wouldnt_take(self):
        """A call written wrong has to fail a test, so each of these is refused, and written down for close() to find."""
        env = self.pc.env()
        show = ["systemctl", "show", "x.service", "--no-pager", "--timestamp=unix"]
        failed = ["systemctl", "list-units", "--state=failed", "--plain", "--no-legend", "--no-pager"]
        for argv in ([*show, "ActiveState"], [*show, "--property=ActiveState", "LoadState"], [*show, "--property=Nonsense"], show,
                     [*failed, "--wrong"], failed[:-1], ["systemctl", "list-units", "--all", "--plain", "--wrong", "restic*"],
                     ["systemctl", "status", "x.service", "--no-pager", "-n", "0", "--wrong"]):
            self.assertEqual(env.run(argv)[0], 64, argv)
        self.assertEqual(len((self.pc.fake / "unexpected").read_text().splitlines()), 8)
        (self.pc.fake / "unexpected").unlink()
        self.assertEqual((env.run([*show, "--property=ActiveState"])[0], env.run(failed)[0]), (0, 0))

    def test_its_status_ends_as_the_real_one(self):
        """systemctl(1), Exit status: 0 it runs, 3 it doesn't, 4 there is no such unit."""
        self.pc.unit("wireplumber.service", "failed")
        for unit, code in (("pipewire.service", 0), ("wireplumber.service", 3), ("nobody.service", 4)):
            self.assertEqual(self.pc.env().run(["systemctl", "--user", "status", unit, "--no-pager", "-n", "0", "--lines=0"])[0], code, unit)


class TheLabsNames(unittest.TestCase):
    def test_the_labs_check_has_three_outcomes_too(self):
        sys.path.append(str(Path(__file__).resolve().parents[2] / "homelab/lib"))
        self.addCleanup(sys.path.pop)
        from bromigos_homelab import labnames
        pc = Computer()
        self.addCleanup(pc.close)
        pc.unit("tailscaled.service")
        self.assertEqual([(f["id"], f["status"]) for f in D.lab_names(pc.env())], [("network.lab", "unknown")])     # it runs and doesn't answer
        pc.write("tailscale.json", {"BackendState": "Running", "Self": {"DNSName": "desk.example.ts.net."}})
        bad = labnames.finding("names.self", "x", "fail", "y", "z")
        for answer in ([labnames.finding("names.network", "x", "skip")], KeyError("x"), [{"id": "names.self"}], ["x"], None, [dict(bad, status="sideways")]):
            with mock.patch.object(labnames, "check", **({"side_effect": answer} if isinstance(answer, Exception) else {"return_value": answer})):
                self.assertEqual([(f["id"], f["status"]) for f in D.lab_names(pc.env())], [("network.lab", "unknown")])
        with mock.patch.object(labnames, "check", return_value=[labnames.finding("names.accept", "x", "ok"), bad]):
            self.assertEqual([(f["id"], f["status"]) for f in D.lab_names(pc.env())], [("network.names.self", "fail")])
        pc.write("tailscale.json", {"BackendState": "Stopped"})
        self.assertEqual(D.lab_names(pc.env()), [])

    def test_the_labs_own_check_is_asked(self):
        """bromigos-lab's check of the lab network's names, through this computer's stand-ins."""
        sys.path.append(str(Path(__file__).resolve().parents[2] / "homelab/lib"))
        self.addCleanup(sys.path.pop)
        pc = Computer()
        self.addCleanup(pc.close)
        self.assertEqual(D.lab_names(pc.env()), [])                     # not on a lab network
        pc.write("tailscale.json", {"BackendState": "Running", "Self": {"DNSName": "desk.example.ts.net.", "TailscaleIPs": ["100.64.0.2"]},
                                    "Peer": {}, "MagicDNSSuffix": "example.ts.net"})
        rows = D.lab_names(pc.env())
        self.assertIn("network.names.self", [f["id"] for f in rows])
        self.assertIn("bromigos lab network names --fix", rows[0]["fix"]["say"])
        was = D.A.Env.run
        for code in (124, 127):                                         # no answer in time, and no getent: nobody said "not found"
            def run(env, argv, **more):
                return (code, "", "") if argv[0] == "getent" else was(env, argv, **more)
            with mock.patch.object(D.A.Env, "run", run):
                rows = {f["id"]: f for f in D.lab_names(pc.env())}
            self.assertNotIn("network.names.self", rows)
            self.assertEqual((rows["network.lab"]["status"], "desk.example.ts.net" in rows["network.lab"]["detail"]), ("unknown", True))


if __name__ == "__main__":
    unittest.main()
