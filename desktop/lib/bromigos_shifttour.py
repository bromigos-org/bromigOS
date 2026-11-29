"""The shift window's first-run tour: five short steps, from asking for work to finding its proof
and taking it back into your own hands (docs/shift.md, "The tour").

Offered once, over the window, the first time it opens with no route; a returning person lands
straight in the last shift they opened. The ? button in the window's header opens it again.
Each step shows how it goes today (without the shift) beside how it goes with it (the
surfaces that ship), and a "Try it" pill that opens the real thing. It wears the Ghost UI
(bromigos_ghostui): numbered round steps, rounded cards, pills. No step shows a number
or a session of its own: what you see when you try it is your own shift, or why there's none.

Keys: ← → step, Esc closes. Closing (or DONE) marks the tour seen, in the window's Seen.
"""
import os
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import bromigos_shiftdesk as D  # noqa: E402

# (title, glyph, today, proposed, try-it label, what try-it opens, its hint)
STEPS = (
    ("Say it", "◉",
     "You write an issue on GitHub, or ask VECTOR, then go back to GitHub later to see whether anything happened.",
     "Tell VECTOR, on your desk, phone or watch. The work gets a session: one record with one address, the same "
     "on every screen.",
     "Talk to VECTOR", ("vector",), "Show VECTOR: say what you want done"),
    ("It's on it", "◌",
     "The Tasks card in bromigos lab status says a task is working. To learn more you open its repository.",
     "The pill beside VECTOR on the bar counts what needs you (amber), what a ghost is working on (green) and "
     "what has news (cyan). Each ghost's face shows its state. Nothing pings while it works.",
     "Settings", ("settings",), "Settings › Lab › Shift: the session store, the company and the bar item"),
    ("Peek first", "▣",
     "To see why a task stopped, you open its pull request and read the checks one by one.",
     "Click the pill on the bar. Peek shows a ghost's question first, as one card with one answer, then the "
     "faces by who moves next, before you open anything.",
     "Peek", ("peek",), "Open Peek now: your own shift at a glance"),
    ("Find the proof", "✓",
     "A merged pull request and a CI log. What was checked, and what was only claimed, is up to you to tell apart.",
     "Finished work shows a result card: what was delivered, what was checked and what nobody checked yet, "
     "each from the system's own records.",
     "The shift", ("window",), "The shift window: every ghost and session, its work and its proof"),
    ("Take it back", "↗",
     "You find the right terminal, branch or issue yourself, and hope it's the one the agent used.",
     "Every session has one address. Take the wheel opens it where it lives: its Herdr pane, BRODEC or "
     "GitHub. Steer or stop it there.",
     "Last shift", ("last",), "Back to the last shift you opened, where you left it"),
)

CSS = """
.st-veil { background-color: alpha(@ghost_canvas, 0.82); }
.st-card { background-color: @ghost_side; border-radius: 26px; padding: 22px 24px; min-width: 640px;
           box-shadow: 0 20px 60px alpha(black, 0.5), inset 0 0 0 1px @ghost_ring; }
.st-title { color: @ghost_ink; font-size: 22px; font-weight: 700; }
.st-sub { color: @ghost_ink3; font-size: 12.5px; }
.st-num { border-radius: 999px; min-width: 26px; min-height: 26px; font-size: 12px; font-weight: 700;
          background-color: @ghost_s2; color: @ghost_ink3; }
.st-num.done { background-color: @ghost_accentTint; color: @ghost_accentText; }
.st-num.now { background-color: @ghost_accent; color: @ghost_onAccent; }
.st-col { background-color: @ghost_s1; border-radius: 20px; padding: 14px; min-height: 110px; }
.st-col.st-now { background-color: @ghost_accentTint; box-shadow: inset 0 0 0 1px alpha(@ghost_accent, 0.25); }
.st-colhead { color: @ghost_ink3; font-size: 12px; font-weight: 600; letter-spacing: 0.04em; }
.st-col.st-now .st-colhead { color: @ghost_accentText; }
.st-text { color: @ghost_ink; font-size: 14px; margin-top: 6px; }
"""


class Tour:
    """The tour's overlay: `widget` goes over the window (Gtk.Overlay); on_close() ends it."""

    def __init__(self, sh, on_close, opener=None):
        self.sh, self.Gtk, self.on_close = sh, sh.Gtk, on_close
        self.opener = opener or self._open
        self.i = 0
        self.view = "proposed"
        Gtk = self.Gtk
        prov = Gtk.CssProvider()
        import bromigos_ghostui as G                  # the Ghost UI's tokens and pills, whatever the window wears
        text = G.css(sh.pal, getattr(sh, "hc", False), getattr(sh, "still", False)) + CSS
        prov.load_from_string(text) if hasattr(prov, "load_from_string") else prov.load_from_data(text.encode())
        from gi.repository import Gdk
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 3)
        self.widget = Gtk.Box(halign=Gtk.Align.FILL, valign=Gtk.Align.FILL, hexpand=True, vexpand=True)
        self.widget.add_css_class("st-veil")
        self.card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, halign=Gtk.Align.CENTER,
                            valign=Gtk.Align.CENTER, hexpand=True)
        self.card.add_css_class("st-card")
        self.card.add_css_class("ghost-surface")
        self.widget.append(self.card)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._key)
        self.widget.add_controller(keys)
        self.widget.set_focusable(True)
        self.render()

    def render(self):
        sh, Gtk = self.sh, self.Gtk
        child = self.card.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.card.remove(child)
            child = nxt
        title, _glyph, today, proposed, try_label, what, try_hint = STEPS[self.i]
        steps = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        for k in range(len(STEPS)):
            n = sh.label(str(k + 1), "st-num " + ("now" if k == self.i else "done" if k < self.i else ""),
                         f"Step {k + 1}: {STEPS[k][0]}", xalign=0.5)
            steps.append(n)
        steps.append(sh.label("The first-run tour. ← → step through, Esc closes", "st-sub", hexpand=True, xalign=1.0))
        self.card.append(steps)
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14, margin_top=4)
        top.append(sh.label(title, "st-title", hexpand=True))
        seg = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0, valign=Gtk.Align.CENTER)
        seg.add_css_class("ghost-seg")
        first = None
        for v, label, tip in (("today", "Today", "How it goes today, without the shift"),
                              ("proposed", "With the shift", "How it goes with the shift, on the surfaces that ship")):
            b = Gtk.ToggleButton(label=label)
            b.set_tooltip_text(tip)
            b.set_active(self.view == v)
            if first is None:
                first = b
            else:
                b.set_group(first)
            b.connect("toggled", lambda b, v=v: b.get_active() and self._view(v))
            seg.append(b)
        top.append(seg)
        self.card.append(top)
        cols = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12, homogeneous=True)
        for v, label, words in (("today", "TODAY", today), ("proposed", "WITH THE SHIFT", proposed)):
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            col.add_css_class("st-col")
            if self.view == v:
                col.add_css_class("st-now")
            col.append(sh.label(label, "st-colhead"))
            col.append(sh.label(words, "st-text", wrap=True, max_width_chars=36))
            col.set_tooltip_text("How it goes today" if v == "today" else "How it goes with the shift")
            cols.append(col)
        self.card.append(cols)
        foot = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, margin_top=6)
        foot.append(self._pill("Skip", "quiet", "Close the tour (Esc). The tour button in the window opens it again",
                               self.close))
        foot.append(Gtk.Box(hexpand=True))
        if self.i > 0:
            foot.append(self._pill("Back", "", "The step before (←)", lambda: self.step(-1)))
        foot.append(self._pill(f"Try it: {try_label}", "line", try_hint, lambda: self.opener(what[0])))
        last = self.i == len(STEPS) - 1
        foot.append(self._pill("Done" if last else "Next", "primary", "Close the tour and go to your shift" if last
                               else "The next step (→)", self.close if last else (lambda: self.step(1))))
        self.card.append(foot)

    def _pill(self, text, kind, tip, fn):
        b = self.Gtk.Button(label=text)
        b.add_css_class("ghost-pill")
        if kind:
            b.add_css_class(kind)
        b.set_tooltip_text(tip)
        b.connect("clicked", lambda *_: fn())
        return b

    def _view(self, v):
        if v != self.view:
            self.view = v
            self.render()

    def step(self, n):
        self.i = max(0, min(len(STEPS) - 1, self.i + n))
        self.render()

    def _key(self, ctl, keyval, code, state):
        Gdk = self.sh.Gdk
        if keyval == Gdk.KEY_Escape:
            self.close()
            return True
        if keyval in (Gdk.KEY_Right, Gdk.KEY_l):
            self.step(1)
            return True
        if keyval in (Gdk.KEY_Left, Gdk.KEY_h):
            self.step(-1)
            return True
        return False

    def close(self):
        self.on_close()

    def _open(self, what):
        """TRY IT: the real surface, never a demo. The window and the last shift are behind the
        tour already: TRY IT closes it."""
        if what == "vector":
            D.spawn(["bromigos", "vector", "vector"])
        elif what == "settings":
            D.open_settings()
        elif what == "peek":
            D.spawn(["bromigos", "shift", "peek"])
        elif what in ("window", "last"):
            self.close()
