#!/usr/bin/env python3
"""The docs' pictures of the panels on their own, drawn offscreen like render.py's.

  tools/screenshots/panel-pictures.py OUTDIR [--only ID[,ID…]] [--list] [--no-check]

The same renderer, outputs and check as tools/screenshots/render.py (this imports it and
runs its main with these pictures instead of its own):

  panels-cinder       the six panels in two columns, in Cinder's colours

The panels are drawn by the widgets themselves (bromigos_previews.panels: plugins.make,
Panel.render) with demo readings, in a throwaway home wearing the theme. Nothing opens a
window. Needs what render.py needs.
"""
import os
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
import render as R  # noqa: E402

PV = R.PV
R.SHOTS[:] = []                                 # only this file's pictures

# the six panels in two columns, as docs/widgets.md shows them
PANEL_COLUMNS = (("system", "network", "storage"), ("workbench", "weather", "shortcuts"))


@R.shot("panels-cinder", "The panels in Cinder",
      "SYSTEM, NETWORK and STORAGE beside WORKBENCH, WEATHER and SHORTCUTS, drawn by the widgets in Cinder's "
      "colours with demo readings, on Cinder's soot.")
def _panels_cinder(ctx, m):
    from PIL import Image
    box = ctx.box("cinder")
    names = [n for col in PANEL_COLUMNS for n in col]
    sizes = PV.panels(box, ctx.log, {"panels": [{"name": n} for n in names]})
    missing = sorted(set(names) - set(sizes))
    if missing:
        raise RuntimeError(f"panels missing: {missing}")
    pad, gap = 32, 24
    cols = [[(n, sizes[n]) for n in col] for col in PANEL_COLUMNS]
    cw = [max(w for _, (w, _h) in c) for c in cols]
    hs = [sum(h for _, (_w, h) in c) + gap * (len(c) - 1) for c in cols]
    sheet = Image.new("RGBA", (2 * pad + sum(cw) + gap, 2 * pad + max(hs)), (9, 6, 6, 255))   # soot (colors.toml)
    x = pad
    for c, w in zip(cols, cw):
        y = pad
        for n, (_pw, ph) in c:
            sheet.alpha_composite(Image.open(os.path.join(box.out, f"{n}.png")).convert("RGBA"), (x, y))
            y += ph + gap
        x += w + gap
    sheet.convert("RGB").save(m)


if __name__ == "__main__":
    sys.exit(R.main())
