"""Rosé Pine's colours (themes/rose-pine/) against Rosé Pine's own palette.

Every hex in colors.toml must be a colour of the main palette, named at the start of its
comment, or a mix that its comment spells out as "base with N% <colour>". The licence beside
the theme must be upstream's, word for word.

PALETTE and COPYRIGHT were recorded on 2 Dec 2026 from the npm package @rose-pine/palette
4.0.1 (https://registry.npmjs.org/@rose-pine/palette/-/palette-4.0.1.tgz, sha1
cfa635e69a4ba02028c888425be4aa9ed9a8dfe0, built from git 7d950f087d1f9be28fae7a4169d108b38256212b
of https://github.com/rose-pine/palette): the main palette is the `--rp-*` block of
dist/css/rose-pine.css, the copyright line is line 3 of its `license` file.
"""
import re
import unittest
from pathlib import Path

THEME = Path(__file__).resolve().parents[2] / "themes" / "rose-pine"

PALETTE = {
    "base": "#191724",
    "surface": "#1f1d2e",
    "overlay": "#26233a",
    "muted": "#6e6a86",
    "subtle": "#908caa",
    "text": "#e0def4",
    "love": "#eb6f92",
    "gold": "#f6c177",
    "rose": "#ebbcba",
    "pine": "#31748f",
    "foam": "#9ccfd8",
    "iris": "#c4a7e7",
    "highlight low": "#21202e",
    "highlight med": "#403d52",
    "highlight high": "#524f67",
}
COPYRIGHT = "Copyright (c) mvllow"

LINE = re.compile(r'^\s*(\w+)\s*=\s*"(#[0-9a-fA-F]{6})"\s*(?:#\s*(.*))?$')
MIX = re.compile(r"base with (\d+)% (\w+)")


def rgb(h):
    return [int(h[i:i + 2], 16) for i in (1, 3, 5)]


def mix(a, b, share):
    return "#" + "".join("%02x" % round(x * (1 - share) + y * share)
                         for x, y in zip(rgb(a), rgb(b)))


def expected(comment):
    """The hex a comment names, or None when it names nothing."""
    m = MIX.match(comment)
    if m:
        other = "#000000" if m[2] == "black" else PALETTE.get(m[2])
        return other and mix(PALETTE["base"], other, int(m[1]) / 100)
    for name in sorted(PALETTE, key=len, reverse=True):
        if re.match(re.escape(name) + r"\b", comment):
            return PALETTE[name]
    return None


class Palette(unittest.TestCase):
    def test_every_hex_is_the_colour_its_comment_names(self):
        seen = 0
        for n, line in enumerate((THEME / "colors.toml").read_text().splitlines(), 1):
            m = LINE.match(line)
            if not m:
                continue
            key, hexa, comment = m[1], m[2].lower(), (m[3] or "")
            seen += 1
            with self.subTest(line=n, key=key):
                want = expected(comment)
                self.assertIsNotNone(want, f"{key}: the comment names no Rosé Pine colour")
                self.assertEqual(hexa, want)
        self.assertGreater(seen, 20)

    def test_theme_toml_holds_no_hex_of_its_own(self):
        self.assertIsNone(re.search(r'"#[0-9a-fA-F]{6}"', (THEME / "theme.toml").read_text()))

    def test_a_wrong_hex_or_an_unnamed_one_is_caught(self):
        self.assertEqual(expected("rose"), "#ebbcba")
        self.assertNotEqual(expected("rose"), "#ea9a97")  # Moon's rose, not main's
        self.assertEqual(expected("highlight med"), "#403d52")
        self.assertEqual(expected("base with 30% black"), "#121019")
        self.assertIsNone(expected("a nice pink"))


class Licence(unittest.TestCase):
    def test_the_licence_is_upstreams_mit_with_its_copyright_line(self):
        lines = (THEME / "LICENSE-rose-pine").read_text().splitlines()
        self.assertEqual(lines[0], "MIT License")
        self.assertEqual(lines[2], COPYRIGHT)


if __name__ == "__main__":
    unittest.main()
