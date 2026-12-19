"""Draws the WORKBENCH panel offscreen with demo.py's made-up projects and folders, to a PNG:
the picture of its rows and their buttons (NVIM, >_, DIR and ghost's mark, which starts
ghost, the coding agent). Nothing on this machine is read.

    python3 widgets/tests/render_workbench.py OUT.png [W H]     (default 470 x 300, its start size)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plugintest  # noqa: E402,F401  (a throwaway config home, the import path)

os.environ["BROMIGOS_WIDGETS_DEMO"] = "1"
import cairo  # noqa: E402

import demo  # noqa: E402,F401  made-up readings
import panels as P  # noqa: E402


def main(argv):
    if len(argv) not in (1, 3):
        sys.exit(__doc__)
    out = argv[0]
    w, h = (int(argv[1]), int(argv[2])) if len(argv) == 3 else (470, 300)
    panel = P.WorkbenchPanel({})
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surf)
    panel.render(cr, w, h)
    surf.write_to_png(out)
    print(out)


if __name__ == "__main__":
    main(sys.argv[1:])
