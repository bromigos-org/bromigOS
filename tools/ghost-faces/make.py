#!/usr/bin/env python3
"""The desktop's ghost faces: round-ready crops of the public roster's portraits.

  tools/ghost-faces/make.py PORTRAITS_DIR [--out desktop/art/ghosts/faces] [--index PUBLIC_INDEX]

PORTRAITS_DIR holds one portrait per public ghost, `<id>.png`, as bromigos.org/ghosts shows
them (https://bromigos.org/ghosts/art/<id>.png, 512 x 512). For each id in the public roster
(lib/bromigos_ghostwords.py ROSTER) it writes `<id>-64.webp` and `<id>-128.webp`: the head and
shoulders cropped square, on the hologram stage colour, ready for a round avatar
(desktop/lib/bromigos_ghostui.py, GhostAvatar). VECTOR's face is his own hologram
(desktop/art/vector-idle.png), the ring and core he projects, not a portrait.

--index: the public ghost index (the fleet's `ghosts/public-index.json`, made from the public
roster only) becomes desktop/art/ghosts/roster.json beside the faces: each ghost's id, callsign,
role and specialties, nothing else, for the roster's ids only. The shift window shows the role.

Only the public roster: an id that isn't in ROSTER is never written, a file in the folder
that isn't in ROSTER is skipped and named, and a word the privacy check refuses
(tools/privacy/private_words.py) stops the run. docs/ASSETS.md has the faces' row.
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
    ap.add_argument("--index", help="the public ghost index, for roster.json (each ghost's role)")
    a = ap.parse_args(argv)
    words = P.Finder()
    for gid, callsign in W.ROSTER.items():
        why = words.search(f"{gid} {callsign}")
        if why:
            sys.exit(f"make.py: the roster holds {why}; refusing")
    os.makedirs(a.out, exist_ok=True)
    for f in sorted(os.listdir(a.portraits)):
        gid = os.path.splitext(f)[0]
        if f.endswith(".png") and gid not in W.ROSTER:
            print(f"skipped {f}: not in the public roster", file=sys.stderr)
    made = []
    for gid in W.ROSTER:
        if gid == "vector":
            im = Image.open(os.path.join(ROOT, "desktop", "art", "vector-idle.png"))
            made += write(face(im, VECTOR_CROP), a.out, gid)
            continue
        src = os.path.join(a.portraits, f"{gid}.png")
        if not os.path.exists(src):
            sys.exit(f"make.py: no portrait for {gid} ({src})")
        im = Image.open(src)
        w, h = im.size
        box = (round(CROP[0] * w), round(CROP[1] * h), round(CROP[2] * w), round(CROP[3] * h))
        made += write(face(im, box), a.out, gid)
    print(f"{len(made)} faces in {a.out}")
    if a.index:
        roster(a.index, os.path.join(os.path.dirname(a.out), "roster.json"), words)
    return 0


def roster(index, out, words):
    """roster.json: the public index's id, callsign, role and specialties, for ROSTER's ids."""
    import json
    with open(index, encoding="utf-8") as f:
        d = json.load(f)
    ghosts = [{k: g[k] for k in ("id", "callsign", "role", "specialties") if k in g}
              for g in d.get("ghosts") or [] if isinstance(g, dict) and g.get("id") in W.ROSTER]
    doc = {"schema": 1, "identity_version": d.get("identity_version"),
           "source": "the public ghost index (wolfpack and network only), as bromigos.org/ghosts shows them",
           "ghosts": ghosts}
    text = json.dumps(doc, indent=1, ensure_ascii=False)
    why = words.search(text)
    if why:
        sys.exit(f"make.py: the index holds {why}; refusing")
    with open(out, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    print(f"{len(ghosts)} roles in {out}")


if __name__ == "__main__":
    sys.exit(main())
