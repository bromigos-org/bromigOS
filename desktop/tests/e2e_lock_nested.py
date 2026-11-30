#!/usr/bin/env python3
"""End to end: a world's own lock screen, drawn by the real gtklock in a nested desktop.

The nested Hyprland is e2e_keys_nested.py's (kwin_wayland --virtual hosting it, with its own
runtime directory, HOME and D-Bus, and no seat: nothing reaches the session it's run from,
and the session it's run from is never locked). In it, this checkout's theme is rendered
with `bromigos theme set THEME --no-reload` (no hooks run), the lock screen's files are made
from desktop/gtklock/*.in as the migration makes them, and gtklock runs on them in preview
mode. grim takes the nested screen. gtklock is then ended inside the nest.

It checks, for Rime and Sunder (worlds with [lock] over in theme.toml and a lock plate):

  - the lock screen is up, on the world's own plate (not the darkened painting);
  - its overlay (Rime's frost, Sunder's sand) comes over the burn-in: a share of the emblem is
    clearly brighter once the overlay's fade is done than a moment after the lock;

and for the Wick (no [lock]):

  - the lock screen is the same as before: nothing is drawn where the overlay sits;

and Rime again on an ultrawide screen (3440x1440):

  - the plate fills it cropped, not stretched (gtklock's own CSS stretches its background:
    desktop/gtklock/style.css sets cover).

Not part of `unittest discover` (it needs kwin_wayland, Hyprland, gtklock, grim and a GPU):

    python3 desktop/tests/e2e_lock_nested.py [--keep] [--shots DIR] [--bromigos PATH]
"""
import argparse
import os
import shutil
import signal
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from e2e_keys_nested import REPO, Nest, Run, wait_for  # noqa: E402

DESKTOP = os.path.join(REPO, "desktop")


def grab(n, name):
    path = os.path.join(n.tmp, name + ".png")
    subprocess.run(["grim", path], env=n.env, capture_output=True, timeout=20)
    from PIL import Image
    im = Image.open(path).convert("RGB")
    if n.shots:
        os.makedirs(n.shots, exist_ok=True)
        im.save(os.path.join(n.shots, name + ".png"))
    return np.asarray(im, dtype=np.float32)


def brighter(early, late, box):
    """The share of a box that came in brighter, in every channel, between two frames: frost."""
    x0, y0, x1, y1 = box
    return float(((late - early)[y0:y1, x0:x1].min(axis=2) > 40).mean())


def corr(a, b):
    a, b = a - a.mean(), b - b.mean()
    return float((a * b).sum() / np.sqrt((a * a).sum() * (b * b).sum()))


def prepare(n, theme, bromigos):
    """The theme rendered in the nest's HOME, and the lock screen's files, as on a desktop."""
    share = n.base["BROMIGOS_SHARE_DIR"]
    for d in ("themes", "theme"):
        if not os.path.exists(os.path.join(share, d)):
            os.symlink(os.path.join(REPO, d), os.path.join(share, d))
    env = dict(n.base, PATH="/usr/bin")
    r = subprocess.run([bromigos, "theme", "set", theme, "--no-reload"], env=env, capture_output=True, text=True,
                       timeout=120)
    if r.returncode != 0:
        raise RuntimeError(f"theme set {theme}: {r.stderr[-800:]}")
    state = n.base["XDG_STATE_HOME"]
    cur = os.path.join(state, "bromigos", "theme", "current")
    # the emblem and wallpaper hooks' links, made here (no hook runs in the test)
    link = os.path.join(state, "bromigos", "emblem")
    if os.path.lexists(link):
        os.unlink(link)
    os.symlink(os.path.join(cur, "emblem"), link)
    wp = os.path.join(state, "bromigos", "wallpaper")
    os.makedirs(wp, exist_ok=True)
    from PIL import Image, ImageEnhance, ImageFilter
    plate = os.path.join(cur, "lock", "plate.webp")
    if os.path.isfile(plate):
        im = Image.open(plate).convert("RGB")
    else:
        comp = os.path.join(cur, "backgrounds", "comp.webp")
        src = comp if os.path.isfile(comp) else os.path.join(REPO, "desktop", "wallpaper",
                                                             "bromigos-lock-empty-2560x1440.jpg")
        im = ImageEnhance.Brightness(Image.open(src).convert("RGB").filter(ImageFilter.GaussianBlur(6))).enhance(0.4)
    im.resize((2560, 1440)).save(os.path.join(wp, "lock.jpg"), quality=92)
    conf = n.base["XDG_CONFIG_HOME"]
    g = os.path.join(conf, "gtklock")
    os.makedirs(g, exist_ok=True)
    for name in ("config.ini", "layout.ui"):
        with open(os.path.join(DESKTOP, "gtklock", name + ".in")) as f:
            text = f.read().replace("@CONFIG@", conf).replace("@STATE@", state)
        with open(os.path.join(g, name), "w") as f:
            f.write(text)
    with open(os.path.join(DESKTOP, "user", "gtklock", "style.css")) as f:
        style = f.read().replace("/usr/share/bromigos/default/gtklock/style.css",
                                 os.path.join(DESKTOP, "gtklock", "style.css"))
    with open(os.path.join(g, "style.css"), "w") as f:
        f.write(style)
    return os.path.join(g, "config.ini")


def lock(n, config):
    p = subprocess.Popen(["gtklock", "-p", "-c", config], env=n.env, stdout=subprocess.DEVNULL,
                         stderr=open(os.path.join(n.tmp, "gtklock.err"), "w"), start_new_session=True)
    n.procs.append(p)
    return p


def end(p):
    if p.poll() is None:
        os.killpg(p.pid, signal.SIGTERM)
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--shots")
    ap.add_argument("--bromigos", default=shutil.which("bromigos") or "/usr/bin/bromigos")
    a = ap.parse_args()
    run = Run()
    W, H = Nest.SIZE
    # the emblem: centred, near the top of the lock screen's column (its 560 px box, at this size)
    mid = (W // 2 - 220, 50, W // 2 + 220, 430)
    worlds = {"rime": "the frost", "sunder": "the sand"}      # a world's own lock: its overlay, its plate
    # where each overlay comes in: frost over the whole mark, sand heaped up over its lower half
    where = {"rime": mid, "sunder": (mid[0], (mid[1] + mid[3]) // 2, mid[2], mid[3])}
    for theme in ("rime", "sunder", "wick"):
        n = Nest(keep=a.keep, shots=a.shots)
        try:
            n.start()
            cfg = prepare(n, theme, a.bromigos)
            before = grab(n, f"{theme}-desktop")
            p = lock(n, cfg)
            up = wait_for(lambda: p.poll() is None and np.abs(grab(n, f"{theme}-probe") - before).mean() > 4, 15)
            run.check(f"{theme}: the lock screen is up", up)
            early = grab(n, f"{theme}-lock-early")
            time.sleep(47)                         # the overlay's fade: 2 s wait, then 40 s (theme.toml [lock])
            late = grab(n, f"{theme}-lock-late")
            b = brighter(early, late, where.get(theme, mid))
            if theme in worlds:
                run.check(f"{theme}: {worlds[theme]} comes over the burn-in", b > 0.03, f"{b:.3f} of the emblem came in")
                from PIL import Image
                plate = Image.open(os.path.join(REPO, "themes", theme, "lock", "plate.webp")).convert("L")
                seen = late.mean(axis=2)                           # settled: the first frame may still fade in
                c = 0.0
                for z in (1.0, 1.05, 1.1, 1.15, 1.2, 1.25):       # the nest's small screen shows it a little zoomed
                    s_ = max(W / plate.width, H / plate.height) * z
                    big = plate.resize((round(plate.width * s_), round(plate.height * s_)))
                    x0, y0 = (big.width - W) // 2, (big.height - H) // 2
                    ref = np.asarray(big.crop((x0, y0, x0 + W, y0 + H)), dtype=np.float32)
                    c = max(c, corr(seen[:, : W // 8], ref[:, : W // 8]))   # the left edge, clear of the clock
                run.check(f"{theme}: on its own plate", c > 0.5, f"best correlation {c:.3f}")
            else:
                run.check(f"{theme}: nothing comes over the burn-in", b < 0.005, f"{b:.3f} of the emblem came in")
            end(p)
        except Exception as e:                         # noqa: BLE001
            run.check(f"{theme}: ran", False, str(e))
        finally:
            n.stop()
    class Wide(Nest):
        SIZE = (3440, 1440)
    n = Wide(keep=a.keep, shots=a.shots)
    try:
        from PIL import Image
        n.start()
        cfg = prepare(n, "rime", a.bromigos)
        p = lock(n, cfg)
        time.sleep(6)
        img = grab(n, "rime-ultrawide").mean(axis=2)
        W, H = Wide.SIZE
        plate = Image.open(os.path.join(n.base["XDG_STATE_HOME"], "bromigos", "wallpaper", "lock.jpg")).convert("L")
        s = max(W / plate.width, H / plate.height)
        big = plate.resize((round(plate.width * s), round(plate.height * s)))
        x0, y0 = (big.width - W) // 2, (big.height - H) // 2
        cover = np.asarray(big.crop((x0, y0, x0 + W, y0 + H)), dtype=np.float32)
        stretched = np.asarray(plate.resize((W, H)), dtype=np.float32)
        edge = (slice(0, H), slice(0, W // 8))           # the frost at the left, clear of the clock
        c, st = corr(img[edge], cover[edge]), corr(img[edge], stretched[edge])
        run.check("rime, ultrawide: the plate is cropped, not stretched", c > 0.95 and c > st + 0.1,
                  f"cover {c:.3f}, stretched {st:.3f}")
        end(p)
    except Exception as e:                             # noqa: BLE001
        run.check("rime, ultrawide: ran", False, str(e))
    finally:
        n.stop()
    fails = [r for r in run.results if not r[1]]
    print("PASS" if not fails else f"{len(fails)} failed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
