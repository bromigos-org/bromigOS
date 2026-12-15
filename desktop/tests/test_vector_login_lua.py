"""VECTOR's start at login (the defaults' hyprland.lua, its hyprland.start handlers): the
defaults run with a stand-in `hl` that keeps each handler, then the start handlers are fired
and what they exec is recorded.

- With VECTOR installed (bromigos/vector.lua finds his launcher), login runs one command:
  `bromigos session adopt`, then `<launcher> start`, in that order, quietly. No separate adopt.
- `bromigos.vector_autostart = false`, or VECTOR not installed: `bromigos session adopt` alone,
  as before, and nothing of VECTOR's.
- The command itself, run with stand-ins: adopt runs before start; an older bromigos-vector
  whose launcher has no `start` (it prints its usage and exits 1) leaves nothing on the screen
  or in the output.

    PYTHONPATH=lib python -m unittest discover -s tests
"""
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
DESKTOP = os.path.dirname(HERE)

# a stand-in `hl`: every call accepted; hl.on keeps the handlers, hl.exec_cmd records
DRIVER = r'''
local function stub()
    return setmetatable({}, {
        __index = function() return stub() end,
        __call = function() return stub() end,
    })
end
local handlers, cmds = {}, {}
hl = setmetatable({}, { __index = function(_, k)
    if type(k) == "string" and k:sub(1, 4) == "get_" then return function() return {} end end
    return stub()
end })
hl.get_config = function() return "" end
hl.on = function(event, fn)
    handlers[event] = handlers[event] or {}
    table.insert(handlers[event], fn)
end
hl.exec_cmd = function(cmd) cmds[#cmds + 1] = cmd end
local path = arg[1]
local real_print = print
print = function() end
dofile(path)
cmds = {}                                   -- only what login runs
for _, fn in ipairs(handlers["hyprland.start"] or {}) do fn() end
print = real_print
io.write(table.concat(cmds, "\n"), "\n")
'''

USER = '''bromigos = {%s}
dofile(os.getenv("BROMIGOS_SHARE_DIR") .. "/default/hypr/hyprland.lua")
'''


@unittest.skipUnless(shutil.which("lua"), "needs lua")
class VectorLoginTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="vector-login-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        share = os.path.join(self.tmp, "share", "default")
        os.makedirs(share)
        os.symlink(os.path.join(DESKTOP, "hypr"), os.path.join(share, "hypr"))
        self.driver = os.path.join(self.tmp, "driver.lua")
        with open(self.driver, "w") as f:
            f.write(DRIVER)
        self.holo = os.path.join(self.tmp, "bin", "bromigos-holo")

    def login(self, settings="", holo=None):
        """What login execs, with BROMIGOS_HOLO_BIN = holo (a missing file: not installed)."""
        conf = os.path.join(self.tmp, "hyprland.lua")
        with open(conf, "w") as f:
            f.write(USER % settings)
        env = {"HOME": self.tmp, "PATH": os.environ.get("PATH", "/usr/bin"),
               "XDG_STATE_HOME": os.path.join(self.tmp, "state"),
               "BROMIGOS_SHARE_DIR": os.path.join(self.tmp, "share"),
               "BROMIGOS_HOLO_BIN": holo or os.path.join(self.tmp, "no-such", "bromigos-holo")}
        r = subprocess.run(["lua", self.driver, conf], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return [c for c in r.stdout.splitlines() if c]

    def launcher(self, body):
        os.makedirs(os.path.dirname(self.holo), exist_ok=True)
        with open(self.holo, "w") as f:
            f.write(body)
        os.chmod(self.holo, 0o755)

    def test_installed_starts_him_after_adopt(self):
        self.launcher("#!/bin/sh\nexit 0\n")
        cmds = self.login(holo=self.holo)
        adopt = [c for c in cmds if "bromigos session adopt" in c]
        self.assertEqual(adopt, [f"sh -c 'bromigos session adopt; exec {self.holo} start >/dev/null 2>&1'"])
        self.assertEqual(sum(1 for c in cmds if "bromigos-holo" in c), 1, cmds)
        # the rest of login is still there
        for c in ("bromigos-bar start", "bromigos-live start --login"):
            self.assertIn(c, cmds)

    def test_opt_out(self):
        self.launcher("#!/bin/sh\nexit 0\n")
        cmds = self.login("vector_autostart = false", holo=self.holo)
        self.assertIn("bromigos session adopt", cmds)
        self.assertFalse([c for c in cmds if "bromigos-holo" in c], cmds)
        # anything else in the table leaves him on
        cmds = self.login("vector_autostart = true", holo=self.holo)
        self.assertTrue([c for c in cmds if c.endswith(" start >/dev/null 2>&1'")], cmds)

    def test_not_installed(self):
        cmds = self.login()
        self.assertIn("bromigos session adopt", cmds)
        self.assertFalse([c for c in cmds if "bromigos-holo" in c], cmds)

    def run_login_command(self, holo_body):
        """The command login runs, through sh as Hyprland's exec does, with stand-ins that log."""
        self.launcher(holo_body)
        cmd = next(c for c in self.login(holo=self.holo) if "bromigos session adopt" in c)
        bin_ = os.path.join(self.tmp, "stand-ins")
        os.makedirs(bin_, exist_ok=True)
        log = os.path.join(self.tmp, "order.log")
        with open(os.path.join(bin_, "bromigos"), "w") as f:
            f.write(f'#!/bin/sh\nsleep 0.3\necho "bromigos $*" >> {log}\n')
        os.chmod(os.path.join(bin_, "bromigos"), 0o755)
        env = {"PATH": bin_ + ":/usr/bin:/bin", "HOME": self.tmp, "ORDER_LOG": log}
        r = subprocess.run(["/bin/sh", "-c", cmd], env=env, capture_output=True, text=True, timeout=30)
        try:
            with open(log) as f:
                order = f.read().splitlines()
        except FileNotFoundError:
            order = []
        return r, order

    def test_adopt_then_start(self):
        r, order = self.run_login_command('#!/bin/sh\necho "holo $*" >> "$ORDER_LOG"\necho started\n')
        self.assertEqual(order, ["bromigos session adopt", "holo start"])
        self.assertEqual((r.stdout, r.stderr), ("", ""))

    def test_older_vector_without_start_is_quiet(self):
        # an older launcher: an unknown verb prints its usage and exits 1
        r, order = self.run_login_command('#!/bin/sh\necho "# usage: bromigos-holo vector|ask|…"\n'
                                          'echo "holo $*" >> "$ORDER_LOG"\nexit 1\n')
        self.assertEqual(order, ["bromigos session adopt", "holo start"])
        self.assertEqual((r.stdout, r.stderr), ("", ""))


if __name__ == "__main__":
    unittest.main()
