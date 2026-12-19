"""The desktop tour's callouts (tools/screenshots/tour_callouts.py): placed from where the
nested desktop puts the bar, the panels and the window, and refused when one would point at
nothing. No compositor needed: the boxes are hyprctl's answers, made here from Hyprland's own
templates.

The layout below is the hero scene (tools/screenshots/scenes/hero.json) as the committed
picture manual/src/images/desktop-tour.webp shows it (1600x900, here x1.6 to 2560x1440): the
panels' places are the scene's (y below the 34 px bar), their heights read off the picture,
the window is the scene's `at`.

The answers are not written by hand. fixtures/hyprctl-0.57.2.json holds the std::format
templates Hyprland 0.57.2 prints `hyprctl layers -j` and `hyprctl clients -j` with, cut whole
from its binary (the file says which package, its sha256 and when). `answers` fills them with
str.format, which reads {}, {:x}, {{ and }} as std::format does, joins them the way the JSON
nests (a monitor, its levels "0" to "3", each a list of layers) with the trailing commas
trimmed, and parses the text with json.loads: every field the real answer has is there, with
the real types, and nothing else.
"""
import copy
import json
import os
import re
import sys
import tomllib
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools", "screenshots"))
import tour_callouts as TC  # noqa: E402

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "hyprctl-0.57.2.json")) as f:
    HYPRCTL = json.load(f)

SIZE = (2560, 1440)
BAR = (0, 0, 2560, 34)
PANELS = {                      # name: (x, y, w, h)
    "system": (28, 50, 470, 472),
    "network": (28, 536, 470, 259),
    "weather": (28, 814, 470, 295),
    "storage": (28, 1130, 470, 211),
    "lab": (514, 50, 470, 640),
    "workbench": (514, 706, 470, 297),
    "notes": (514, 1022, 470, 266),
}
WINDOW = (1520, 836, 1012, 576)


def _fill(template, args):
    n = len(re.findall(r"\{(?::x)?\}", template.replace("{{", "").replace("}}", "")))
    assert n == len(args), f"the template takes {n} values, given {len(args)}"
    return template.format(*args)


def _trim(text):
    """Hyprland's trimTrailingComma: the last entry's comma goes."""
    return text.rstrip().rstrip(",")


def layer_text(ns, box, pid=100, alpha=1.0):
    x, y, w, h = box
    # address, x, y, w, h, alpha, namespace, pid: the template's order
    return _fill(HYPRCTL["layer"], [0x5612 + x + y, x, y, w, h, alpha, ns, pid])


def layer(ns, box, pid=100, alpha=1.0):
    """One layer as `hyprctl layers -j` lists it."""
    return json.loads(_trim(layer_text(ns, box, pid, alpha)))


def client_text(window, cls="bromigos-preview", mapped=True, hidden=False, visible=None):
    x, y, w, h = window
    b = lambda v: "true" if v else "false"  # noqa: E731
    return _fill(HYPRCTL["client"], [
        0x5613, b(mapped), b(hidden), b(not hidden if visible is None else visible), "true",  # address, mapped, hidden, visible, acceptsInput
        x, y, w, h,                                                # at, size
        "0x5614", '\n        "id": 1,', "normal", "1",          # workspace: address, its id, type, name
        "false", 0,                                                # floating, monitor
        cls, "~/projects/drift-atlas", cls, "kitty",               # class, title, initialClass, initialTitle
        4242, "false", "false", "false", 0, 0, "0", "false",       # pid ... allowedOverFullscreen
        "", "", 0, 0, "false", "", "", "none", "false", 0x99])     # grouped ... stableId


def answers(panels=PANELS, window=WINDOW, clients_text=None):
    """What `hyprctl layers -j` and `hyprctl clients -j` answer on the hero desktop."""
    levels = {"0": [layer_text("wallpaper", (0, 0) + SIZE)],
              "1": [layer_text("waybar", BAR)] + [layer_text("bromigos-widgets", b) for b in panels.values()],
              "2": [], "3": []}
    text = _fill(HYPRCTL["layers_monitor"], ["WAYLAND-1"])
    text += ",".join(_fill(HYPRCTL["layers_level"], [k]) + _trim("".join(v)) + "\n        ]"
                     for k, v in levels.items())
    text = "{" + text + _trim(HYPRCTL["layers_monitor_close"]) + "}"
    clients = "[" + _trim(clients_text if clients_text is not None else client_text(window)) + "]"
    return json.loads(text), json.loads(clients)


class Boxes(unittest.TestCase):
    def test_reads_the_bar_the_panels_and_the_window(self):
        bar, panels, window = TC.boxes(*answers())
        self.assertEqual(bar, BAR)
        self.assertEqual(panels, sorted(PANELS.values()))
        self.assertEqual(window, WINDOW)

    def test_skips_unmapped_layers_and_edit_mode(self):
        layers, clients = answers()
        lvl = layers["WAYLAND-1"]["levels"]["1"]
        lvl.append(layer("bromigos-widgets", (600, 600, 0, 0)))            # not mapped yet
        lvl.append(layer("bromigos-widgets-edit", (0, 34, 2560, 1406)))    # edit mode's overlay
        self.assertEqual(TC.boxes(layers, clients)[1], sorted(PANELS.values()))

    def test_answers_have_hyprlands_fields_and_no_others(self):
        layers, clients = answers()
        lay = layers["WAYLAND-1"]["levels"]["1"][0]
        self.assertEqual(set(lay), {"address", "x", "y", "w", "h", "alpha", "namespace", "pid"})
        self.assertEqual(sorted(layers["WAYLAND-1"]["levels"]), ["0", "1", "2", "3"])
        top = set(re.findall(r'^    "(\w+)":', HYPRCTL["client"], re.M))
        self.assertEqual(set(clients[0]), top)
        self.assertIn("sha256 ", HYPRCTL["_source"])

    def test_a_hidden_or_unmapped_terminal_is_no_window(self):
        layers, _ = answers()
        for kw in ({"hidden": True}, {"mapped": False}):
            _, clients = answers(clients_text=client_text(WINDOW, **kw))
            with self.assertRaisesRegex(ValueError, "no the terminal window"):
                TC.boxes(layers, clients)

    def test_an_invisible_terminal_is_no_window(self):
        layers, _ = answers()
        _, clients = answers(clients_text=client_text(WINDOW, mapped=True, hidden=False, visible=False))
        with self.assertRaisesRegex(ValueError, "no the terminal window"):
            TC.boxes(layers, clients)

    def test_a_fully_transparent_bar_or_panel_is_not_a_target(self):
        layers, clients = answers()
        lvl = layers["WAYLAND-1"]["levels"]["1"]
        bar = next(x for x in lvl if x["namespace"] == "waybar")
        bar["alpha"] = 0.0                                               # fading out, or not yet in
        with self.assertRaisesRegex(ValueError, "no the bar"):
            TC.boxes(layers, clients)
        layers, clients = answers()
        lvl = layers["WAYLAND-1"]["levels"]["1"]
        lvl.append(layer("bromigos-widgets", (1100, 300, 300, 300), alpha=0.0))
        self.assertNotIn((1100, 300, 300, 300), TC.boxes(layers, clients)[1])
        for x in lvl:
            if x["namespace"] == "bromigos-widgets":
                x["alpha"] = 0.0
        with self.assertRaisesRegex(ValueError, "no a panel"):
            TC.boxes(layers, clients)

    def test_refuses_a_desktop_missing_a_piece(self):
        layers, clients = answers()
        no_bar = copy.deepcopy(layers)
        no_bar["WAYLAND-1"]["levels"]["1"] = [x for x in no_bar["WAYLAND-1"]["levels"]["1"]
                                              if x["namespace"] != "waybar"]
        with self.assertRaisesRegex(ValueError, "no the bar"):
            TC.boxes(no_bar, clients)
        with self.assertRaisesRegex(ValueError, "no a panel"):
            TC.boxes(answers(panels={})[0], clients)
        with self.assertRaisesRegex(ValueError, "no the terminal window"):
            TC.boxes(layers, [dict(clients[0], **{"class": "kitty"})])


class Placement(unittest.TestCase):
    def place(self, panels=PANELS, window=WINDOW):
        bar, ps, w = TC.boxes(*answers(panels, window))
        marks = TC.place(SIZE, bar, ps, w)
        return marks, TC.check(marks, SIZE, bar, ps, w), ps

    def test_fits_the_hero_layout(self):
        marks, wrong, _ = self.place()
        self.assertEqual(wrong, [])
        self.assertEqual([c["n"] for c in marks], [1, 2, 3, 4])

    def test_bar_callout_ends_on_the_bar(self):
        one = self.place()[0][0]
        self.assertTrue(TC._inside(one["to"], BAR))
        self.assertGreater(one["at"][0], max(x + w for x, y, w, h in PANELS.values()))   # clear of the panels

    def test_panels_callout_ends_on_a_panel(self):
        two = self.place()[0][1]
        self.assertTrue(TC._inside(two["to"], PANELS["notes"], TC.INSET - 1), two)
        # the old fixed spot, (740, 1310), ended in the empty strip under FIELD NOTES
        self.assertFalse(any(TC._inside((740, 1310), b) for b in PANELS.values()))

    def test_window_and_background_callouts(self):
        marks = self.place()[0]
        self.assertTrue(TC._inside(marks[2]["at"], WINDOW, TC.R + TC.RING))
        self.assertFalse(any(TC._hits(marks[3]["at"], b) for b in [BAR, WINDOW, *PANELS.values()]))

    def test_panels_down_to_the_bottom_get_callout_2_beside_them(self):
        tall = dict(PANELS, notes=(514, 1022, 470, 418), storage=(28, 1130, 470, 310))
        marks, wrong, _ = self.place(tall)
        self.assertEqual(wrong, [])
        two = marks[1]
        self.assertTrue(TC._inside(two["to"], tall["notes"]))
        self.assertGreater(two["at"][0], 984)

    def test_follows_a_moved_layout(self):
        moved = {n: (x + 40, y + 20, w, h - 20) for n, (x, y, w, h) in PANELS.items()}
        window = (1400, 760, 1100, 640)
        marks, wrong, ps = self.place(moved, window)
        self.assertEqual(wrong, [])
        self.assertEqual(marks[0]["at"][0], 984 + 40 + TC.GAP)
        self.assertTrue(any(TC._inside(marks[1]["to"], b) for b in ps))
        self.assertTrue(TC._inside(marks[2]["at"], window, TC.R + TC.RING))

    def test_refuses_a_callout_that_lands_on_nothing(self):
        bar, ps, w = TC.boxes(*answers())
        old = [{"n": 1, "at": (1040, 124), "to": (1040, 17)},          # the fixed spots this replaces
               {"n": 2, "at": (740, 1388), "to": (740, 1310)},
               {"n": 3, "at": (2452, 916), "to": None},
               {"n": 4, "at": (2050, 180), "to": None}]
        wrong = TC.check(old, SIZE, bar, ps, w)
        self.assertEqual(len(wrong), 1, wrong)
        self.assertIn("callout 2's leader ends at (740, 1310), not on a panel", wrong[0])

    def test_refuses_a_leader_across_another_panel(self):
        bar, ps, w = TC.boxes(*answers())
        marks = TC.place(SIZE, bar, ps, w)
        marks[1] = {"n": 2, "at": (749, 1374), "to": (749, 666)}         # up through two panels into LAB
        wrong = TC.check(marks, SIZE, bar, ps, w)
        self.assertEqual(wrong, ["callout 2's leader crosses something on its way"])

    def test_refuses_when_the_background_has_no_room(self):
        bar, ps, _ = TC.boxes(*answers())
        everywhere = (1000, 34, 1560, 1406)                              # a window over all the free screen
        wrong = TC.check(TC.place(SIZE, bar, ps, everywhere), SIZE, bar, ps, everywhere)
        self.assertTrue(any("callout 4" in s for s in wrong), wrong)


class Sources(unittest.TestCase):
    def test_the_placement_code_makes_the_picture_stale(self):
        with open(os.path.join(ROOT, "media.toml"), "rb") as f:
            assets = {a["id"]: a for a in tomllib.load(f)["assets"]}
        self.assertIn("tools/screenshots/tour_callouts.py", assets["desktop-tour"]["sources"])


if __name__ == "__main__":
    unittest.main()
