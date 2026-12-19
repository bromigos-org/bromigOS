"""The theme switcher's offscreen check (tools/theme-switcher/check.py) end to end, here so the
desktop tests run it: its own tests (tools/theme-switcher/test_check.py) draw stand-in previews
with Pillow and run check.py on them. Mire and Wick · Mire may match; any other matching pair
still fails. Pillow is a makedepend of bromigos-desktop and the desktop tests job installs it;
without it the Pictures tests fail rather than skip.

    PYTHONPATH=lib python -m unittest -v tests/test_theme_switcher_check.py
"""
import importlib.machinery
import importlib.util
import os

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
TESTS = os.path.join(REPO, "tools", "theme-switcher", "test_check.py")


def load_tests(loader, standard_tests, pattern):
    """Every test in tools/theme-switcher/test_check.py: Declared, Run and the Pillow Pictures."""
    spec = importlib.util.spec_from_loader(
        "theme_switcher_test_check", importlib.machinery.SourceFileLoader("theme_switcher_test_check", TESTS))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    standard_tests.addTests(loader.loadTestsFromModule(mod))
    return standard_tests
