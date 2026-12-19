#!/usr/bin/env python3
"""Checks an offscreen run of the theme switcher (tools/theme-switcher/render.sh OUTDIR):

  - every shipped theme (themes/* in this checkout) has a preview in OUTDIR/previews,
    1280x720, drawn from every piece (the live layer's frame, the bar, the SYSTEM and
    NETWORK panels, the terminal) and not blank; a nested one captured at the size it
    asked for (the whole desktop, not its top-left corner);
  - every preview differs from every other where the theme shows: the bar and the SYSTEM
    panel (the den is the same behind every colour theme, so the whole picture can be
    close between two of them). Only a pair declared in SAME_PALETTE may match, and then
    its two colors.toml must hold one palette;
  - the switcher was drawn at each size given, at that size.

  tools/theme-switcher/check.py OUTDIR [WxH …]     (default sizes: render.sh's four)

Exit 0 when everything passes; one line per check.
"""
import glob
import itertools
import json
import os
import re
import sys
import tomllib

try:
    from PIL import Image, ImageChops, ImageStat
except ImportError:     # declared(), palette() and closest() need no pictures
    Image = ImageChops = ImageStat = None

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", ".."))
SIZES = ["1366x768", "1920x1080", "2560x1440", "3440x1440"]
PIECES = {"background", "bar", "panel:system", "panel:network", "terminal"}
# where a preview wears the theme, in the saved 1280x720 picture: the bar, the SYSTEM panel
REGIONS = [(0, 0, 1280, 22), (19, 34, 331, 345)]
MIN_DIFF = 2.0
# Themes that wear one palette on purpose: Wick · Mire is the den in Mire's colours, its
# colors.toml a copy of Mire's (docs/theming.md, "The den in a world's colours"). Their
# previews may match; every other pair must still differ by MIN_DIFF.
SAME_PALETTE = {frozenset({"mire", "wick-mire"})}


def declared(a, b):
    """True when themes a and b are declared to share one palette."""
    return frozenset((a, b)) in SAME_PALETTE


def palette(theme, root=ROOT):
    """A theme's colours, as its colors.toml holds them (comments left out)."""
    with open(os.path.join(root, "themes", theme, "colors.toml"), "rb") as f:
        return tomllib.load(f)


def closest(diffs):
    """The closest pair that is not declared, as (difference, a, b), from {(a, b): difference};
    None when every pair is declared."""
    worst = None
    for (a, b), d in sorted(diffs.items()):
        if declared(a, b):
            continue
        if worst is None or d < worst[0]:
            worst = (d, a, b)
    return worst


def difference(a, b):
    """How far apart two previews are where the theme shows: the mean difference per channel in
    the closer of REGIONS (needs Pillow)."""
    return min(sum(ImageStat.Stat(ImageChops.difference(a.crop(r), b.crop(r))).mean) / 3 for r in REGIONS)


def colour_rules(diffs, root, check):
    """The all-pairs colour check on the measured differences, {(a, b): difference}: a declared
    pair passes while its two colors.toml hold one palette, and the closest other pair must
    differ by MIN_DIFF. check(ok, what) reports each line."""
    for a, b in sorted(tuple(sorted(p)) for p in SAME_PALETTE):
        if (a, b) in diffs:
            same = palette(a, root) == palette(b, root)
            check(same, f"{a} and {b} may match: one palette on purpose "
                        f"(their colors.toml {'equal' if same else 'differ'})")
    worst = closest(diffs)
    if worst:
        check(worst[0] >= MIN_DIFF, f"every preview differs from every other in the theme's colours "
                                    f"(closest: {worst[1]} and {worst[2]}, {worst[0]:.1f} >= {MIN_DIFF})")


def main(root=ROOT):
    out = sys.argv[1]
    sizes = sys.argv[2:] or SIZES
    fails = []

    def check(ok, what):
        print(f"{'PASS' if ok else 'FAIL'}  {what}")
        if not ok:
            fails.append(what)

    themes = sorted(os.path.basename(d.rstrip("/")) for d in glob.glob(os.path.join(root, "themes", "*/"))
                    if os.path.exists(os.path.join(d, "colors.toml")))
    previews = {}
    for t in themes:
        found = [p for p in glob.glob(os.path.join(out, "previews", f"{t}-*.jpg"))
                 if re.fullmatch(re.escape(t) + r"-[0-9a-f]{12}\.jpg", os.path.basename(p))]
        check(len(found) == 1, f"{t}: one preview ({len(found)} found)")
        if not found:
            continue
        p = found[0]
        im = Image.open(p).convert("RGB")
        check(im.size == (1280, 720), f"{t}: 1280x720 ({im.size[0]}x{im.size[1]})")
        lum = ImageStat.Stat(im.convert("L")).mean[0]
        check(lum > 8, f"{t}: not blank (mean light {lum:.1f})")
        try:
            with open(os.path.splitext(p)[0] + ".json") as f:
                meta = json.load(f)
        except (OSError, ValueError):
            meta = {}
        if meta.get("desktop") == "nested":     # the whole desktop, not a corner of it
            check(meta.get("captured") == meta.get("size"),
                  f"{t}: captured at the size asked for ({meta.get('captured')}, asked {meta.get('size')})")
        missing = PIECES - set(meta.get("pieces", []))
        check(not missing, f"{t}: every piece drawn" + (f" (missing {', '.join(sorted(missing))}; "
                                                        f"{'; '.join(meta.get('notes', []))})" if missing else
                                                        f" ({meta.get('background')}, {meta.get('seconds')} s)"))
        previews[t] = im
    diffs = {}
    for a, b in itertools.combinations(sorted(previews), 2):
        diffs[(a, b)] = difference(previews[a], previews[b])
    colour_rules(diffs, root, check)
    for s in sizes:
        p = os.path.join(out, f"switcher-{s}.png")
        if not os.path.exists(p):
            check(False, f"switcher at {s}: {p} missing")
            continue
        with Image.open(p) as image:
            w, h = image.size
        check(f"{w}x{h}" == s, f"switcher at {s}: drawn at {w}x{h}")
    print(f"{len(fails)} failed" if fails else "all passed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
