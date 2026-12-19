"""WORKBENCH's GHOST button: on each project and folder row, ghost's mark with a hover hint
that names ghost and the row's folder; a click starts `bromigos code` (ghost, the coding
agent) in a kitty terminal there.

What the click runs is the real thing's: `bromigos code` is the CLI's command that starts
ghost in the current folder (core/crates/bromigos/src/main.rs, `code_cmd`; checked below
against the source), and kitty's --directory and --hold are its own options (kitty
--help; https://sw.kovidgoyal.net/kitty/invocation/, read 2026-12-18)."""
import os
import re
import unittest
from unittest import mock

import cairo

import plugintest as PT
import draw as D
import panels as P

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROJECTS = [("tide-tables", 0, "main", 2), ("chart-room", 3600, "fix/lamps", 0), ("harbour", 7200, "main", 0)]
FOLDERS = [("music", 12.0), ("scratch", 4.0)]


class Bench(P.WorkbenchPanel):
    """The panel with fixed rows: no scan of this machine's home."""

    def _loop(self):
        self._scan()

    def _scan(self):
        self.projects = [{"path": f"/srv/test/{n}", "name": n, "where": "~/projects", "t": 1_700_000_000 - ago,
                          "branch": b, "changed": c, "ahead": 0, "behind": 0, "subject": "a commit",
                          "days": [1] * 14} for n, ago, b, c in PROJECTS]
        self.folders = [{"path": f"/srv/test/{n}", "name": n, "where": "~", "score": s} for n, s in FOLDERS]
        self.scanned = 1


def ghost_regions(panel):
    return [r for r in panel.regions if (r[4] or "").startswith("Start ghost")]


class GhostButton(unittest.TestCase):
    def setUp(self):
        self.panel = Bench({})

    def test_a_ghost_button_on_every_row_with_buttons(self):
        for cls in ("standard", "tall", "large"):
            for (w, h) in [c[1:3] for c in self.panel.size_classes() if c[0] == cls][0]:
                PT.draw(self.panel, w, h)
                ghosts = ghost_regions(self.panel)
                rows = [r for r in self.panel.regions if (r[4] or "").startswith("Open in nvim (in kitty): ")]
                self.assertTrue(rows, f"{cls} {w}x{h}: no rows drawn")
                self.assertEqual(len(ghosts), len(rows), f"{cls} {w}x{h}: a row without its ghost button")
                for g, nv in zip(ghosts, rows):
                    self.assertIn("coding agent", g[4])
                    self.assertIn("bromigos code", g[4])
                    self.assertEqual(g[4].split(" in ", 1)[1].split(" (")[0], nv[4].split(": ", 1)[1])
                    self.assertTrue(0 <= g[0] and g[0] + g[2] <= w and 0 <= g[1] and g[1] + g[3] <= h)
                    self.assertTrue(callable(g[5]))
                    # beside the row's other buttons, never on top of one
                    for o in self.panel.regions:
                        if o is g or o[5] is None or o[2] >= w / 2:
                            continue
                        overlap = min(g[0] + g[2], o[0] + o[2]) - max(g[0], o[0])
                        vert = min(g[1] + g[3], o[1] + o[3]) - max(g[1], o[1])
                        self.assertFalse(overlap > 0 and vert > 0, f"{cls}: the ghost button covers {o[4][:30]}")

    def test_the_click_starts_bromigos_code_there(self):
        PT.draw(self.panel, 470, 300)
        ghosts = ghost_regions(self.panel)
        self.assertIn("~/projects/tide-tables", ghosts[0][4])
        with mock.patch.object(P.subprocess, "Popen") as popen:
            ghosts[0][5]()
        argv = popen.call_args.args[0]
        self.assertEqual(argv, ["kitty", "--directory", "/srv/test/tide-tables", "--hold", "bromigos", "code"])
        self.assertEqual(popen.call_args.kwargs["cwd"], "/srv/test/tide-tables")
        self.assertTrue(popen.call_args.kwargs["start_new_session"])

    def test_bromigos_code_is_the_cli_s_command(self):
        with open(os.path.join(REPO, "core", "crates", "bromigos", "src", "main.rs")) as f:
            src = f.read()
        self.assertRegex(src, r'b\("code", Verbs::All')
        self.assertIn("Cmd::Code { args } => Ok(code_cmd(&args))", src)

    def test_the_mark_is_drawn(self):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 470, 300)
        self.panel.render(cairo.Context(surf), 470, 300)
        x, y, w, h = [int(v) for v in ghost_regions(self.panel)[0][:4]]
        stride, data = surf.get_stride(), surf.get_data()
        pr, pg, pb = (int(c * 255) for c in D.rgb("phosphor"))
        lit = 0
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                b, g, r = data[yy * stride + xx * 4: yy * stride + xx * 4 + 3]
                lit += abs(r - pr) + abs(g - pg) + abs(b - pb) < 60
        self.assertGreater(lit, 20, "ghost's mark isn't on the button")

    def test_the_header_hint_names_it(self):
        PT.draw(self.panel, 470, 300)
        head = self.panel.regions[0][4]
        self.assertTrue(re.search(r"ghost, the coding agent", head), head)


if __name__ == "__main__":
    unittest.main()
