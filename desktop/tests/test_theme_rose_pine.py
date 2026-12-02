"""Rosé Pine's colours (themes/rose-pine/) against Rosé Pine's own palette.

Every hex in colors.toml must be a colour of the main palette, named at the start of its
comment, or a mix that its comment spells out as "base with N% <colour>". The licence beside
the theme must be upstream's, word for word.

PALETTE and COPYRIGHT were recorded on 2 Dec 2026 from the npm package @rose-pine/palette
4.0.1 (https://registry.npmjs.org/@rose-pine/palette/-/palette-4.0.1.tgz, sha1
cfa635e69a4ba02028c888425be4aa9ed9a8dfe0, built from git 7d950f087d1f9be28fae7a4169d108b38256212b
of https://github.com/rose-pine/palette): the main palette is the `--rp-*` block of
dist/css/rose-pine.css, LICENCE is its `license` file (sha256 LICENCE_SHA256), whose line 3
is the copyright line.
"""
import hashlib
import re
import tomllib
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
LICENCE_SHA256 = "0e691132d5d92a848a1688b90fd4c662f62f78f3bd550ba46826ec31ec98fc70"
LICENCE = """MIT License

Copyright (c) mvllow

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

# One `key = "value"  # comment` line, the value in either kind of TOML string quote.
LINE = re.compile(r"""^\s*([\w-]+)\s*=\s*(["'])(#[^"']*)\2\s*(?:#\s*(.*))?$""")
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
            wrong.append(f"line {n}, {key}: the comment names no Rosé Pine colour")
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

    def test_an_off_palette_colour_is_caught_however_it_is_written(self):
        good = 'gold = "#f6c177"  # gold\n'
        self.assertEqual(problems(good), [])
        self.assertEqual(problems("gold = '#f6c177'  # gold\n"), [])
        for bad in ("gold = '#123456'\n",                   # single quotes, no comment
                    "gold = '#123456'  # gold\n",           # single quotes, wrong hex
                    'gold = """#123456"""\n',               # multi-line string
                    'ink = { gold = "#123456" }  # gold\n',  # inline table
                    'golds = ["#f6c177", "#123456"]  # gold\n',
                    '"gold" = "#123456"  # gold\n',         # quoted key
                    # an annotated line inside a multi-line string can't vouch for a real
                    # colour of the same value written elsewhere
                    'note = """\ngold = "#f6c177"  # gold\n"""\nink = { gold = "#f6c177" }\n',
                    'note = """\ngold = "#f6c177"  # gold\n"""\ninks = ["#f6c177"]\n',
                    'gold = "#f6c"  # gold\n'):             # short hex
            with self.subTest(bad=bad):
                self.assertNotEqual(problems(bad), [])

    def test_theme_toml_holds_no_hex_of_its_own(self):
        self.assertEqual(hexes((THEME / "theme.toml").read_text()), [])

    def test_a_hex_in_theme_toml_is_caught_however_it_is_written(self):
        self.assertEqual(hexes('name = "Rosé Pine"\nmode = "dark"\n'), [])
        for bad in ('accent = "#ebbcba"\n', "accent = '#ebbcba'\n", 'accent = "\\u0023ebbcba"\n',
                    'accent = "#EBC"\n', 'accent = """#ebbcba"""\n', 'ink = { accent = "#ebbcba" }\n',
                    'inks = ["#ebbcba"]\n', "accent = '#ebbcba80'\n"):
            with self.subTest(bad=bad):
                self.assertNotEqual(hexes(bad), [])

    def test_a_wrong_hex_or_an_unnamed_one_is_caught(self):
        self.assertEqual(expected("rose"), "#ebbcba")
        self.assertNotEqual(expected("rose"), "#ea9a97")  # Moon's rose, not main's
        self.assertEqual(expected("highlight med"), "#403d52")
        self.assertEqual(expected("base with 30% black"), "#121019")
        self.assertIsNone(expected("a nice pink"))


class Licence(unittest.TestCase):
    def test_the_licence_is_upstreams_word_for_word(self):
        self.assertEqual(hashlib.sha256(LICENCE.encode()).hexdigest(), LICENCE_SHA256)
        self.assertEqual(LICENCE.splitlines()[2], COPYRIGHT)
        self.assertEqual((THEME / "LICENSE-rose-pine").read_text(), LICENCE)


if __name__ == "__main__":
    unittest.main()
