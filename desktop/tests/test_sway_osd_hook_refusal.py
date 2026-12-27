"""The Sway on-screen display's theme-set hook (desktop/hooks/theme-set.d/osd) keeps going
when its first command is refused: swayosd-server is still started again with the new
style, after the stop, and the hook ends well (bromigOS#947).

The hook asks two things in order: `pkill -x -u <uid> swayosd-server` (stop the running
one), then `setsid -f swayosd-server --style <swayosd.css>` (start it with the theme's
colours). The first is not the last, so its refusal must not stop the second.

The stand-in for pkill refuses as the real one does. Recorded from procps-ng 4.0.4's
pkill on Ubuntu, 2026-12-27, run as a normal user:
  - no process matched: nothing on stdout or stderr, exit 1;
  - a matching process it may not signal (one of root's):
    "pkill: killing pid 2078 failed: Operation not permitted" on stderr, exit 1.
pkill(1), "EXIT STATUS": 1 "No processes matched or none of them could be signalled".

    cd desktop && PYTHONPATH=lib python -m unittest tests.test_sway_osd_hook_refusal
"""
import os
import subprocess
import tempfile
import unittest

DESKTOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOK = os.path.join(DESKTOP, "hooks", "theme-set.d", "osd")

# what the real pkill wrote to stderr, and its exit, for each way it refuses (recorded above)
REFUSALS = {
    "no swayosd-server running": ("", 1),
    "not allowed to signal it": ("pkill: killing pid 2078 failed: Operation not permitted", 1),
}


def tool(bin_, name, body):
    path = os.path.join(bin_, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write("#!/bin/sh\n" + body)
    os.chmod(path, 0o755)


class RefusedStopTest(unittest.TestCase):
    def run_hook(self, stderr, status):
        """Runs the hook with swayosd-server installed, the theme's style rendered and pkill
        answering `status` (with `stderr`). Returns (exit code, calls in order, style)."""
        d = self.enterContext(tempfile.TemporaryDirectory())
        bin_ = os.path.join(d, "bin")
        os.makedirs(bin_)
        calls = os.path.join(d, "calls")
        state = os.path.join(d, "state")
        style = os.path.join(state, "bromigos", "theme", "current", "swayosd.css")
        os.makedirs(os.path.dirname(style))
        open(style, "w").close()
        tool(bin_, "pkill", f'echo "pkill $*" >> "{calls}"\n'
                            + (f'echo "{stderr}" >&2\n' if stderr else "")
                            + f"exit {status}\n")
        tool(bin_, "setsid", f'echo "setsid $*" >> "{calls}"\n')       # never starts a real one
        tool(bin_, "swayosd-server", f'echo "swayosd-server $*" >> "{calls}"\n')
        env = {"PATH": f"{bin_}:/usr/bin:/bin", "HOME": d, "XDG_STATE_HOME": state}
        r = subprocess.run(["bash", HOOK], env=env, capture_output=True, text=True)
        with open(calls, encoding="utf-8") as f:
            return r.returncode, f.read().splitlines(), style

    def test_the_osd_is_still_started_after_the_stop_is_refused(self):
        uid = os.getuid()
        for why, (stderr, status) in REFUSALS.items():
            with self.subTest(pkill=why):
                code, calls, style = self.run_hook(stderr, status)
                self.assertEqual(calls, [f"pkill -x -u {uid} swayosd-server",
                                         f"setsid -f swayosd-server --style {style}"],
                                 "the stop is asked first, and the start still comes after its refusal")
                self.assertEqual(code, 0, "a refused stop doesn't fail the theme change")

    def test_with_the_stop_taken_the_order_is_the_same(self):
        code, calls, style = self.run_hook("", 0)
        self.assertEqual(calls, [f"pkill -x -u {os.getuid()} swayosd-server",
                                 f"setsid -f swayosd-server --style {style}"])
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
