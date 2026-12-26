"""The words for message actions (bromigOS#863): every desktop surface that sends a ghost a message
labels what it does with Note, Steer, Queue, Interrupt or Stop, and no other word
(manual/src/steering.md, "The words"; shift.MESSAGE_WORDS).

    PYTHONPATH=lib:../lib:tests python -m unittest test_message_words

The labels are read from the code itself: the SHIFT tab's keys and note dialog (shifttab.py, read
with ast so the check needs no Textual), the session pane's capabilities (shift.CAPS), the Lab
board's session page (board/web/views/Session.tsx) and the Swarm deck's buttons
(live/live/swarm_deck.py). With Textual installed, the note dialog is also opened and its buttons
read as they are drawn.
"""
import ast
import asyncio
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "homelab", "lib"))
import isolated_home  # noqa: E402,F401  (a home of its own, before bromigos_homelab reads one)

from bromigos_homelab import shift as S  # noqa: E402

WORDS = {"note", "steer", "queue", "interrupt", "stop"}
# the words these surfaces used before, for the same actions
OLD = ("message", "send note", "send as an ask", "talk to", "asks for a reply")


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def action_words(label):
    """The vocabulary words a label leads with: 'Queue, steer, stop' -> [queue, steer, stop],
    'Note, asking for a reply' -> [note], 'Note or steer the ghost' -> [note, steer]."""
    out = []
    for part in re.split(r",\s*|\s+or\s+", label.strip()):
        first = part.split()[0].lower() if part.split() else ""
        if first not in WORDS:
            break
        out.append(first)
    return out


def shifttab_tree():
    return ast.parse(read("homelab", "lib", "bromigos_homelab", "shifttab.py"))


def label_of(node):
    """A label as the code writes it, with S.MESSAGE_WORD[...] read from shift.py."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Subscript) and ast.unparse(node.value) == "S.MESSAGE_WORD":
        return S.MESSAGE_WORD[ast.literal_eval(node.slice)]
    if isinstance(node, ast.JoinedStr):
        return "".join(label_of(v.value) if isinstance(v, ast.FormattedValue) else v.value for v in node.values)
    raise AssertionError(f"a label this test can't read: {ast.unparse(node)}")


class TheVocabulary(unittest.TestCase):
    def test_exactly_the_five_words(self):
        self.assertEqual([w for _, w, _ in S.MESSAGE_WORDS], ["Note", "Steer", "Queue", "Interrupt", "Stop"])
        self.assertEqual({k for k, _, _ in S.MESSAGE_WORDS}, WORDS)
        for _, word, meaning in S.MESSAGE_WORDS:
            self.assertTrue(meaning, word)

    def test_no_interject_while_ghosts_have_no_background_waits(self):
        self.assertNotIn("interject", {k for k, _, _ in S.MESSAGE_WORDS})

    def test_the_manual_defines_each_word(self):
        text = read("manual", "src", "steering.md")
        section = text.split("## The words", 1)[1].split("\n## ", 1)[0]
        for _, word, _ in S.MESSAGE_WORDS:
            self.assertRegex(section, rf"(?m)^\| \*\*{word}\*\* \|", word)
        self.assertIn("MESSAGE_WORDS", section)


class TheShiftTab(unittest.TestCase):
    def test_the_session_pane_capabilities(self):
        caps = {k: label for k, label, _ in S.CAPS}
        self.assertEqual(caps["message"], "Note")
        self.assertEqual(action_words(caps["control"]), ["queue", "steer", "stop"])

    def test_the_keys_that_message_a_session(self):
        keys = {}
        for node in ast.walk(shifttab_tree()):
            if isinstance(node, ast.Call) and ast.unparse(node.func) == "Binding" and len(node.args) >= 3:
                keys[ast.literal_eval(node.args[1])] = label_of(node.args[2])
        self.assertEqual(keys["steer"], "Steer")
        self.assertEqual(keys["note"], "Queue")

    def test_the_stop_line_on_a_session_that_can_stop(self):
        # shifttab.py writes S.W.STOP_WORDS on the Queue, steer, stop line when W.can_stop(c)
        tree = shifttab_tree()
        self.assertIn("S.W.STOP_WORDS", {ast.unparse(n) for n in ast.walk(tree) if isinstance(n, ast.Attribute)})
        self.assertEqual(S.W.STOP_WORDS.split()[0], S.MESSAGE_WORD["stop"])
        self.assertEqual(action_words(S.W.STOP_WORDS), ["stop"])

    def test_the_note_dialog_buttons(self):
        note = next(n for n in ast.walk(shifttab_tree()) if isinstance(n, ast.ClassDef) and n.name == "Note")
        buttons = {}
        for node in ast.walk(note):
            if isinstance(node, ast.Call) and ast.unparse(node.func) == "Button":
                bid = next(ast.literal_eval(k.value) for k in node.keywords if k.arg == "id")
                buttons[bid] = label_of(node.args[0])
        self.assertEqual(buttons["note-send"], "Note")
        self.assertEqual(buttons["note-ask"], "Note, asking for a reply")
        for bid in ("note-send", "note-ask"):
            self.assertEqual(action_words(buttons[bid]), ["note"], buttons[bid])
            for old in OLD:
                self.assertNotIn(old, buttons[bid].lower())


class TheOtherSurfaces(unittest.TestCase):
    def test_the_lab_board_session_page(self):
        text = read("board", "web", "views", "Session.tsx")
        self.assertIn("`Note or steer ${row.ghost}`", text)
        self.assertIn('"Note or steer the ghost"', text)
        self.assertEqual(action_words("Note or steer the ghost"), ["note", "steer"])
        self.assertNotIn("Talk to", text)
        self.assertNotIn("Asking and steering", text)

    def test_the_swarm_deck_buttons(self):
        text = read("live", "live", "swarm_deck.py")
        self.assertIn('("STEER (VECTOR)", "send")', text)     # the label changed; the click's action id did not
        self.assertIn("'steer' if act == 'send' else act", text)
        self.assertNotIn("MESSAGE (VECTOR)", text)


try:                      # only a missing Textual skips; CI installs it and fails on a skip (noskips.py)
    import textual  # noqa: F401
except ImportError:
    textual = None


@unittest.skipIf(textual is None, "the drawn dialog needs python-textual (CI installs it)")
class TheDrawnNoteDialog(unittest.TestCase):
    def test_the_buttons_as_drawn(self):
        from bromigos_homelab import shifttab   # a broken app import fails here, never skips
        from textual.app import App
        from textual.widgets import Button

        class Host(App):
            def on_mount(self):
                self.push_screen(shifttab.Note("GS-226"))

        async def go():
            app = Host()
            async with app.run_test(size=(100, 30)) as pilot:
                await pilot.pause()
                return [str(b.label) for b in app.screen.query(Button)]

        labels = asyncio.run(go())
        self.assertEqual(labels, ["Note", "Note, asking for a reply", "Leave it"])


if __name__ == "__main__":
    unittest.main()
