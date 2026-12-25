"""Starting ghost from the desktop: the app entry, the menu's line and the key, all through
bromigos-ghost-start. rofi, the terminal and ghost are stand-ins; no ghost, model or account
is used, and nothing reaches a desktop."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
DESKTOP = os.path.dirname(HERE)
REPO = os.path.dirname(DESKTOP)
START = os.path.join(DESKTOP, "bin", "bromigos-ghost-start")
MENU = os.path.join(DESKTOP, "bin", "bromigos-menu")
ENTRY = os.path.join(DESKTOP, "applications", "org.bromigos.Ghost.desktop")

# the CLI as far as this reaches it: `terminal` is the real one, `code` runs ghost or says it's missing
BROMIGOS = """#!/bin/sh
case "$1" in
  terminal) shift; exec "$REPO/bin/bromigos-terminal" "$@" ;;
  code) command -v ghost >/dev/null && exec ghost; echo "ghost, the coding agent, isn't installed. sudo pacman -S bromigos-ghost"; exit 127 ;;
  commands) echo '{"commands": [], "builtins": []}' ;;
  *) exit 0 ;;
esac
"""
# a terminal: runs what follows -e with the output kept, in the folder it was started in
TERM = """#!/bin/sh
printf '%s\\n' "$*" > "$OUT/terminal"
pwd > "$OUT/folder"
while [ $# -gt 0 ] && [ "$1" != -e ]; do shift; done
shift
"$@" > "$OUT/screen" 2>&1
echo closed > "$OUT/closed"
"""
ROFI = """#!/bin/sh
cat > "$OUT/rows"
printf '%s\\n' "$*" > "$OUT/rofi"
[ -s "$OUT/answer" ] || exit 1
cat "$OUT/answer"
"""


def until(check, seconds=8):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(.02)
    return False


class Box(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bgs-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.bin, self.home, self.out = (os.path.join(self.tmp, d) for d in ("bin", "home", "out"))
        for d in (self.bin, self.home, self.out, os.path.join(self.tmp, "run"), os.path.join(self.tmp, "share")):
            os.makedirs(d)
        # only what the scripts need from the system, so this computer's own ghost isn't found
        for tool in ("sh", "bash", "env", "cat", "pwd", "true"):
            os.symlink(shutil.which(tool), os.path.join(self.bin, tool))
        os.symlink(sys.executable, os.path.join(self.bin, "python3"))
        os.symlink(START, os.path.join(self.bin, "bromigos-ghost-start"))      # as installed: only ghost can be missing
        self.write("bromigos", BROMIGOS)
        self.write("kitty", TERM)
        self.write("rofi", ROFI)
        self.write("notify-send", '#!/bin/sh\nprintf "%s\\n" "$*" > "$OUT/notice"\n')
        # the shell the terminal falls back to: says it's there, and in which folder
        self.write("myshell", '#!/bin/sh\necho "shell in $(pwd)"\n')
        self.env = {"PATH": self.bin, "HOME": self.home, "OUT": self.out, "REPO": REPO, "TERMINAL": "kitty",
                    "SHELL": os.path.join(self.bin, "myshell"), "XDG_RUNTIME_DIR": os.path.join(self.tmp, "run"),
                    "XDG_DATA_DIRS": os.path.join(self.tmp, "share"), "LANG": "C.UTF-8",
                    "XDG_DATA_HOME": os.path.join(self.tmp, "share"), "DBUS_SESSION_BUS_ADDRESS": "disabled:",
                    "BROMIGOS_GHOST_HARNESS": os.path.join(self.tmp, "no-harness"),
                    "PYTHONPATH": os.pathsep.join([os.path.join(DESKTOP, "lib"), os.path.join(REPO, "lib")])}

    def write(self, name, text):
        p = os.path.join(self.bin, name)
        with open(p, "w") as f:
            f.write(text)
        os.chmod(p, 0o755)

    def ghost(self, says="ghost is here", code=0):
        self.write("ghost", f'#!/bin/sh\necho "{says}"\npwd\nexit {code}\n')

    def project(self, name, age):
        d = os.path.join(self.home, "Repos", name)
        os.makedirs(os.path.join(d, ".git"))
        p = os.path.join(d, ".git", "HEAD")
        open(p, "w").close()
        os.utime(p, (time.time() - age,) * 2)
        return d

    def run_it(self, *args):
        return subprocess.run([sys.executable, START, *args], env=self.env, capture_output=True, text=True, timeout=30)

    def got(self, name):
        try:
            with open(os.path.join(self.out, name)) as f:
                return f.read()
        except OSError:
            return ""

    def ended(self):
        self.assertTrue(until(lambda: self.got("closed")), "the terminal never ran: " + self.got("terminal"))

    def answer(self, text):
        with open(os.path.join(self.out, "answer"), "w") as f:
            f.write(text + "\n")

    def rows(self):
        return [l.split("\0")[0] for l in self.got("rows").splitlines()]


class Start(Box):
    def test_the_chosen_project_is_where_ghost_starts(self):
        self.ghost()
        self.project("old-chart", 9 * 86400)
        new = self.project("tide-tables", 7200)
        self.run_it()                                             # Esc: nothing starts
        rows = self.rows()
        self.assertEqual([r.split("  ")[0] for r in rows], ["tide-tables", "old-chart", "Home folder"])
        self.assertIn("~/Repos/tide-tables · 2 hours ago", rows[0])
        self.assertFalse(self.got("terminal"))
        self.answer(rows[0])
        self.assertEqual(self.run_it().returncode, 0)
        self.ended()
        self.assertEqual(self.got("folder").strip(), new)
        self.assertEqual(self.got("screen").splitlines(), ["ghost is here", new])
        self.assertIn("--title ghost · ~/Repos/tide-tables", self.got("terminal"))
        self.assertTrue(self.got("terminal").rstrip().endswith("bromigos code"))

    def test_with_no_projects_the_home_folder_is_offered_and_a_path_can_be_typed(self):
        self.ghost()
        self.run_it()
        self.assertEqual(len(self.rows()), 1)
        self.assertTrue(self.rows()[0].startswith("Home folder"))
        self.assertNotIn("-no-custom", self.got("rofi"))
        there = os.path.join(self.home, "a & b")
        os.makedirs(there)
        for typed in ("~/a & b", "a & b", there):
            self.answer(typed)
            self.run_it()
            self.ended()
            self.assertEqual(self.got("folder").strip(), there, typed)
            os.unlink(os.path.join(self.out, "closed"))

    def test_a_folder_that_isnt_there_is_said_and_nothing_starts(self):
        self.ghost()
        self.answer("~/nowhere")
        self.assertEqual(self.run_it().returncode, 1)
        self.assertTrue(until(lambda: "no folder ~/nowhere" in self.got("notice")), self.got("notice"))
        self.assertFalse(self.got("terminal"))

    def test_a_ghost_with_no_model_leaves_its_message_and_your_shell(self):
        self.ghost("no model is connected. Connect one: ghost setup accounts", 1)
        self.run_it("--home")
        self.ended()
        said = self.got("screen").splitlines()
        self.assertIn("ghost setup accounts", said[0])
        self.assertTrue(any("bromigos code ended (1)" in l for l in said), said)
        self.assertEqual(said[-1], f"shell in {self.home}")

    def test_quitting_ghost_closes_the_terminal(self):
        for code in (0, 130):
            self.ghost("bye", code)
            self.run_it("--home")
            self.ended()
            self.assertNotIn("shell in", self.got("screen"))
            os.unlink(os.path.join(self.out, "closed"))

    def test_without_ghost_no_folder_is_asked_and_the_terminal_says_how_to_get_it(self):
        self.answer("anything")
        self.run_it()
        self.ended()
        self.assertFalse(self.got("rofi"))
        self.assertIn("sudo pacman -S bromigos-ghost", self.got("screen"))
        self.assertIn("shell in", self.got("screen"))

    def test_a_word_it_doesnt_know_starts_nothing(self):
        self.assertEqual(self.run_it("--there").returncode, 2)
        self.assertFalse(self.got("terminal"))


class MenuLine(Box):
    def line(self):
        apps = os.path.join(self.tmp, "share", "applications")
        os.makedirs(apps, exist_ok=True)
        shutil.copy(ENTRY, apps)
        r = subprocess.run([sys.executable, MENU, "--json"], env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        launch = json.loads(r.stdout)["launch"]
        self.assertEqual([i["id"] for i in launch], ["launch/ghost"], "one line, the entry not listed beside it")
        self.assertEqual((launch[0]["label"], launch[0]["icon"]), ("Start ghost", "bromigos-ghost"))
        self.assertEqual(launch[0]["action"], ["run", ["bromigos-ghost-start"]])
        self.assertLess(len(launch[0]["hint"]), 47, "longer is cut off in the menu")
        return launch[0]["hint"]

    def test_with_ghost_it_says_what_it_does(self):
        self.ghost()
        self.assertIn("the coding agent, in a folder", self.line())

    def test_without_ghost_it_says_how_to_get_it(self):
        self.assertIn("not installed: sudo pacman -S bromigos-ghost", self.line())


class Entry(Box):
    def listed(self):
        """What a launcher lists, read as rofi's drun reads it (GIO, TryExec honoured)."""
        apps = os.path.join(self.tmp, "share", "applications")
        os.makedirs(apps, exist_ok=True)
        shutil.copy(ENTRY, apps)
        code = "from gi.repository import Gio\nprint([a.get_name() for a in Gio.AppInfo.get_all() if a.should_show()])"
        return subprocess.run([sys.executable, "-c", code], env=self.env, capture_output=True, text=True,
                              timeout=30, check=True).stdout.strip()

    def test_listed_only_while_ghost_is_installed(self):
        self.assertEqual(self.listed(), "[]")
        self.ghost()
        self.assertEqual(self.listed(), "['ghost']")

    def test_it_starts_ghost_in_the_home_folder(self):
        with open(ENTRY) as f:
            self.assertIn("\nExec=bromigos-ghost-start --home\n", f.read())
        self.ghost()
        self.run_it("--home")
        self.ended()
        self.assertFalse(self.got("rofi"))
        self.assertEqual(self.got("screen").splitlines(), ["ghost is here", self.home])


if __name__ == "__main__":
    unittest.main()
