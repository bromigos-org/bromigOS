"""The shift window's first-run tour: five short steps, from asking for work to finding its proof
and taking it back into your own hands (docs/shift.md, "The tour").

Offered once, over the window, the first time it opens with no route; a returning person lands
straight in the last shift they opened. The ? button in the window's header opens it again.
Each step shows how it goes TODAY (without the shift) beside how it goes with it (PROPOSED,
the surfaces that ship), and a TRY IT button that opens the real thing. No step shows a number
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
     "VECTOR", ("vector",), "Show VECTOR: say what you want done"),
    ("It's on it", "◌",
     "The Tasks card in bromigos lab status says a task is working. To learn more you open its repository.",
     "The bar's SHIFT item counts what needs you (●), what a ghost is working on (◌) and what has news (•). "
     "Nothing pings while it works.",
     "SETTINGS", ("settings",), "Settings › Lab › Shift: the session store, the company and the bar item"),
    ("Peek first", "▣",
     "To see why a task stopped, you open its pull request and read the checks one by one.",
     "Click SHIFT on the bar. Peek shows the session that matters most and its top finding, taken from the "
     "evidence, before you open anything.",
     "PEEK", ("peek",), "Open Peek now: the top finding from your own shift"),
    ("Find the proof", "✓",
     "A merged pull request and a CI log. What was checked, and what was only claimed, is up to you to tell apart.",
     "Finished work keeps the evidence the store recorded: a passed review, a merge, a receipt. Open the "
     "session to see each one, with its source.",
     "THE SHIFT", ("window",), "The shift window: every session, its plan, events and transcript"),
    ("Take it back", "↗",
     "You find the right terminal, branch or issue yourself, and hope it's the one the agent used.",
     "Every session has one address. ATTACH opens it where it lives: its Herdr pane, BRODEC or GitHub. Steer "
     "or stop it there.",
     "LAST SHIFT", ("last",), "Back to the last shift you opened, where you left it"),
)

CSS = """
.st-veil { background: alpha(@dg_void, 0.86); }
.st-card { padding: 22px 26px; min-width: 620px; }
.st-step { color: @dg_muted; font-size: 11px; font-weight: 700; letter-spacing: 3px; }
.st-title { color: @dg_white; font-size: 22px; font-weight: 600; margin-top: 4px; }
.st-glyph { color: @dg_primary; font-size: 34px; }
.st-col { padding: 12px 14px; border: 1px solid alpha(@dg_dim, 0.5); min-height: 96px; }
.st-col.st-now { border-color: alpha(@dg_primary, 0.8); background: alpha(@dg_primary, 0.06); }
.st-colhead { color: @dg_muted; font-size: 10px; font-weight: 700; letter-spacing: 2px; }
.st-col.st-now .st-colhead { color: @dg_primary; }
.st-text { color: @dg_text; font-size: 13px; margin-top: 6px; }
.st-dots { color: @dg_faint; font-size: 14px; letter-spacing: 6px; }
.st-dots-on { color: @dg_primary; }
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
        text = "".join(f"@define-color dg_{k} {v};\n" for k, v in sh.pal.items()) + CSS
        prov.load_from_string(text) if hasattr(prov, "load_from_string") else prov.load_from_data(text.encode())
        from gi.repository import Gdk
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 3)
        self.widget = Gtk.Box(halign=Gtk.Align.FILL, valign=Gtk.Align.FILL, hexpand=True, vexpand=True)
        self.widget.add_css_class("st-veil")
        self.card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, halign=Gtk.Align.CENTER,
                            valign=Gtk.Align.CENTER, hexpand=True)
        self.card.add_css_class("dg-frame")
        self.card.add_css_class("st-card")
        framed = sh.frame_overlay(self.card)
        framed.set_halign(Gtk.Align.CENTER)
        framed.set_valign(Gtk.Align.CENTER)
        framed.set_hexpand(True)
        self.widget.append(framed)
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
        title, glyph, today, proposed, try_label, what, try_hint = STEPS[self.i]
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        top.append(sh.label(glyph, "st-glyph", "This step's sign"))
        head = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        head.append(sh.label(f"THE SHIFT · STEP {self.i + 1} OF {len(STEPS)}", "st-step",
                             "The first-run tour: five steps. ← → step through, Esc closes"))
        head.append(sh.label(title, "st-title"))
        top.append(head)
        seg = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0, valign=Gtk.Align.START)
        first = None
        for v, label, tip in (("today", "TODAY", "How it goes today, without the shift"),
                              ("proposed", "PROPOSED", "How it goes with the shift, on the surfaces that ship")):
            b = Gtk.ToggleButton(label=label)
            b.add_css_class("dg-seg")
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
        for v, label, words in (("today", "TODAY", today), ("proposed", "PROPOSED", proposed)):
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
        foot.append(sh.button("SKIP", "dg-btn", "Close the tour (Esc). The ? in the window's header opens it again",
                              self.close))
        dots = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, hexpand=True, halign=Gtk.Align.CENTER)
        for k in range(len(STEPS)):
            dots.append(sh.label("●" if k == self.i else "○", "st-dots" + (" st-dots-on" if k == self.i else ""),
                                 f"Step {k + 1}: {STEPS[k][0]}"))
        foot.append(dots)
        foot.append(sh.button(f"TRY IT: {try_label}", "dg-btn", try_hint, lambda: self.opener(what[0])))
        if self.i > 0:
            foot.append(sh.button("←", "dg-btn", "The step before (←)", lambda: self.step(-1)))
        last = self.i == len(STEPS) - 1
        foot.append(sh.button("DONE" if last else "NEXT →", "dg-act", "Close the tour and go to your shift" if last
                              else "The next step (→)", self.close if last else (lambda: self.step(1))))
        self.card.append(foot)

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
