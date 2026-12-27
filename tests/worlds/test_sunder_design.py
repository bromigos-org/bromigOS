"""Sunder's design in docs/worlds.md, "Planned worlds", holds every part a world's design has, and
stays provisional (bromigOS#946, as narrowed on 2026-12-27).

The entry is read as a reader sees it: its heading under "Planned worlds", the scene, the keeper's
three states, one line for each reading, the mark, the motto and the TV decision. Its canon blurb is
held to the theme's own `canon` (themes/sunder/theme.toml), word for word, and to the public rules
(AGENTS.md, "Nothing operator-specific"). Its names are working names and its lore review is still
owed: this test checks the entry says so, never that either is done. Standard library only.
"""
import os
import re
import tomllib
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DOC = os.path.join(ROOT, "docs", "worlds.md")
THEME = os.path.join(ROOT, "themes", "sunder", "theme.toml")
HEADING = "### Sunder (provisional)"

# The readings every world's design maps, as the other planned worlds name them (docs/worlds.md,
# "What every world does" and Deepvein's entry), and what Sunder shows for each.
READINGS = {
    "Agents": "salvage rovers",
    "Network": "caravan",
    "Notifications": "heliograph",
    "CPU": "sandstorm",
    "Lab health": "sky",
    "Fills": "salvage crane",
    "VECTOR": "scout drone",
    "Activity": "scrap lizards",
    "Sound": "wind over sand",
    "Lock screen": "cockpit window",
}

# The names the entry keeps as working names until the world bible's owner clears them.
WORKING_NAMES = ["Sunder", "the Spine", "Tamsin Rook", "the Debtor", "salvage rovers", "the Drift",
                 "the motto, \"ONE WRECK'S END · ANOTHER POST'S PART ·\""]


def words(text):
    """The text as one line: Markdown wraps a sentence over several."""
    return " ".join(text.split())


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def entry(lines):
    """(the level-2 heading above Sunder's design, the design's own lines)."""
    start = lines.index(HEADING)
    parent = next(line for line in reversed(lines[:start]) if line.startswith("## "))
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"#{1,3} ", lines[i])), len(lines))
    return parent, lines[start + 1:end]


def bullets(body):
    """{label: its text} for the entry's `- **Label:** text` lines, wrapped lines joined."""
    out, label = {}, None
    for line in body:
        found = re.match(r"- \*\*(.+?):\*\* (.*)", line)
        if found:
            label = found.group(1)
            out[label] = found.group(2)
        elif label and line.startswith("  ") and not line.strip().startswith("-"):
            out[label] += " " + line.strip()
        else:
            label = None
    return {k: words(v) for k, v in out.items()}


def paragraph(body, lead):
    """The paragraph that starts with `**Lead.**`, as one line."""
    start = next(i for i, line in enumerate(body) if line.startswith(f"**{lead}.**"))
    end = next((i for i in range(start, len(body)) if not body[i].strip()), len(body))
    return words(" ".join(body[start:end]))


class SunderDesign(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lines = read(DOC).split("\n")
        cls.parent, cls.body = entry(cls.lines)
        cls.text = words("\n".join(cls.body))
        cls.readings = bullets(cls.body)
        with open(THEME, "rb") as handle:
            cls.theme = tomllib.load(handle)

    def test_it_sits_under_planned_worlds(self):
        self.assertEqual(self.parent, "## Planned worlds")
        planned = self.lines.index("## Planned worlds")
        note = []  # the section's opening note, a blockquote
        for line in self.lines[planned + 1:]:
            if line.startswith(">"):
                note.append(line[1:].strip())
            elif note:
                break
        intro = words(" ".join(note))
        self.assertIn("Sunder's design is here too, marked provisional", intro)

    def test_the_scene_looks_at_the_spine(self):
        scene = paragraph(self.body, "Scene")
        self.assertIn("looking at the Spine", scene)
        self.assertIn("a fallen cruiser's spine", scene)
        self.assertIn("relay mast welded to it", scene)

    def test_tamsin_rooks_three_states(self):
        keeper = paragraph(self.body, "Keeper")
        self.assertTrue(keeper.startswith("**Keeper.** Tamsin Rook"), keeper)
        for state in ("works while you work", "rests against the mast when you're idle",
                      "sleeps under a tarp when the screen locks"):
            self.assertIn(state, keeper)

    def test_every_reading_has_its_creature_or_sign(self):
        for reading, shown in READINGS.items():
            with self.subTest(reading=reading):
                self.assertIn(reading, self.readings)
                self.assertIn(shown, self.readings[reading])
        # the agents' three states, as every world shows them: working, needing you, finished
        agents = self.readings["Agents"]
        self.assertIn("One that needs you", agents)
        self.assertIn("A finished one", agents)

    def test_the_mark_and_the_motto(self):
        self.assertIn("flame welded on hull plate", self.readings["Mark"])
        self.assertIn("tuning gap", self.readings["Mark"])
        self.assertIn("\"ONE WRECK'S END · ANOTHER POST'S PART ·\"", self.readings["Motto"])
        self.assertIn("a working motto", self.readings["Motto"])

    def test_no_tv_and_the_theme_agrees(self):
        tv = self.readings["TV"]
        self.assertTrue(tv.startswith("none."), tv)
        self.assertIn("heliographs already carry the notifications", tv)
        self.assertIn("Sunder has no `[tv]`", tv)
        self.assertNotIn("tv", self.theme)

    def test_the_canon_blurb_is_the_themes_and_public(self):
        start = next(i for i, line in enumerate(self.body) if line.startswith("**Canon blurb.**"))
        quote = []
        for line in self.body[start + 1:]:
            if line.startswith(">"):
                quote.append(line[1:].strip())
            elif quote:
                break
        blurb = words(" ".join(quote))
        self.assertEqual(blurb, words(self.theme["canon"]))
        self.assertIn("Tamsin Rook keeps the Spine", blurb)
        private = {
            "an address": r"\b\d{1,3}(\.\d{1,3}){3}\b",
            "a hostname": r"\b[\w-]+\.(local|lan|internal|home)\b",
            "a Vault path": r"\b(vault|secret/)",
            "a link": r"https?://|www\.",
            "token-like text": r"[A-Za-z0-9_\-]{24,}",
        }
        for what, pattern in private.items():
            with self.subTest(what=what):
                self.assertIsNone(re.search(pattern, blurb, re.IGNORECASE), what)

    def test_unresolved_names_stay_provisional(self):
        self.assertIn("it stays provisional", self.text)
        owed = self.body[next(i for i, line in enumerate(self.body) if line.startswith("**Still owed.**")):]
        cleared = [words(line.strip()[2:]) for line in owed if line.startswith("  - ")]
        for name in WORKING_NAMES:
            with self.subTest(name=name):
                self.assertTrue(any(item.startswith(name) for item in cleared), cleared)
        owed = words(" ".join(owed))
        self.assertIn("Each name below is a working name until the world bible's owner clears it", owed)
        self.assertIn("**Lore review.**", owed)
        self.assertIn("A review of the public lore export doesn't count", owed)


if __name__ == "__main__":
    unittest.main()
