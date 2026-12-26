#!/usr/bin/env python3
"""End to end: tools/theme-switcher/render.sh finishes on a bare machine (bromigOS#771).

A clean checkout (`git archive` of this commit: no build, no installed /usr/share/bromigos
used, no BROMIGOS_SHARE_DIR), the `bromigos` built from it, and
`render.sh OUTDIR --size 1366x768`: every preview, then the switcher. It must end within
10 minutes and write OUTDIR/switcher-1366x768.png, a PNG of 1366x768. Every preview must
have its bar and its terminal; one without says which and why (its notes).

On a fresh Ubuntu 24.04 the render stopped at once without an installed share folder
("bromigos theme: unknown theme: wick (themes: )", no picture); the switcher step was also
seen to hang until the run's timeout; and every preview came out without a bar where
PyGObject's cairo support was missing (Ubuntu: python3-gi-cairo).

Nothing reaches the desktop you're on: render.sh draws in throwaway homes and headless
compositors of its own.

Not part of `unittest discover` (it needs weston, kitty, GTK 3 and 4 for Python, Pillow,
psutil and a built `bromigos`, and takes a few minutes). Build `bromigos` first (cargo
build -p bromigos in core/, or set $BROMIGOS):

    python3 desktop/tests/e2e_switcher_render.py [--keep]

Exit 0 when it passes; one line per check.
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
LIMIT = 600                     # the issue's 10 minutes
SIZE = (1366, 768)


def main():
    keep = "--keep" in sys.argv[1:]
    bro = os.environ.get("BROMIGOS") or os.path.join(REPO, "core", "target", "debug", "bromigos")
    if not os.access(bro, os.X_OK):
        print(f"e2e_switcher_render: no {bro} (cargo build -p bromigos in core/, or set $BROMIGOS)", file=sys.stderr)
        return 2
    from PIL import Image
    tmp = tempfile.mkdtemp(prefix="e2e-switcher-render.")
    fails = []

    def check(ok, what):
        print(f"{'PASS' if ok else 'FAIL'}  {what}", flush=True)
        if not ok:
            fails.append(what)

    try:
        co = os.path.join(tmp, "checkout")
        os.makedirs(co)
        arch = subprocess.run(["git", "-C", REPO, "archive", "--format=tar", "HEAD"], capture_output=True, check=True)
        subprocess.run(["tar", "-x", "-C", co], input=arch.stdout, check=True)
        out = os.path.join(tmp, "out")
        env = dict(os.environ, BROMIGOS=os.path.abspath(bro))
        for k in ("BROMIGOS_SHARE_DIR", "BROMIGOS_SRC", "DISPLAY", "WAYLAND_DISPLAY"):
            env.pop(k, None)
        print(f"a clean checkout of {REPO} at HEAD in {co}; /usr/share/bromigos "
              f"{'exists here (render.sh must not need it)' if os.path.exists('/usr/share/bromigos') else 'is not here'}",
              flush=True)
        start = time.monotonic()
        try:
            r = subprocess.run(["bash", os.path.join(co, "tools", "theme-switcher", "render.sh"), out,
                                "--size", f"{SIZE[0]}x{SIZE[1]}"], env=env, capture_output=True, text=True,
                               timeout=LIMIT, stdin=subprocess.DEVNULL)
            took, timed_out = time.monotonic() - start, False
        except subprocess.TimeoutExpired as e:
            took, timed_out = time.monotonic() - start, True
            r = subprocess.CompletedProcess(e.cmd, None, e.stdout or "", e.stderr or "")
            r.stdout = r.stdout.decode() if isinstance(r.stdout, bytes) else r.stdout
            r.stderr = r.stderr.decode() if isinstance(r.stderr, bytes) else r.stderr
        with open(os.path.join(tmp, "render.out"), "w") as f:
            f.write(r.stdout + "\n--- stderr\n" + r.stderr)
        check(not timed_out, f"render.sh ended within {LIMIT} s ({took:.0f} s, exit {r.returncode})")
        png = os.path.join(out, f"switcher-{SIZE[0]}x{SIZE[1]}.png")
        if not os.path.exists(png):
            check(False, f"{png} written")
            print("\n".join((r.stdout + r.stderr).strip().splitlines()[-8:]))
        else:
            with Image.open(png) as im:
                im.verify()                         # a whole PNG, not a truncated one
            with Image.open(png) as im:
                check(im.format == "PNG" and im.size == SIZE,
                      f"switcher-{SIZE[0]}x{SIZE[1]}.png: a {im.format} of {im.size[0]}x{im.size[1]}")
        metas = sorted(glob.glob(os.path.join(out, "previews", "*-" + "[0-9a-f]" * 12 + ".json")))
        check(bool(metas), f"previews drawn ({len(metas)})")
        for m in metas:
            with open(m) as f:
                meta = json.load(f)
            missing = {"bar", "terminal"} - set(meta.get("pieces", []))
            check(not missing, f"{meta.get('name')}: its bar and terminal" +
                  (f" (missing {', '.join(sorted(missing))}: {'; '.join(meta.get('notes', []))})" if missing else ""))
    finally:
        if keep:
            print(f"kept {tmp}")
        else:
            shutil.rmtree(tmp, ignore_errors=True)
    print(f"{len(fails)} failed" if fails else "all passed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
