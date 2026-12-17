"""Settings › Lab › Doctor's Fix (settings/pages/_lab_doctor.py): while one repair and the doctor's
refresh after it are in flight, any further Fix is ignored. That covers the same button clicked
again before GTK takes its row away, and an older Fix firing late. Once the doctor has answered,
a fresh Fix works again (#620).

The stand-ins are the ones test_settings_lab_doctor_names.py uses: the homelab's own Computer
stand-in, the real labnames.check() and labnames.fix(), and a Ctx whose json refuses every command
except the doctor and the repair's exact pkexec line (pkexec(1) answers as polkit documents)."""
import importlib.util
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def _names_tests():
    spec = importlib.util.spec_from_file_location("lab_doctor_names_tests",
                                                  os.path.join(HERE, "test_settings_lab_doctor_names.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


T = _names_tests()
REPAIR = ["network", "names", "--fix", "--json"]


class FixGuard(T.DoctorNamesFix):
    """Reuses DoctorNamesFix's setUp and open_doctor; its own tests aren't run again here."""

    def repairs(self, ctx):
        return sum(1 for a in ctx.ran if a[:1] == ["pkexec"] and a[2:] == REPAIR)

    def doctors(self, ctx):
        return sum(1 for a in ctx.ran if a == ["bromigos", "lab", "doctor", "--json"])

    def test_a_second_click_on_the_same_fix_starts_no_second_repair(self):
        ctx, group = self.open_doctor(hold=True)
        click = T.fix_buttons(group)[0][1][1]
        click()
        click()                                         # the same button, before its row is gone
        self.assertEqual(self.repairs(ctx), 1, "one repair while the first is running")
        ctx.pending.pop(0)()                            # the repair answers; the doctor runs again
        click()                                         # a late click while the doctor refreshes
        self.assertEqual(self.repairs(ctx), 1, "and none while the doctor runs again")
        self.assertEqual(self.doctors(ctx), 2, "one refresh: the first run and the one after the repair")
        while ctx.pending:
            ctx.pending.pop(0)()
        self.assertEqual(self.repairs(ctx), 1)
        self.assertEqual(self.doctors(ctx), 2)
        self.assertIn("●  This computer's own name on the lab network", T.titles(group))

    def test_fix_works_again_once_the_doctor_has_answered(self):
        ctx, group = self.open_doctor(password=False, hold=True)
        T.fix_buttons(group)[0][1][1]()
        while ctx.pending:                              # dismissed prompt, then the doctor answers
            ctx.pending.pop(0)()
        self.assertEqual(self.repairs(ctx), 1)
        ctx.password = True
        T.fix_buttons(group)[0][1][1]()                 # the fresh Fix the doctor offered again
        while ctx.pending:
            ctx.pending.pop(0)()
        self.assertEqual(self.repairs(ctx), 2, "the retry runs")
        self.assertEqual(self.pc.resolve("desk.net.example"), ["100.64.0.9"])

    def test_a_missing_lab_tool_leaves_fix_usable(self):
        ctx, group = self.open_doctor(hold=True)
        click = T.fix_buttons(group)[0][1][1]
        os.chmod(self.lab_bin, 0o644)                   # bromigos-lab not runnable: only a toast
        click()
        self.assertIn("isn't installed", ctx.toasts[-1])
        self.assertEqual(self.repairs(ctx), 0)
        self.assertEqual(len(T.fix_buttons(group)), 1, "the line and its Fix stay")
        os.chmod(self.lab_bin, 0o755)
        click()
        self.assertEqual(self.repairs(ctx), 1, "Fix isn't stuck as busy after the toast")


def load_tests(loader, tests, pattern):
    """Only FixGuard's own tests: the inherited ones run in test_settings_lab_doctor_names.py."""
    names = [n for n in loader.getTestCaseNames(FixGuard) if n in FixGuard.__dict__]
    return unittest.TestSuite(FixGuard(n) for n in names)


if __name__ == "__main__":
    unittest.main()
