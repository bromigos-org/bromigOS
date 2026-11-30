#!/usr/bin/env python3
"""Paint a prop into a world as its own sprite: a crop of the plate, a mask, an edit on the
lab, then the edited part cut out (docs/worlds.md, "A world's TV").

  set-patch.py crop THEME X Y W H OUT [S]    the world's layers flattened, cut to the box (and
                                             scaled by S, so the edit has pixels to paint with)
  set-patch.py mask W H X Y BW BH OUT [R]    an edit mask the crop's size: transparent where
                                             the edit may paint (the box, corners rounded by R)
  set-patch.py box IN W H X Y BW BH OUT      IN at W x H, cut to the box: the edit's prop on its
                                             own, so a cut-out finds it and not the whole box
  set-patch.py cut CROP EDITED MASK OUT [--feather PX] [--match K] [--soften R] [--alpha CUT]
                                             [--shadow PX] [--keep FILE]
                                             the edit, back at the crop's size, with alpha only
                                             where the mask let it paint, feathered. --match
                                             moves its colours a share K (0..1) toward the
                                             plate's round it, and --soften blurs it by R px,
                                             so a new prop takes the painting's light and
                                             grain. The result is drawn over the plate at the
                                             crop's box (live/world.toml [tv] set and rect).
                                             --alpha CUT[@X,Y] takes the coverage from a cut-out
                                             of the edit (Lucida on the lab, of `box`'s crop,
                                             placed at X,Y) instead of from what the edit
                                             changed: for an edit that repainted its box.
                                             --shadow lays a soft contact shadow PX below it

Each step is a `command` asset in the world's art.toml, so the chain from plate to sprite is
logged with the lab's edit between. Paths are relative to the theme folder (the folder
`bromigos art run` runs commands in).
"""
import glob
import os
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter


def crop(theme, x, y, w, h, out, scale=1.0):
    base = None
    for f in sorted(glob.glob(os.path.join(theme, "backgrounds", "layers", "*.webp"))):
        im = Image.open(f).convert("RGBA")
        base = im if base is None else Image.alpha_composite(base, im)
    if base is None:
        sys.exit(f"{theme}: no backgrounds/layers/*.webp")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    c = base.crop((x, y, x + w, y + h)).convert("RGB")
    if scale != 1.0:
        c = c.resize((round(w * scale), round(h * scale)), Image.LANCZOS)
    c.save(out)


def box(src, w, h, x, y, bw, bh, out):
    im = Image.open(src).convert("RGB").resize((w, h), Image.LANCZOS)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    im.crop((x, y, x + bw, y + bh)).save(out)


def mask(w, h, x, y, bw, bh, out, r=0):
    m = Image.new("RGBA", (w, h), (0, 0, 0, 255))           # opaque: keep as it is
    d = ImageDraw.Draw(m)
    d.rounded_rectangle((x, y, x + bw, y + bh), radius=r, fill=(0, 0, 0, 0))   # transparent: may change
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    m.save(out)


def match(ed, base, inside, ring, k):
    """Move `ed`'s colours inside the mask toward the plate's in the ring round it: each
    channel's mean and spread, a share k (a Reinhard transfer, in RGB)."""
    e = np.asarray(ed, dtype=np.float32)
    b = np.asarray(base, dtype=np.float32)
    i, r = np.asarray(inside) > 127, np.asarray(ring) > 127
    if i.sum() < 16 or r.sum() < 16:
        return ed
    out = e.copy()
    for c in range(3):
        em, es = e[..., c][i].mean(), e[..., c][i].std() + 1e-3
        bm, bs = b[..., c][r].mean(), b[..., c][r].std() + 1e-3
        moved = (e[..., c] - em) * (bs / es) + bm
        out[..., c] = np.where(i, e[..., c] + (moved - e[..., c]) * k, e[..., c])
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


def cut(crop_path, edited, mask_path, out, feather=6, keep=None, k=0.0, soften=0.0, alpha=None, shadow=0):
    base = Image.open(crop_path).convert("RGB")
    ed = Image.open(edited).convert("RGB").resize(base.size, Image.LANCZOS)
    m = Image.open(mask_path).convert("RGBA").resize(base.size, Image.NEAREST)
    may = ImageChops.invert(m.getchannel("A"))               # 255 where the edit could paint
    # only what the edit changed, so the patch's edge melts into the plate it came from
    diff = ImageChops.difference(base, ed).convert("L").point(lambda v: 255 if v > 10 else int(v * 25.5))
    diff = diff.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(2))
    if alpha:                                                # the subject alone, as the cut-out found it
        path, _, at = alpha.partition("@")
        ca = Image.open(path).convert("RGBA").getchannel("A")
        diff = Image.new("L", base.size, 0)
        if at:
            ax, ay = (int(v) for v in at.split(","))
            diff.paste(ca, (ax, ay))
        else:
            diff = ca.resize(base.size, Image.LANCZOS)
    a = ImageChops.multiply(may, diff)
    if feather:
        a = ImageChops.multiply(a, may.filter(ImageFilter.GaussianBlur(feather)))
    if k > 0:
        inside = a.point(lambda v: 255 if v > 127 else 0)
        grown = may.filter(ImageFilter.MaxFilter(31))
        ring = ImageChops.subtract(grown, may)
        ed = match(ed, base, inside, ring, k)
    if soften > 0:
        ed = ed.filter(ImageFilter.GaussianBlur(soften))
    rgba = ed.copy()
    rgba.putalpha(a)
    if shadow:                                               # where it meets what it stands on
        sh = Image.new("L", base.size, 0)
        sh.paste(a, (0, shadow))
        sh = sh.filter(ImageFilter.GaussianBlur(shadow * 1.5)).point(lambda v: int(v * 0.7))
        under = Image.new("RGBA", base.size, (0, 0, 0, 0))
        under.putalpha(sh)
        rgba = Image.alpha_composite(under, rgba)
    bbox = a.getbbox()
    if not bbox:
        sys.exit("cut: the edit changed nothing inside the mask")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    rgba.save(out, lossless=True) if out.endswith(".webp") else rgba.save(out)
    if keep:
        ed.save(keep)
    print(f"cut: alpha box {bbox} of {base.size}")


def main(a):
    if not a:
        sys.exit(__doc__)
    verb = a[0]
    if verb == "crop" and len(a) in (7, 8):
        crop(a[1], *map(int, a[2:6]), a[6], float(a[7]) if len(a) == 8 else 1.0)
    elif verb == "box" and len(a) == 9:
        box(a[1], *map(int, a[2:8]), a[8])
    elif verb == "mask" and len(a) in (8, 9):
        mask(*map(int, a[1:7]), a[7], int(a[8]) if len(a) == 9 else 0)
    elif verb == "cut" and len(a) >= 5:
        opts, rest = {"--feather": "6", "--keep": None, "--match": "0", "--soften": "0", "--alpha": None,
                      "--shadow": "0"}, a[1:]
        for flag in list(opts):
            if flag in rest:
                i = rest.index(flag)
                opts[flag] = rest[i + 1]
                rest = rest[:i] + rest[i + 2:]
        cut(*rest[:4], feather=int(opts["--feather"]), keep=opts["--keep"], k=float(opts["--match"]),
            soften=float(opts["--soften"]), alpha=opts["--alpha"], shadow=int(opts["--shadow"]))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
