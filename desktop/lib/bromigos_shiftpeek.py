"""The bar's Peek (`bromigos shift peek`): the shift's top finding before you open a terminal
or a window (docs/shift.md, "On the desktop").

A GLOW popup under the bar, built from the popups' kit (bromigos_popup). It shows the one
session that matters most (the first that needs you, else the first with unread news, else
the first at work) with its top finding taken from evidence, then the next few sessions.
Every row opens the same route in the shift window; ATTACH opens the session's own place.
Closing is the kit's: Esc, the bar item again, or a click anywhere else.
"""
import os
import sys
import threading

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import bromigos_shiftdesk as D  # noqa: E402
from bromigos_popup import Outside, Shell, load_gtk  # noqa: E402

S = D.S
WIDTH = 440
APP_ID = "org.bromigos.ShiftPeek"
NAMESPACE = "bromigos-shift-peek"
ROWS = 5
GLYPH = {"needs_you": "●", "working": "◌", "waiting": "○", "finished": "✓"}

EXTRA_CSS = """
.sp-head { color: @dg_white; font-size: 13px; font-weight: 600; margin-top: 6px; }
.sp-ghost { color: @dg_cyan; font-size: 11px; font-weight: 700; letter-spacing: 2px; }
.sp-short { color: @dg_muted; font-size: 11px; }
.sp-title { color: @dg_white; font-size: 14px; font-weight: 600; }
.sp-why { color: @dg_soft; font-size: 11px; margin-top: 4px; }
.sp-why.sp-need { color: @dg_warn; }
.sp-glyph { font-size: 12px; color: @dg_primary; }
.sp-glyph.sp-need { color: @dg_warn; }
.sp-glyph.sp-wait, .sp-glyph.sp-done { color: @dg_muted; }
.sp-when { color: @dg_muted; font-size: 11px; }
.sp-acct { color: @dg_muted; font-size: 10px; margin-top: 8px; }
"""


def pick(rows):
    """The row Peek leads with: needs you, else unread, else working, else the first."""
    for test in (lambda r: r["lane"] == "needs_you", lambda r: r["unread"], lambda r: r["lane"] == "working"):
        r = next((r for r in rows if test(r)), None)
        if r:
            return r
    return rows[0] if rows else None


class Peek:
    def __init__(self, sh, on_close, snapshot=None, src_factory=None):
        self.sh, self.on_close = sh, on_close
        self.snapshot = snapshot or (lambda: D.snapshot(max_age=20))
        self.src_factory = src_factory or (lambda: S.source())
        self.snap = None
        self.top = None
        self.finding = None
        self.places = []
        self.on_ready = None
        Gtk = sh.Gtk
        self.win = Gtk.Window(title="Shift")
        self.win.add_css_class("dg-win")
        self.win.set_decorated(False)
        self.win.set_resizable(False)
        sh.style(self.win.get_display())
        prov = Gtk.CssProvider()
        text = "".join(f"@define-color dg_{k} {v};\n" for k, v in sh.pal.items()) + EXTRA_CSS
        prov.load_from_string(text) if hasattr(prov, "load_from_string") else prov.load_from_data(text.encode())
        Gtk.StyleContext.add_provider_for_display(self.win.get_display(), prov,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)
        self.frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.frame.add_css_class("dg-frame")
        self.frame.set_size_request(WIDTH, -1)
        self.win.set_child(sh.frame_overlay(self.frame))
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._key)
        self.win.add_controller(keys)
        self.win.connect("close-request", lambda *_: self.close() or True)

    def refresh(self):
        def go():
            snap = self.snapshot()
            top = pick(snap.get("rows") or [])
            finding, places = None, []
            if top and snap.get("tenant"):
                try:
                    src = self.src_factory()
                    full = src.session(snap["tenant"], top["id"])
                    evs = src.events(snap["tenant"], top["id"]).get("events") or []
                    finding, places = S.top_finding(full, evs), S.places(full)
                except Exception:
                    pass
            self.sh.GLib.idle_add(self.show, snap, top, finding, places)
        threading.Thread(target=go, daemon=True).start()

    def show(self, snap, top, finding, places):
        sh, Gtk = self.sh, self.sh.Gtk
        self.snap, self.top, self.finding, self.places = snap, top, finding, places
        _clear(self.frame)
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        head.append(sh.label("SHIFT", "dg-eyebrow", "The shift: what your company's ghosts are doing. Click a row to "
                             "open it; Esc closes", hexpand=True))
        head.append(sh.label(f"{snap.get('tenant') or ''} · read {D.age_words(snap)}" if snap.get("tenant") else "",
                             "dg-adapter", "The company on shift, and when the store was last read"))
        self.frame.append(head)
        if snap.get("error") and not snap.get("rows"):
            self.frame.append(sh.label(snap["error"], "dg-msg dg-error", wrap=True, max_width_chars=48))
            self._foot()
            return self._ready()
        self.frame.append(sh.label(snap.get("headline") or "Nothing needs you", "sp-head", "Who moves next"))
        rule = Gtk.Box()
        rule.add_css_class("dg-rule")
        self.frame.append(rule)
        if top:
            self.frame.append(self._card(top))
        rest = [r for r in snap.get("rows") or [] if not top or r["id"] != top["id"]][:ROWS]
        if rest:
            self.frame.append(sh.label("NEXT", "dg-section", "The other sessions, by who moves next"))
            for r in rest:
                self.frame.append(self._row(r))
        accts = snap.get("usage") or []
        if accts:
            self.frame.append(sh.label(" · ".join(f"{a['label']} {a['words']}" for a in accts), "sp-acct",
                                       "Account windows from the fleet report; unknown ones say how old the report is",
                                       wrap=True, max_width_chars=56))
        self._foot()
        return self._ready()

    def _card(self, r):
        sh, Gtk = self.sh, self.sh.Gtk
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        card.add_css_class("dg-prompt")
        card.set_tooltip_text("Peek: the exact finding, without opening the session")
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        if r["ghost"]:
            top.append(sh.label(r["ghost"], "sp-ghost", "The ghost on this work"))
        top.append(sh.label(r["short"], "sp-short", hexpand=True))
        top.append(sh.label(r["when"], "sp-when", "Since the last change"))
        card.append(top)
        card.append(sh.label(r["title"], "sp-title", wrap=True, max_width_chars=44))
        f = self.finding
        if f and f["verb"] != "Now":
            card.append(sh.label(f"{f['verb'].upper()}" + (f" · {f['who']}" if f["who"] else ""), "dg-prompt-title"))
            card.append(sh.label(f["text"], "dg-prompt-text", wrap=True, max_width_chars=48))
        why = (r["phrase"] or S.LANE_TITLE.get(r["lane"], "")) + (f" · next: {r['next']}" if r["next"] else "")
        card.append(sh.label(why, "sp-why" + (" sp-need" if r["lane"] == "needs_you" else ""), "What it's doing and "
                             "who moves next", wrap=True, max_width_chars=48))
        acts = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, margin_top=8)
        acts.append(sh.button("OPEN", "dg-act", f"Open {r['short']} in the shift window ({r['route']})",
                              lambda: self.go(r["route"])))
        if self.places:
            p = self.places[0]
            more = f" (and {len(self.places) - 1} more in the window)" if len(self.places) > 1 else ""
            acts.append(sh.button("ATTACH ↗", "dg-btn", f"Open it in {p['label']}: {p['why']}{more}",
                                  lambda: self.attach(p)))
        acts.append(sh.button("ESC", "dg-btn", "Close Peek (Esc)", self.close))
        card.append(acts)
        return card

    def _row(self, r):
        sh, Gtk = self.sh, self.sh.Gtk
        b = Gtk.Button()
        b.add_css_class("dg-item")
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        box.append(sh.label(GLYPH[r["lane"]], "sp-glyph " + {"needs_you": "sp-need", "waiting": "sp-wait",
                                                             "finished": "sp-done"}.get(r["lane"], "")))
        box.append(sh.label(r["short"], "sp-short"))
        box.append(sh.label(("• " if r["unread"] else "") + r["title"], "dg-item-label", ellipsize=3, hexpand=True))
        box.append(sh.label(r["when"], "sp-when"))
        b.set_child(box)
        b.set_tooltip_text(f"{r['short']} {r['title']}: {r['phrase']}\nClick to open it in the shift window")
        b.connect("clicked", lambda *_: self.go(r["route"]))
        return b

    def _foot(self):
        sh, Gtk = self.sh, self.sh.Gtk
        foot = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, margin_top=10, spacing=6)
        foot.append(sh.button("⚙", "dg-btn", "Settings › Lab › Shift", lambda: (D.open_settings(), self.close())))
        foot.append(Gtk.Box(hexpand=True))
        foot.append(sh.button("OPEN THE SHIFT →", "dg-btn", "The shift window: every session, its plan, events "
                              "and transcript", lambda: self.go(None)))
        self.frame.append(foot)

    def go(self, route):
        D.open_route(route)
        self.close()

    def attach(self, place):
        words = D.open_place(place)
        if words:
            self.close()

    def _key(self, ctl, keyval, code, state):
        if keyval == self.sh.Gdk.KEY_Escape:
            self.close()
            return True
        return False

    def close(self):
        self.win.set_visible(False)
        self.on_close()

    def _ready(self):
        if self.on_ready:
            self.on_ready()
        return False


def _clear(box):
    child = box.get_first_child()
    while child is not None:
        nxt = child.get_next_sibling()
        box.remove(child)
        child = nxt


class App:
    """One process: a second `bromigos shift peek` closes an open Peek (the bar's toggle)."""

    def __init__(self):
        self.Gtk, self.Gdk, self.GLib, self.LS = load_gtk()
        from gi.repository import Gio
        self.app = self.Gtk.Application(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.app.connect("command-line", self.on_cmd)
        self.sh = self.peek = self.catch = None
        self.opener = None
        self.held = False

    def on_cmd(self, app, cl):
        verb = (cl.get_arguments()[1:] or ["pin"])[0]
        if self.peek is not None and self.peek.win.get_visible():
            self.peek.close()
            return 0
        if verb == "close":
            return 0
        if self.sh is None:
            self.sh = Shell(self.Gtk, self.Gdk, self.GLib, self.LS, namespace=NAMESPACE)
            self.peek = Peek(self.sh, self.closed)
            self.peek.win.set_application(app)
            self.sh.layer(self.peek.win, keyboard=True)
        if not self.held:
            app.hold()
            self.held = True
        if self.sh.LS is not None and self.sh.LS.is_layer_window(self.peek.win):
            self.opener = self.sh.place(self.peek.win, WIDTH)
        self.peek.refresh()
        self.peek.win.present()
        if self.catch is None:
            self.catch = Outside(self.sh, self.peek.close, self.opener, app)
            self.catch.present()
        return 0

    def closed(self):
        if self.catch is not None:
            self.catch.destroy()
            self.catch = None
        if self.held:
            self.GLib.timeout_add_seconds(300, self._release)

    def _release(self):
        if self.held and not (self.peek and self.peek.win.get_visible()):
            self.app.release()
            self.held = False
        return False

    def run(self, argv):
        return self.app.run(argv)


def main(argv):
    if S is None:
        print("Peek needs bromigos-lab, the session store's reader.", file=sys.stderr)
        return 3
    return App().run([sys.argv[0]] + list(argv))


# ------------------------------------------------------------------ offscreen
def render(path, demo):
    """Draw Peek to a PNG from a fixture file (never the store)."""
    os.environ.setdefault("GSK_RENDERER", "cairo")
    Gtk, Gdk, GLib, _LS = load_gtk()
    if not Gtk.init_check():
        raise RuntimeError("no display to render on")
    import tempfile
    os.environ.setdefault("XDG_STATE_HOME", tempfile.mkdtemp())
    sh = Shell(Gtk, Gdk, GLib, None, namespace=NAMESPACE)
    peek = Peek(sh, lambda: None, snapshot=lambda: D.fetch(demo=demo), src_factory=lambda: S.FixtureSource(demo))
    loop = GLib.MainLoop()
    got, out = {}, {}
    peek.on_ready = lambda: got.setdefault("ready", True)
    peek.refresh()
    peek.win.present()

    def snap():
        if not got.get("ready"):
            return True
        got["n"] = got.get("n", 0) + 1
        if got["n"] < 4:
            return True
        frame = peek.win.get_child()
        w, h = frame.get_width(), frame.get_height()
        if w <= 1:
            return True
        paintable = Gtk.WidgetPaintable.new(frame)
        snapshot = Gtk.Snapshot.new()
        paintable.snapshot(snapshot, w, h)
        node = snapshot.to_node()
        if node is None:
            return True
        peek.win.get_renderer().render_texture(node, None).save_to_png(path)
        out["size"] = (w, h)
        loop.quit()
        return False
    GLib.timeout_add(150, snap)
    GLib.timeout_add(20000, loop.quit)
    loop.run()
    peek.win.destroy()
    if "size" not in out:
        raise RuntimeError("Peek never laid out")
    return out["size"]
