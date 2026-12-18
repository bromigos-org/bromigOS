#!/usr/bin/env python3
"""Cinder's states, drawn headless (EGL, as tools/offscreen.py: never a window), in a
throwaway HOME with demo readings, each driven by the world verbs `bromigos-live world set`
and `bromigos-live world event` use (live/world.py World.command). Each state is checked
against the quiet foundry where its element is (docs/worlds.md, "Cinder"):

  busy       net 0.9 and CPU 0.95: all three crucibles pour, the furnace throws sparks
  agents     three golems on the floor: working, one that needs you, one finished
  lab-down   lab health 2: the lava cools dark
  speaking   VECTOR speaks: the relay's lamp lights
  notify     a notification: an ember burst at the furnace, Brask up at the window
  critical   a critical one: red embers all along the floor
  fill-win   a fill won: an ingot stamped clean, out of the crucible
  fill-loss  a fill lost: the ingot scrapped
  dozing     you're idle: Brask leans back, the crows roost
  asleep     the screen is locked: Brask asleep, the crows still roosting

    python3 live/tests/offscreen_cinder.py [--out DIR]
    (DIR: a PNG of each state, for review; exit 1 when a state doesn't show)

Needs PyOpenGL, Pillow, numpy, pycairo and an EGL driver (Mesa's llvmpipe will do: run it
with EGL_PLATFORM=surfaceless where there is no display).
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.dirname(HERE)
REPO = os.path.dirname(LIVE)
THEME = os.path.join(REPO, "themes", "cinder")
W, H = 1920, 1080
S = W / 2560

QUIET = "0 w set hour 22; 0 w set user working; 0 w set net 0; 0 w set cpu 0.05; 0 w set vector off; " \
        "0 w set lab 1; 0 w set health 0; 0 w set agents "
# name: (script after the quiet one, the time drawn, [(what, plate box, "brighter"|"darker"|"differs")])
STATES = {
    "busy": ("0 w set net 0.9; 0 w set cpu 0.95", 3.0,
             [("the far crucible pours", (1340, 840, 1380, 915), "brighter"),
              ("the middle crucible pours", (1030, 860, 1070, 950), "brighter"),
              ("the furnace throws sparks", (300, 860, 430, 975), "brighter")]),
    "agents": ("0 w set agents a:working,b:needs_you,c:finished", 6.0,
               [("golems on the floor", (540, 900, 1300, 1075), "differs")]),
    "lab-down": ("0 w set health 2", 8.0,
                 [("the lava goes dark", (760, 1250, 1160, 1440), "darker")]),
    "speaking": ("0 w set vector speaking", 3.0,
                 [("the relay's lamp lights", (1495, 540, 1530, 576), "brighter")]),
    "notify": ("0.2 w event notify", 1.2,
               [("an ember burst over the lava", (1140, 1010, 1230, 1100), "brighter"),
                ("an ember burst at the furnace", (300, 820, 430, 960), "differs"),
                ("Brask up at the window", (1930, 420, 2000, 500), "differs")]),
    "critical": ("0.2 w event critical", 1.6,
                 [("red embers along the floor", (1000, 830, 1110, 960), "differs")]),
    "fill-win": ("0.2 w event fill win", 4.0,
                 [("an ingot, stamped", (575, 1075, 690, 1125), "differs")]),
    "fill-loss": ("0.2 w event fill loss", 4.0,
                  [("an ingot, scrapped", (575, 1075, 690, 1125), "differs")]),
    "dozing": ("0 w set user dozing", 4.0,
               [("Brask leans back", (1930, 420, 2000, 500), "differs"),
                ("the crows roost on the stack", (930, 205, 995, 230), "differs")]),
    "asleep": ("0 w set user asleep", 4.0,
               [("Brask asleep, his lamp low", (1930, 420, 2000, 500), "differs")]),
}


def sandbox():
    root = tempfile.mkdtemp(prefix="bromigos-cinder-")
    env = {k: v for k, v in os.environ.items() if k not in (
        "WAYLAND_DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE", "DISPLAY", "DBUS_SESSION_BUS_ADDRESS", "BROMIGOS_WORLD",
        "BROMIGOS_LIVE_CONFIG", "BROMIGOS_LIVE_PLUGINS", "BROMIGOS_HOMELAB", "BROMIGOS_VECTOR")}
    for k, sub in (("HOME", ""), ("XDG_CONFIG_HOME", ".config"), ("XDG_STATE_HOME", ".local/state"),
                   ("XDG_CACHE_HOME", ".cache"), ("XDG_RUNTIME_DIR", "run")):
        env[k] = os.path.join(root, sub)
        os.makedirs(env[k], exist_ok=True)
    os.chmod(env["XDG_RUNTIME_DIR"], 0o700)
    env.update(OFF_W=str(W), OFF_H=str(H), OFF_WARM="1", OFF_DEMO="1", OFF_WORLD=THEME)
    return root, env


def render(env, out, script, t):
    """The world at time t (seconds), with the scene stepped up to it from the start."""
    times = [f"{x:.2f}" for x in sorted({0.5, *[k for k in (1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0) if k < t], t})]
    pattern = out[:-4] + "-%.png"
    r = subprocess.run(["nice", "-n", "19", sys.executable, os.path.join(LIVE, "tools", "offscreen.py"), "world",
                        pattern, *times], env=dict(env, OFF_SCRIPT=script), capture_output=True, text=True, timeout=600)
    last = pattern.replace("%", f"{float(times[-1]):05.2f}")
    if r.returncode != 0 or not os.path.isfile(last):
        raise RuntimeError(f"{os.path.basename(out)}: exit {r.returncode}: {r.stderr[-1500:]}")
    os.replace(last, out)
    for x in times[:-1]:
        p = pattern.replace("%", f"{float(x):05.2f}")
        if os.path.exists(p):
            os.remove(p)
    from PIL import Image
    return Image.open(out).convert("RGB")


def box(b):
    return tuple(int(round(v * S)) for v in b)


def lum(im, b):
    import numpy as np
    a = np.asarray(im.crop(box(b)), dtype=np.float32) / 255.0
    return a @ np.array([0.3, 0.59, 0.11], dtype=np.float32)


def judge(quiet, im, b, how):
    import numpy as np
    q, s = lum(quiet, b), lum(im, b)
    if how == "brighter":
        v = float(s.mean() - q.mean())
        return v > 0.02, f"{v:+.3f} brighter"
    if how == "darker":
        v = float(q.mean() - s.mean())
        return v > 0.02, f"{v:+.3f} darker"
    v = float((np.abs(s - q) > 0.06).mean())
    return v > 0.02, f"{v:.3f} of the box changed"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", help="a folder for the PNGs (default: a throwaway one)")
    ap.add_argument("states", nargs="*", help="only these states")
    a = ap.parse_args()
    root, env = sandbox()
    out = a.out or os.path.join(root, "out")
    os.makedirs(out, exist_ok=True)
    fails = []
    try:
        quiet = {}

        def base(t):
            if t not in quiet:
                quiet[t] = render(env, os.path.join(out, f"cinder-quiet-{t:g}s.png"), QUIET, t)
            return quiet[t]
        for name, (script, t, checks) in STATES.items():
            if a.states and name not in a.states:
                continue
            im = render(env, os.path.join(out, f"cinder-{name}.png"), QUIET + "; " + script, t)
            for what, b, how in checks:
                ok, why = judge(base(t), im, b, how)
                print(f"cinder {name}: {what}: {why}: {'ok' if ok else 'FAIL'}")
                if not ok:
                    fails.append(f"{name}: {what} ({why})")
    finally:
        shutil.rmtree(root, ignore_errors=True)       # the throwaway HOME (and the PNGs, without --out)
    if fails:
        print("\n".join(["FAILED:"] + fails))
        return 1
    print("cinder: every state shows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
