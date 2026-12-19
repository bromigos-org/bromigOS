"""The lab's names (private DNS) have one repair in Settings: Doctor's Fix (settings/pages/_lab_doctor.py)
and Settings › Network's Fix (settings/pages/network.py) both call the shared handler,
bromigos_settings.names_repair.repair_names, and each click runs one privileged command: one pkexec,
so one password prompt, and the same command from both pages (#605, #694).

The context, the computer and the doctor's answers are test_settings_lab_doctor_names.py's own
stand-ins (its Ctx answers only the doctor and the repair's exact pkexec command, refuses anything
else, and runs pkexec only on an executable file, as pkexec(1) does). That file is left as it is;
this one adds the check that the two pages share the handler. Network's page needs GTK 4 and
libadwaita's Python bindings, as test_settings_network_names.py does."""
import importlib.util
import os
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
DESKTOP = os.path.dirname(HERE)
REPO = os.path.dirname(DESKTOP)
sys.path[:0] = [os.path.join(DESKTOP, "settings"), os.path.join(DESKTOP, "lib"), os.path.join(REPO, "homelab", "lib")]

from bromigos_settings import names_repair  # noqa: E402

try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # noqa: F401
    HAVE_GTK = True
except (ImportError, ValueError):
    HAVE_GTK = False


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


DOCTOR_TESTS = load("doctor_names_tests", os.path.join(HERE, "test_settings_lab_doctor_names.py"))


def pkexecs(ctx):
    return [a for a in ctx.ran if a[:1] == ["pkexec"]]


class SharedRepair(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        env = mock.patch.dict(os.environ, {"BROMIGOS_TAILSCALE": "tailscale"})
        env.start()
        self.addCleanup(env.stop)
        self.lab_bin = os.path.join(self.root, "bromigos-lab")       # bromigos-lab "installed" (never run)
        with open(self.lab_bin, "w") as f:
            f.write("#!/bin/sh\nexit 1\n")
        os.chmod(self.lab_bin, 0o755)
        self.pc = DOCTOR_TESTS.STAND_IN.Computer(self.root)   # resolved off, plain resolv.conf, the router answers

    def page_with_spy(self, name, file, side_effect=None):
        """Load a page while the shared module's repair_names is a spy (wrapping the real one unless
        side_effect replaces it). The spy sits on bromigos_settings.names_repair, not on the page, so
        only a page that calls the shared handler reaches it: a copy of the repair kept in the page,
        under any name, never does."""
        kw = {"side_effect": side_effect} if side_effect else {"wraps": names_repair.repair_names}
        p = mock.patch.object(names_repair, "repair_names", **kw)
        spy = p.start()
        self.addCleanup(p.stop)
        m = load(name, os.path.join(DESKTOP, "settings", "pages", file))
        lab = mock.patch.object(m, "LAB_BIN", self.lab_bin)
        lab.start()
        self.addCleanup(lab.stop)
        return m, spy

    def doctor_fix(self, side_effect=None):
        """Open Doctor on the broken lookup, click its one Fix and let every answer come in."""
        m, spy = self.page_with_spy("lab_page_doctor_shared", "_lab_doctor.py", side_effect)
        ctx, group, rows = DOCTOR_TESTS.Ctx(self.pc, self.root), DOCTOR_TESTS.Group(), []

        def waiting(text=None):
            group.add({"title": text or "Running the checks", "buttons": [], "waiting": True})
            return group[-1]
        m.run(ctx, group, rows, waiting)
        fixes = DOCTOR_TESTS.fix_buttons(group)
        self.assertEqual(len(fixes), 1, "the broken lookup offers one Fix")
        fixes[0][1][1]()
        return m, ctx, spy, group

    def test_the_doctors_fix_does_what_the_shared_handler_does(self):
        """Change what the shared handler does: Doctor's Fix does that, and nothing of its own."""
        def shared(ctx, refresh, *, lab_bin, before=None):
            ctx.toast("the shared repair ran")
        _, ctx, spy, _ = self.doctor_fix(side_effect=shared)
        self.assertEqual(ctx.toasts, ["the shared repair ran"])
        self.assertEqual(pkexecs(ctx), [], "no privileged command of Doctor's own")

    def test_the_doctors_fix_runs_through_the_shared_handler_once(self):
        m, ctx, spy, group = self.doctor_fix()
        self.assertEqual(spy.call_count, 1, "one click, one call of the shared repair")
        self.assertEqual(spy.call_args.kwargs["lab_bin"], self.lab_bin)
        self.assertIs(spy.call_args.args[0], ctx)
        self.assertEqual(pkexecs(ctx), [names_repair.names_fix_command(self.lab_bin)],
                         "one privileged command, so one password prompt")
        self.assertEqual(ctx.ran[-1], m.DOCTOR, "the doctor runs again after the repair")
        self.assertIn("●  The lab network hands this computer its names", DOCTOR_TESTS.titles(group),
                      "the doctor runs again and shows the names lookup passing")

    def test_a_second_click_on_the_doctors_fix_while_it_runs_prompts_no_more(self):
        m, spy = self.page_with_spy("lab_page_doctor_shared", "_lab_doctor.py")
        ctx, group, rows = DOCTOR_TESTS.Ctx(self.pc, self.root, hold=True), DOCTOR_TESTS.Group(), []

        def waiting(text=None):
            group.add({"title": text or "Running the checks", "buttons": [], "waiting": True})
            return group[-1]
        m.run(ctx, group, rows, waiting)
        while ctx.pending:
            ctx.pending.pop(0)()
        click = DOCTOR_TESTS.fix_buttons(group)[0][1][1]
        click()
        click()                                     # the same button again, before the repair answers
        while ctx.pending:
            ctx.pending.pop(0)()
        self.assertEqual(spy.call_count, 1)
        self.assertEqual(len(pkexecs(ctx)), 1, "one repair, one password prompt")

    @unittest.skipUnless(HAVE_GTK, "GTK 4 and libadwaita's Python bindings aren't installed")
    def test_network_and_doctor_run_the_same_shared_repair(self):
        _, doctor_ctx, _, _ = self.doctor_fix()     # first: Network's repair mends the stand-in computer
        net, spy = self.page_with_spy("network_page_shared", "network.py")
        ctx = DOCTOR_TESTS.Ctx(self.pc, self.root)
        refreshed = []
        page = types.SimpleNamespace(ctx=ctx, _names=lambda *a: refreshed.append(a))
        net.NetworkPage._names_fix(page)            # Network's Fix button
        self.assertEqual(spy.call_count, 1, "one click, one call of the shared repair")
        self.assertEqual(spy.call_args.kwargs["lab_bin"], self.lab_bin)
        net_pkexecs = pkexecs(ctx)
        self.assertEqual(len(net_pkexecs), 1, "one privileged command, so one password prompt")
        self.assertEqual(refreshed, [()], "Network looks the names up again after the repair")
        self.assertEqual(net_pkexecs, pkexecs(doctor_ctx), "both pages run the very same repair")

    @unittest.skipUnless(HAVE_GTK, "GTK 4 and libadwaita's Python bindings aren't installed")
    def test_networks_fix_does_what_the_shared_handler_does(self):
        """Change what the shared handler does: Network's Fix does that, and nothing of its own."""
        def shared(ctx, refresh, *, lab_bin, before=None):
            ctx.toast("the shared repair ran")
        net, spy = self.page_with_spy("network_page_shared", "network.py", side_effect=shared)
        ctx = DOCTOR_TESTS.Ctx(self.pc, self.root)
        net.NetworkPage._names_fix(types.SimpleNamespace(ctx=ctx, _names=lambda *a: None))
        self.assertEqual(spy.call_count, 1)
        self.assertEqual(ctx.toasts, ["the shared repair ran"])
        self.assertEqual(pkexecs(ctx), [], "no privileged command of Network's own")


if __name__ == "__main__":
    unittest.main()
