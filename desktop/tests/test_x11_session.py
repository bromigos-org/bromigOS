"""The X11 session (docs/x11.md): the login screen's entry, the launcher, bromigOS's i3
config and the theme-set hook. The colours' template and `i3 -C` on the whole config are
held by core's tests/theme_i3.rs.

    cd desktop && PYTHONPATH=lib python -m unittest tests.test_x11_session
"""
import configparser
import os
import re
import subprocess
import tempfile
import unittest

DESKTOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(DESKTOP)
X11 = os.path.join(DESKTOP, "x11")


def read(*p):
    with open(os.path.join(*p), encoding="utf-8") as f:
        return f.read()


class SessionTest(unittest.TestCase):
    def test_the_login_screens_entry_starts_the_launcher_and_needs_i3(self):
        c = configparser.ConfigParser(interpolation=None)
        c.optionxform = str
        c.read_string(read(X11, "bromigos-x11.desktop"))
        e = c["Desktop Entry"]
        self.assertEqual(e["Name"], "bromigOS (X11)")
        self.assertEqual(e["Exec"], "/usr/lib/bromigos/desktop/x11/bromigos-x11-session")
        self.assertEqual(e["TryExec"], "i3", "listed only where i3 is installed")
        pkg = read(ROOT, "packaging", "bromigos-desktop", "PKGBUILD")
        self.assertIn('install -Dm0644 x11/bromigos-x11.desktop "$pkgdir/usr/share/xsessions/bromigos-x11.desktop"', pkg)
        self.assertIn('install -Dm0755 x11/bromigos-x11-session "$lib/desktop/x11/bromigos-x11-session"', pkg)
        self.assertIn('install -Dm0644 x11/i3.conf "$pkgdir/usr/share/bromigos/x11/i3.conf"', pkg)
        self.assertIn("'i3-wm: the X11 session", pkg, "optional: a Wayland-only machine gets nothing new")

    def test_the_launcher_and_the_hook_are_valid_bash(self):
        for path in (os.path.join(X11, "bromigos-x11-session"), os.path.join(DESKTOP, "hooks", "theme-set.d", "x11")):
            self.assertEqual(subprocess.run(["bash", "-n", path]).returncode, 0, path)
            self.assertTrue(os.access(path, os.X_OK), path)

    def test_the_hook_does_nothing_without_a_running_i3(self):
        with tempfile.TemporaryDirectory() as d:
            bin_ = os.path.join(d, "bin")
            os.makedirs(bin_)
            calls = os.path.join(d, "calls")
            for tool in ("i3-msg", "xwallpaper"):
                with open(os.path.join(bin_, tool), "w") as f:
                    f.write(f"#!/bin/sh\necho {tool} \"$@\" >> {calls}\n")
                os.chmod(os.path.join(bin_, tool), 0o755)
            with open(os.path.join(bin_, "pgrep"), "w") as f:
                f.write("#!/bin/sh\nexit 1\n")          # no i3 of this user
            os.chmod(os.path.join(bin_, "pgrep"), 0o755)
            env = {"PATH": f"{bin_}:/usr/bin:/bin", "HOME": d, "DISPLAY": ":9"}
            r = subprocess.run(["bash", os.path.join(DESKTOP, "hooks", "theme-set.d", "x11")], env=env)
            self.assertEqual(r.returncode, 0)
            self.assertFalse(os.path.exists(calls), "nothing is asked of an i3 that isn't running")
            with open(os.path.join(bin_, "pgrep"), "w") as f:
                f.write("#!/bin/sh\nexit 0\n")          # one is running
            r = subprocess.run(["bash", os.path.join(DESKTOP, "hooks", "theme-set.d", "x11")], env=env)
            self.assertEqual(r.returncode, 0)
            self.assertEqual(read(calls).split("\n")[0], "i3-msg -q reload")

    def test_the_i3_config_includes_the_theme_and_yours_last_and_binds_each_key_once(self):
        text = read(X11, "i3.conf")
        lines = [l.strip() for l in text.splitlines() if l.strip() and not l.strip().startswith("#")]
        includes = [l for l in lines if l.startswith("include ")]
        self.assertEqual(includes, ["include ~/.local/state/bromigos/theme/current/i3.conf",
                                    "include ~/.config/bromigos/i3.conf"])
        self.assertEqual(lines[-1], "include ~/.config/bromigos/i3.conf", "yours last: yours win")
        keys = [l.split()[1] for l in lines if l.startswith("bindsym ")]
        self.assertEqual(len(keys), len(set(keys)), [k for k in keys if keys.count(k) > 1])
        # the Wayland session's main keys, the same under X11
        for key in ("$mod+Shift+Return", "$mod+c", "$mod+p", "$super+space", "$super+Return", "$super+Control+Shift+space",
                    "$super+comma", "$super+l", "$mod+1", "$mod+Shift+0"):
            self.assertIn(key, keys)
        self.assertIn("set $mod Mod1", lines, "Alt, as bromigos.mod's default")
        # no compositor, live layer or Wayland-only tool started by the config itself
        for wayland in ("waybar", "swaybg", "hyprctl", "wl-copy", "bromigos-live"):
            self.assertNotIn(wayland, text)

    def test_the_session_starts_no_compositor_in_lite(self):
        text = read(X11, "bromigos-x11-session")
        self.assertRegex(text, r'BROMIGOS_X11_PICOM:-0}" = 1 \] && \[ "\$lite" != lite \]')
        self.assertIn('exec i3 -c "$config"', text)
        self.assertTrue(re.search(r"^check\)\n\s+ensure_files\n\s+exec i3 -C -c", text, re.M))


if __name__ == "__main__":
    unittest.main()
