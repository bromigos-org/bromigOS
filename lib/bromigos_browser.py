"""Open a page in the browser, without the browser's noise in the terminal (package bromigos-core,
/usr/lib/bromigos/lib).

A browser started from a terminal writes to it: Chrome says "Opening in existing browser session."
and its zygote errors, Firefox and xdg-open have their own lines. Every bromigOS command, panel
and app that opens a page goes through here, so none of that reaches the person:

- the opener (xdg-open, else `gio open`) starts detached, in its own session, with stdin, stdout
  and stderr on /dev/null;
- nothing waits for it or the browser;
- the command still says the address itself, in one line, so it can be opened by hand.

    launch(url)            open it quietly; True when an opener started (no graphical session: False)
    open_url(url, say)     launch, then say "Your browser opened: URL" (or "Open this in your browser: URL")
    quiet_env()            the environment for a program that opens the browser itself (`gcloud auth
                           login`): BROWSER is bromigos-open-url, which opens it through here

`bromigos-open-url URL` (bin/) is the same for shell scripts, and the BROWSER that quiet_env names.
"""
import os
import shutil
import subprocess
import sys

OPENED = "Your browser opened: {url}"
NOT_OPENED = "Open this in your browser: {url}"


def script():
    """bin/bromigos-open-url: beside this lib/ in a checkout, /usr/lib/bromigos/bin when installed;
    None when neither is here (the lab console's own copy, without bromigos-core)."""
    here = os.path.dirname(os.path.realpath(__file__))
    for path in (os.path.normpath(os.path.join(here, "..", "bin", "bromigos-open-url")),
                 "/usr/lib/bromigos/bin/bromigos-open-url"):
        if os.access(path, os.X_OK):
            return path
    return None


def graphical(environ=None):
    """A desktop session a browser can open in: a display on Linux, always on macOS."""
    environ = os.environ if environ is None else environ
    return sys.platform == "darwin" or bool(environ.get("WAYLAND_DISPLAY") or environ.get("DISPLAY"))


def opener(which=None):
    """The command that opens a page here, as argv without the page; None when there is none."""
    which = which or shutil.which
    if sys.platform == "darwin":
        found = which("open")
        return [found] if found else None
    found = which("xdg-open")
    if found:
        return [found]
    found = which("gio")
    return [found, "open"] if found else None


def child_env(environ=None):
    """The opener's environment: BROWSER without bromigos-open-url, which would open it here again
    (xdg-open with no desktop it knows runs $BROWSER)."""
    env = dict(os.environ if environ is None else environ)
    keep = [c for c in (env.get("BROWSER") or "").split(os.pathsep)
            if c.strip() and os.path.basename(c.split()[0]) != "bromigos-open-url"]
    if keep:
        env["BROWSER"] = os.pathsep.join(keep)
    else:
        env.pop("BROWSER", None)
    return env


def launch(url, spawn=None, which=None, environ=None, command=None):
    """Start the opener for `url` detached and silent, and don't wait for it. True when it started.
    `command` is a browser the person set (argv without the page) in place of xdg-open."""
    if not url or not graphical(environ):
        return False
    argv = list(command) if command else opener(which)
    if not argv:
        return False
    try:
        (spawn or subprocess.Popen)(argv + [url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
              start_new_session=True, close_fds=True, env=child_env(environ))
    except OSError:
        return False
    return True


def open_url(url, say=print, opened=OPENED, not_opened=NOT_OPENED, **kw):
    """Open `url` quietly and say so in one line with the address; returns whether it opened.
    `opened` and `not_opened` are the line's words, with {url} where the address goes."""
    done = launch(url, **kw)
    if say:
        say((opened if done else not_opened).format(url=url))
    return done


def quiet_env(environ=None):
    """The environment for a program that opens the browser itself through Python's webbrowser
    (gcloud): BROWSER is bromigos-open-url, so the browser's noise stays out of the terminal too.
    Unchanged when bromigos-open-url isn't here."""
    env = dict(os.environ if environ is None else environ)
    ours = script()
    if ours:
        env["BROWSER"] = ours
    return env


def main(argv=None):
    """bromigos-open-url [--say] URL: open it quietly; --say adds the one line with the address."""
    args = list(sys.argv[1:] if argv is None else argv)
    say = "--say" in args
    args = [a for a in args if a != "--say"]
    if len(args) != 1 or args[0] in ("-h", "--help"):
        print("usage: bromigos-open-url [--say] URL", file=sys.stderr)
        return 2
    done = open_url(args[0], say=print if say else None)
    return 0 if done else 1


if __name__ == "__main__":
    sys.exit(main())
