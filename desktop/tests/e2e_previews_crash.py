#!/usr/bin/env python3
"""End to end: the previews keep every piece when the drawing compositor crashes (bromigOS#484).

Where the nested desktop can't be used (no kwin_wayland or Hyprland: a headless Ubuntu, CI),
each preview is composed from pieces, the bar and the terminal drawn in one headless weston
shared by the run. On a headless Ubuntu that weston died during the eighth or ninth theme
of every full run, and every theme after it came out with no bar and no terminal. This runs
tools/theme-switcher/render.sh with the nested desktop turned off, kills that weston as
soon as the third preview is drawn, and checks that every preview still has its bar and its
terminal, and that the switcher is drawn after it.

Nothing reaches the desktop you're on: render.sh draws in throwaway homes and headless
compositors of its own.

Not part of `unittest discover` (it needs weston, kitty and a `bromigos`, and takes a few
minutes). Build `bromigos` first (cargo build -p bromigos in core/, or set $BROMIGOS):

    python3 desktop/tests/e2e_previews_crash.py [--keep]
"""
import glob
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
RENDER = os.path.join(REPO, "tools", "theme-switcher", "render.sh")
KILL_AFTER = 3


def children(pid):
    """Every process under `pid` (start_new_session keeps the parent link)."""
    kids = {}
    for d in glob.glob("/proc/[0-9]*"):
        try:
            with open(os.path.join(d, "stat")) as f:
                ppid = int(f.read().rsplit(")", 1)[1].split()[1])
            kids.setdefault(ppid, []).append(int(os.path.basename(d)))
        except (OSError, ValueError, IndexError):
            pass
    found, todo = [], [pid]
    while todo:
        p = todo.pop()
        for c in kids.get(p, []):
            found.append(c)
            todo.append(c)
    return found


def previews_weston(pid):
    """The previews' shared weston under `pid` (socket wl-0; the switcher's own is wl-render)."""
    for c in children(pid):
        try:
            with open(f"/proc/{c}/cmdline", "rb") as f:
                argv = f.read().split(b"\0")
        except OSError:
            continue
        if argv and os.path.basename(argv[0]) == b"weston" and b"--socket=wl-0" in argv:
            return c
    return None


def main():
    keep = "--keep" in sys.argv
    for t in ("weston", "kitty"):
        if not shutil.which(t):
            sys.exit(f"needs {t}")
    out = tempfile.mkdtemp(prefix="bromigos-previews-crash.")
    env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY")}
    env["BROMIGOS_PREVIEWS_NESTED"] = "0"
    proc = subprocess.Popen([RENDER, out, "--size", "1366x768"], env=env, stdin=subprocess.DEVNULL)
    killed, fails = None, []
    try:
        while proc.poll() is None:
            drawn = glob.glob(os.path.join(out, "previews", "*.jpg"))
            if killed is None and len(drawn) >= KILL_AFTER:
                w = previews_weston(proc.pid)
                if w:
                    os.kill(w, signal.SIGKILL)
                    killed = (w, len(drawn))
                    print(f"e2e: killed the previews' weston (pid {w}) after {len(drawn)} previews", flush=True)
            time.sleep(0.2)
        rc = proc.returncode
        if killed is None:
            fails.append("the previews' weston was never found to kill")
        metas = sorted(glob.glob(os.path.join(out, "previews", "*.json")))
        if len(metas) <= KILL_AFTER:
            fails.append(f"only {len(metas)} previews: none drawn after the crash")
        for m in metas:
            with open(m) as f:
                meta = json.load(f)
            missing = [p for p in ("background", "bar", "terminal") if p not in meta.get("pieces", [])]
            line = f"{meta['name']:<14} {meta.get('desktop')}  {', '.join(meta.get('pieces', []))}"
            print(("MISSING " + ", ".join(missing) + ": " if missing else "ok ") + line)
            if meta.get("desktop") != "composed":
                fails.append(f"{meta['name']}: drawn {meta.get('desktop')}, not composed")
            if missing:
                fails.append(f"{meta['name']}: no {', '.join(missing)}")
        if not os.path.exists(os.path.join(out, "switcher-1366x768.png")):
            fails.append("no switcher picture")
        # render.sh's exit status also counts check.py's colour rule, which wick-mire and mire
        # (one palette) can miss when drawn from pieces: reported, not this test's failure
        print(f"render.sh exited {rc}")
        for f in fails:
            print("FAIL", f)
        print(f"e2e_previews_crash: {'FAILED' if fails else 'passed'} ({len(metas)} previews, weston killed "
              f"after {killed[1] if killed else '-'}); pictures in {out}" if keep or fails else
              f"e2e_previews_crash: passed ({len(metas)} previews, weston killed after {killed[1]})")
        return 1 if fails else 0
    finally:
        if proc.poll() is None:
            proc.terminate()
        if not keep and not fails:
            shutil.rmtree(out, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
