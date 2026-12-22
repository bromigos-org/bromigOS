"""The fallback lock screen's config (hypr/hyprlock.conf) on the real hyprlang parser.

tests/hyprlock_check.cpp registers every option, category and handler hyprlock 0.9.7 registers
and parses a file with the real libhyprlang. These tests build it once and run it on the shipped
default, on the user file that sources it, and on broken copies, which must be refused as
hyprlock refuses them.

It builds against hyprlang as pkg-config finds it, with the first C++23 compiler that can: $CXX,
g++, c++ or clang++. The desktop tests workflow's tools step installs hyprlang, pkgconf and gcc.
Without hyprlang or a compiler the class says why and doesn't run; tools/ci/tmpguard.py
--no-skips turns that into a failure.

    cd desktop && PYTHONPATH=lib python ../tools/ci/tmpguard.py --no-skips -v tests/test_hyprlock_config.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
DESKTOP = os.path.dirname(HERE)
HARNESS = os.path.join(HERE, "hyprlock_check.cpp")
DEFAULT = os.path.join(DESKTOP, "hypr", "hyprlock.conf")
USER = os.path.join(DESKTOP, "user", "hypr", "hyprlock.conf")
INSTALLED = "/usr/share/bromigos/default/hypr/hyprlock.conf"

# The widgets the default draws: the den, the burn-in, the passphrase line and four labels
# (the banner, the clock, the date, the sign-off).
WIDGETS = {"background": 1, "shape": 0, "image": 1, "input-field": 1, "label": 4}


def hyprlang_flags():
    """pkg-config's flags for hyprlang, or None when pkg-config or hyprlang is missing."""
    pkg = shutil.which("pkg-config") or shutil.which("pkgconf")
    if not pkg:
        return None
    run = subprocess.run([pkg, "--cflags", "--libs", "hyprlang"], capture_output=True, text=True)
    return run.stdout.split() if run.returncode == 0 else None


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def compilers():
    """Every C++ compiler on PATH to try, in order: $CXX, g++, c++, clang++."""
    found = []
    for name in (os.environ.get("CXX", ""), "g++", "c++", "clang++"):
        path = name and shutil.which(name)
        if path and path not in found:
            found.append(path)
    return found


def build(binary):
    """Builds the harness against the system's hyprlang: (True, how) or (False, why)."""
    flags = hyprlang_flags()
    if flags is None:
        return False, "hyprlang not found by pkg-config (install hyprlang and pkgconf)"
    if not compilers():
        return False, "no C++ compiler (install gcc)"
    errors = []
    for cxx in compilers():
        run = subprocess.run([cxx, "-std=c++23", "-O0", HARNESS, *flags, "-o", binary],
                             capture_output=True, text=True)
        if run.returncode == 0:
            return True, os.path.basename(cxx)
        first = next((line for line in run.stderr.splitlines() if "error" in line), run.stderr.strip()[:200])
        errors.append(f"{os.path.basename(cxx)}: {first}")
    return False, "no compiler here builds the harness with C++23: " + "; ".join(errors)


class RealHyprlangTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.tmp = tmp.name
        cls.binary = os.path.join(cls.tmp, "hyprlock-check")
        built, how = build(cls.binary)
        if not built:
            raise unittest.SkipTest(how)
        print(f"\nhyprlock-check built with {how}", file=sys.stderr)

    def check(self, path):
        return subprocess.run([self.binary, path], capture_output=True, text=True, timeout=30)

    def counts(self, run):
        return {name: int(n) for name, n in (line.split() for line in run.stdout.splitlines())}

    def broken(self, name, old, new, text=None):
        """A copy of the default with `old` replaced by `new` once; the replacement must happen."""
        text = text if text is not None else read(DEFAULT)
        self.assertIn(old, text)
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text.replace(old, new, 1))
        return path

    def refused(self, path, why):
        run = self.check(path)
        self.assertEqual(run.returncode, 1, run.stdout + run.stderr)
        self.assertIn(why, run.stdout)

    def test_the_default_parses_with_no_errors(self):
        run = self.check(DEFAULT)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertEqual(self.counts(run), WIDGETS)

    def test_the_users_file_sources_the_default_and_gets_every_widget(self):
        user = read(USER)
        self.assertIn(f"source = {INSTALLED}", user)
        path = self.broken("user.conf", INSTALLED, DEFAULT, text=user)
        run = self.check(path)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertEqual(self.counts(run), WIDGETS)

    def test_a_key_hyprlock_does_not_have_is_refused(self):
        path = self.broken("key.conf", "font_size = 104", "font_sise = 104")
        self.refused(path, "config option <label:font_sise> does not exist")

    def test_a_misspelt_colour_variable_is_refused(self):
        path = self.broken("colour.conf", "check_color = $amber", "check_color = $ambr")
        self.refused(path, "Error parsing gradient $ambr")

    def test_a_misspelt_variable_in_a_plain_colour_is_refused(self):
        path = self.broken("plain.conf", "inner_color = $panel", "inner_color = $panl")
        self.refused(path, '"$panl"')

    def test_a_block_left_open_is_refused(self):
        text = read(DEFAULT)
        end = text.rstrip().rfind("}")
        path = os.path.join(self.tmp, "open.conf")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text[:end])
        self.refused(path, "Unclosed category")

    def test_an_animation_hyprlock_lacks_is_refused(self):
        path = self.broken("anim.conf", "animation = fadeIn,", "animation = fadeInn,")
        self.refused(path, "no such animation")

    def test_an_undefined_bezier_is_refused(self):
        path = self.broken("bezier.conf", "animation = fadeOut, 1, 3, crisp", "animation = fadeOut, 1, 3, brisk")
        self.refused(path, "no such bezier")

    def test_a_layout_with_one_number_is_refused(self):
        path = self.broken("layout.conf", "position = 0, -330", "position = -330")
        self.refused(path, "expected two comma seperated values")

    def test_a_source_that_does_not_exist_is_refused(self):
        user = read(USER)
        path = self.broken("missing.conf", INSTALLED, os.path.join(self.tmp, "nowhere", "hyprlock.conf"), text=user)
        self.refused(path, "found no match")


if __name__ == "__main__":
    unittest.main()
