"""Gruvbox's colours (themes/gruvbox/) against Gruvbox's own palette.

Every hex in colors.toml must be a colour of Gruvbox's palette, named at the start of its
comment by upstream's name (https://github.com/morhetz/gruvbox, the palette in its README:
dark0_hard, bright_orange, gray_245, …), or a mix that its comment spells out as
"dark0 with N% <colour>".

PALETTE was recorded on 2 Dec 2026 from the npm package gruvbox 1.1.2
(https://registry.npmjs.org/gruvbox/-/gruvbox-1.1.2.tgz, sha1
bc966ea05574b5c630759b4f7a8c60854602eb36, MIT): its index.js holds upstream's palette in
camel case (dark0Hard, brightOrange, gray245, …), written here in upstream's own snake case.
PYGMENTS_DARK was recorded the same day from Pygments 2.21.0's port of the dark theme
(pygments/styles/gruvbox.py in pygments-2.21.0-py3-none-any.whl, sha256
2363c69b61c4a97c838da3b130dcd6468f4848992b21a82f2a63ec34377137d9), a second, independent
copy of the colours it uses: the two must agree.
"""
import re
import tomllib
import unittest
from pathlib import Path

THEME = Path(__file__).resolve().parents[2] / "themes" / "gruvbox"

PALETTE = {
    "dark0_hard": "#1d2021",
    "dark0": "#282828",
    "dark0_soft": "#32302f",
    "dark1": "#3c3836",
    "dark2": "#504945",
    "dark3": "#665c54",
    "dark4": "#7c6f64",
    "gray_245": "#928374",
    "gray_244": "#928374",
    "light0_hard": "#f9f5d7",
    "light0": "#fbf1c7",
    "light0_soft": "#f2e5bc",
    "light1": "#ebdbb2",
    "light2": "#d5c4a1",
    "light3": "#bdae93",
    "light4": "#a89984",
    "bright_red": "#fb4934",
    "bright_green": "#b8bb26",
    "bright_yellow": "#fabd2f",
    "bright_blue": "#83a598",
    "bright_purple": "#d3869b",
    "bright_aqua": "#8ec07c",
    "bright_orange": "#fe8019",
    "neutral_red": "#cc241d",
    "neutral_green": "#98971a",
    "neutral_yellow": "#d79921",
    "neutral_blue": "#458588",
    "neutral_purple": "#b16286",
    "neutral_aqua": "#689d6a",
    "neutral_orange": "#d65d0e",
    "faded_red": "#9d0006",
    "faded_green": "#79740e",
    "faded_yellow": "#b57614",
    "faded_blue": "#076678",
    "faded_purple": "#8f3f71",
    "faded_aqua": "#427b58",
    "faded_orange": "#af3a03",
}
# the dark theme's colours in Pygments' port, by the upstream name they stand for
PYGMENTS_DARK = {
    "dark0": "#282828",          # background_color
    "dark0_soft": "#32302f",
    "dark1": "#3c3836",
    "dark4": "#7c6f64",
    "gray_245": "#928374",       # Comment
    "light0": "#fbf1c7",
    "light1": "#ebdbb2",         # highlight_color
    "light4": "#a89984",
    "bright_red": "#fb4934",     # Keyword
    "bright_green": "#b8bb26",   # String
    "bright_yellow": "#fabd2f",  # Name.Attribute
    "bright_blue": "#83a598",    # Name.Variable
    "bright_purple": "#d3869b",  # Number
    "bright_aqua": "#8ec07c",    # Name.Function
    "bright_orange": "#fe8019",  # Name.Builtin
}

# One `key = "value"  # comment` line, the value in either kind of TOML string quote.
LINE = re.compile(r"""^\s*([\w-]+)\s*=\s*(["'])(#[^"']*)\2\s*(?:#\s*(.*))?$""")
MIX = re.compile(r"dark0 with (\d+)% (\w+)")


def rgb(h):
    return [int(h[i:i + 2], 16) for i in (1, 3, 5)]


def mix(a, b, share):
    return "#" + "".join("%02x" % round(x * (1 - share) + y * share)
                         for x, y in zip(rgb(a), rgb(b)))


def expected(comment):
    """The hex a comment names, or None when it names nothing."""
    m = MIX.match(comment)
    if m:
        other = PALETTE.get(m[2])
        return other and mix(PALETTE["dark0"], other, int(m[1]) / 100)
    for name in sorted(PALETTE, key=len, reverse=True):
        if re.match(re.escape(name) + r"\b", comment):
            return PALETTE[name]
    return None


def strings(value, path=()):
    """(key path, string) for every string in a parsed TOML value."""
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from strings(v, path + (k,))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from strings(v, path + (i,))


def annotated(text):
    """(line number, key, colour, comment) for each one-colour line of a colors.toml."""
    found = []
    for n, line in enumerate(text.splitlines(), 1):
        m = LINE.match(line)
        if m:
            found.append((n, m[1], m[3], m[4] or ""))
    return found


SENTINEL = "#sentinel"


def assignment(text, n):
    """The key path that line n's colour is assigned to in the parsed TOML, or None when the
    line assigns nothing of its own (it sits inside a multi-line string, say). Found by
    swapping the line's colour for SENTINEL and seeing which one value changes."""
    lines = text.splitlines(keepends=True)
    line = lines[n - 1]
    m = LINE.match(line.rstrip("\r\n"))
    lines[n - 1] = line[:m.start(3)] + SENTINEL + line[m.end(3):]
    try:
        after = dict(strings(tomllib.loads("".join(lines))))
    except tomllib.TOMLDecodeError:
        return None
    before = dict(strings(tomllib.loads(text)))
    changed = [p for p in before.keys() | after.keys() if before.get(p) != after.get(p)]
    if len(changed) == 1 and before.get(changed[0]) == m[3] and after.get(changed[0]) == SENTINEL:
        return changed[0]
    return None


def problems(text):
    """What is wrong with a colors.toml's colours, as a list of sentences; [] when nothing."""
    parsed = {p: v for p, v in strings(tomllib.loads(text)) if v.startswith("#")}
    claimed = set()
    wrong = []
    for n, key, colour, comment in annotated(text):
        path = assignment(text, n)
        if path is None:
            wrong.append(f"line {n}, {key}: not a TOML assignment of its own")
            continue
        claimed.add(path)
        want = expected(comment)
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", colour):
            wrong.append(f"line {n}, {key}: {colour} is not a six-digit hex")
        elif want is None:
            wrong.append(f"line {n}, {key}: the comment names no Gruvbox colour")
        elif colour.lower() != want:
            wrong.append(f"line {n}, {key}: {colour} is not {want}, the colour its comment names")
    for path in sorted(parsed.keys() - claimed, key=str):
        wrong.append(f"{'.'.join(map(str, path))} = {parsed[path]!r} is not on a line of its own"
                     " with a comment")
    return wrong


def hexes(text):
    """Every string in a TOML file, however it is quoted or escaped, that is a hex colour."""
    return [v for _, v in strings(tomllib.loads(text))
            if re.fullmatch(r"#(?:[0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})", v.strip())]


class Palette(unittest.TestCase):
    def test_every_hex_is_the_colour_its_comment_names(self):
        text = (THEME / "colors.toml").read_text()
        self.assertEqual(problems(text), [])
        self.assertGreater(len(annotated(text)), 20)

    def test_the_two_recorded_copies_of_the_palette_agree(self):
        for name, colour in PYGMENTS_DARK.items():
            with self.subTest(name=name):
                self.assertEqual(PALETTE[name], colour)

    def test_the_theme_is_dark_at_medium_contrast(self):
        text = (THEME / "colors.toml").read_text()
        self.assertEqual(tomllib.loads(text)["background"], PALETTE["dark0"])
        self.assertEqual(tomllib.loads((THEME / "theme.toml").read_text())["mode"], "dark")

    def test_an_off_palette_colour_is_caught_however_it_is_written(self):
        good = 'gold = "#fabd2f"  # bright_yellow\n'
        self.assertEqual(problems(good), [])
        self.assertEqual(problems("gold = '#fabd2f'  # bright_yellow\n"), [])
        for bad in ("gold = '#123456'\n",                            # single quotes, no comment
                    "gold = '#123456'  # bright_yellow\n",           # single quotes, wrong hex
                    'gold = "#d79921"  # bright_yellow\n',           # neutral, not bright
                    'gold = """#123456"""\n',                        # multi-line string
                    'ink = { gold = "#123456" }  # bright_yellow\n',  # inline table
                    'golds = ["#fabd2f", "#123456"]  # bright_yellow\n',
                    '"gold" = "#123456"  # bright_yellow\n',         # quoted key
                    # an annotated line inside a multi-line string can't vouch for a real
                    # colour of the same value written elsewhere
                    'note = """\ngold = "#fabd2f"  # bright_yellow\n"""\nink = { gold = "#fabd2f" }\n',
                    'gold = "#fb2"  # bright_yellow\n'):             # short hex
            with self.subTest(bad=bad):
                self.assertNotEqual(problems(bad), [])

    def test_theme_toml_holds_no_hex_of_its_own(self):
        self.assertEqual(hexes((THEME / "theme.toml").read_text()), [])

    def test_a_hex_in_theme_toml_is_caught_however_it_is_written(self):
        self.assertEqual(hexes('name = "Gruvbox"\nmode = "dark"\n'), [])
        for bad in ('accent = "#fe8019"\n', "accent = '#fe8019'\n", 'accent = "\\u0023fe8019"\n',
                    'accent = "#F81"\n', 'accent = """#fe8019"""\n', 'ink = { accent = "#fe8019" }\n',
                    'inks = ["#fe8019"]\n', "accent = '#fe801980'\n"):
            with self.subTest(bad=bad):
                self.assertNotEqual(hexes(bad), [])

    def test_a_wrong_hex_or_an_unnamed_one_is_caught(self):
        self.assertEqual(expected("dark0"), "#282828")
        self.assertEqual(expected("dark0_hard, below"), "#1d2021")  # the longer name wins
        self.assertEqual(expected("gray_245"), "#928374")
        self.assertEqual(expected("dark0 with 25% neutral_red"), "#512725")
        self.assertIsNone(expected("dark0 with 25% crimson"))
        self.assertIsNone(expected("a warm orange"))


if __name__ == "__main__":
    unittest.main()
