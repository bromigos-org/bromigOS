#!/usr/bin/env python3
"""Build a world's plate from a concept board by masked edits on the lab, then split it
into layers (docs/worlds.md, "Stages"; docs/art.md, "Split a plate into layers").

Every step is a `command` asset in the world's art.toml, between the lab's edits, so the
whole chain from board to layers is logged. Paths are relative to the theme folder.

  plate.py box IN X Y W H OUT [S]           IN cut to the box, scaled by S: what an edit paints on
  plate.py mask W H OUT [R] -- X,Y X,Y ...  an edit mask W x H: transparent inside the polygon
                                            (corners rounded by R px), so the edit may paint there;
                                            more polygons after another --
  plate.py paste BASE EDIT MASK X Y OUT [--feather PX] [--scale S]
                                            EDIT (made from `box` at X,Y) back into BASE, only where
                                            MASK let it paint, feathered: the next plate
  plate.py split OUT_DIR NAME:PLATE[:MASK] ... [--feather PX]
                                            layers by subtraction. The plates go front to back: the
                                            whole plate, then the same plate with the nearest thing
                                            painted out (a masked edit), and so on, the last one
                                            the farthest layer, whole. Each nearer layer is its plate
                                            where it differs from the next, inside its MASK (the
                                            mask that edit used). Writes OUT_DIR/NAME.webp with
                                            alpha, each 2560 x 1440.
  plate.py place CUT X Y [S] OUT             a cut-out's alpha (Lucida on a box of the plate at X,Y,
                                            scaled S) placed in a full-size mask, 2560 x 1440
  plate.py hole ALPHA X Y W H S GROW OUT    an edit mask for a box: transparent where ALPHA covers,
                                            grown GROW px: an edit paints only what that layer hides
  plate.py sky PLATE HORIZON OUT_LAND OUT_AURORA OUT_SKY
                                            the sky, the aurora and the land told apart by colour: the
                                            land's mask (bright or below HORIZON), the aurora's (green
                                            and cyan light in the sky) and the bare sky, the aurora
                                            taken out and the sky carried down behind the land
  plate.py binarize IN OUT [X Y S] [--fill]         a mask the lab's edit model painted (white what's
                                            asked for, black the rest, maybe with line art): clean
                                            black and white, placed at X,Y of a full 2560 x 1440 mask
                                            (from a box scaled S), or stretched to it
  plate.py ice PLATE OUT X,Y,W,H ...         clear blue ice, told by its colour (blue over red, saturated),
                                            inside the boxes given: Rime's ice blocks, where neither
                                            Lucida nor the edit model tells ice from snow
  plate.py compose BASE FILL OUT MASK... [--grow PX]
                                            BASE, with FILL only inside the masks (grown a little):
                                            what shows is the plate as painted, and a fill only
                                            behind the nearer layer that hides it
  plate.py union OUT MASK...                the masks together (each pixel the most covered)
  plate.py floor MASK OUT [RUN] [--close PX] [--except MASK]  the ground doesn't float: each column, from the first run of
                                            RUN white pixels down to the bottom, is ground; holes closed
  plate.py skyfrom PLATE LAND OUT_AURORA OUT_SKY [--except MASK]
                                            inside the sky (not LAND): the aurora's alpha (light over
                                            the bare sky) and the bare sky itself, carried down
                                            behind the land, as an opaque layer
  plate.py layer PLATE ALPHA OUT [--feather PX]
                                            a layer: PLATE where ALPHA covers, 2560 x 1440 with alpha
  plate.py clip IN OUT W H [FPS]            a clip, sized and encoded for the live layer: H.264, BT.709, W x H
  plate.py rectmask W H X Y BW BH FEATHER OUT  a loop's mask (<name>-mask.png): white where it shows, a
                                            rounded box, its edge feathered
  plate.py alphamask SPRITE OUT W H          a sprite's alpha as a loop's mask, W x H: the loop shows where the still did
  plate.py onblack IN OUT                   a layer with alpha laid on black: glow art for a video model
  plate.py sprite IN OUT HEIGHT             a cut-out trimmed to what it shows, HEIGHT px tall (an actor)
  plate.py shadow IN OUT HEIGHT [R,G,B] [BLUR]  a dark shape on a pale ground as a shadow: its darkness
                                            becomes alpha, in the colour given
  plate.py glow IN OUT HEIGHT               glow art on black: its brightness becomes alpha
"""
import os
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

W, H = 2560, 1440


def box(src, x, y, w, h, out, s=1.0):
    im = Image.open(src).convert("RGB").crop((x, y, x + w, y + h))
    if s != 1.0:
        im = im.resize((round(w * s), round(h * s)), Image.LANCZOS)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    im.save(out)


def mask(w, h, out, polys, r=0):
    m = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(m)
    for p in polys:
        d.polygon(p, fill=255)
    if r:
        m = m.filter(ImageFilter.MaxFilter(r | 1)).filter(ImageFilter.GaussianBlur(r / 2)).point(
            lambda v: 255 if v > 64 else 0)
    rgba = Image.new("RGBA", (w, h), (0, 0, 0, 255))
    rgba.putalpha(ImageChops.invert(m))                     # transparent: the edit may paint here
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    rgba.save(out)


def _may(mask_path, size):
    return ImageChops.invert(Image.open(mask_path).convert("RGBA").getchannel("A").resize(size, Image.LANCZOS))


def paste(base, edit, mask_path, x, y, out, feather=6, s=1.0):
    """The mask was drawn at the edit's input size (box's W*S x H*S): the box in the base is that over S."""
    b = Image.open(base).convert("RGB")
    m = Image.open(mask_path).convert("RGBA")
    bw, bh = round(m.width / s), round(m.height / s)
    e = Image.open(edit).convert("RGB").resize((bw, bh), Image.LANCZOS)
    may = _may(mask_path, (bw, bh))
    if feather:
        may = may.filter(ImageFilter.GaussianBlur(feather))
    patch = b.crop((x, y, x + bw, y + bh))
    b.paste(Image.composite(e, patch, may), (x, y))
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    b.save(out)


def split(out_dir, specs, feather=3):
    os.makedirs(out_dir, exist_ok=True)
    plates = []
    for spec in specs:
        name, path, *rest = spec.split(":")
        im = Image.open(path).convert("RGB").resize((W, H), Image.LANCZOS)
        plates.append((name, im, rest[0] if rest else None))
    for i, (name, im, m) in enumerate(plates):
        if i == len(plates) - 1:
            a = Image.new("L", (W, H), 255)                  # the farthest layer: whole
        else:
            nxt = plates[i + 1][1]
            d = np.asarray(ImageChops.difference(im, nxt).convert("L"), dtype=np.float32)
            a = np.clip((d - 6.0) * 255.0 / 20.0, 0, 255).astype(np.uint8)
            a = Image.fromarray(a).filter(ImageFilter.MedianFilter(5)).filter(ImageFilter.MaxFilter(3))
            if m:
                a = ImageChops.multiply(a, _may(m, (W, H)))
            # fill small holes inside the thing, so a layer is solid where it's solid
            a = a.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.MinFilter(7))
            if feather:
                a = a.filter(ImageFilter.GaussianBlur(feather))
        rgba = im.copy()
        rgba.putalpha(a)
        rgba.save(os.path.join(out_dir, f"{name}.webp"), quality=92, method=6)
        cov = np.asarray(a, dtype=np.float32).mean() / 255
        print(f"split: {name} covers {cov:.1%}")


def _save(im, out, height):
    bbox = im.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    if bbox:
        im = im.crop(bbox)
    im = im.resize((max(1, round(im.width * height / im.height)), height), Image.LANCZOS)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    im.save(out, quality=92, method=6)
    print(f"sprite: {out} {im.width}x{im.height}")


def sprite(src, out, height):
    _save(Image.open(src).convert("RGBA"), out, height)


def shadow(src, out, height, rgb=(8, 18, 34), blur=3.0):
    g = np.asarray(Image.open(src).convert("L"), dtype=np.float32)
    bg = np.percentile(g, 90)
    a = np.clip((bg - g) / max(bg - g.min(), 1.0), 0, 1) ** 0.8
    im = Image.new("RGBA", (g.shape[1], g.shape[0]), tuple(rgb) + (0,))
    im.putalpha(Image.fromarray((a * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(blur)))
    _save(im, out, height)


def glow(src, out, height):
    im = Image.open(src).convert("RGB")
    a = im.convert("L").point(lambda v: 0 if v < 10 else min(255, int((v - 10) * 1.4)))
    rgba = im.copy()
    rgba.putalpha(a)
    _save(rgba, out, height)


def place(cut, x, y, s, out):
    a = Image.open(cut).convert("RGBA").getchannel("A")
    a = a.resize((round(a.width / s), round(a.height / s)), Image.LANCZOS)
    m = Image.new("L", (W, H), 0)
    m.paste(a, (x, y))
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    m.save(out)


def hole(alpha, x, y, w, h, s, grow, out):
    a = Image.open(alpha).convert("L").crop((x, y, x + w, y + h)).point(lambda v: 255 if v > 24 else 0)
    if grow:
        a = a.filter(ImageFilter.MaxFilter(grow * 2 + 1))
    a = a.resize((round(w * s), round(h * s)), Image.NEAREST)
    rgba = Image.new("RGBA", a.size, (0, 0, 0, 255))
    rgba.putalpha(ImageChops.invert(a))
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    rgba.save(out)


def sky(plate, horizon, out_land, out_aurora, out_sky):
    p = np.asarray(Image.open(plate).convert("RGB").resize((W, H), Image.LANCZOS), dtype=np.float32) / 255.0
    r, g, b = p[..., 0], p[..., 1], p[..., 2]
    lum = 0.3 * r + 0.59 * g + 0.11 * b
    sat = p.max(axis=2) - p.min(axis=2)
    ys = np.arange(H, dtype=np.float32)[:, None] * np.ones((1, W), np.float32)
    # land: snow and rock are bright and grey, or anything below the horizon; the sky is dark or coloured
    # the sky is dark, or the aurora's colour (green over red, saturated); everything else is land
    skyish = (lum < 0.16) | ((g > 1.25 * r) & (sat > 0.12) & (lum < 0.75))
    land = ~skyish | (ys > horizon)
    land = land.astype(np.uint8) * 255
    # columns: the ground starts at the first run of 24 land pixels (a star or a light isn't
    # ground), and everything below it is land (the ground doesn't float)
    run = 24
    c = np.cumsum(land > 0, axis=0)
    solid = np.zeros_like(land, dtype=bool)
    solid[run:] = (c[run:] - c[:-run]) >= run
    first = np.where(solid.any(axis=0), solid.argmax(axis=0) - run + 1, horizon)
    first = np.minimum(first, horizon)
    land[:] = 0
    for x in range(W):
        land[max(0, first[x]):, x] = 255
    la = Image.fromarray(land).filter(ImageFilter.MedianFilter(5)).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1.2))
    la.save(out_land)
    # the bare sky's colour at each height, from the darkest of each row (stars aside)
    skyrows = np.where(np.asarray(la) < 128, 1.0, 0.0)
    base = np.zeros((H, 3), np.float32)
    lastrow = np.array([0.02, 0.03, 0.06], np.float32)
    for y in range(H):
        m = skyrows[y] > 0.5
        if y < horizon - 30 and m.sum() > 40:          # below that, the sky carries on as it was
            px = p[y][m]
            k = np.argsort(px.sum(axis=1))[: max(8, len(px) // 10)]
            lastrow = px[k].mean(axis=0)
        base[y] = lastrow
    bare = base[:, None, :] * np.ones((1, W, 1), np.float32)
    # the aurora: light above the bare sky, leaning green or cyan
    over = np.clip(p - bare, 0, 1)
    au = np.clip((over[..., 1] * 0.7 + over[..., 2] * 0.3 - 0.02) * 2.4, 0, 1) * (np.asarray(la) < 128)
    Image.fromarray((au * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2)).save(out_aurora)
    Image.fromarray((np.clip(bare, 0, 1) * 255).astype(np.uint8)).save(out_sky)
    print(f"sky: land {np.asarray(la).mean() / 255:.1%}, aurora {au.mean():.1%}")


def binarize(src, out, x=None, y=None, s=1.0):
    m = Image.open(src).convert("L").point(lambda v: 255 if v > 128 else 0)
    m = m.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5))      # line art inside: gone
    m = m.filter(ImageFilter.MinFilter(5)).filter(ImageFilter.MaxFilter(5))      # specks outside: gone
    if x is None:
        full = m.resize((W, H), Image.LANCZOS)
    else:
        m = m.resize((round(m.width / s), round(m.height / s)), Image.LANCZOS)
        full = Image.new("L", (W, H), 0)
        full.paste(m, (x, y))
    full = full.point(lambda v: 255 if v > 128 else 0)
    if getattr(binarize, "fill", False):                 # holes inside a thing (a dark door): part of it
        probe = full.copy()
        ImageDraw.floodfill(probe, (0, 0), 128)
        full = probe.point(lambda v: 0 if v == 128 else 255)
    full = full.filter(ImageFilter.GaussianBlur(1.0))
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    full.save(out)


def ice(plate, out, boxes):
    p = np.asarray(Image.open(plate).convert("RGB").resize((W, H), Image.LANCZOS), dtype=np.float32) / 255.0
    r, b = p[..., 0], p[..., 2]
    sat = p.max(axis=2) - p.min(axis=2)
    keep = np.zeros((H, W), bool)
    for x, y, w, h in boxes:
        keep[y:y + h, x:x + w] = True
    m = (((b - r) > 0.14) & (sat > 0.16) & keep).astype(np.uint8) * 255
    im = Image.fromarray(m).filter(ImageFilter.MedianFilter(9))
    # round morphology (blur, then threshold), never square filters: the edge stays smooth
    im = im.filter(ImageFilter.GaussianBlur(7)).point(lambda v: 255 if v > 150 else 0)    # specks: gone
    im = im.filter(ImageFilter.GaussianBlur(12)).point(lambda v: 255 if v > 90 else 0)    # cracks inside: filled
    im.filter(ImageFilter.GaussianBlur(2.0)).save(out)
    print(f"ice: covers {np.asarray(im).mean() / 255:.1%}")


def compose(base, fill, out, masks, grow=6):
    b = Image.open(base).convert("RGB").resize((W, H), Image.LANCZOS)
    f = Image.open(fill).convert("RGB").resize((W, H), Image.LANCZOS)
    m = None
    for p in masks:
        a = Image.open(p).convert("L").resize((W, H))
        m = a if m is None else ImageChops.lighter(m, a)
    # grow > 0 widens the masks, grow < 0 narrows them (the fill stays behind the layer, its seam hidden)
    cut = 20 if grow > 0 else 235
    m = m.filter(ImageFilter.GaussianBlur(abs(grow))).point(lambda v: 255 if v > cut else 0).filter(ImageFilter.GaussianBlur(1.5))
    Image.composite(f, b, m).save(out)


def union(out, masks):
    m = None
    for p in masks:
        a = Image.open(p).convert("L").resize((W, H))
        m = a if m is None else ImageChops.lighter(m, a)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    m.save(out)


def floor(src, out, run=40, close=0, exclude=None):
    m = np.asarray(Image.open(src).convert("L").resize((W, H)), dtype=np.uint8) > 128
    c = np.cumsum(m, axis=0)
    solid = np.zeros_like(m)
    solid[run:] = (c[run:] - c[:-run]) >= run
    first = np.where(solid.any(axis=0), solid.argmax(axis=0) - run + 1, H)
    # the skyline moves slowly: a lone spike (a mast, a lamp) isn't the ground
    if exclude:                                         # columns where a nearer thing (the hut) stands
        ex = np.asarray(Image.open(exclude).convert("L").resize((W, H)), dtype=np.uint8) > 64
        cover = np.array([first[x] < H and ex[min(first[x] + 4, H - 1), x] for x in range(W)])
        cover = np.convolve(cover.astype(float), np.ones(21) / 21, mode="same") > 0
        xs = np.arange(W)
        if (~cover).any():
            first = np.where(cover, np.interp(xs, xs[~cover], first[~cover]), first).astype(int)
    from statistics import median
    k = 15
    sm = [int(median(first[max(0, x - k):x + k + 1])) for x in range(W)]
    g = np.zeros((H, W), np.uint8)
    for x in range(W):
        g[max(0, min(first[x], sm[x] + 6)):, x] = 255
    im = Image.fromarray(g)
    if close:
        im = im.filter(ImageFilter.MaxFilter(close | 1)).filter(ImageFilter.MinFilter(close | 1))
    im.filter(ImageFilter.GaussianBlur(1.0)).save(out)


def skyfrom(plate, land, out_aurora, out_sky, exclude=None):
    p = np.asarray(Image.open(plate).convert("RGB").resize((W, H), Image.LANCZOS), dtype=np.float32) / 255.0
    la = np.asarray(Image.open(land).convert("L").resize((W, H)), dtype=np.float32) / 255.0
    sky = la < 0.5
    rows = sky.sum(axis=1)
    horizon = int(np.max(np.where(rows > W * 0.05)[0])) if (rows > W * 0.05).any() else H // 2
    base = np.zeros((H, 3), np.float32)
    last = np.array([0.02, 0.03, 0.06], np.float32)
    for y in range(H):
        if y <= horizon and rows[y] > 40:
            px = p[y][sky[y]]
            k = np.argsort(px.sum(axis=1))[: max(8, len(px) // 8)]
            last = px[k].mean(axis=0)
        base[y] = last
    bare = base[:, None, :] * np.ones((1, W, 1), np.float32)
    over = np.clip(p - bare, 0, 1)
    au = np.clip((over.max(axis=2) - 0.015) * 2.2, 0, 1) * sky
    if exclude:                                          # a nearer thing against the sky (the dish): not aurora
        ex = Image.open(exclude).convert("L").resize((W, H)).filter(ImageFilter.GaussianBlur(6))
        au = au * (1.0 - np.clip(np.asarray(ex, dtype=np.float32) / 60.0, 0, 1))
    # stars are the stars effect's: points too small to be aurora go
    a8 = Image.fromarray((au * 255).astype(np.uint8)).filter(ImageFilter.MedianFilter(5)).filter(ImageFilter.GaussianBlur(1.5))
    rgba = Image.fromarray((np.clip(p, 0, 1) * 255).astype(np.uint8))
    rgba.putalpha(a8)
    os.makedirs(os.path.dirname(out_aurora) or ".", exist_ok=True)
    rgba.save(out_aurora, quality=92, method=6)
    Image.fromarray((np.clip(bare, 0, 1) * 255).astype(np.uint8)).save(out_sky, quality=92, method=6)
    print(f"skyfrom: horizon {horizon}, aurora covers {np.asarray(a8).mean() / 255:.1%}")


def layer(plate, alpha, out, feather=1.5):
    im = Image.open(plate).convert("RGB").resize((W, H), Image.LANCZOS)
    a = Image.open(alpha).convert("L").resize((W, H), Image.LANCZOS)
    if feather:
        a = a.filter(ImageFilter.GaussianBlur(feather))
    im.putalpha(a)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    im.save(out, quality=92, method=6)


def clip(src, out, w, h, fps=None):
    import subprocess
    vf = f"scale={w}:{h}:flags=lanczos,format=yuv420p"
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-i", src, "-vf", vf, "-c:v", "libx264", "-preset", "slow",
           "-crf", "18", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-an"]
    if fps:
        cmd += ["-r", str(fps)]
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    subprocess.run(cmd + [out], check=True)


def rectmask(w, h, x, y, bw, bh, feather, out):
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((x, y, x + bw, y + bh), radius=max(2, feather), fill=255)
    m = m.filter(ImageFilter.GaussianBlur(feather / 2))
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    m.save(out)


def alphamask(src, out, w, h):
    a = Image.open(src).convert("RGBA").getchannel("A").resize((w, h), Image.LANCZOS)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    a.save(out)


def onblack(src, out):
    im = Image.open(src).convert("RGBA")
    bg = Image.new("RGBA", im.size, (0, 0, 0, 255))
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    Image.alpha_composite(bg, im).convert("RGB").save(out)


def main(a):
    if not a:
        sys.exit(__doc__)
    verb, rest = a[0], a[1:]
    if verb == "box" and len(rest) in (6, 7):
        box(rest[0], *map(int, rest[1:5]), rest[5], float(rest[6]) if len(rest) == 7 else 1.0)
    elif verb == "mask" and "--" in rest:
        head, polys = rest[:rest.index("--")], rest[rest.index("--"):]
        groups, cur = [], None
        for t in polys:
            if t == "--":
                cur = []
                groups.append(cur)
            else:
                x, y = t.split(",")
                cur.append((float(x), float(y)))
        mask(int(head[0]), int(head[1]), head[2], groups, int(head[3]) if len(head) > 3 else 0)
    elif verb == "paste" and len(rest) >= 6:
        feather, s = 6, None
        if "--feather" in rest:
            i = rest.index("--feather")
            feather = int(rest[i + 1])
            rest = rest[:i] + rest[i + 2:]
        if "--scale" in rest:
            i = rest.index("--scale")
            s = float(rest[i + 1])
            rest = rest[:i] + rest[i + 2:]
        paste(rest[0], rest[1], rest[2], int(rest[3]), int(rest[4]), rest[5], feather, s or 1.0)
    elif verb == "place" and len(rest) == 5:
        place(rest[0], int(rest[1]), int(rest[2]), float(rest[3]), rest[4])
    elif verb == "hole" and len(rest) == 8:
        hole(rest[0], *map(int, rest[1:5]), float(rest[5]), int(rest[6]), rest[7])
    elif verb == "sky" and len(rest) == 5:
        sky(rest[0], int(rest[1]), rest[2], rest[3], rest[4])
    elif verb == "binarize" and "--fill" in rest:
        rest.remove("--fill")
        binarize.fill = True
        binarize(rest[0], rest[1], *(int(rest[2]), int(rest[3]), float(rest[4])) if len(rest) == 5 else ())
    elif verb == "binarize" and len(rest) in (2, 5):
        binarize(rest[0], rest[1], *(int(rest[2]), int(rest[3]), float(rest[4])) if len(rest) == 5 else ())
    elif verb == "ice" and len(rest) >= 3:
        ice(rest[0], rest[1], [tuple(int(v) for v in b.split(",")) for b in rest[2:]])
    elif verb == "union" and len(rest) >= 2:
        union(rest[0], rest[1:])
    elif verb == "floor" and len(rest) >= 2:
        cl = 0
        if "--close" in rest:
            i = rest.index("--close")
            cl = int(rest[i + 1])
            rest = rest[:i] + rest[i + 2:]
        ex = None
        if "--except" in rest:
            i = rest.index("--except")
            ex = rest[i + 1]
            rest = rest[:i] + rest[i + 2:]
        floor(rest[0], rest[1], int(rest[2]) if len(rest) > 2 else 40, cl, ex)
    elif verb == "skyfrom" and len(rest) in (4, 6):
        ex = None
        if "--except" in rest:
            i = rest.index("--except")
            ex = rest[i + 1]
            rest = rest[:i] + rest[i + 2:]
        skyfrom(*rest, exclude=ex)
    elif verb == "compose" and len(rest) >= 4:
        gr = 6
        if "--grow" in rest:
            i = rest.index("--grow")
            gr = int(rest[i + 1])
            rest = rest[:i] + rest[i + 2:]
        compose(rest[0], rest[1], rest[2], rest[3:], gr)
    elif verb == "layer" and len(rest) >= 3:
        fe = 1.5
        if "--feather" in rest:
            i = rest.index("--feather")
            fe = float(rest[i + 1])
            rest = rest[:i] + rest[i + 2:]
        layer(rest[0], rest[1], rest[2], fe)
    elif verb == "clip" and len(rest) in (4, 5):
        clip(rest[0], rest[1], int(rest[2]), int(rest[3]), int(rest[4]) if len(rest) == 5 else None)
    elif verb == "rectmask" and len(rest) == 8:
        rectmask(*map(int, rest[:7]), rest[7])
    elif verb == "alphamask" and len(rest) == 4:
        alphamask(rest[0], rest[1], int(rest[2]), int(rest[3]))
    elif verb == "onblack" and len(rest) == 2:
        onblack(*rest)
    elif verb == "sprite" and len(rest) == 3:
        sprite(rest[0], rest[1], int(rest[2]))
    elif verb == "shadow" and len(rest) in (3, 4, 5):
        shadow(rest[0], rest[1], int(rest[2]), tuple(int(v) for v in rest[3].split(",")) if len(rest) >= 4 else (8, 18, 34),
               float(rest[4]) if len(rest) == 5 else 3.0)
    elif verb == "glow" and len(rest) == 3:
        glow(rest[0], rest[1], int(rest[2]))
    elif verb == "split" and len(rest) >= 2:
        feather = 3
        if "--feather" in rest:
            i = rest.index("--feather")
            feather = int(rest[i + 1])
            rest = rest[:i] + rest[i + 2:]
        split(rest[0], rest[1:], feather)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
