"""`bromigos connect site`: a website's sign-in of the company's agents' account, handed to the lab.

Some of the agents' work needs a website as a signed-in user. The account is one made for the
agents, never a person's. Somebody signs it in once, by hand, here:

  * a browser opens on a profile made for this one run, empty, in a folder of its own that only
    this user can read (in memory, under $XDG_RUNTIME_DIR, when there is one). The person's own
    browser, its profile and its cookies are never opened or read;
  * the cookies are asked of that browser over a pipe only this program holds
    (`--remote-debugging-pipe`: no port, so no other program can ask), and everything that is not
    the site's own is dropped at once;
  * the browser is closed and the folder deleted before this returns, also after an error,
    Ctrl-C, or the terminal closing. A run that was killed outright is swept by the next one.

A cookie is never printed, written to a file here, or put in an argument. Standard library only;
the browser is run as a program (Chromium, or another built on it).
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import re
import select
import shutil
import signal
import stat
import tempfile
import time

BROWSERS = ("chromium", "chromium-browser", "google-chrome-stable", "google-chrome", "brave", "brave-browser",
            "vivaldi-stable", "microsoft-edge-stable")
SITE = re.compile(r"[a-z][a-z0-9-]{0,30}")
HOST = re.compile(r"(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}")
ACCOUNT = re.compile(r"[a-z0-9._%+-]{1,64}@[a-z0-9.-]{1,190}\.[a-z]{2,63}")
# What a Cookie header can carry, as the lab takes it.
_NAME = re.compile(r"[A-Za-z0-9!#$%&'*+.^_`|~-]{1,128}")
_VALUE = re.compile(r"[\x21\x23-\x2b\x2d-\x3a\x3c-\x5b\x5d-\x7e]{0,4096}")
_PATH = re.compile(r"/[!-~]{0,255}")
PREFIX = "bromigos-site-"
ANSWER_S, CLOSE_S = 20, 8
MAX_ANSWER = 16 << 20


class Problem(Exception):
    def __init__(self, words: str, code: int = 3):
        super().__init__(words)
        self.words, self.code = words, code


def find_browser(which=None):
    which = which or shutil.which
    return next((path for path in map(which, BROWSERS) if path), None)


# ------------------------------------------------------------------ the profile

def _base():
    """This user's own folder in memory, else the temporary folder."""
    run = os.environ.get("XDG_RUNTIME_DIR") or ""
    try:
        st = os.stat(run)
        if stat.S_ISDIR(st.st_mode) and st.st_uid == os.getuid() and not st.st_mode & 0o077:
            return run
    except OSError:
        pass
    return tempfile.gettempdir()


def _running(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        pass
    return True


def sweep(base=None):
    """Delete the profiles of runs that were killed before they could: this user's folders of this
    program's name, whose program is gone."""
    base = base or _base()
    for name in os.listdir(base):
        found = re.fullmatch(re.escape(PREFIX) + r"([0-9]{1,10})-[A-Za-z0-9_]+", name)
        path = os.path.join(base, name)
        if found and not _running(int(found.group(1))) and not os.path.islink(path) and os.lstat(path).st_uid == os.getuid():
            shutil.rmtree(path, ignore_errors=True)


def _delete(folder):
    for _ in range(20):                # a browser's last child may still be writing
        shutil.rmtree(folder, ignore_errors=True)
        if not os.path.lexists(folder):
            return
        time.sleep(0.1)
    raise Problem(f"the browser's temporary profile could not be deleted: it holds the sign-in. Delete it yourself: {folder}")


@contextlib.contextmanager
def _ends_cleanly():
    """The terminal closing, or being told to stop, ends the run through its clean-up like Ctrl-C."""
    def stop(number, _frame):
        raise SystemExit(128 + number)
    kept = {}
    try:
        for number in (signal.SIGTERM, signal.SIGHUP):
            kept[number] = signal.signal(number, stop)
    except ValueError:                 # not the main thread: the caller's signals
        pass
    try:
        yield
    finally:
        for number, before in kept.items():
            signal.signal(number, before)


@contextlib.contextmanager
def _undisturbed():
    """A second Ctrl-C doesn't stop the clean-up."""
    kept = {}
    try:
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            kept[number] = signal.signal(number, signal.SIG_IGN)
    except ValueError:
        pass
    try:
        yield
    finally:
        for number, before in kept.items():
            signal.signal(number, before)


# ------------------------------------------------------------------ the browser

class Browser:
    """One browser on one profile folder, talked to over its own pipe."""

    def __init__(self, program, folder, url, more=()):
        for name in ("profile", "t"):
            os.mkdir(os.path.join(folder, name), 0o700)
        argv = [program, f"--user-data-dir={folder}/profile", "--remote-debugging-pipe", "--no-first-run", "--no-default-browser-check",
                "--disable-sync", "--disable-extensions", "--disable-background-mode", "--disable-breakpad", "--password-store=basic", "--new-window",
                *more, url]
        theirs_in, self._out = os.pipe()
        self._in, theirs_out = os.pipe()
        # The browser reads its commands on 3 and answers on 4: first off those numbers, then onto them.
        high = [fcntl.fcntl(fd, fcntl.F_DUPFD_CLOEXEC, 10) for fd in (theirs_in, theirs_out)]
        null = os.devnull
        try:
            self.pid = os.posix_spawn(program, argv, dict(os.environ, TMPDIR=f"{folder}/t"), setpgroup=0, file_actions=[
                (os.POSIX_SPAWN_OPEN, 0, null, os.O_RDONLY, 0), (os.POSIX_SPAWN_OPEN, 1, null, os.O_WRONLY, 0),
                (os.POSIX_SPAWN_OPEN, 2, null, os.O_WRONLY, 0), (os.POSIX_SPAWN_DUP2, high[0], 3), (os.POSIX_SPAWN_DUP2, high[1], 4)])
        except OSError as e:
            self.pid = None
            raise Problem(f"the browser didn't start ({e.strerror})") from None
        finally:
            for fd in (theirs_in, theirs_out, *high):
                os.close(fd)
        self._held, self._id = b"", 0

    def call(self, method, seconds=ANSWER_S):
        """One command's result."""
        self._id += 1
        gone = Problem("the browser was closed before its sign-in could be read. Run this again, and leave its window open until it is asked for.")
        try:
            os.write(self._out, json.dumps({"id": self._id, "method": method}).encode() + b"\0")
        except OSError:
            raise gone from None
        until = time.monotonic() + seconds
        while True:
            while b"\0" in self._held:
                raw, self._held = self._held.split(b"\0", 1)
                try:
                    said = json.loads(raw)
                except ValueError:
                    continue
                if isinstance(said, dict) and said.get("id") == self._id:
                    if not isinstance(said.get("result"), dict):
                        raise Problem("the browser wouldn't say what the site left in it")
                    return said["result"]
            left = until - time.monotonic()
            if left <= 0 or not select.select([self._in], [], [], left)[0]:
                raise Problem("the browser didn't answer")
            data = os.read(self._in, 1 << 16)
            if not data:
                raise gone
            self._held += data
            if len(self._held) > MAX_ANSWER:
                raise Problem("the browser's answer was too long")

    def _ended(self, seconds):
        until = time.monotonic() + seconds
        while self.pid is not None:
            try:
                if os.waitpid(self.pid, os.WNOHANG)[0]:
                    return True
            except ChildProcessError:
                return True
            if time.monotonic() > until:
                return False
            time.sleep(0.05)
        return True

    def close(self):
        """Ask it to close, then make it: the whole group it started."""
        if self.pid is not None:
            with contextlib.suppress(Problem, OSError):
                self.call("Browser.close", CLOSE_S)
            ended = self._ended(CLOSE_S)
            for number in (signal.SIGTERM, signal.SIGKILL):
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.killpg(self.pid, number)
                ended = ended or self._ended(2)
            self.pid = None
        for fd in (self._in, self._out):
            with contextlib.suppress(OSError):
                os.close(fd)


def signed_in(program, url, hosts, wait, now=time.time, more=()):
    """(the site's cookies, how many others were left behind, how many the lab couldn't send): open
    `url` in a fresh browser, `wait()` for the person, read, close, delete."""
    with _ends_cleanly():
        sweep()
        folder = tempfile.mkdtemp(prefix=f"{PREFIX}{os.getpid()}-", dir=_base())
        browser = None
        try:
            browser = Browser(program, folder, url, more)
            wait()
            return own_cookies(browser.call("Storage.getCookies").get("cookies"), hosts, now())
        finally:
            with _undisturbed():
                try:
                    if browser is not None:
                        browser.close()
                finally:
                    _delete(folder)


# ------------------------------------------------------------------ the cookies

def covers(domain, host):
    """Whether a browser sends a cookie of `domain` to `host`: with a leading dot to the hosts below
    it too, without one to that host alone."""
    return host == domain[1:] or host.endswith(domain) if domain.startswith(".") else host == domain


def _other_sites_frame(cookie, hosts):
    """A cookie kept apart for pages of another site that show this one in a frame."""
    key = cookie.get("partitionKey")
    if not key:
        return False
    top = (key.get("topLevelSite") if isinstance(key, dict) else key) or ""
    site = str(top).split("://", 1)[-1].split(":", 1)[0]
    return not site or not any(covers("." + site, host) for host in hosts)


def own_cookies(found, hosts, now):
    kept, others, unfit = [], 0, 0
    for c in found if isinstance(found, list) else []:
        domain = str(c.get("domain") or "").lower()
        if not any(covers(domain, host) for host in hosts) or _other_sites_frame(c, hosts):
            others += 1
            continue
        expires = c.get("expires", -1)
        expires = int(expires) if isinstance(expires, (int, float)) and expires > 0 else -1
        if 0 < expires <= now:
            continue
        name, value, path = c.get("name"), c.get("value"), c.get("path") or "/"
        if not (isinstance(name, str) and _NAME.fullmatch(name) and isinstance(value, str) and _VALUE.fullmatch(value) and _PATH.fullmatch(path)):
            unfit += 1
            continue
        kept.append({"name": name, "value": value, "domain": domain, "path": path, "expires": expires})
    return kept, others, unfit


def lasts(cookies):
    """How long the sign-in should last, as far as its cookies say."""
    def day(t):
        return time.strftime("%-d %B %Y", time.localtime(t))
    dated = sorted(c["expires"] for c in cookies if c["expires"] > 0)
    if not dated:
        return "How long it should last: the cookies don't say. The site decides when to ask again."
    undated = len(cookies) - len(dated)
    words = (f"its cookies end on {day(dated[0])}" if day(dated[0]) == day(dated[-1])
             else f"the first of its cookies ends on {day(dated[0])}, the last on {day(dated[-1])}")
    return (f"How long it should last: {words}" + (f", and {undated} {'has' if undated == 1 else 'have'} no date" if undated else "")
            + ". The site can end the sign-in sooner.")
