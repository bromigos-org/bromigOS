"""The SHIFT tab's test, run 50 times in a row, so a random failure shows on every CI run and not
only in one developer's loop (bromigOS#705). Each run must leave run_test() with every interval
stopped and nothing pending, and no SHIFT tab test may wait on a timed pause.

    PYTHONPATH=lib:../lib:tests python -m pytest -q tests/test_lab_shift_soak.py
"""
import ast
import contextlib
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
RUNS = 50


class NoTimedPauseTest(unittest.TestCase):
    def test_no_timed_pause_in_the_shift_tab_tests(self):
        # test_lab_shift.py holds the SHIFT tab's tests; test_lab_tui.py the settle() and close()
        # they wait with, and the tab bar test that moves onto SHIFT.
        found = []
        for name in ("test_lab_shift.py", "test_lab_tui.py"):
            tree = ast.parse((HERE / name).read_text(encoding="utf-8"), filename=name)
            for call in ast.walk(tree):
                if not isinstance(call, ast.Call):
                    continue
                if isinstance(call.func, ast.Attribute):
                    function = call.func.attr
                elif isinstance(call.func, ast.Name):
                    function = call.func.id
                else:
                    continue
                if function == "sleep" or (function == "pause" and (call.args or call.keywords)):
                    found.append(f"{name}:{call.lineno}: {function}()")
        self.assertEqual(found, [], "wait with settle(), never a guessed delay")


class ShiftSoakTest(unittest.TestCase):
    def test_fifty_runs_in_a_row_leave_nothing_pending(self):
        try:
            import textual  # noqa: F401
        except ModuleNotFoundError as error:
            if error.name != "textual":
                raise
            self.skipTest("python-textual isn't installed")

        import test_lab_shift  # isolates the test home before loading LabApp
        from bromigos_homelab import tui
        from test_lab_tui import _busy

        exits = []

        class Watched(tui.LabApp):
            """Notes each interval it sets, and how the app is at the moment the test leaves
            run_test(): an interval still running or work still pending is the race."""

            def set_interval(self, *a, **k):
                t = super().set_interval(*a, **k)
                self.made = getattr(self, "made", []) + [t]
                return t

            @contextlib.asynccontextmanager
            async def run_test(self, *a, **k):
                async with super().run_test(*a, **k) as pilot:
                    yield pilot
                    exits.append({"intervals": len(getattr(self, "made", [])),
                                  "running": [t.name for t in getattr(self, "made", []) if t._task is not None],
                                  "busy": _busy(self)})

        test_lab_shift.ShiftTabTest.setUpClass()
        try:
            with mock.patch.object(tui, "LabApp", Watched):
                for run in range(1, RUNS + 1):
                    case = test_lab_shift.ShiftTabTest("test_wide_list_and_session")
                    result = unittest.TestResult()
                    case.run(result)
                    problems = result.failures + result.errors
                    self.assertEqual((result.testsRun, result.skipped), (1, []), f"run {run} didn't run")
                    self.assertEqual(problems, [], f"run {run} of {RUNS} failed: "
                                     + "".join(t for _, t in problems))
                    self.assertEqual(len(exits), run, f"run {run} never left run_test()")
                    self.assertGreaterEqual(exits[-1]["intervals"], 1, f"run {run} set no interval")
                    self.assertEqual({k: exits[-1][k] for k in ("running", "busy")},
                                     {"running": [], "busy": False}, f"run {run} left work behind")
        finally:
            test_lab_shift.ShiftTabTest.tearDownClass()
        self.assertEqual(len(exits), RUNS)


if __name__ == "__main__":
    unittest.main()
