"""Render the Stop controls in a GTK window using the shift demo."""
from pathlib import Path
import tempfile
import unittest

from bromigos_popup import Shell, load_gtk
from bromigos_shiftwin import Window
from bromigos_homelab import shift as S

FIXTURE = Path(__file__).resolve().parents[2] / "homelab/tests/fixtures/shift/example-co.json"
WORDS = "Stop ends the run now. The work goes to checks and review. Restart the ticket manually."


def descendants(widget):
    yield widget
    child = widget.get_first_child()
    while child is not None:
        yield from descendants(child)
        child = child.get_next_sibling()


class DesktopStopWords(unittest.TestCase):
    def test_header_and_composer_follow_the_stop_capability(self):
        try:
            Gtk, Gdk, GLib, _ = load_gtk()
        except (ImportError, ValueError) as exc:
            self.skipTest(f"GTK 4 is required ({exc})")
        if Gdk.Display.get_default() is None:
            self.skipTest("GTK needs a display")
        source = S.FixtureSource(FIXTURE)
        tenant = "example-co"
        session = source.session(tenant, source.resolve(tenant, "GS-226"))
        with tempfile.TemporaryDirectory() as state:
            shell = Shell(Gtk, Gdk, GLib, None, namespace="bromigos-shift", ghost=True)
            window = Window(shell, src_factory=lambda: source, seen=S.Seen(str(Path(state) / "seen.json")))
            self.addCleanup(window.win.destroy)
            window.tenant = tenant
            window.win.present()
            opened = []
            window._open = lambda place: opened.append(place["open"])

            def labels(widget):
                return [item.get_label() for item in descendants(widget) if isinstance(item, Gtk.Label)]

            def controls():
                window._header(session, S.row(session))
                window._session_composer(session, S.row(session))
                button = next(item for item in descendants(window.composer)
                              if isinstance(item, Gtk.ToggleButton) and "Stop" in labels(item))
                header = next(item for item in descendants(window.top)
                              if isinstance(item, Gtk.Button) and "danger" in item.get_css_classes())
                return header, button

            header, composer = controls()
            self.assertTrue(header.get_sensitive())
            self.assertIn("GitHub #211", " ".join(labels(header)))
            self.assertIn(WORDS, labels(window.top))
            self.assertIn(WORDS, composer.get_tooltip_text())
            header.emit("clicked")
            self.assertEqual(opened, [session["capabilities"]["control"]["open"]])
            composer.set_active(True)
            self.assertIn(WORDS, labels(window.composer_area))
            self.assertTrue(window.stop_hint.get_visible())
            self.assertTrue(window.send_btn.get_sensitive())
            window.send_btn.emit("clicked")
            self.assertEqual(opened, [session["capabilities"]["control"]["open"]] * 2)

            for state, address in (("not_enabled", session["capabilities"]["control"]["open"]),
                                   ("elsewhere", None)):
                with self.subTest(state=state):
                    session["capabilities"]["control"].update(state=state, open=address)
                    header, composer = controls()
                    self.assertFalse(header.get_sensitive())
                    self.assertFalse(composer.get_sensitive())
                    self.assertNotIn(WORDS, labels(window.top))
                    self.assertNotIn(WORDS, labels(window.composer_area))
