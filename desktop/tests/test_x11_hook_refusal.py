"""The X11 session's theme-set hook (desktop/hooks/theme-set.d/x11) keeps going when i3
refuses its reload: the wallpaper is still set, after the reload, and the hook ends well.

i3 is the X11 twin of Sway, and `i3-msg` of `swaymsg`; this is bromigOS's Sway-family
theme hook. The hook asks two things in order: `i3-msg -q reload`, then
`xwallpaper --zoom <wall.jpg>`. The first is not the last, so a refusal there must not
stop the second (bromigOS#947).

The stand-in for i3-msg refuses as the real one does. i3-msg(1), "Exit status"
(https://github.com/i3/i3/blob/next/man/i3-msg.man, lines 97-104, read 2026-12-27):
0 if OK, 1 "if invalid syntax or unable to connect to ipc-socket", 2 "if i3 returned
an error processing your command(s)". On a refusal it writes the error to stderr and
nothing to stdout.

    cd desktop && PYTHONPATH=lib python -m unittest tests.test_x11_hook_refusal
"""
import os
import subprocess
import tempfile
import unittest

DESKTOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOK = os.path.join(DESKTOP, "hooks", "theme-set.d", "x11")


def tool(bin_, name, body):
    path = os.path.join(bin_, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write("#!/bin/sh\n" + body)
    os.chmod(path, 0o755)


class RefusedReloadTest(unittest.TestCase):
    def run_hook(self, i3_status, i3_error):
        """Runs the hook with i3 running, a wallpaper in place and i3-msg answering
        `i3_status` (with `i3_error` on stderr). Returns (exit code, calls in order)."""
        d = self.enterContext(tempfile.TemporaryDirectory())
        bin_ = os.path.join(d, "bin")
        os.makedirs(bin_)
        calls = os.path.join(d, "calls")
        wall = os.path.join(d, "state", "bromigos", "wallpaper", "wall.jpg")
        os.makedirs(os.path.dirname(wall))
        open(wall, "wb").close()
        tool(bin_, "pgrep", "exit 0\n")                        # an i3 of this user is running
        tool(bin_, "i3-msg", f'echo "i3-msg $*" >> "{calls}"\n'
                             f'[ {i3_status} -eq 0 ] || echo "{i3_error}" >&2\n'
                             f"exit {i3_status}\n")
        tool(bin_, "xwallpaper", f'echo "xwallpaper $*" >> "{calls}"\n')
        env = {"PATH": f"{bin_}:/usr/bin:/bin", "HOME": d, "DISPLAY": ":9",
               "XDG_STATE_HOME": os.path.join(d, "state")}
        r = subprocess.run(["bash", HOOK], env=env, capture_output=True, text=True)
        with open(calls, encoding="utf-8") as f:
            return r.returncode, f.read().splitlines(), wall

    def test_the_wallpaper_is_still_set_after_i3_refuses_the_reload(self):
        for status, error in ((2, "ERROR: Your command: reload"),          # i3 refused it
                              (1, "ERROR: Could not connect to i3 on socket")):  # no socket
            with self.subTest(i3_msg_exit=status):
                code, calls, wall = self.run_hook(status, error)
                self.assertEqual(calls, ["i3-msg -q reload", f"xwallpaper --zoom {wall}"],
                                 "the reload is asked first, and the wallpaper still comes after its refusal")
                self.assertEqual(code, 0, "a refused reload doesn't fail the theme change")

    def test_with_i3_taking_the_reload_the_order_is_the_same(self):
        code, calls, wall = self.run_hook(0, "")
        self.assertEqual(calls, ["i3-msg -q reload", f"xwallpaper --zoom {wall}"])
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
