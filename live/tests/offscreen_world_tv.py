#!/usr/bin/env python3
"""Offscreen render checks for a world's TV (live/live/worldtv.py), headless (EGL, as
tools/offscreen.py: never a window), in a throwaway HOME, for each world with a [tv]:

  - switched off (its own channel), the glass is the set as painted: dark, and nothing
    of a picture on it;
  - a generated test clip (ffmpeg's test pattern, made here: never real media) plays on
    the set through libmpv: the glass is bright and colourful;
  - the hover menu draws below the set;
  - away from the set and its light, the scene is the scene: the same world without its
    [tv] differs there no more than two renders of the world do (the fireflies and the
    readings move between renders).

    python3 live/tests/offscreen_world_tv.py [--out DIR] [WORLD...]
    (DIR: PNGs of each render; exit 1 on a failure)
"""
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.dirname(HERE)
REPO = os.path.dirname(LIVE)
W, H = 1920, 1080
SX, SY = W / 2560, H / 1440


def sandbox():
    root = tempfile.mkdtemp(prefix="bromigos-worldtv-")
    env = {k: v for k, v in os.environ.items() if k not in (
        "WAYLAND_DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE", "DISPLAY", "DBUS_SESSION_BUS_ADDRESS", "BROMIGOS_WORLD",
        "BROMIGOS_LIVE_CONFIG", "BROMIGOS_LIVE_PLUGINS", "BROMIGOS_HOMELAB", "BROMIGOS_VECTOR")}
    for k, sub in (("HOME", ""), ("XDG_CONFIG_HOME", ".config"), ("XDG_STATE_HOME", ".local/state"),
                   ("XDG_CACHE_HOME", ".cache"), ("XDG_RUNTIME_DIR", "run")):
        env[k] = os.path.join(root, sub)
        os.makedirs(env[k], exist_ok=True)
    os.chmod(env["XDG_RUNTIME_DIR"], 0o700)
    env.update(OFF_W=str(W), OFF_H=str(H), OFF_WARM="1", OFF_SCRIPT="0 w set hour 22; 0 w set user working")
    return root, env


def clip(root):
    out = os.path.join(root, "testcard.mp4")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=640x480:rate=24",
                    "-t", "8", "-pix_fmt", "yuv420p", out], check=True)
    return out


def without_tv(root, world):
    """A copy of the world (links to its art) whose world.toml has no [tv]."""
    src = os.path.join(REPO, "themes", world)
    dst = os.path.join(root, world + "-no-tv")
    if os.path.isdir(dst):
        return dst
    os.makedirs(os.path.join(dst, "live"))
    for f in os.listdir(src):
        if f != "live":
            os.symlink(os.path.join(src, f), os.path.join(dst, f))
    for f in os.listdir(os.path.join(src, "live")):
        if f != "world.toml":
            os.symlink(os.path.join(src, "live", f), os.path.join(dst, "live", f))
    text = open(os.path.join(src, "live", "world.toml")).read()
    with open(os.path.join(dst, "live", "world.toml"), "w") as f:
        f.write(text[:text.index("\n[tv]")] + "\n")         # [tv] is the file's last table
    return dst


def render(env, theme, out, **extra):
    e = dict(env, OFF_WORLD=theme, **extra)
    r = subprocess.run(["nice", "-n", "19", sys.executable, os.path.join(LIVE, "tools", "offscreen.py"), "world", out,
                        "1"], env=e, capture_output=True, text=True, timeout=240)
    if r.returncode != 0 or not os.path.isfile(out):
        raise RuntimeError(f"{os.path.basename(out)}: exit {r.returncode}: {r.stderr[-1500:]}")
    from PIL import Image
    return Image.open(out).convert("RGB")


def stats(im, box):
    import numpy as np
    a = np.asarray(im.crop(box), dtype=np.float32) / 255.0
    lum = (a @ np.array([0.3, 0.59, 0.11])).mean()
    sat = (a.max(axis=2) - a.min(axis=2)).mean()
    return lum, sat


def menu(a, b, box):
    """How much of the box the menu covers: pixels much brighter, or much darker, with it
    (its panel is dark and its ink bright) than without it."""
    import numpy as np
    x = np.asarray(a.crop(box), dtype=np.float32) @ np.array([0.3, 0.59, 0.11]) / 255.0
    y = np.asarray(b.crop(box), dtype=np.float32) @ np.array([0.3, 0.59, 0.11]) / 255.0
    return float((np.abs(x - y) > 0.12).mean())


def away(a, b, keep):
    """Mean difference outside `keep` (the set, its light and the menu), 0..1."""
    import numpy as np
    x = np.asarray(a, dtype=np.float32)
    y = np.asarray(b, dtype=np.float32)
    m = np.ones(x.shape[:2], bool)
    x0, y0, x1, y1 = keep
    m[y0:y1, x0:x1] = False
    return float(np.abs(x - y)[m].mean() / 255.0)


def check(world, out_dir):
    with open(os.path.join(REPO, "themes", world, "live", "world.toml"), "rb") as f:
        t = tomllib.load(f).get("tv")
    if not t:
        return [f"{world}: no [tv]"]
    root, env = sandbox()
    fails = []
    try:
        theme = os.path.join(REPO, "themes", world)
        xs = [p[0] * SX for p in t["glass"]]
        ys = [p[1] * SY for p in t["glass"]]
        inset = 3
        glass = (int(min(xs)) + inset, int(min(ys)) + inset, int(max(xs)) - inset, int(max(ys)) - inset)
        gx0, gy0 = min(p[0] for p in t["glass"]), min(p[1] for p in t["glass"])
        gx1, gy1 = max(p[0] for p in t["glass"]), max(p[1] for p in t["glass"])
        rx, ry, rw, rh = t.get("rect") or (gx0 - 60, gy0 - 60, gx1 - gx0 + 120, gy1 - gy0 + 120)   # Rime's set is in the plate
        keep = (int(rx * SX) - 140, int(ry * SY) - 40, int((rx + rw) * SX) + 140, int((ry + rh) * SY) + 260)
        p = lambda n: os.path.join(out_dir or root, f"{world}-{n}.png")   # noqa: E731
        off = render(env, theme, p("off"))
        on = render(env, theme, p("on"), OFF_TV=clip(root))
        hint = render(env, theme, p("hint"), OFF_TV=os.path.join(root, "testcard.mp4"), OFF_TV_HINT="1")
        bare = render(env, without_tv(root, world), p("no-tv"))
        again = render(env, without_tv(root, world), p("no-tv-again"))
        lo, so = stats(off, glass)
        ln, sn = stats(on, glass)
        print(f"{world}: glass off lum {lo:.3f} sat {so:.3f}; on lum {ln:.3f} sat {sn:.3f}")
        if not (lo < 0.25 and so < 0.2):
            fails.append(f"{world}: switched off, the glass isn't the dark set as painted ({lo:.3f}, {so:.3f})")
        if not (ln > lo + 0.08 and sn > 0.25):
            fails.append(f"{world}: playing, there's no picture on the glass ({ln:.3f}, {sn:.3f})")
        near = (max(0, glass[0] - 420), glass[1] - 60, min(W, glass[2] + 420), min(H, glass[3] + 260))
        if menu(hint, on, near) < 0.03:
            fails.append(f"{world}: the hover menu didn't draw")
        noise = away(bare, again, keep)
        d = away(off, bare, keep)
        print(f"{world}: away from the set, with the TV {d:.4f}, two renders without {noise:.4f}")
        if d > noise * 1.5 + 0.004:
            fails.append(f"{world}: the TV changed the scene away from the set ({d:.4f} vs {noise:.4f})")
    except Exception as e:                                          # noqa: BLE001
        fails.append(f"{world}: {e}")
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return fails


def main(args):
    out = None
    if "--out" in args:
        i = args.index("--out")
        out = os.path.abspath(args[i + 1])
        os.makedirs(out, exist_ok=True)
        args = args[:i] + args[i + 2:]
    worlds = args or ["mire", "tidewell", "rime"]
    fails = [f for w in worlds for f in check(w, out)]
    for f in fails:
        print("FAIL", f)
    print("PASS" if not fails else f"{len(fails)} failed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
