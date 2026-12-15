"""Settings › Lab › Doctor (settings/pages/lab.py, doctor_view, _doctor, _names_fix): a failing
check of the lab's names (private DNS) gets one Fix; clicking it runs the one-action repair through
the password prompt, then runs the doctor again, which shows the names lookup passing.

The computer is homelab's own stand-in (homelab/tests/test_labnames.py, Computer: resolved off, a
plain resolv.conf, the router answering every name), and the doctor's lines and the repair's answer
come from the real labnames.check() and labnames.fix() run against it. No window, no real
`bromigos`, no root."""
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

try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # noqa: F401
    HAVE_GTK = True
except (ImportError, ValueError):
    HAVE_GTK = False

from bromigos_homelab import labnames as N  # noqa: E402


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def page_module():
    return load("lab_page_doctor", os.path.join(DESKTOP, "settings", "pages", "lab.py"))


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
    refused, as a command that isn't installed. A password prompt that is dismissed makes pkexec
    exit 126 with nothing on stdout, which context.json passes on as (None, stderr)."""

    def __init__(self, pc, root, password=True):
        self.pc, self.root, self.password = pc, root, password
        self.ran, self.toasts = [], []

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
        m = sys.modules["lab_page_doctor"]
        if argv == m.DOCTOR:
            done(doctor_doc(N.check(self.root, self.pc.run, self.pc.resolve) + [OTHER]), "")
        elif argv[:1] == ["pkexec"] and argv[2:] == ["network", "names", "--fix", "--json"]:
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


# BROMIGOS_REQUIRE_GTK=1 (as desktop-tests.yml sets for the shift calendar) fails these instead of
# skipping them when GTK 4 or a display is missing.
@unittest.skipUnless(HAVE_GTK or os.environ.get("BROMIGOS_REQUIRE_GTK") == "1",
                     "GTK 4 and libadwaita's Python bindings aren't installed")
class DoctorNamesFix(unittest.TestCase):
    def setUp(self):
        self.assertTrue(HAVE_GTK, "BROMIGOS_REQUIRE_GTK=1, but GTK 4's Python bindings are missing")
        self.m = page_module()
        sys.modules["lab_page_doctor"] = self.m
        self.addCleanup(sys.modules.pop, "lab_page_doctor", None)
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        env = mock.patch.dict(os.environ, {"BROMIGOS_TAILSCALE": "tailscale"})
        env.start()
        self.addCleanup(env.stop)
        lab = mock.patch.object(self.m, "LAB_BIN", sys.executable)    # bromigos-lab "installed"
        lab.start()
        self.addCleanup(lab.stop)
        self.pc = STAND_IN.Computer(self.root)        # resolved off, plain resolv.conf, the router answers

    def open_doctor(self, password=True):
        ctx, group, rows = Ctx(self.pc, self.root, password), Group(), []
        self.m._doctor(ctx, group, rows)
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
        self.assertEqual(ctx.ran[1], ["pkexec", "/usr/lib/bromigos/bin/bromigos-lab", "network", "names", "--fix",
                                      "--json"],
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

    def test_the_fix_runs_bromigos_lab_through_the_password_prompt(self):
        m = page_module()
        self.assertEqual(m.NAMES_FIX, ["pkexec", "/usr/lib/bromigos/bin/bromigos-lab", "network", "names",
                                       "--fix", "--json"])
        self.assertIn(m.NAMES_REPAIR, N.FIX, "the doctor's own words name the repair the button runs")


# BROMIGOS_REQUIRE_GTK=1 (as desktop-tests.yml sets for the shift calendar) fails these instead of
# skipping them when GTK 4 or a display is missing.
@unittest.skipUnless(HAVE_GTK or os.environ.get("BROMIGOS_REQUIRE_GTK") == "1",
                     "GTK 4 and libadwaita's Python bindings aren't installed")
class DoctorView(unittest.TestCase):
    def setUp(self):
        self.assertTrue(HAVE_GTK, "BROMIGOS_REQUIRE_GTK=1, but GTK 4's Python bindings are missing")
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

    def test_passing_lines_show_only_for_the_check_just_repaired(self):
        doc = doctor_doc([self.f("names.self", "ok"), self.f("tls.x", "ok", check="tls")])
        self.assertEqual(self.m.doctor_view(doc)["rows"], [])
        rows = self.m.doctor_view(doc, ("names",))["rows"]
        self.assertEqual([r["title"] for r in rows], ["●  names.self"])


if __name__ == "__main__":
    unittest.main()
