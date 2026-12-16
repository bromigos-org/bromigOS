"""Settings › Lab › Doctor (settings/pages/_lab_doctor.py, which lab.py loads: doctor_view, run,
_names_fix): a failing
check of the lab's names (private DNS) gets one Fix; clicking it runs the one-action repair through
the password prompt, then runs the doctor again, which shows the names lookup passing.

The computer is homelab's own stand-in (homelab/tests/test_labnames.py, Computer: resolved off, a
plain resolv.conf, the router answering every name), and the doctor's lines and the repair's answer
come from the real labnames.check() and labnames.fix() run against it. No window, no real
`bromigos`, no root, and no GTK: the module imports none, so these run on any machine."""
import importlib.util
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
DESKTOP = os.path.dirname(HERE)
REPO = os.path.dirname(DESKTOP)
sys.path[:0] = [os.path.join(DESKTOP, "settings"), os.path.join(DESKTOP, "lib"), os.path.join(REPO, "homelab", "lib")]

from bromigos_homelab import labnames as N  # noqa: E402


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def page_module():
    return load("lab_page_doctor", os.path.join(DESKTOP, "settings", "pages", "_lab_doctor.py"))


STAND_IN = load("homelab_test_labnames", os.path.join(REPO, "homelab", "tests", "test_labnames.py"))
OTHER = {"id": "tls.grafana", "check": "tls", "title": "TLS certificate of grafana.lab", "status": "fail",
         "detail": "expired 2 days ago", "fix": "Renew it: bromigos lab certs renew"}


def doctor_doc(findings):
    """`bromigos lab doctor --json`'s shape (homelab/lib/bromigos_homelab/doctor.py, run()): every
    finding, failing first, and the count of each status."""
    order = {"fail": 0, "warn": 1, "ok": 2, "skip": 3}
    found = sorted(findings, key=lambda f: (order[f["status"]], f["check"], f["id"]))
    return {"findings": found, "summary": {s: sum(1 for f in found if f["status"] == s) for s in order},
            "checks": sorted({f["check"] for f in found})}


class Group(list):
    """An Adw.PreferencesGroup: add and remove; removing a widget that isn't there raises, as GTK
    warns and does nothing (the page's clear_group swallows it)."""

    def add(self, w):
        self.append(w)


class Ctx:
    """The settings context's calls this page makes (bromigos_settings/context.py: row, note,
    toast, json, clear_group). json answers only the two commands the doctor runs; anything else is
    refused, as a command that isn't installed. pkexec as polkit documents it (pkexec(1), EXIT
    STATUS; src/programs/pkexec.c, read 2026-12-15): a dismissed password prompt exits 126, and a
    program that isn't there (or can't run) exits 127 with "Cannot run program …", both with
    nothing on stdout, which context.json passes on as (None, stderr). pkexec here runs only the
    repair's exact command, and only from an executable file.

    hold: answers wait in `pending` until the test runs them (context.json answers later, from a
    thread). doctor_answers: how many doctor runs answer; later ones give no document."""

    def __init__(self, pc, root, password=True, hold=False, doctor_answers=None):
        self.pc, self.root, self.password = pc, root, password
        self.hold, self.doctor_answers = hold, doctor_answers
        self.ran, self.toasts, self.pending = [], [], []

    def row(self, group, title, subtitle="", hint=None, buttons=(), icon=None, activate=None, key=None,
            advanced=None, control=None):
        r = {"title": title, "subtitle": subtitle, "hint": hint, "buttons": list(buttons), "advanced": advanced}
        group.add(r)
        return r

    def note(self, group, text, level="note", hint=None):
        r = {"title": text, "subtitle": "", "buttons": [], "level": level}
        group.add(r)
        return r

    def toast(self, text, undo=None, timeout=5):
        self.toasts.append(text)

    @staticmethod
    def clear_group(group, rows):
        for r in rows:
            try:
                group.remove(r)
            except ValueError:
                pass
        rows.clear()

    def json(self, argv, done, stdin=None):
        self.ran.append(list(argv))
        if self.hold:
            self.pending.append(lambda: self._answer(list(argv), done))
        else:
            self._answer(list(argv), done)

    def _answer(self, argv, done):
        if argv == ["bromigos", "lab", "doctor", "--json"]:
            runs = sum(1 for a in self.ran if a == argv)
            if self.doctor_answers is not None and runs > self.doctor_answers:
                done(None, "bromigos lab doctor: no answer from the lab")
                return
            done(doctor_doc(N.check(self.root, self.pc.run, self.pc.resolve) + [OTHER]), "")
        elif argv[:1] == ["pkexec"] and len(argv) > 1:
            prog = argv[1]
            if not (os.path.isfile(prog) and os.access(prog, os.X_OK)):
                done(None, f"Cannot run program {prog}: No such file or directory")
                return
            if os.path.basename(prog) != "bromigos-lab" or argv[2:] != ["network", "names", "--fix", "--json"]:
                raise AssertionError(f"not the repair the doctor's Fix runs: {argv}")
            if not self.password:
                done(None, "Error executing command as another user: Request dismissed")
                return
            done(N.fix(self.root, self.pc.run, self.pc.resolve, wait=0), "")
        else:
            raise AssertionError(f"not a command the doctor runs: {argv}")


def titles(group):
    return [r["title"] for r in group if isinstance(r, dict)]


def fix_buttons(group):
    return [(r, b) for r in group if isinstance(r, dict) for b in r["buttons"] if b[0] == "Fix"]


class DoctorNamesFix(unittest.TestCase):
    def setUp(self):
        self.m = page_module()
        sys.modules["lab_page_doctor"] = self.m
        self.addCleanup(sys.modules.pop, "lab_page_doctor", None)
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        env = mock.patch.dict(os.environ, {"BROMIGOS_TAILSCALE": "tailscale"})
        env.start()
        self.addCleanup(env.stop)
        self.lab_bin = os.path.join(self.root, "bromigos-lab")       # bromigos-lab "installed" (never run)
        with open(self.lab_bin, "w") as f:
            f.write("#!/bin/sh\nexit 1\n")
        os.chmod(self.lab_bin, 0o755)
        lab = mock.patch.object(self.m, "LAB_BIN", self.lab_bin)
        lab.start()
        self.addCleanup(lab.stop)
        self.pc = STAND_IN.Computer(self.root)        # resolved off, plain resolv.conf, the router answers

    def open_doctor(self, password=True, **kw):
        ctx, group, rows = Ctx(self.pc, self.root, password, **kw), Group(), []

        def waiting(text=None):
            group.add({"title": text or "Running the checks", "buttons": [], "waiting": True})
            return group[-1]
        self.m.run(ctx, group, rows, waiting)
        while ctx.pending:
            ctx.pending.pop(0)()
        return ctx, group

    def test_a_broken_lookup_shows_one_fix_and_other_failures_none(self):
        ctx, group = self.open_doctor()
        self.assertEqual(ctx.ran, [["bromigos", "lab", "doctor", "--json"]])
        self.assertTrue(any("own name on the lab network" in t for t in titles(group)))
        fixes = fix_buttons(group)
        self.assertEqual(len(fixes), 1, "one Fix for the one action, whichever names lines fail")
        row, _ = fixes[0]
        self.assertIn("names", row["hint"])
        self.assertEqual(row["advanced"], {"runs": "bromigos lab network names --fix"})
        tls = [r for r in group if isinstance(r, dict) and "grafana" in r["title"]][0]
        self.assertEqual(tls["buttons"], [], "a finding whose fix isn't the names repair gets no button")
        self.assertIn("bromigos lab certs renew", tls["subtitle"])

    def test_one_click_repairs_and_the_doctor_shows_the_lookup_passing(self):
        ctx, group = self.open_doctor()
        self.assertEqual(self.pc.resolve("desk.net.example"), [STAND_IN.ROUTER], "broken before the click")
        fix_buttons(group)[0][1][1]()                   # one click
        self.assertEqual(ctx.ran[1], ["pkexec", self.lab_bin, "network", "names", "--fix", "--json"],
                         "the repair runs as root once, through the password prompt")
        self.assertEqual(ctx.ran[2], ["bromigos", "lab", "doctor", "--json"], "then the doctor again")
        self.assertEqual(len(ctx.ran), 3, "one click, one repair, one doctor run")
        self.assertIn("Repaired", ctx.toasts[-1])
        self.assertEqual(self.pc.resolve("desk.net.example"), ["100.64.0.9"], "the lab's name resolves")
        shown = titles(group)
        self.assertIn("●  This computer's own name on the lab network", shown, "the doctor shows the lookup passing")
        self.assertIn("●  The resolver takes the lab network's names", shown)
        self.assertEqual(fix_buttons(group), [], "nothing left to fix")
        self.assertEqual(sum(1 for t in shown if "grafana" in t), 1, "the doctor's list replaced, not added to")
        self.assertTrue(shown[0].endswith("1 failing"), shown[0])

    def test_a_dismissed_password_prompt_says_so_and_keeps_fix(self):
        ctx, group = self.open_doctor(password=False)
        fix_buttons(group)[0][1][1]()
        self.assertIn("Not repaired", ctx.toasts[-1])
        self.assertIn("dismissed", ctx.toasts[-1])
        self.assertEqual(ctx.ran[-1], ["bromigos", "lab", "doctor", "--json"])
        self.assertEqual(len(fix_buttons(group)), 1, "still broken: Fix is still offered")
        self.assertEqual(self.pc.resolve("desk.net.example"), [STAND_IN.ROUTER])

    def test_while_the_repair_runs_there_is_no_fix_to_click_again(self):
        ctx, group = self.open_doctor(hold=True)
        fix_buttons(group)[0][1][1]()
        self.assertEqual(fix_buttons(group), [], "the Fix button is gone while the repair runs")
        self.assertTrue(any(r.get("waiting") and "Repairing" in r["title"] for r in group))
        ctx.pending.pop(0)()                            # the repair answers; the doctor runs again
        self.assertEqual(fix_buttons(group), [], "and while the doctor runs again")
        ctx.pending.pop(0)()
        self.assertEqual([a[0] for a in ctx.ran].count("pkexec"), 1, "one click, one repair")
        self.assertIn("●  This computer's own name on the lab network", titles(group))

    def test_a_failed_repair_and_a_silent_doctor_keep_fix_and_check_again(self):
        ctx, group = self.open_doctor(password=False, doctor_answers=1)
        fix_buttons(group)[0][1][1]()
        self.assertIn("Not repaired", ctx.toasts[-1])
        labels = [b[0] for r in group if isinstance(r, dict) for b in r["buttons"]]
        self.assertEqual(labels, ["Check again", "Fix"], "the doctor didn't answer: both ways on stay")
        self.assertTrue(any("didn't answer" in t for t in titles(group)))
        ctx.password = True
        fix_buttons(group)[0][1][1]()                   # the retry repairs
        self.assertEqual(self.pc.resolve("desk.net.example"), ["100.64.0.9"])

    def test_pkexec_refuses_a_program_that_isnt_there(self):
        ctx, answers = Ctx(self.pc, self.root), []
        ctx.json(["pkexec", os.path.join(self.root, "missing", "bromigos-lab"), "network", "names", "--fix",
                  "--json"], lambda d, e: answers.append((d, e)))
        self.assertIsNone(answers[0][0])
        self.assertIn("Cannot run program", answers[0][1])
        self.assertEqual(self.pc.resolve("desk.net.example"), [STAND_IN.ROUTER], "nothing repaired")

    def test_the_fix_runs_bromigos_lab_through_the_password_prompt(self):
        m = page_module()
        self.assertEqual(m.NAMES_FIX, ["pkexec", "/usr/lib/bromigos/bin/bromigos-lab", "network", "names",
                                       "--fix", "--json"])
        self.assertEqual(m.names_fix(), m.NAMES_FIX, "the installed path, by default")
        self.assertIn(m.NAMES_REPAIR, N.FIX, "the doctor's own words name the repair the button runs")


class DoctorView(unittest.TestCase):
    def setUp(self):
        self.m = page_module()

    def f(self, id, status, fix="", check="names"):
        return {"id": id, "check": check, "title": id, "status": status, "detail": "d", "fix": fix}

    def test_no_answer(self):
        self.assertIsNone(self.m.doctor_view(None))

    def test_names_turned_off_in_the_lab_gets_no_fix(self):
        # the lab network's names are off (MagicDNS): only the lab can turn them on, not this computer
        v = self.m.doctor_view(doctor_doc([self.f("names.accept", "warn", "In your lab: turn on the network's names")]))
        self.assertFalse(v["rows"][0]["fix"])

    def test_fragile_resolver_is_offered_the_fix(self):
        v = self.m.doctor_view(doctor_doc([self.f("names.resolver", "warn", "Repair it with one action: " + N.FIX)]))
        self.assertTrue(v["rows"][0]["fix"])

    def test_the_repairable_line_is_shown_after_twelve_other_failures(self):
        others = [self.f(f"tls.site{i:02}", "fail", "Renew it", check="tls") for i in range(13)]
        doc = {"findings": others + [self.f("names.self", "fail", "Repair it with one action: " + N.FIX)],
               "summary": {"fail": 14}}
        rows = self.m.doctor_view(doc)["rows"]
        self.assertEqual(len(rows), 12)
        self.assertEqual([r["title"] for r in rows if r["fix"]], ["✖  names.self"])

    def test_passing_lines_show_only_for_the_check_just_repaired(self):
        doc = doctor_doc([self.f("names.self", "ok"), self.f("tls.x", "ok", check="tls")])
        self.assertEqual(self.m.doctor_view(doc)["rows"], [])
        rows = self.m.doctor_view(doc, ("names",))["rows"]
        self.assertEqual([r["title"] for r in rows], ["●  names.self"])


if __name__ == "__main__":
    unittest.main()
