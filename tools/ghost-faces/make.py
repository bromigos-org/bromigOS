#!/usr/bin/env python3
"""The desktop's ghost faces: round-ready crops of the cast's portraits.

  tools/ghost-faces/make.py PORTRAITS_DIR [--out desktop/art/ghosts/faces]

PORTRAITS_DIR holds one portrait per ghost of the cast, `<id>.png` (512 x 512; the cast is
desktop/art/ghosts/cast.json, the same as lib/bromigos_ghostwords.py CAST). For each cast id with a
portrait it writes `<id>-64.webp` and `<id>-128.webp`: the head and shoulders cropped square, on
the hologram stage colour, ready for a round avatar (desktop/lib/bromigos_ghostui.py,
GhostAvatar). A ghost with no portrait yet is named and skipped: the screens show its job's mark
until it has one. VECTOR's face is his own hologram (desktop/art/vector-idle.png), the ring and
core he projects, not a portrait.

Only the cast: an id that isn't in CAST is never written, a file in the folder that isn't in
CAST is skipped and named, and a word the privacy check refuses (tools/privacy/private_words.py)
stops the run. docs/ASSETS.md has the faces' row.
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(ROOT, "lib"), os.path.join(ROOT, "tools", "privacy")]

import bromigos_ghostwords as W  # noqa: E402
import private_words as P  # noqa: E402

SIZES = (64, 128)
STAGE = (3, 7, 3)                 # the hologram stage (GHOST_UI.md `stage`)
# the portraits' head and shoulders: a square from 18% to 82% across, 3% to 67% down
CROP = (0.18, 0.03, 0.82, 0.67)
# VECTOR's construct in vector-idle.png (268 x 400): the ring and its core
VECTOR_CROP = (22, 44, 246, 268)


def face(im, box):
    from PIL import Image
    im = im.convert("RGBA")
    floor = Image.new("RGBA", im.size, STAGE + (255,))
    floor.alpha_composite(im)
    return floor.crop(box).convert("RGB")


def write(img, out, gid):
    from PIL import Image
    paths = []
    for s in SIZES:
        p = os.path.join(out, f"{gid}-{s}.webp")
        img.resize((s, s), Image.LANCZOS).save(p, "WEBP", quality=88, method=6)
        paths.append(p)
    return paths


def main(argv=None):
    from PIL import Image
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("portraits")
    ap.add_argument("--out", default=os.path.join(ROOT, "desktop", "art", "ghosts", "faces"))
    a = ap.parse_args(argv)
    words = P.Finder()
    for gid, callsign in W.ROSTER.items():
        why = words.search(f"{gid} {callsign}")
        if why:
            sys.exit(f"make.py: the roster holds {why}; refusing")
    os.makedirs(a.out, exist_ok=True)
    for f in sorted(os.listdir(a.portraits)):
        gid = os.path.splitext(f)[0]
        if f.endswith(".png") and gid not in W.CAST:
            print(f"skipped {f}: not in the cast", file=sys.stderr)
    made = []
    for gid in W.ROSTER:
        if gid == "vector":
            im = Image.open(os.path.join(ROOT, "desktop", "art", "vector-idle.png"))
            made += write(face(im, VECTOR_CROP), a.out, gid)
            continue
        src = os.path.join(a.portraits, f"{gid}.png")
        if not os.path.exists(src):
            print(f"no portrait yet for {W.ROSTER[gid]} ({src}): its job's mark shows", file=sys.stderr)
            continue
        im = Image.open(src)
        w, h = im.size
        box = (round(CROP[0] * w), round(CROP[1] * h), round(CROP[2] * w), round(CROP[3] * h))
        made += write(face(im, box), a.out, gid)
    print(f"{len(made)} faces in {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
