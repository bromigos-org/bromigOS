#!/usr/bin/env python3
"""The manual's pictures that used to be made by hand, drawn offscreen like render.py's.

  tools/screenshots/manual-pictures.py OUTDIR [--only ID[,ID…]] [--list] [--no-check]

The same renderer, outputs and check as tools/screenshots/render.py (this imports it and
runs its main with these pictures instead of its own):

  app-launcher        the app launcher (Alt+P, rofi) cut from the Wick desktop
  desktop-tour        the hero picture with numbered callouts (1 bar, 2 panels, 3 window, 4 background),
                      drawn over docs/images/hero-wick.webp (or OUTDIR/masters/hero-wick.png when
                      render.py drew one there first): no display or desktop, the same PNG each time
  den-world-colours   Wick · Tidewell, Tidewell, Wick · Mire and Mire, a two-by-two sheet
  den-tv              the den TV playing ffmpeg's test pattern, with its hint
  den-colour-themes   one strip of the den in the Wick, Cinder and Rime
  boot-snapshots      the snapshot list (GRUB, Mire's theme), in a VM
  fieldkit-boot-menu  the Field Kit medium's boot menu (GRUB, the Wick's theme), in a VM

Demo readings and sample data everywhere, as in render.py. Nothing opens a window on the
desktop you're on: the nested desktop, the live layer (EGL) and QEMU (-display none) all
draw offscreen. Needs what render.py needs.
"""
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
import render as R  # noqa: E402

PV = R.PV
R.SHOTS[:] = []                                 # only this file's pictures


def _grub(ctx, m, theme, menu, medium=False, heading=None, name=None):
    """GRUB itself drawing `menu` in `theme`'s boot theme, in a VM (settings/grub/preview.py)."""
    t = os.path.join(ctx.work, f"grub-theme-{name or menu}")
    o = os.path.join(ctx.work, f"grub-shots-{name or menu}")
    argv = [sys.executable, os.path.join(R.ROOT, "settings", "grub", "build-grub-theme.py"), "--theme-dir",
            os.path.join(R.ROOT, "themes", theme), "--out", t]
    argv += (["--medium"] if medium else []) + (["--heading", heading] if heading else [])
    subprocess.run(argv, check=True, capture_output=True)
    subprocess.run([sys.executable, os.path.join(R.ROOT, "settings", "grub", "preview.py"), "--theme", t, "--out", o,
                    "--mode", f"{R.W}x{R.H}", "--menu", menu, "--firmware", "uefi", "--at", "4"], check=True,
                   capture_output=True, timeout=600)
    shutil.copy(os.path.join(o, f"{menu}-uefi-{R.W}x{R.H}.png"), m)


@R.shot("boot-snapshots", "The snapshot list",
      "An installed bromigOS's boot menu, Roll back to a snapshot opened (GRUB, Mire's theme), as GRUB itself "
      "draws it in a VM: the snapshots before and after each update, newest first. Sample dates.")
def _boot_snapshots(ctx, m):
    _grub(ctx, m, "mire", "snapshots")


@R.shot("fieldkit-boot-menu", "Field Kit's boot menu",
      "The Field Kit medium's boot menu (GRUB, the Wick's theme) as GRUB itself draws it in a VM: Start Field "
      "Kit, Install bromigOS Server, then unplug the stick, remote help over SSH, basic graphics, the memory "
      "test, More options and the help page.")
def _boot_fieldkit(ctx, m):
    _grub(ctx, m, "wick", "fieldkit", medium=True, heading="BROMIGOS // FIELD KIT")


def _layer_box(n, namespace):
    """(x, y, w, h) of the nested desktop's layer surface `namespace`, or None."""
    try:
        doc = json.loads(n.ctl("layers", "-j") or "{}")
    except ValueError:
        return None
    for mon in doc.values():
        for lvl in (mon.get("levels") or {}).values():
            for x in lvl:
                if x.get("namespace") == namespace and x.get("w") and x.get("h"):
                    return (x["x"], x["y"], x["w"], x["h"])
    return None


@R.shot("app-launcher", "The app launcher",
      "The app launcher (Alt+P: rofi's APPS, RUN and WINDOWS) listing bromigOS's own apps, nothing typed, "
      "cut from the Wick desktop.")
def _app_launcher(ctx, m):
    from PIL import Image
    got = {}

    def hook(n):
        R.rofi_config(n)
        p = subprocess.Popen(["rofi", "-show", "drun"], env=R.own_apps(ctx, n), stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
        n.procs.append(p)
        if not R.wait_for(lambda: "rofi" in n.layers(), 15):
            raise RuntimeError("the launcher didn't show")
        time.sleep(2.0)                          # its icons load after the first frame
        got["box"] = _layer_box(n, "rofi")
    full = os.path.join(ctx.work, "app-launcher-desktop.png")
    ctx.desktop("wick", R.scene("menu"), full, hook=hook)
    if not got.get("box"):
        raise RuntimeError("no size for the launcher's window")
    x, y, w, h = got["box"]
    Image.open(full).convert("RGB").crop((x, y, x + w, y + h)).save(m)


CALLOUT = (245, 197, 24)
# the desktop tour's base: render.py's hero-wick as the README and the manual show it
PUBLISHED_HERO = os.path.join(R.ROOT, "docs", "images", "hero-wick.webp")


def _callout(d, n, xy, to=None, r=38, s=1.0):
    """A numbered callout: a filled circle at xy, a leader line to `to`, a dot at its end. The
    sizes are a 2560-wide picture's; `s` scales them to the picture's own width."""
    x, y = xy
    r, dot, edge = round(r * s), round(9 * s), max(1, round(4 * s))
    if to:
        d.line((x, y, to[0], to[1]), fill=CALLOUT, width=max(2, round(5 * s)))
        d.ellipse((to[0] - dot, to[1] - dot, to[0] + dot, to[1] + dot), fill=CALLOUT)
    d.ellipse((x - r - edge, y - r - edge, x + r + edge, y + r + edge), fill=(0, 0, 0))
    d.ellipse((x - r, y - r, x + r, y + r), fill=CALLOUT)
    f = R._font(round(46 * s), bold=True)
    d.text((x, y + round(2 * s)), str(n), font=f, fill=(0, 0, 0), anchor="mm")


def tour_hero(ctx):
    """The picture the tour draws on: a hero-wick master render.py drew into the same OUTDIR
    (render.py OUTDIR --only hero-wick first), else the published hero (PUBLISHED_HERO). Never a
    desktop of its own: the tour needs no display, no nested desktop and no GPU."""
    fresh = os.path.join(ctx.masters, "hero-wick.png")
    return fresh if os.path.exists(fresh) else PUBLISHED_HERO


def draw_tour(hero, out):
    """The numbered callouts over `hero`, to `out` (a PNG, the hero's size). Same hero, same bytes."""
    from PIL import Image, ImageDraw
    im = Image.open(hero).convert("RGB")
    s = im.width / R.W                           # the callouts are placed on a 2560x1440 desktop
    d = ImageDraw.Draw(im)
    with open(R.scene("hero")) as f:
        sc = json.load(f)
    bar = PV.BAR_H
    tx, ty, tw, th = sc["terminal"]["at"]

    def at(x, y):
        return (round(x * s), round(y * s))
    _callout(d, 1, at(1040, bar + 90), to=at(1040, bar // 2), s=s)
    _callout(d, 2, at(740, R.H - 52), to=at(740, R.H - 130), s=s)
    _callout(d, 3, at(tx + tw - 80, ty + 80), s=s)
    _callout(d, 4, at(2050, 180), s=s)
    im.save(out, "PNG")
    return out


@R.shot("desktop-tour", "What's on the screen",
      "The Wick desktop (the hero picture) with numbered callouts: 1 the bar, 2 the panels, 3 a window (the "
      "terminal), 4 the background, the live layer. Drawn over render.py's hero-wick (the published one, or "
      "a master drawn into the same folder first); no display, the same picture every time.")
def _desktop_tour(ctx, m):
    hero = tour_hero(ctx)
    if not os.path.exists(hero):
        raise RuntimeError(f"no hero picture to draw the tour on: {os.path.relpath(hero, R.ROOT)}")
    draw_tour(hero, m)


@R.shot("den-world-colours", "The den in a world's colours",
      "Wick · Tidewell and Wick · Mire, the den in each world's colours, each beside its world (Tidewell, Mire): "
      "four desktops with SYSTEM, NETWORK and a terminal, demo readings, in a two-by-two sheet.")
def _den_world_colours(ctx, m):
    from PIL import Image
    names = ["wick-tidewell", "tidewell", "wick-mire", "mire"]
    gap = 16
    cw = (R.W - gap) // 2
    ch = cw * R.H // R.W
    sheet = Image.new("RGB", (R.W, 2 * ch + gap), (6, 8, 7))
    for i, n in enumerate(names):
        p = os.path.join(ctx.work, f"world-colours-{n}.png")
        ctx.desktop(n, None, p)
        r, c = divmod(i, 2)
        sheet.paste(Image.open(p).convert("RGB").resize((cw, ch), Image.LANCZOS), (c * (cw + gap), r * (ch + gap)))
    sheet.save(m)


def _den_frame(ctx, theme, out, extra=None, t=6.0):
    """One frame of the den (the live layer's background) in `theme`'s colours, demo readings."""
    from PIL import Image
    box = ctx.box(theme)
    raw = os.path.join(ctx.work, f"den-{theme}-raw.png")
    ctx.live(box, "bg", raw, [t], extra=extra)
    Image.open(raw).convert("RGB").save(out)
    return out


# where the den's pieces are in a 2560x1440 frame: the big TV with its hint and the console
# around it; the window over the console, top to bottom
DEN_TV_CROP = (900, 560, 2100, 1172)
DEN_STRIP = (1040, 0, 2000, 1256)


@R.shot("den-tv", "Den TV",
      "The den's big monitor playing a test pattern ffmpeg generates (a TEST CLIP channel), with its hint "
      "(channel, time, the buttons) and its speaker, demo readings, cut from the den.")
def _den_tv(ctx, m):
    from PIL import Image
    clip = os.path.join(ctx.work, "Test pattern.mp4")     # the hint names it
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=30:duration=60",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", clip], check=True)
    frame = _den_frame(ctx, "wick", os.path.join(ctx.work, "den-tv.png"),
                       extra=dict(OFF_TV=clip, OFF_TV_HINT="1", OFF_TV_SOUND="1"))
    Image.open(frame).crop(DEN_TV_CROP).save(m)


@R.shot("den-colour-themes", "The den, recoloured",
      "The same strip of the den in the Wick, Cinder and Rime: a colour theme recolours the painted den and its "
      "live screens. Demo readings.")
def _den_colour_themes(ctx, m):
    from PIL import Image
    x0, y0, x1, y1 = DEN_STRIP
    sw, sh = x1 - x0, y1 - y0
    gap = 8
    sheet = Image.new("RGB", (3 * sw + 2 * gap, sh), (0, 0, 0))
    for i, n in enumerate(["wick", "cinder", "rime"]):
        f = _den_frame(ctx, n, os.path.join(ctx.work, f"den-colour-{n}.png"))
        sheet.paste(Image.open(f).crop(DEN_STRIP), (i * (sw + gap), 0))
    sheet.save(m)


if __name__ == "__main__":
    sys.exit(R.main())
