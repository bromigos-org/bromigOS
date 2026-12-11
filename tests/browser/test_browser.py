"""lib/bromigos_browser.py: a page opens in the browser and nothing the opener or the browser
prints reaches the command's terminal.

A stand-in xdg-open does what Chrome does when it's started from a terminal: it writes to stdout
and stderr, then goes on running and writes more. The caller runs in its own process with its
stdout and stderr on pipes, so anything the opener inherited would show up there, and the pipes
wouldn't close until the opener ended."""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LIB = ROOT / "lib"
sys.path.insert(0, str(LIB))

import bromigos_browser as B  # noqa: E402

URL = "https://accounts.example.com/o/oauth2/auth?client_id=example&state=abc"
LINGER = 3        # seconds the stand-in browser keeps running after its first lines

FAKE = f"""#!/bin/sh
# a stand-in xdg-open: Chrome's noise on both streams, then it keeps running and says more
echo "Opening in existing browser session."
echo "[1:1:0100/000000.400314:ERROR:content/zygote/zygote_main_linux.cc:197] Failed sending zygote boot message: Broken pipe (32)" >&2
printf '%s' "$1" > "$MARK.url"
printf '%s' "$BROWSER" > "$MARK.browser"
echo $$ > "$MARK.pid"
"{sys.executable}" -c 'import os, sys; print(os.getsid(int(sys.argv[1])))' $$ > "$MARK.sid"
sleep {LINGER}
echo "late noise on stdout"
echo "late noise on stderr" >&2
touch "$MARK.done"
"""


class QuietOpen(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="bromigos-browser-test-"))
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        fake = bin_dir / "xdg-open"
        fake.write_text(FAKE)
        fake.chmod(0o755)
        self.mark = str(self.tmp / "opener")
        self.env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '/usr/bin')}",
                    "MARK": self.mark, "WAYLAND_DISPLAY": "wayland-test", "PYTHONPATH": str(LIB)}
        self.env.pop("BROWSER", None)

    def tearDown(self):
        # let a stand-in that started finish before its folder goes
        if Path(self.mark + ".pid").exists():
            self.wait_for(".done")
        subprocess.run(["rm", "-rf", str(self.tmp)], check=False)

    def wait_for(self, suffix, seconds=LINGER + 10):
        path = Path(self.mark + suffix)
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if path.exists() and path.stat().st_size >= 0:
                return path
            time.sleep(0.05)
        self.fail(f"the stand-in opener never wrote {path.name}")

    def caller(self, code, env=None):
        """Run `code` in a caller with its stdout and stderr on pipes; (stdout, stderr, seconds)."""
        start = time.monotonic()
        done = subprocess.run([sys.executable, "-c", code], env=env or self.env, capture_output=True, text=True,
                              timeout=LINGER + 20, cwd=self.tmp)
        return done.stdout, done.stderr, time.monotonic() - start, done.returncode

    def test_nothing_from_the_opener_reaches_the_callers_stdout_or_stderr(self):
        out, err, seconds, code = self.caller(f"import bromigos_browser as B; B.open_url({URL!r})")
        self.assertEqual(code, 0, err)
        self.assertEqual(out, f"Your browser opened: {URL}\n", "only our own line, with the address")
        self.assertEqual(err, "")
        self.assertLess(seconds, LINGER, "the caller's pipes closed while the browser still ran: not waited on")
        self.assertFalse(Path(self.mark + ".done").exists(), "the caller ended before the stand-in browser")
        self.assertEqual(self.wait_for(".url").read_text(), URL, "the opener was started with the page")
        self.wait_for(".done")
        pid = int(Path(self.mark + ".pid").read_text())
        self.assertEqual(int(Path(self.mark + ".sid").read_text()), pid, "the opener leads its own session")

    def test_a_program_that_opens_the_browser_itself_is_quiet_too(self):
        # gcloud auth login: Python's webbrowser runs $BROWSER, which quiet_env makes bromigos-open-url
        env = B.quiet_env(self.env)
        self.assertEqual(env["BROWSER"], str(ROOT / "bin" / "bromigos-open-url"))
        out, err, seconds, code = self.caller(f"import webbrowser; print(webbrowser.open({URL!r}))", env=env)
        self.assertEqual((code, out, err), (0, "True\n", ""))
        self.assertLess(seconds, LINGER)
        self.assertEqual(self.wait_for(".url").read_text(), URL)
        self.assertEqual(self.wait_for(".browser").read_text(), "", "the opener isn't sent back to bromigos-open-url")

    def test_the_command_says_its_line_with_say(self):
        out, err, seconds, code = self.caller(
            f"import subprocess, sys; sys.exit(subprocess.call([{str(ROOT / 'bin' / 'bromigos-open-url')!r}, '--say', {URL!r}]))")
        self.assertEqual((code, out, err), (0, f"Your browser opened: {URL}\n", ""))
        self.assertLess(seconds, LINGER)
        self.assertEqual(self.wait_for(".url").read_text(), URL)

    def test_no_graphical_session_opens_nothing_and_says_where_to_go(self):
        env = {k: v for k, v in self.env.items() if k not in ("WAYLAND_DISPLAY", "DISPLAY")}
        out, err, _seconds, code = self.caller(f"import bromigos_browser as B; B.open_url({URL!r})", env=env)
        self.assertEqual((code, out, err), (0, f"Open this in your browser: {URL}\n", ""))
        time.sleep(0.3)
        self.assertFalse(Path(self.mark + ".pid").exists(), "no opener without a display")


class Pieces(unittest.TestCase):
    def test_launch_starts_the_opener_detached_on_dev_null(self):
        started = []
        ok = B.launch(URL, spawn=lambda argv, **kw: started.append((argv, kw)), which=lambda n: f"/usr/bin/{n}",
                      environ={"DISPLAY": ":0", "BROWSER": str(ROOT / "bin" / "bromigos-open-url")})
        self.assertTrue(ok)
        (argv, kw), = started
        self.assertEqual(argv, ["/usr/bin/xdg-open", URL])
        self.assertEqual((kw["stdin"], kw["stdout"], kw["stderr"], kw["start_new_session"]),
                         (subprocess.DEVNULL,) * 3 + (True,))
        self.assertNotIn("BROWSER", kw["env"], "xdg-open never runs bromigos-open-url again")

    def test_a_browser_the_person_set_is_kept(self):
        started = []
        B.launch(URL, spawn=lambda argv, **kw: started.append(argv), environ={"DISPLAY": ":0"},
                 command=["firefox", "--new-tab"])
        self.assertEqual(started, [["firefox", "--new-tab", URL]])

    def test_no_opener_is_false(self):
        self.assertFalse(B.launch(URL, which=lambda n: None, environ={"DISPLAY": ":0"}))
        self.assertFalse(B.launch("", environ={"DISPLAY": ":0"}))


if __name__ == "__main__":
    unittest.main()
