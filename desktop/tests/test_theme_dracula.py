"""Dracula's colours (themes/dracula/) against Dracula's own classic palette.

Every hex in colors.toml must be a colour of the classic palette, named at the start of its
comment, or a mix that its comment spells out as "<colour> with N% <colour>" (black counts
as a colour for a mix).

PALETTE was recorded on 2 Dec 2026 from the npm package tailwind-dracula 1.1.1, Dracula's
own Tailwind port (https://registry.npmjs.org/tailwind-dracula/-/tailwind-dracula-1.1.1.tgz,
sha1 d146acb53ae40dd7f803993b745053182de27d61, built from git
c64dfaa5bdc527abc5f2c6033cb5790ceb09f0c6 of https://github.com/dracula/tailwind): the
DEFAULT of each colour in colors.js (sha256 5ce89957f033eade1fa47170d1ce5619aaa6f8effde25aee94fdb973e6caabba),
where background is `darker`, current line is `dark`, foreground is `light` and comment is
`blue`. They are the eleven colours of https://draculatheme.com/spec.
"""
import re
import tomllib
import unittest
from pathlib import Path

THEME = Path(__file__).resolve().parents[2] / "themes" / "dracula"

PALETTE = {
    "background": "#282a36",
    "current line": "#44475a",
    "foreground": "#f8f8f2",
    "comment": "#6272a4",
    "cyan": "#8be9fd",
    "green": "#50fa7b",
    "orange": "#ffb86c",
    "pink": "#ff79c6",
    "purple": "#bd93f9",
    "red": "#ff5555",
    "yellow": "#f1fa8c",
}
COLOUR = "|".join(re.escape(n) for n in sorted(PALETTE, key=len, reverse=True))

# One `key = "value"  # comment` line, the value in either kind of TOML string quote.
LINE = re.compile(r"""^\s*([\w-]+)\s*=\s*(["'])(#[^"']*)\2\s*(?:#\s*(.*))?$""")
# A colour name ends at the end of the comment, a space or a , : ; . ) after it, never at a
# hyphen or a letter: "comment-teal" is not comment.
END = r"(?=$|[\s,:;.)])"
MIX = re.compile(r"(%s) with (\d+)%% (%s|black)%s" % (COLOUR, COLOUR, END))


def rgb(h):
    return [int(h[i:i + 2], 16) for i in (1, 3, 5)]


def mix(a, b, share):
    return "#" + "".join("%02x" % round(x * (1 - share) + y * share)
                         for x, y in zip(rgb(a), rgb(b)))


def expected(comment):
    """The hex a comment names, or None when it names nothing."""
    m = MIX.match(comment)
    if m and int(m[2]) <= 100:
        other = "#000000" if m[3] == "black" else PALETTE[m[3]]
        return mix(PALETTE[m[1]], other, int(m[2]) / 100)
    # Anything else that reads like a mix (a share over 100%, a fraction, a colour off the
    # palette) names nothing: it must not fall back to its first colour.
    if m or "%" in comment or re.match(r"(%s) with\b" % COLOUR, comment):
        return None
    for name in sorted(PALETTE, key=len, reverse=True):
        if re.match(re.escape(name) + END, comment):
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
    # strip(): a colour padded with spaces is still a colour that needs its own checked line.
    parsed = {p: v for p, v in strings(tomllib.loads(text)) if v.strip().startswith("#")}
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
            wrong.append(f"line {n}, {key}: the comment names no Dracula colour")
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
        good = 'gold = "#f1fa8c"  # yellow\n'
        self.assertEqual(problems(good), [])
        self.assertEqual(problems("gold = '#f1fa8c'  # yellow\n"), [])
        for bad in ("gold = '#123456'\n",                   # single quotes, no comment
                    "gold = '#123456'  # yellow\n",           # single quotes, wrong hex
                    'gold = """#123456"""\n',               # multi-line string
                    'ink = { gold = "#123456" }  # yellow\n',  # inline table
                    'golds = ["#f1fa8c", "#123456"]  # yellow\n',
                    '"gold" = "#123456"  # yellow\n',         # quoted key
                    # an annotated line inside a multi-line string can't vouch for a real
                    # colour of the same value written elsewhere
                    'note = """\ngold = "#f1fa8c"  # yellow\n"""\nink = { gold = "#f1fa8c" }\n',
                    'note = """\ngold = "#f1fa8c"  # yellow\n"""\ninks = ["#f1fa8c"]\n',
                    'gold = "#f6c"  # yellow\n',              # short hex
                    'gold = " #123456 "\n',                  # padded with spaces
                    'gold = " #f1fa8c "  # yellow\n'):       # padded, even when on the palette
            with self.subTest(bad=bad):
                self.assertNotEqual(problems(bad), [])

    def test_theme_toml_holds_no_hex_of_its_own(self):
        self.assertEqual(hexes((THEME / "theme.toml").read_text()), [])

    def test_a_hex_in_theme_toml_is_caught_however_it_is_written(self):
        self.assertEqual(hexes('name = "Dracula"\nmode = "dark"\n'), [])
        for bad in ('accent = "#bd93f9"\n', "accent = '#bd93f9'\n", 'accent = "\\u0023ebbcba"\n',
                    'accent = "#BD9"\n', 'accent = """#bd93f9"""\n', 'ink = { accent = "#bd93f9" }\n',
                    'inks = ["#bd93f9"]\n', "accent = '#bd93f980'\n"):
            with self.subTest(bad=bad):
                self.assertNotEqual(hexes(bad), [])

    def test_a_wrong_hex_or_an_unnamed_one_is_caught(self):
        self.assertEqual(expected("purple"), "#bd93f9")
        self.assertNotEqual(expected("purple"), "#9580ff")  # Dracula Pro's purple, not classic's
        self.assertEqual(expected("current line"), "#44475a")
        self.assertEqual(expected("background with 18% black"), "#21222c")  # the spec's ANSI black
        self.assertEqual(expected("current line with 50% comment"), "#535c7f")
        self.assertIsNone(expected("a nice violet"))
        self.assertIsNone(expected("background with 20% teal"))
        self.assertIsNone(expected("purple with 12.5% teal"))
        self.assertIsNone(expected("purple with 12.5% comment"))
        self.assertIsNone(expected("purple with 150% comment"))
        self.assertIsNone(expected("purple with comment"))
        self.assertEqual(expected("purple with 100% comment"), "#6272a4")
        # A colour name must be whole: a hyphen or letters after it make another colour.
        self.assertIsNone(expected("purple with 20% comment-teal"))
        self.assertIsNone(expected("background with 18% blackish"))
        self.assertIsNone(expected("purple-ish"))
        self.assertIsNone(expected("comment-teal"))
        self.assertEqual(expected("purple with 20% comment, a softer accent"), "#ab8ce8")
        self.assertNotEqual(problems('gold = "#ab8ce8"  # purple with 20% comment-teal\n'), [])


if __name__ == "__main__":
    unittest.main()
