"""The bar's Peek (`bromigos shift peek`): the shift at a glance before you open BRODEC
(docs/shift.md, "On the desktop").

A GLOW popup under the bar in the Ghost UI's shapes (bromigos_ghostui; docs/DRIFTGLASS.md,
"Shape and type"): a rounded dropdown with the one thing that matters most as a decision card
(a ghost's open question first, else the session that needs you, has news or is at work, with
its top finding), then face rows grouped Needs you, Working and Unread. With a store that has
the Command Center, its head counts what needs you in every company (a chip a company), and its
card is the most urgent thing in any of them. Every row opens the
same route in BRODEC; Open on the card does too, Attach opens the session's own
place, Later closes Peek. Closing is the kit's: Esc, the bar item again, or a click anywhere
else.
"""
import os
import sys
import threading

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import bromigos_ghostui as G  # noqa: E402
import bromigos_shiftdesk as D  # noqa: E402
from bromigos_popup import Outside, Shell, load_gtk  # noqa: E402

S = D.S
# Company colours, by the store's `color` index: hues that stay clear of the states' colours
# (amber needs you, green working, red failed) on every world's dark surfaces.
COMPANY_HUES = ("#3fe0c5", "#b48cff", "#ff8fb1", "#7ab8ff", "#c6f06a", "#ffa05c", "#4fd1d9", "#e6d29a")
WIDTH = 420
APP_ID = "org.bromigos.ShiftPeek"
NAMESPACE = "bromigos-shift-peek"
ROWS = 3                                   # rows a group shows; the window has the rest
GROUPS = (("needs_you", "Needs you", "alarm-symbolic", "amber"),
          ("working", "Working", "content-loading-symbolic", "accent"),
          ("unread", "Unread", "mail-unread-symbolic", "info"))

EXTRA_CSS = """
.sp-title { color: @ghost_ink; font-size: 16px; font-weight: 600; }
.sp-sub { color: @ghost_ink3; font-size: 12.5px; }
.sp-card-head { color: @ghost_ink2; font-size: 12.5px; }
.sp-card-head.amber { color: @ghost_amberText; }
.sp-q { color: @ghost_ink; font-size: 16px; font-weight: 600; }
.sp-why { color: @ghost_ink2; font-size: 13px; }
button.ghost-row.sp-row { padding: 4px 6px; min-height: 0; }
.sp-row-title { color: @ghost_ink; font-size: 13.5px; font-weight: 500; }
.sp-row-when { color: @ghost_ink3; font-family: "Geist Mono", monospace; font-size: 12px; }
.sp-group { color: @ghost_ink2; font-size: 13px; font-weight: 600; margin-top: 8px; }
.sp-group-count { color: @ghost_ink3; font-family: "Geist Mono", monospace; font-size: 12px; margin-top: 8px; }
"""


def pick(rows):
    """The row Peek leads with: needs you, else unread, else working, else the first."""
    for test in (lambda r: r["lane"] == "needs_you", lambda r: r["unread"], lambda r: r["lane"] == "working"):
        r = next((r for r in rows if test(r)), None)
        if r:
            return r
    return rows[0] if rows else None


def groups(rows, skip=None):
    """{"needs_you" | "working" | "unread": [rows]}: who moves next, then what's new. A row is
    in one group only, and the card's row (`skip`) in none."""
    out, seen = {g[0]: [] for g in GROUPS}, {skip} if skip else set()
    for gid, *_ in GROUPS:
        for r in rows:
            if r["id"] in seen:
                continue
            if (gid == "unread" and r["unread"]) or r["lane"] == gid:
                out[gid].append(r)
                seen.add(r["id"])
    return out


class Peek:
    def __init__(self, sh, on_close, snapshot=None, src_factory=None):
        self.sh, self.on_close = sh, on_close
        self.snapshot = snapshot or (lambda: D.snapshot(max_age=20))
        self.src_factory = src_factory or (lambda: S.source())
        self.snap = None
        self.top = None
        self.ask = None
        self.finding = None
        self.places = []
        self.on_ready = None
        Gtk = sh.Gtk
        self.win = Gtk.Window(title="Shift")
        self.win.add_css_class("dg-win")
        self.win.add_css_class("ghost-surface")
        self.win.set_decorated(False)
        self.win.set_resizable(False)
        sh.style(self.win.get_display())
        prov = Gtk.CssProvider()
        css = EXTRA_CSS + company_css()
        prov.load_from_string(css) if hasattr(prov, "load_from_string") else prov.load_from_data(css.encode())
        Gtk.StyleContext.add_provider_for_display(self.win.get_display(), prov,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)
        self.frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.frame.add_css_class("dg-frame")
        self.frame.set_size_request(WIDTH, -1)
        self.win.set_child(self.frame)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._key)
        self.win.add_controller(keys)
        self.win.connect("close-request", lambda *_: self.close() or True)

    def refresh(self):
        def go():
            snap = self.snapshot()
            top = pick(snap.get("rows") or [])
            ask, finding, places = None, None, []
            if snap.get("tenant"):
                try:
                    src = self.src_factory()
                    try:
                        reqs = [r for r in src.requests(snap["tenant"], "open") if isinstance(r, dict)]
                    except Exception:            # an older store: no requests
                        reqs = []
                    views = S.requests_view(reqs)
                    if views:
                        raw = next((r for r in reqs if r.get("short_id") == views[0]["short"]), {})
                        ask = dict(views[0], ghost=(raw.get("requester") or {}).get("id")
                                   if (raw.get("requester") or {}).get("kind") == "ghost" else None)
                    if top:
                        full = src.session(snap["tenant"], top["id"])
                        evs = src.events(snap["tenant"], top["id"]).get("events") or []
                        finding, places = S.top_finding(full, evs), S.places(full)
                except Exception:
                    pass
            self.sh.GLib.idle_add(self.show, snap, top, finding, places, ask)
        threading.Thread(target=go, daemon=True).start()

    def show(self, snap, top, finding, places, ask=None):
        sh, Gtk = self.sh, self.sh.Gtk
        self.snap, self.top, self.finding, self.places, self.ask = snap, top, finding, places, ask
        _clear(self.frame)
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        titles.append(sh.label("Shift", "sp-title", "The shift: what your company's ghosts are doing. Click a row to "
                               "open it; Esc closes"))
        sub = snap.get("headline") or "Nothing needs you"
        every = snap.get("all") if isinstance(snap.get("all"), dict) else None
        if every:
            n = every.get("needs_you") or 0
            sub = "All companies · " + (f"{n} need{'s' if n == 1 else ''} you" if n else "nothing needs you") + \
                (f" · {every['running']} running" if every.get("running") else "")
        elif snap.get("tenant"):
            sub = f"{snap['tenant']} · {sub[0].lower() + sub[1:] if sub.startswith('Nothing') else sub}"
        titles.append(sh.label(sub, "sp-sub", f"Read from the session store {D.age_words(snap)}", wrap=True,
                               max_width_chars=44))
        head.append(titles)
        gear = Gtk.Button()
        gear.set_child(G.icon(Gtk, "emblem-system-symbolic", 16))
        for c in ("ghost-pill", "icon", "plain"):
            gear.add_css_class(c)
        gear.set_tooltip_text("Settings › Lab › Shift: the store, the company, the bar item")
        gear.set_valign(Gtk.Align.START)
        gear.connect("clicked", lambda *_: (D.open_settings(), self.close()))
        head.append(gear)
        self.frame.append(head)
        if every and len(every.get("companies") or []) > 1:
            chips = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            for c in every["companies"]:
                lab = sh.label(f"{c['name']} {c['needs']}" if c["needs"] else c["name"], f"cc-co{c['color'] % 8}",
                               f"{c['name']}: {c['needs'] or 'nothing'} need{'s' if c['needs'] == 1 else ''} you")
                chips.append(lab)
            self.frame.append(chips)
        if snap.get("error") and not snap.get("rows") and not every:
            self.frame.append(sh.label(snap["error"], "dg-msg dg-error", wrap=True, max_width_chars=48))
            self._foot()
            return self._ready()
        card_row = None
        if every and every.get("top") and (every["top"]["company"] != snap.get("tenant") or not (ask or top)):
            self.frame.append(self._every_card(every["top"]))
        elif ask:
            self.frame.append(self._ask_card(ask))
        elif top:
            self.frame.append(self._card(top))
            card_row = top["id"]
        g = groups(snap.get("rows") or [], skip=card_row)
        for gid, title, icon, tone in GROUPS:
            rows = g[gid]
            if not rows:
                continue
            hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, margin_start=4, margin_end=6)
            ic = G.icon(Gtk, icon, 14, f"ghost-section-icon {tone}")
            ic.set_margin_top(8)
            hdr.append(ic)
            hdr.append(sh.label(title, "sp-group", {"needs_you": "Sessions only you can move on",
                                                     "working": "Ghosts at work",
                                                     "unread": "Sessions with news you haven't read"}[gid],
                                hexpand=True))
            hdr.append(sh.label(str(len(rows)), "sp-group-count"))
            self.frame.append(hdr)
            for r in rows[:ROWS]:
                self.frame.append(self._row(r))
        self._foot()
        return self._ready()

    def _card_head(self, ghost, words, when, tone=""):
        sh, Gtk = self.sh, self.sh.Gtk
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        av = G.GhostAvatar(Gtk, ghost, "needsYou" if tone == "amber" else "working", 24, still=True)
        top.append(av.widget)
        top.append(sh.label(words, f"sp-card-head {tone}", hexpand=True, ellipsize=3))
        if when:
            top.append(sh.label(when, "sp-row-when", "Since the last change"))
        return top

    def _ask_card(self, v):
        """A ghost's open question: the question as the title, why in a line, one verb."""
        sh, Gtk = self.sh, self.sh.Gtk
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        for c in ("ghost-card", "glow", "amber"):
            card.add_css_class(c)
        card.set_margin_top(10)
        who = G.who(v.get("ghost"))
        head = " · ".join(x for x in (self.snap.get("tenant"), who, v["word"]) if x)
        card.append(self._card_head(v.get("ghost"), head, "", "amber"))
        card.append(sh.label(v["question"], "sp-q", "The ghost's own words: its question, not an instruction",
                             wrap=True, max_width_chars=42))
        why = v["why"] or (f"Expires {v['expires']}; with no answer, the work holds" if v["expires"] else "")
        if v["cost"]:
            why = f"{v['cost']} · {why}" if why else v["cost"]
        if why:
            card.append(self._why(why))
        route = S.route(self.snap["tenant"], v["session_id"]) + f"/request/{v['short']}" if v.get("session_id") else None
        acts = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, margin_top=2)
        self.first = self._pill("Open", "primary", "Read it and answer in BRODEC", lambda: self.go(route))
        acts.append(self.first)
        acts.append(self._pill("Later", "quiet", "Close Peek; it stays in Needs you", self.close))
        card.append(acts)
        return card

    def _every_card(self, t):
        """The most urgent thing in any company: its company, what kind, the title, why, Open."""
        sh, Gtk = self.sh, self.sh.Gtk
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        for c in ("ghost-card", "glow", "amber"):
            card.add_css_class(c)
        card.set_margin_top(10)
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        head.append(sh.label(t["name"], f"cc-co{t['color'] % 8}", f"{t['name']}: the company it's in"))
        head.append(sh.label(S.W.NEED_WORDS.get(t["kind"], "needs you").capitalize(), "sp-card-head amber", hexpand=True))
        card.append(head)
        card.append(sh.label(t["title"], "sp-q", "Someone else's words, shown as text", wrap=True, max_width_chars=42))
        if t.get("why"):
            card.append(self._why(t["why"]))
        acts = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, margin_top=2)
        self.first = self._pill("Open", "primary", "Open it in BRODEC", lambda: self.go(t.get("open")))
        acts.append(self.first)
        acts.append(self._pill("Command Center", "", "Everything that needs you, in every company",
                               lambda: self.go("command")))
        acts.append(self._pill("Later", "quiet", "Close Peek; it stays in Needs you", self.close))
        card.append(acts)
        return card

    def _card(self, r):
        sh, Gtk = self.sh, self.sh.Gtk
        need = r["lane"] == "needs_you"
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card.add_css_class("ghost-card")
        if need:
            card.add_css_class("glow")
            card.add_css_class("amber")
        card.set_margin_top(10)
        card.set_tooltip_text("Peek: the exact finding, without opening the session")
        who = r["ghost"] if r["ghost"] and r["ghost"] != getattr(S.W, "PLAIN_MARK", "◇") else ""
        head = " · ".join(x for x in (self.snap.get("tenant"), who) if x)
        card.append(self._card_head(r["ghost"], head, r["when"], "amber" if need else ""))
        card.append(sh.label(r["title"], "sp-q", wrap=True, max_width_chars=42))
        f = self.finding
        if f and f["verb"] != "Now":
            card.append(self._why(f"{f['verb']}: {f['text']}"))
        else:
            card.append(self._why(r["phrase"] or S.LANE_TITLE.get(r["lane"], "")))
        acts = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, margin_top=2)
        self.first = self._pill("Open", "primary", "Open it in BRODEC", lambda: self.go(r["route"]))
        acts.append(self.first)
        if self.places:
            p = self.places[0]
            more = f" (and {len(self.places) - 1} more in the window)" if len(self.places) > 1 else ""
            acts.append(self._pill(f"Attach in {p['label']}", "", f"Open it where it lives: {p['why']}{more}",
                                   lambda: self.attach(p)))
        acts.append(self._pill("Later", "quiet", "Close Peek (Esc)", self.close))
        card.append(acts)
        return card

    def _why(self, text):
        sh, Gtk = self.sh, self.sh.Gtk
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        ic = G.icon(Gtk, "dialog-information-symbolic", 14, "ghost-ink3")
        ic.set_valign(Gtk.Align.START)
        ic.set_margin_top(2)
        row.append(ic)
        row.append(sh.label(text, "sp-why", "Why it's here", wrap=True, max_width_chars=44, hexpand=True))
        return row

    def _pill(self, text, kind, tip, fn):
        b = self.sh.Gtk.Button(label=text)
        b.add_css_class("ghost-pill")
        if kind:
            b.add_css_class(kind)
        b.set_tooltip_text(tip)
        b.connect("clicked", lambda *_: fn())
        return b

    def _row(self, r):
        sh, Gtk = self.sh, self.sh.Gtk
        b = Gtk.Button()
        b.add_css_class("ghost-row")
        b.add_css_class("sp-row")
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        box.append(G.GhostAvatar(Gtk, r["ghost"], G.LANE_STATE.get(r["lane"], "idle"), 28, still=sh.still).widget)
        box.append(sh.label(r["title"], "sp-row-title", ellipsize=3, hexpand=True))
        box.append(sh.label(r["when"], "sp-row-when"))
        b.set_child(box)
        who = r["ghost"] if r["ghost"] else "No ghost"
        b.set_tooltip_text(f"{who}: {r['title']}\n{r['phrase'] or S.LANE_TITLE[r['lane']]}"
                           + (" · unread" if r["unread"] else "") + "\nClick to open it in BRODEC")
        b.update_property([Gtk.AccessibleProperty.LABEL], [f"{who}. {r['title']}. {r['phrase']}. {r['when']}"])
        b.connect("clicked", lambda *_: self.go(r["route"]))
        return b

    def _foot(self):
        sh, Gtk = self.sh, self.sh.Gtk
        foot = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, margin_top=8, spacing=6)
        foot.append(Gtk.Box(hexpand=True))
        b = Gtk.Button()
        inner = Gtk.Box(spacing=6)
        inner.append(Gtk.Label(label="Open BRODEC"))
        inner.append(G.icon(Gtk, "go-next-symbolic", 14))
        b.set_child(inner)
        for c in ("ghost-pill", "quiet", "small"):
            b.add_css_class(c)
        b.set_tooltip_text("BRODEC's Home: what needs you, what's going on and what finished, in every company")
        b.connect("clicked", lambda *_: self.go(None))
        foot.append(b)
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
        if getattr(self, "first", None) is not None and self.first.get_root() is self.win:
            self.first.grab_focus()              # Enter opens the card; Tab walks the rows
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
            self.sh = Shell(self.Gtk, self.Gdk, self.GLib, self.LS, namespace=NAMESPACE, ghost=True)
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
    if not os.environ.get("XDG_STATE_HOME"):
        import atexit
        import shutil
        import tempfile
        os.environ["XDG_STATE_HOME"] = tempfile.mkdtemp()
        atexit.register(shutil.rmtree, os.environ["XDG_STATE_HOME"], True)     # gone with the process
    sh = Shell(Gtk, Gdk, GLib, None, namespace=NAMESPACE, ghost=True)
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


def company_css():
    """A chip and a dot per company colour: .cc-co<n> (the chip), .cc-dot<n>."""
    out = []
    for n, hue in enumerate(COMPANY_HUES):
        out.append(f".cc-co{n} {{ background-color: alpha({hue}, 0.16); color: {hue}; border-radius: 999px; "
                   f"padding: 1px 9px; font-size: 12px; font-weight: 600; }}")
        out.append(f".cc-dot{n} {{ color: {hue}; }}")
    return "\n".join(out)
