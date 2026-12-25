"""The shift window (`bromigos shift open [ROUTE]`): a company's ghosts and their sessions, one
session in depth, and its proof (docs/shift.md, "The shift window").

The Ghost UI's layout (bromigos_ghostui; docs/DRIFTGLASS.md, "Shape and type"), four parts left
to right:

- **The rail.** Icons: the shift, the crew, VECTOR, the tour, read again and, at the foot,
  Settings › Lab › Shift. Each says what it does on hover.
- **The Shift column.** The company as pills, the lanes as face rows (Needs you, with the
  ghosts' open questions first; Working; Waiting; Done, folded), the account windows in a
  line, and VECTOR's composer: what you type goes to VECTOR (`bromigos vector ask`).
- **The session.** Its ghost's face, its title, who and what it is; Watch (the session's
  events in a terminal, `bromigos ghosts watch`), Take the wheel (its own place: a Herdr pane,
  BRODEC, GitHub) and Stop (where the store says stopping happens). Under them, a ghost's
  open question as a decision card, its top finding, its result card with checks, its plan,
  and its work folded to one line a step ("Worked 3h"). Ctrl+O shows the raw stream. Ids,
  attempts, engines and what the store can show live behind Details. The composer at the
  foot leaves the session a note (Queue), or opens the place where steering and stopping
  happen (Steer, Stop).
- **The proof pane.** What the session's shell can show (terminal, diff, screen, transcript,
  in the store's own words, with Open where it lives), then "Proof so far": the checks as
  evidence pills (checked, claimed, not checked) and the proof shelf's editions with Preview,
  Seal and Revoke.

A ghost's face opens its profile drawer: its face, callsign, state and its work on this shift.

One window for every entry point. The bar's Peek, the Shift panel, the Swarm and Lab decks
and any `bromigos-shift:` link call `bromigos shift open /c/{company}/s/{session}[/event/N]`;
a second call reaches the running window (GApplication's command line) and moves it to that
session and event. With no route it opens the last shift this person opened. Selecting a
question (or `/c/…/s/…/request/Q-n`) opens its answer as a decision card: the question, why,
its options, a note and Answer. A reserved request (money, arming, funds, legal terms, secrets,
sending as you) is the owner's alone, and its short id has to be typed before Answer works.

Reads run in threads; the window never waits on the store. The only writes are yours: an
answer, your read place, notes to your sessions, your sessions' mailboxes and your editions.
"""
import os
import sys
import threading
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import bromigos_ghostui as G  # noqa: E402
import bromigos_shiftcc as CC  # noqa: E402
import bromigos_shiftdesk as D  # noqa: E402

S = D.S
WIDTH, HEIGHT = 1360, 820
LANE_STATE = G.LANE_STATE
LANE_TONE = {"needs_you": "amber", "working": "accent", "waiting": "", "finished": "done"}
LANE_ICON = {"needs_you": "alarm-symbolic", "working": "content-loading-symbolic", "waiting": "preferences-system-time-symbolic",
             "finished": "object-select-symbolic"}
LANE_TIP = {"needs_you": "Sessions only you can move on, and the ghosts' questions", "working": "Ghosts at work",
            "waiting": "Queued, scheduled, or waiting on something outside", "finished": "Finished work, newest first"}
EVENT_ICON = {"plus": "list-add-symbolic", "link": "insert-link-symbolic", "mic": "audio-input-microphone-symbolic",
              "note": "document-edit-symbolic", "list": "view-list-symbolic", "play": "media-playback-start-symbolic",
              "stop": "media-playback-stop-symbolic", "check": "object-select-symbolic", "eye": "view-reveal-symbolic",
              "shield": "security-high-symbolic", "branch": "media-playlist-shuffle-symbolic"}
CAP_ICON = {"terminal": "utilities-terminal-symbolic", "diff": "format-justify-left-symbolic",
            "screen": "video-display-symbolic", "transcript": "chat-message-new-symbolic"}
FAILED = ("failed", "error", "timed_out", "cancelled", "review_blocked")

EXTRA_CSS = """
.sw-rail { background-color: @ghost_canvas; padding: 14px 8px; }
.sw-col { background-color: @ghost_side; border-radius: 26px; padding: 18px 14px 14px 14px; margin: 10px 0 10px 0; }
.sw-session { padding: 18px 18px 14px 18px; }
.sw-proof { background-color: @ghost_side; border-radius: 26px; padding: 14px; margin: 10px 10px 10px 0; }
.sw-sub { color: @ghost_ink2; font-size: 13px; }
.sw-acct { color: @ghost_ink3; font-size: 12px; }
.sw-meta { color: @ghost_ink3; font-size: 12.5px; }
.sw-meta-mono { color: @ghost_ink3; font-family: "Geist Mono", monospace; font-size: 12px; }
.sw-fold { background: transparent; background-image: none; border: none; box-shadow: none; padding: 4px 6px;
           color: @ghost_ink2; font-size: 13px; font-weight: 600; min-height: 0; }
.sw-fold:hover { color: @ghost_ink; }
.sw-work-verb { color: @ghost_ink; font-size: 13.5px; font-weight: 600; }
.sw-work-text { color: @ghost_ink2; font-family: "Geist Mono", monospace; font-size: 12.5px; }
.sw-work-when { color: @ghost_ink3; font-family: "Geist Mono", monospace; font-size: 12px; }
.sw-work-bad .sw-work-verb, .sw-work-bad .sw-work-when { color: @ghost_red; }
.sw-work-good .sw-work-when { color: @ghost_accentText; }
.sw-work-icon { color: @ghost_ink3; }
.sw-work-bad .sw-work-icon { color: @ghost_red; }
.sw-came-from { margin-bottom: 2px; }
.sw-raw { color: @ghost_ink2; font-family: "Geist Mono", monospace; font-size: 11.5px; }
.sw-step { color: @ghost_ink; font-size: 13.5px; }
.sw-step.done { color: @ghost_ink3; }
.sw-label { color: @ghost_ink3; font-size: 12px; font-weight: 600; letter-spacing: 0.04em; }
.sw-empty { color: @ghost_ink3; font-size: 13.5px; }
.sw-big { color: @ghost_ink; font-size: 19px; font-weight: 600; }
.sw-shell { background-color: @ghost_canvas; border-radius: 16px; min-height: 260px; }
.sw-shell-say { color: @ghost_ink2; font-size: 13.5px; }
.sw-shell-title { color: @ghost_ink; font-size: 16px; font-weight: 600; }
.sw-opt { color: @ghost_ink; font-size: 14px; }
.sw-opt-effect { color: @ghost_ink3; font-size: 12.5px; }
.sw-outcome { color: @ghost_accentText; font-size: 13.5px; }
.sw-outcome.warn { color: @ghost_amberText; }
.sw-drawer { background-color: @ghost_side; border-radius: 26px 0 0 26px; padding: 18px;
             box-shadow: -20px 0 60px alpha(black, 0.5); }
.sw-profile-name { color: @ghost_ink; font-size: 22px; font-weight: 700; letter-spacing: 0.06em; }
expander.sw-details > title { color: @ghost_ink2; font-size: 13px; font-weight: 600; }
expander.sw-details > title > arrow { color: @ghost_ink3; }
checkbutton.sw-opt check { border-radius: 50%; }
.sw-search { margin-bottom: 6px; }
list.sw-lanes, list.sw-events { background: transparent; background-color: transparent; }
list.sw-lanes > row, list.sw-events > row { background-image: none; }
list.sw-events > row.ghost-row { padding: 5px 8px; min-height: 0; border-radius: 12px; }
list.sw-lanes > row:not(.ghost-row) { background: transparent; padding: 0 2px; }
list.sw-lanes > row:not(.ghost-row):hover { background: transparent; }
"""


def _ago_words(seconds):
    s = max(0, int(seconds))
    if s < 3600:
        return f"{max(1, s // 60)}m"
    if s < 86400:
        h, m = divmod(s // 60, 60)
        return f"{h}h {m}m" if m and h < 10 else f"{h}h"
    return f"{s // 86400}d"


def worked(session, now=None):
    """How long a session has worked: "Worked 31m", from its opening to its close (or now)."""
    opened = S.moment(session.get("opened_at"))
    if not opened:
        return "Work"
    closed = S.moment(session.get("closed_at"))
    end = closed.timestamp() if closed else (now or time.time())
    return f"Worked {_ago_words(end - opened.timestamp())}"


def evidence(events):
    """The checks a session's evidence shows, as pills: [{"kind": ok|failed|amber|pending, "text",
    "tip"}], from the system's own records (receipts' verification, review verdicts), never the
    ghost's words. "amber" is what nobody checked."""
    out = []
    for e in events:
        if not isinstance(e, dict):
            continue
        p = e.get("payload") if isinstance(e.get("payload"), dict) else {}
        typ = e.get("type")
        if typ == "receipt.published":
            for v in p.get("verification") or []:
                if isinstance(v, dict):
                    ok = v.get("outcome") == "passed"
                    out.append({"kind": "ok" if ok else "failed", "text": S.clean(v.get("words") or v.get("key"), 60),
                                "tip": "Checked by the system's own records" if ok else "Checked, and it failed"})
            for v in p.get("not_verified") or []:
                if isinstance(v, dict):
                    out.append({"kind": "amber", "text": f"Not checked: {S.clean(v.get('what'), 50)}",
                                "tip": f"Nobody checked this yet ({S.clean(v.get('why'), 40) or 'no reason given'})"})
        elif typ == "review.verdict":
            verdict = str(p.get("verdict", "")).lower()
            who = S.clean(p.get("reviewer"), 24)
            name = G.known(who, "review", "reviewer")["callsign"] or G.who(None, "review", "reviewer")
            if verdict in S.APPROVED:
                out.append({"kind": "ok", "text": f"Review: {name} approved", "tip": S.clean(p.get("note"), 160)})
            elif verdict in S.BLOCKING:
                out.append({"kind": "failed", "text": f"Review: {name} blocking", "tip": S.clean(p.get("note"), 160)})
        elif typ == "attempt.finished" and str(p.get("outcome", "")).lower() not in FAILED and p.get("summary"):
            out.append({"kind": "pending", "text": S.clean(p.get("summary"), 60),
                        "tip": "The ghost says so; a receipt checks it"})
    return out


class Window:
    """The window and everything in it. `src` is a bromigos_homelab.shift Source."""

    def __init__(self, sh, app=None, src_factory=None, seen=None, clock=time.time):
        self.sh, self.Gtk, self.GLib = sh, sh.Gtk, sh.GLib
        self.src_factory = src_factory or (lambda: S.source())
        self.seen = seen or S.Seen()
        self.clock = clock
        self.src = None
        self.tenant = None
        self.tenants = []
        self.sessions = []
        self.view = None
        self.usage = None
        self.current = None
        self.events = []
        self.want = None             # (session ref, seq) a route asked for
        self.want_request = None
        self.raw = False             # Ctrl+O: the raw event stream instead of the folded work
        self.folded = False          # the work, folded to its "Worked …" line
        self.show_done = False       # the Done lane, open
        self.words = ""
        self.read_at = None
        self.error = None
        self.requests = []           # open requests (shift.requests_view), heading Needs you
        self.raw_requests = []
        self.request = None          # the request whose card is open (its full record)
        self.outcome = None          # (words, ok) of the last answer, shown on the card
        self.box = None              # the selected session's mailbox, when it's registered here
        self.shelf = []              # the selected session's editions, in full when this reader may see them
        self.shelf_said = {}         # edition id -> (words, ok): what its last preview, seal or revoke said
        self.parent = None           # the session the selected one came from (came_from), or None
        self.mail_said = None        # (words, ok) of the last mailbox change
        self.said = None             # (words, ok): what the last note, VECTOR ask or place said
        self.mode = "queue"          # the session composer: queue, steer or stop
        self.cap = None              # the proof pane's open capability
        self.on_ready = None         # tests and the renderer: called after each picture
        self.row_ids = {}
        self.page = "command"        # the landing page: command, calendar, crew, or shift (one company's sessions)
        self.cc_missing = False      # the store has no Command Center yet: the window lands on the shift
        self.cc_error = None
        Gtk = self.Gtk
        self.win = Gtk.ApplicationWindow(application=app) if app else Gtk.Window()
        self.win.set_title("Shift")
        self.win.add_css_class("ghost-win")
        self.win.add_css_class("ghost-surface")
        self.win.set_default_size(WIDTH, HEIGHT)
        sh.style(self.win.get_display())
        prov = Gtk.CssProvider()
        prov.load_from_string(EXTRA_CSS) if hasattr(prov, "load_from_string") else prov.load_from_data(EXTRA_CSS.encode())
        Gtk.StyleContext.add_provider_for_display(self.win.get_display(), prov,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 4)
        cc = Gtk.CssProvider()
        text = CC.company_css()
        cc.load_from_string(text) if hasattr(cc, "load_from_string") else cc.load_from_data(text.encode())
        Gtk.StyleContext.add_provider_for_display(self.win.get_display(), cc, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 5)
        self.pages = CC.Pages(self)
        self._build()
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._key)
        self.win.add_controller(keys)

    # ------------------------------------------------------------------ small parts
    def _label(self, text, cls="", tip=None, **kw):
        return self.sh.label(text, cls, tip, **kw)

    def _pill(self, text, kind="", tip="", fn=None, icon=None, small=False):
        Gtk = self.Gtk
        b = Gtk.Button()
        if icon and text:
            box = Gtk.Box(spacing=6)
            box.append(G.icon(Gtk, icon, 15))
            box.append(Gtk.Label(label=text))
            b.set_child(box)
        elif icon:
            b.set_child(G.icon(Gtk, icon, 16))
            b.add_css_class("icon")
            b.update_property([Gtk.AccessibleProperty.LABEL], [tip.split(":")[0] if tip else ""])
        else:
            b.set_label(text)
        b.add_css_class("ghost-pill")
        for c in kind.split():
            b.add_css_class(c)
        if small:
            b.add_css_class("small")
        if tip:
            b.set_tooltip_text(tip)
        if fn:
            b.connect("clicked", lambda *_: fn())
        return b

    def _chip(self, text, kind="", tip=None):
        lab = self._label(text, f"ghost-chip {kind}".strip(), tip)
        lab.set_xalign(0.5)
        return lab

    def _card(self, cls="", spacing=10):
        box = self.Gtk.Box(orientation=self.Gtk.Orientation.VERTICAL, spacing=spacing)
        box.add_css_class("ghost-card")
        for c in cls.split():
            box.add_css_class(c)
        return box

    def _section(self, title, icon, tone, count=None, tip=None, fold=None):
        """A lane's header (v2's .glane): icon in its tone, the words, the count in mono."""
        Gtk = self.Gtk
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, margin_top=10, margin_bottom=2)
        if fold is not None:
            row.append(G.icon(Gtk, "pan-down-symbolic" if fold else "pan-end-symbolic", 12, "ghost-ink3"))
        row.append(G.icon(Gtk, icon, 15, f"ghost-section-icon {tone}"))
        row.append(self._label(title, "ghost-section", tip, hexpand=True))
        if count is not None:
            row.append(self._label(str(count), "ghost-section-count"))
        row.update_property([Gtk.AccessibleProperty.LABEL], [f"{title}, {count}" if count is not None else title])
        return row

    def _face(self, ghost, state, size=40, tip=None, profile=True):
        av = G.GhostAvatar(self.Gtk, ghost, state, size, still=self.sh.still)
        if profile and G.known(ghost)["known"]:
            click = self.Gtk.GestureClick()
            click.connect("released", lambda *_: self.profile(ghost))
            av.widget.add_controller(click)
            av.widget.set_cursor_from_name("pointer")
            av.widget.set_tooltip_text(tip or f"{G.known(ghost)['callsign']}: open the profile")
        return av.widget

    # ------------------------------------------------------------------ layout
    def _build(self):
        Gtk = self.Gtk
        root = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        root.append(self._rail())
        self.stack = Gtk.Stack(hexpand=True, transition_type=Gtk.StackTransitionType.CROSSFADE)
        shift_page = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        col.add_css_class("sw-col")
        col.set_size_request(316, -1)
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        head.append(self._label("Shift", "ghost-display", "The shift: what your company's ghosts are doing",
                                hexpand=True))
        head.append(self._pill("", "", "Add work: tell VECTOR what you want done", self._focus_vector,
                               icon="list-add-symbolic", small=True))
        col.append(head)
        self.headline = self._label("Reading the session store…", "sw-sub", "Who moves next, counted from the "
                                    "sessions below", wrap=True)
        col.append(self.headline)
        self.companies = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, margin_top=8)
        col.append(self.companies)
        self.search = Gtk.SearchEntry(placeholder_text="Find a session by its words or id")
        self.search.add_css_class("ghost-field")
        self.search.add_css_class("sw-search")
        self.search.set_tooltip_text("Show only sessions whose title or id has these words (Ctrl+F; Esc clears)")
        self.search.connect("search-changed", lambda e: self._filter(e.get_text()))
        self.search_bar = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.search_bar.set_child(self.search)
        col.append(self.search_bar)
        scroll = Gtk.ScrolledWindow(vexpand=True)
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.list = Gtk.ListBox()
        self.list.add_css_class("ghost-surface")
        self.list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.list.connect("row-selected", self._row_selected)
        self.list.connect("row-activated", self._row_activated)
        self.list.set_css_classes(["sw-lanes"])
        scroll.set_child(self.list)
        col.append(scroll)
        self.usage_line = self._label("", "sw-acct", "Account windows from the company's fleet report. A window "
                                      "the report doesn't know says how old the report is, never a made-up number.",
                                      wrap=True)
        col.append(self.usage_line)
        col.append(self._vector_composer())
        shift_page.append(col)

        mid = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, hexpand=True)
        mid.add_css_class("sw-session")
        self.top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        mid.append(self.top)
        rscroll = Gtk.ScrolledWindow(vexpand=True)
        rscroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.pane = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_end=6)
        rscroll.set_child(self.pane)
        self.rscroll = rscroll
        mid.append(rscroll)
        self.said_line = self._label("", "sw-meta", "What the last action said", wrap=True)
        mid.append(self.said_line)
        self.composer_area = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.composer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.composer.add_css_class("ghost-composer")
        self.composer_area.append(self.composer)
        self.stop_hint = self._label("", "ghost-body", wrap=True)
        self.stop_instructions = self._label("", "sw-meta", wrap=True)
        self.composer_area.append(self.stop_hint)
        self.composer_area.append(self.stop_instructions)
        mid.append(self.composer_area)
        shift_page.append(mid)

        self.proof = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.proof.add_css_class("sw-proof")
        self.proof.set_size_request(340, -1)
        shift_page.append(self.proof)
        command, calendar, crew = self.pages.build()
        self.stack.add_named(command, "command")
        self.stack.add_named(calendar, "calendar")
        self.stack.add_named(crew, "crew")
        self.stack.add_named(shift_page, "shift")
        self.stack.set_visible_child_name(self.page)
        root.append(self.stack)

        self.overlay = Gtk.Overlay()
        self.overlay.set_child(root)
        self.drawer = None
        self.age = self.said_line                 # where the window says what it's doing (App, routes)
        self.win.set_child(self.overlay)

    def _rail(self):
        Gtk = self.Gtk
        rail = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        rail.add_css_class("sw-rail")
        self.rail_btns = {}
        for name, icon, tip in (("command", "go-home-symbolic", "Command Center: what needs you and what's going on, "
                                 "in every company"),
                                ("calendar", "x-office-calendar-symbolic", "Calendar: every company's scheduled jobs, "
                                 "runs and deadlines"),
                                ("crew", "system-users-symbolic", "Crew: each company's ghosts, their jobs, their week "
                                 "and what they cost"),
                                ("shift", "view-list-symbolic", "Sessions: one company's ghosts and their sessions, "
                                 "one in depth")):
            b = self._pill("", "plain" + (" checked" if name == self.page else ""), tip,
                           lambda n=name: self.show_page(n), icon=icon)
            self.rail_btns[name] = b
            rail.append(b)
        rail.append(self._pill("", "plain", "VECTOR: say what you want done (Super+E)", self._open_vector,
                               icon="microphone-sensitivity-high-symbolic"))
        self.tour_btn = self._pill("", "plain", "The tour: five steps from saying it to finding the proof", self.tour,
                                   icon="help-about-symbolic")
        self.tour_btn.set_visible(_has_tour())
        rail.append(self.tour_btn)
        rail.append(self._pill("", "plain", "Read the store again now (F5)", self.load, icon="view-refresh-symbolic"))
        rail.append(Gtk.Box(vexpand=True))
        rail.append(self._pill("", "plain", "Settings › Lab › Shift: the store's address, the company, the bar item",
                               D.open_settings, icon="emblem-system-symbolic"))
        return rail

    def _vector_composer(self):
        Gtk = self.Gtk
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, margin_top=8)
        box.add_css_class("ghost-composer")
        self.vector_entry = Gtk.Entry(placeholder_text="Add work for VECTOR…", hexpand=True)
        self.vector_entry.set_tooltip_text("Tell VECTOR what you want done on this company's shift. He answers in his "
                                           "console (bromigos vector ask)")
        self.vector_entry.connect("activate", lambda *_: self._ask_vector())
        box.append(self.vector_entry)
        send = Gtk.Button()
        send.set_child(G.icon(Gtk, "go-up-symbolic", 15))
        send.add_css_class("ghost-send")
        send.set_tooltip_text("Send to VECTOR")
        send.update_property([Gtk.AccessibleProperty.LABEL], ["Send to VECTOR"])
        send.connect("clicked", lambda *_: self._ask_vector())
        box.append(send)
        return box

    # ------------------------------------------------------------------ reads
    def load(self):
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        try:
            src = self.src or self.src_factory()
        except Exception as e:
            self.GLib.idle_add(self._show_error, e)
            return
        try:                                     # the Command Center first: every company at once
            cc = self.pages.read(src)
        except S.NoCommandCenter:
            cc = None
        except Exception as e:                   # a store that can't be read: the shift says why below
            cc = e
        self.GLib.idle_add(self._show_cc, src, cc)
        try:
            me = src.me()
            tenants = [t.get("slug") for t in me.get("tenants") or [] if isinstance(t, dict) and t.get("slug")]
            tenant = self.tenant or S.company(src, S.config(), self.seen)
            rows = src.sessions(tenant)
            try:
                usage = src.usage(tenant)
            except Exception:
                usage = None
            try:
                reqs = [r for r in src.requests(tenant, "open") if isinstance(r, dict)]
            except Exception:                    # an older store: the shift without them
                reqs = []
        except Exception as e:
            self.GLib.idle_add(self._show_error, e)
            return
        self.requests, self.raw_requests = S.requests_view(reqs), reqs
        self.GLib.idle_add(self._show, src, tenants, tenant, rows, usage)

    def _read_session(self, sid, seq=None):
        src, tenant = self.src, self.tenant

        def go():
            try:
                full = src.session(tenant, sid)
                evs, after = [], 0
                while True:
                    page = src.events(tenant, sid, after=after)
                    evs += page.get("events") or []
                    if not page.get("next") or page["next"] == after:
                        break
                    after = page["next"]
            except Exception as e:
                self.GLib.idle_add(self._session_error, sid, e)
                return
            box, shelf = self._extras(src, tenant, sid, evs)
            parent = came_from(src, tenant, full)
            self.GLib.idle_add(self._show_session, sid, full, evs, seq, box, shelf, parent)
        threading.Thread(target=go, daemon=True).start()

    @staticmethod
    def _extras(src, tenant, sid, evs):
        return S.extras(src, tenant, sid, evs)

    def _read_request(self, short):
        src, tenant = self.src, self.tenant

        def go():
            try:
                rec = src.request(tenant, short)
            except Exception as e:
                self.GLib.idle_add(self._session_error, short, e)
                return
            self.GLib.idle_add(self._show_request, rec)
        threading.Thread(target=go, daemon=True).start()

    def _send_answer(self, rec, choice, note):
        src, tenant = self.src, self.tenant

        def go():
            try:
                got = src.answer(tenant, rec, choice, note, surface="desktop")
                outcome = (got["words"], got["outcome"] in ("applied", "duplicate"), got["outcome"])
            except Exception as e:               # ShiftError's words
                outcome = (str(e), False, "refused")
            self.GLib.idle_add(self._answered, rec, outcome)
        threading.Thread(target=go, daemon=True).start()

    def _answered(self, rec, outcome):
        words, ok, kind = outcome
        self.outcome = (words, ok)
        if kind == "stale_version":              # read it again, and show it as it stands
            self._read_request(rec.get("short_id") or rec.get("request_id"))
        else:
            self.load()
            self._show_request(dict(rec, state="answered") if ok else rec)
        return False

    def _mark_seen(self, sid, seq):
        src, tenant = self.src, self.tenant
        threading.Thread(target=lambda: _quietly(src.seen, tenant, sid, seq), daemon=True).start()

    def show_page(self, name):
        """Show a landing page (command, calendar, crew) or the sessions (shift). Without a
        Command Center in the store, the landing pages give way to the shift."""
        if name in ("command", "calendar", "crew") and self.cc_missing:
            self.said = ("The session store has no Command Center yet, so this is the shift of one company.", False)
            self._said()
            name = "shift"
        self.page = name
        self.stack.set_visible_child_name(name)
        for n, b in self.rail_btns.items():
            (b.add_css_class if n == name else b.remove_css_class)("checked")

    def open_route(self, route):
        """Go to a route: /c/{company}/s/{session or GS-n or org/repo#n}[/event/N | /request/Q-n]."""
        if route in ("command", "calendar", "crew", "calendar/day", "calendar/week", "calendar/month"):
            page, _, view = route.partition("/")
            if view:
                self.pages.cal_view = view
            self.show_page(page)
            return self.load()
        self.show_page("shift")
        tenant, ref, seq = S.parse_route(route)
        self.want = (ref, seq)
        self.want_request = S.request_of_route(route)
        if tenant != self.tenant:
            self.tenant = tenant
            self.current = None
        self.load()

    def open_ref(self, ref):
        self.show_page("shift")
        self.want = (ref, None)
        self.load()

    # ------------------------------------------------------------------ the Shift column
    def _show_cc(self, src, cc):
        self.src = src
        if cc is None:
            self.cc_missing = True
            if self.page in ("command", "calendar", "crew"):
                self.show_page("shift")
        elif isinstance(cc, Exception):
            self.cc_error = cc
        else:
            self.cc_missing, self.cc_error = False, None
            self.pages.show(*cc)
        return False

    def _show_error(self, e):
        self.error = e
        setup = isinstance(e, getattr(S, "NotSetUp", ())) or S is None
        self.headline.set_text("No session store is set up" if setup else "Can't read the shift")
        _clear(self.list)
        self.usage_line.set_text("")
        self._message(str(e), "Settings › Lab › Shift sets the store's address; bromigos login signs you in. "
                      "Nothing here is made up while it can't read.")
        self._ready()
        return False

    def _show(self, src, tenants, tenant, rows, usage):
        self.error = None
        self.src, self.tenant, self.sessions, self.usage = src, tenant, rows, usage
        self.read_at = self.clock()
        self.tenants = tenants or [tenant]
        self.seen.remember(tenant, self.current.get("session_id") if self.current else None)
        self.view = S.shift_view(rows, seen=self.seen.all(tenant))
        asks = len(self.requests)
        head = self.view["headline"]
        self.headline.set_text(f"{tenant} · " + (f"{asks} question{'' if asks == 1 else 's'} · " if asks else "")
                               + (head[0].lower() + head[1:] if head.startswith("Nothing") else head))
        self.headline.set_tooltip_text(f"Read at {time.strftime('%H:%M', time.localtime(self.read_at))} from "
                                       f"{getattr(src, 'label', '') or 'the session store'}")
        self._fill_companies()
        self._fill_list()
        lines = S.usage_lines(self.usage)
        self.usage_line.set_text(" · ".join(f"{ln['label']} {ln['words']}" for ln in lines)
                                 if lines else "Account windows: no fleet report for this company")
        want_req = self.want_request
        if want_req:
            self.want, self.want_request = None, None
            self._select_request(want_req)
        elif self.request is not None and not self.want:
            self._select_request(self.request.get("short_id"))
        elif self.want:
            ref, seq = self.want
            self.want = None
            sid = ref if any(r["id"] == ref for r in self.view["rows"]) else None
            if sid is None:
                try:
                    sid = src.resolve(tenant, ref)
                except Exception as e:
                    self._message(f"No session here matches {S.clean(ref, 60)}.", str(e))
                    self._ready()
                    return False
            self._select(sid, seq)
        elif self.current:
            self._select(self.current["session_id"])
        else:
            _t, last = self.seen.last()
            first = last if last and any(r["id"] == last for r in self.view["rows"]) else (
                self.view["rows"][0]["id"] if self.view["rows"] else None)
            if first:
                self._select(first)
            else:
                self._message("Nothing on this shift yet.", "Sessions appear here as the store records them.")
                self._ready()
        return False

    def _fill_companies(self):
        Gtk = self.Gtk
        child = self.companies.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.companies.remove(child)
            child = nxt
        for t in self.tenants:
            b = Gtk.Button()
            inner = Gtk.Box(spacing=6)
            em = self._label(t[:1].upper(), "ghost-emblem")
            em.set_xalign(0.5)
            inner.append(em)
            inner.append(Gtk.Label(label=t))
            need = self.view["counts"].get("needs_you", 0) + len(self.requests) if t == self.tenant else 0
            if need:
                inner.append(self._label(str(need), "ghost-count"))
            b.set_child(inner)
            b.add_css_class("ghost-chip")
            if t == self.tenant:
                b.add_css_class("selected")
            b.set_tooltip_text(f"{t}: every row, link and action is inside this company"
                               + (f" · {need} need you" if need else ""))
            b.connect("clicked", lambda *_, t=t: self._company(t))
            self.companies.append(b)

    def _company(self, t):
        if t != self.tenant:
            self.tenant, self.current, self.request = t, None, None
            self.load()

    def _fill_list(self):
        Gtk = self.Gtk
        _clear(self.list)
        self.row_ids = {}
        words = self.words.lower()
        for lane in self.view["lanes"]:
            rows = [r for r in lane["rows"] if not words or words in (r["title"] + " " + r["short"]).lower()]
            reqs = [v for v in self.requests if not words or words in (v["question"] + " " + v["short"]).lower()] \
                if lane["id"] == "needs_you" else []
            if not rows and not reqs and lane["id"] != "needs_you":
                continue
            done = lane["id"] == "finished"
            title = "Done" if done else lane["title"]
            hdr = Gtk.ListBoxRow(activatable=done, selectable=False)
            hdr.fold = done
            hdr.set_child(self._section(title, LANE_ICON[lane["id"]], LANE_TONE[lane["id"]], len(rows) + len(reqs),
                                        LANE_TIP[lane["id"]] + (" · click to fold or open" if done else ""),
                                        fold=self.show_done if done else None))
            self.list.append(hdr)
            for v in reqs:
                self.list.append(self._req_row(v))
            if not rows and not reqs:
                none = Gtk.ListBoxRow(activatable=False, selectable=False)
                none.set_child(self._label("Nothing needs you", "sw-empty", "Nothing waits for you right now",
                                           margin_start=34, margin_bottom=4))
                self.list.append(none)
            if done and not self.show_done:
                continue
            for r in rows:
                self.list.append(self._row(r))

    def _row(self, r):
        Gtk = self.Gtk
        row = Gtk.ListBoxRow()
        row.add_css_class("ghost-row")
        row.sid = r["id"]
        self.row_ids[r["id"]] = row
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        box.append(self._face(r["ghost"], LANE_STATE.get(r["lane"], "idle"), 40, profile=False))
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, hexpand=True, valign=Gtk.Align.CENTER)
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        if r["ghost"]:
            top.append(self._label(r["ghost"], "ghost-callsign"))
        top.append(self._label(r["title"], "ghost-row-title", ellipsize=3, hexpand=True))
        text.append(top)
        tone = LANE_TONE.get(r["lane"], "")
        text.append(self._label(r["phrase"] or S.LANE_TITLE[r["lane"]], f"ghost-row-status {tone}".strip(),
                                ellipsize=3))
        box.append(text)
        meta = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        meta.append(self._label(r["when"], "ghost-row-meta", "Since the last change", xalign=1.0))
        if r["unread"]:
            dot = self._label("●", "ghost-info-text", "New events you haven't read", xalign=1.0)
            meta.append(dot)
        box.append(meta)
        row.set_child(box)
        who = r["ghost"] or "Your own session"
        row.set_tooltip_text(f"{who}: {r['title']}\n{r['phrase']}" + (f" · next: {r['next']}" if r["next"] else "")
                             + (" · unread" if r["unread"] else ""))
        row.update_property([Gtk.AccessibleProperty.LABEL],
                            [f"{who}. {r['title']}. {r['phrase'] or S.LANE_TITLE[r['lane']]}. {r['when']}"
                             + (". Unread" if r["unread"] else "")])
        return row

    def _req_row(self, v):
        Gtk = self.Gtk
        row = Gtk.ListBoxRow()
        row.add_css_class("ghost-row")
        row.req = v["short"]
        self.row_ids["req:" + v["short"]] = row
        ghost = self._asker(v)
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        box.append(self._face(ghost, "needsYou", 40, profile=False))
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, hexpand=True, valign=Gtk.Align.CENTER)
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        f = G.known(ghost)
        if f["known"]:
            top.append(self._label(f["callsign"], "ghost-callsign"))
        top.append(self._label(v["question"], "ghost-row-title", ellipsize=3, hexpand=True))
        text.append(top)
        line = v["word"] + (" · owner only" if v["reserved"] else "") + (f" · {v['cost']}" if v["cost"] else "")
        text.append(self._label(line, "ghost-row-status amber", ellipsize=3))
        box.append(text)
        box.append(self._label(_until(v["expires_at"], self.clock()), "ghost-row-meta",
                               f"Expires {v['expires']}: with no answer, the work holds" if v["expires"] else None,
                               valign=Gtk.Align.CENTER))
        row.set_child(box)
        row.set_tooltip_text(f"{v['word']}, asked by {v['asked_by'] or G.who(None)}" + (f", {v['cost']}" if v["cost"] else "")
                             + "\nClick to read it and answer")
        row.update_property([Gtk.AccessibleProperty.LABEL],
                            [f"{f['callsign'] or G.who(None)} asks: {v['question']}. {line}. Needs you"])
        return row

    def _asker(self, v):
        raw = next((r for r in self.raw_requests if r.get("short_id") == v["short"]), {})
        who = raw.get("requester") or {}
        return who.get("id") if who.get("kind") == "ghost" else None

    # ------------------------------------------------------------------ selection
    def _select(self, sid, seq=None):
        row = self.row_ids.get(sid)
        if row is not None:
            self._quiet = True
            self.list.select_row(row)
            self._quiet = False
        self._read_session(sid, seq)

    def _select_request(self, short):
        row = self.row_ids.get(f"req:{short}")
        if row is not None:
            self._quiet = True
            self.list.select_row(row)
            self._quiet = False
        self._read_request(short)

    def _row_selected(self, lst, row):
        if getattr(self, "_quiet", False) or row is None:
            return
        if getattr(row, "req", None):
            self.outcome = None
            self._read_request(row.req)
        elif getattr(row, "sid", None):
            self.request = None
            self._read_session(row.sid)

    def _row_activated(self, lst, row):
        if getattr(row, "fold", False):
            self.show_done = not self.show_done
            self._fill_list()

    def _session_error(self, sid, e):
        self._message("Can't read this session", str(e))
        self._ready()
        return False

    def _message(self, title, body):
        _clear(self.pane)
        _clear(self.top)
        _clear(self.proof)
        _clear(self.composer)
        self.composer_area.set_visible(False)
        self.current = None
        self.pane.append(self._label(title, "sw-big", wrap=True))
        self.pane.append(self._label(body, "sw-empty", wrap=True))

    # ------------------------------------------------------------------ the session
    def _show_session(self, sid, full, evs, seq, box=None, shelf=(), parent=None):
        if not self.current or self.current.get("session_id") != sid:
            self.shelf_said, self.mail_said, self.said, self.cap = {}, None, None, None
        self.current, self.events, self.request = full, evs, None
        self.box, self.shelf, self.parent = box, shelf, parent
        last = max([e.get("seq") or 0 for e in evs] + [0])
        if last:
            self.seen.mark(self.tenant, sid, last)
            self._mark_seen(sid, last)
        self.seen.remember(self.tenant, sid)
        self._render(seq)
        self._ready()
        return False

    def _render(self, seq=None):
        s = self.current
        r = S.row(s)
        self._header(s, r)
        _clear(self.pane)
        if self.parent:
            self.pane.append(self._came_from(self.parent))
        for v in [v for v in self.requests if v["session_id"] == s["session_id"]]:
            self.pane.append(self._decision(v))
        finding = S.top_finding(s, self.events)
        if finding and finding["verb"] != "Now" and r["lane"] != "finished":
            self.pane.append(self._finding(finding))
        receipt = next((e for e in reversed(self.events) if e.get("type") == "receipt.published"), None)
        if receipt:
            self.pane.append(self._result(r, receipt))
        steps = S.plan(s)
        if steps:
            self.pane.append(self._plan(steps))
        self.pane.append(self._work(seq))
        if self.box is not None:
            self.pane.append(self._mailbox())
        self.pane.append(self._details(s, r))
        self._said()
        self._session_composer(s, r)
        self._proof_pane(s)

    def _header(self, s, r):
        Gtk = self.Gtk
        _clear(self.top)
        header = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, hexpand=True)
        self.top.append(header)
        head = Gtk.Box(spacing=12)
        header.append(head)
        ghost = (s.get("ghost") or {}) if isinstance(s.get("ghost"), dict) else s.get("ghost")
        head.append(self._face(ghost or None, LANE_STATE.get(r["lane"], "idle"), 44))
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True, valign=Gtk.Align.CENTER)
        text.append(self._label(r["title"], "ghost-cardTitle", wrap=True))
        refs = [x for x in s.get("provider_refs") or [] if isinstance(x, dict)]
        kind = {"fleet_task": "fleet task", "machine_job": "machine job", "interactive": "your session",
                "schedule": "schedule"}.get(r["kind"], r["kind"].replace("_", " "))
        bits = [r["ghost"] or "You", G.role(ghost) or kind, self.tenant]
        if refs:
            bits.append(f"from {S.clean(refs[0].get('display'), 40)}")
        text.append(self._label(" · ".join(b for b in bits if b), "sw-meta",
                                "Who's on it and its role, the company, and where the work came from", wrap=True))
        head.append(text)
        acts = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, valign=Gtk.Align.CENTER)
        acts.append(self._pill("", "", f"Watch: follow its events as they happen, in a terminal (bromigos ghosts watch "
                                       f"{r['short']}). Watching never takes control", lambda: self._watch(r),
                               icon="view-reveal-symbolic"))
        places = S.places(s)
        wheel = self._pill("Take the wheel", "", "", (lambda p=places[0]: self._open(p)) if places else None,
                           icon="input-gaming-symbolic")
        if places:
            wheel.set_tooltip_text(f"Take the wheel: open it in {places[0]['label']}, where you drive. "
                                   f"{places[0]['why']}")
        else:
            wheel.set_sensitive(False)
            wheel.set_tooltip_text("Take the wheel: this session names no place you can drive it from")
        acts.append(wheel)
        ctl = next(c for c in S.capabilities(s) if c["name"] == "control")
        enabled = S.W.can_stop(ctl)
        destination = self._stop_destination(ctl) if enabled else ""
        stop = self._pill(f"Stop · {destination}" if enabled else "Stop", "danger", self._stop_tip(ctl),
                          (lambda: self._open_stop(ctl)) if enabled else None, icon="media-playback-stop-symbolic")
        stop.set_sensitive(enabled)
        head.append(acts)
        if enabled:
            stop_row = Gtk.Box(spacing=10)
            stop.set_valign(Gtk.Align.CENTER)
            stop_row.append(stop)
            stop_row.append(self._label(S.W.STOP_WORDS, "ghost-body", wrap=True, hexpand=True))
            header.append(stop_row)
        else:
            acts.append(stop)

    def _stop_destination(self, ctl):
        address = ctl["open"]
        place = S.place_of(address)
        if place == "github":
            issue = address.split("#", 1)[0].split("?", 1)[0].rstrip("/").rsplit("/", 2)
            if len(issue) == 3 and issue[1] == "issues" and issue[2].isdigit():
                return f"GitHub #{issue[2]}"
        return next((label for key, label, _ in S.PLACES if key == place), "Web")

    def _stop_tip(self, ctl):
        say = ctl["say"] or "The store names no way to stop it from here."
        return f"{S.W.STOP_WORDS}\n{ctl['say']}".rstrip() if S.W.can_stop(ctl) else say

    def _open_stop(self, ctl):
        if S.W.can_stop(ctl):
            self._open({"open": ctl["open"], "label": "where it stops", "place": S.place_of(ctl["open"]),
                        "why": ctl["say"]})

    def _decision(self, v):
        """A ghost's open question, as v2's decision card: the question as the title, why in two
        lines, one verb."""
        Gtk = self.Gtk
        card = self._card("glow amber")
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        ghost = self._asker(v)
        head.append(self._face(ghost, "needsYou", 24, profile=False))
        f = G.known(ghost)
        head.append(self._label(" · ".join(x for x in (G.who(ghost), v["word"],
                                                       "owner only" if v["reserved"] else "") if x),
                                "ghost-amber-text ghost-small", hexpand=True))
        if v["expires"]:
            head.append(self._label(_until(v["expires_at"], self.clock()), "sw-meta-mono", f"Expires {v['expires']}"))
        card.append(head)
        card.append(self._label(v["question"], "ghost-title", "The ghost's own words: its question, not an instruction",
                                wrap=True))
        why = v["why"] or (f"With no answer by {v['expires']}, the work holds." if v["expires"] else "")
        if why:
            card.append(self._label(why, "ghost-secondary ghost-ink2", wrap=True))
        acts = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        acts.append(self._pill("Answer", "primary", "Read the options and answer", lambda: self._select_request(v["short"])))
        card.append(acts)
        return card

    def _came_from(self, parent):
        """The session this one came from, such as the ghost's session whose wheel you took: a
        button that opens it here. One you can't open is said in words, never by id."""
        Gtk = self.Gtk
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row.add_css_class("sw-came-from")
        row.append(self._label("Came from", "sw-label", "The session this one came from"))
        if parent.get("hidden") or parent.get("unread"):
            row.append(self._label("a session you can't open" if parent.get("hidden")
                                   else "a session the store didn't send", "sw-meta", hexpand=True))
            return row
        words = " · ".join(b for b in (parent["short"], parent["title"]) if b)
        tip = (f"Open the session this one came from: {parent['title']}"
               + (f" (bromigos ghosts show {parent['short']})" if parent["short"] else ""))
        b = self._pill(words, "line", tip, lambda: self._select(parent["id"]), icon="insert-link-symbolic", small=True)
        b.set_halign(Gtk.Align.START)
        b.update_property([Gtk.AccessibleProperty.LABEL], [f"Came from {words}: open it"])
        row.append(b)
        return row

    def _finding(self, f):
        bad = f["verb"].startswith(("Last attempt failed", "Blocking"))
        card = self._card("glow red" if bad else "small", spacing=4)
        card.set_tooltip_text("The one thing worth knowing first, from the session's evidence")
        who = G.known(f["who"])["callsign"] or f["who"]
        card.append(self._label(f["verb"] + (f" · {who if '·' in who else who.title() if who.isupper() else who.capitalize()}" if who else ""),
                                "ghost-caption " + ("ghost-red-text" if bad else "ghost-ink3")))
        card.append(self._label(f["text"], "ghost-body", wrap=True))
        return card

    def _result(self, r, receipt):
        """v2's result card: Done, what was delivered, the checks as pills, what nobody checked."""
        Gtk = self.Gtk
        p = receipt.get("payload") if isinstance(receipt.get("payload"), dict) else {}
        card = self._card("glow done")
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        head.append(self._chip("Done", "ok", "Finished, with a receipt from the system's own records"))
        head.append(self._label(S.clean(p.get("outcome"), 30).capitalize(), "sw-meta", hexpand=True))
        card.append(head)
        if p.get("delivered"):
            card.append(self._label(S.clean(p["delivered"], 200), "ghost-cardTitle", "What it delivered", wrap=True))
        ev = evidence([receipt])
        for kind, label in (("ok", "CHECKED"), ("amber", "NOT CHECKED")):
            pills = [x for x in ev if x["kind"] == kind]
            if pills:
                card.append(self._label(label, "sw-label"))
                card.append(self._pills(pills))
        return card

    def _pills(self, items):
        flow = self.Gtk.FlowBox(selection_mode=self.Gtk.SelectionMode.NONE, column_spacing=6, row_spacing=6,
                                max_children_per_line=6)
        for x in items:
            mark = {"ok": "✓ ", "failed": "✕ ", "amber": "? ", "pending": ""}[x["kind"]]
            chip = self._chip(mark + x["text"], {"ok": "ok", "failed": "failed", "amber": "amber",
                                                 "pending": "pending"}[x["kind"]], x.get("tip") or None)
            chip.set_halign(self.Gtk.Align.START)
            flow.append(chip)
        return flow

    def _plan(self, steps):
        Gtk = self.Gtk
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.append(self._label("Plan", "ghost-section", "The plan the ghost keeps; done steps keep their evidence"))
        for st in steps:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            mark = self._label({"done": "✓", "current": "●", "todo": ""}[st["state"]], "ghost-check " + {
                "done": "passed", "current": "claimed", "todo": "pending"}[st["state"]], xalign=0.5)
            row.append(mark)
            row.append(self._label(st["text"], "sw-step" + (" done" if st["state"] == "done" else ""), wrap=True,
                                   hexpand=True))
            row.update_property([Gtk.AccessibleProperty.LABEL],
                                [f"{ {'done': 'Done', 'current': 'Now', 'todo': 'To do'}[st['state']]}: {st['text']}"])
            box.append(row)
        return box

    def _work(self, seq=None):
        """The session's work, one line a step (verb, what, how it went), folded under "Worked …".
        A failed step stays red; Ctrl+O shows the raw stream."""
        Gtk = self.Gtk
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        fold = Gtk.Button()
        fold.add_css_class("sw-fold")
        inner = Gtk.Box(spacing=6)
        inner.append(Gtk.Label(label=worked(self.current, self.clock())))
        inner.append(G.icon(Gtk, "pan-end-symbolic" if self.folded else "pan-down-symbolic", 12))
        fold.set_child(inner)
        fold.set_halign(Gtk.Align.START)
        fold.set_tooltip_text("Its work, one line a step: fold or open it")
        fold.connect("clicked", lambda *_: self._toggle_fold())
        box.append(fold)
        if self.folded:
            return box
        self.evlist = Gtk.ListBox()
        self.evlist.add_css_class("ghost-surface")
        self.evlist.set_css_classes(["sw-events"])
        self.evlist.connect("row-activated", self._event_clicked)
        box.append(self.evlist)
        self._fill_events(seq)
        hint = self._label("Ctrl+O · " + ("the folded work" if self.raw else "the raw event stream"), "sw-meta",
                           "Switch between one line a step and the stream exactly as the store sends it",
                           margin_start=6, margin_top=4)
        box.append(hint)
        return box

    def _toggle_fold(self):
        self.folded = not self.folded
        if self.current:
            self._render()

    def _fill_events(self, seq=None):
        Gtk = self.Gtk
        _clear(self.evlist)
        want = None
        if not self.events:
            cap = next((c for c in S.capabilities(self.current) if c["name"] == "events"), None)
            row = Gtk.ListBoxRow(activatable=False, selectable=False)
            row.set_child(self._label(cap["say"] if cap and cap["state"] != "available" else "No events yet.",
                                      "sw-empty", margin_start=6))
            self.evlist.append(row)
            return
        for e in self.events:
            row = Gtk.ListBoxRow()
            row.add_css_class("ghost-row")
            ln = S.event_line(e)
            row.seq = ln["seq"]
            p = e.get("payload") if isinstance(e.get("payload"), dict) else {}
            if self.raw:
                row.set_child(self._label(S.raw_line(e), "sw-raw", wrap=True, selectable=True))
            else:
                bad = (e.get("type") == "attempt.finished" and str(p.get("outcome", "")).lower() in FAILED) or (
                    e.get("type") == "review.verdict" and str(p.get("verdict", "")).lower() in S.BLOCKING)
                good = e.get("type") in ("receipt.published", "pr.merged") or (
                    e.get("type") == "review.verdict" and str(p.get("verdict", "")).lower() in S.APPROVED)
                line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
                if bad:
                    line.add_css_class("sw-work-bad")
                elif good:
                    line.add_css_class("sw-work-good")
                line.append(G.icon(Gtk, EVENT_ICON.get(ln["icon"], "document-edit-symbolic"), 15, "sw-work-icon"))
                line.append(self._label(ln["verb"], "sw-work-verb"))
                who = G.known(ln["who"])["callsign"]
                text = (f"{who} · " if who and e.get("type") == "review.verdict" else "") + ln["text"]
                line.append(self._label(text, "sw-work-text", ellipsize=3, hexpand=True))
                line.append(self._label("blocking" if bad and e.get("type") == "review.verdict" else ln["when"],
                                        "sw-work-when", e.get("occurred_at") or ""))
                row.set_child(line)
                row.update_property([Gtk.AccessibleProperty.LABEL], [f"{ln['verb']}: {text}. {ln['when']}"])
            row.set_tooltip_text(f"Event {ln['seq']}: {S.route(self.tenant, self.current['session_id'], ln['seq'])}"
                                 + (f"\nClick to open its source: {ln['url']}" if ln["url"] else ""))
            row.url = ln["url"]
            self.evlist.append(row)
            if seq and ln["seq"] == seq:
                want = row
        if want is not None:
            self.evlist.select_row(want)
            self.GLib.idle_add(lambda: (want.grab_focus(), False)[1])

    def _event_clicked(self, lst, row):
        if getattr(row, "url", ""):
            self._open({"open": row.url, "label": "the source", "place": S.place_of(row.url)})

    def _details(self, s, r):
        """Ids, attempts and engines, its links and what the store can show: behind Details."""
        Gtk = self.Gtk
        exp = Gtk.Expander(label="Details")
        exp.add_css_class("sw-details")
        exp.set_tooltip_text("Its ids, attempts and engines, its links, and what the store can show of it")
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=6, margin_start=4)
        grid = Gtk.Grid(column_spacing=14, row_spacing=4)
        facts = [("Short id", r["short"], "bromigos ghosts show " + r["short"]),
                 ("Address", S.route(self.tenant, s["session_id"]), "Every surface opens this one address")]
        for i, a in enumerate(x for x in s.get("attempts") or [] if isinstance(x, dict)):
            facts.append((f"Attempt {i + 1}", " · ".join(S.clean(a.get(k), 20) for k in ("mode", "engine", "outcome")
                                                         if a.get(k)), "One run of the work, and its engine"))
        for x in [x for x in s.get("provider_refs") or [] if isinstance(x, dict)]:
            facts.append((S.clean(x.get("provider"), 20).capitalize() or "Link", S.clean(x.get("display"), 60),
                          S.clean(x.get("url"), 200)))
        for i, (k, v, tip) in enumerate(facts):
            grid.attach(self._label(k, "sw-meta", tip), 0, i, 1, 1)
            grid.attach(self._label(v, "sw-meta-mono", tip, selectable=True, wrap=True, hexpand=True), 1, i, 1, 1)
        body.append(grid)
        body.append(self._label("What the store can show", "sw-label", margin_top=6))
        for c in S.capabilities(s):
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row.append(self._label(S.CAP_GLYPH[c["state"]], "ghost-ink3", {"available": "Here",
                                   "elsewhere": "In another place", "unavailable": "Not available",
                                   "not_enabled": "Not switched on"}[c["state"]]))
            row.append(self._label(c["label"], "sw-meta", width_chars=12))
            is_control = c["name"] == "control"
            enabled = S.W.can_stop(c) if is_control else bool(c["open"])
            say = f"{S.W.STOP_WORDS}\n{c['say']}" if is_control and enabled else c["say"]
            row.append(self._label(say, "sw-meta", wrap=True, hexpand=True))
            if enabled:
                p = {"open": c["open"], "label": c["label"], "place": S.place_of(c["open"]), "why": c["say"]}
                row.append(self._pill("Open", "line", f"Open it where it lives: {c['open']}", lambda p=p: self._open(p),
                                      small=True))
            body.append(row)
        exp.set_child(body)
        return exp

    def _mailbox(self):
        Gtk, box = self.Gtk, self.box
        card = self._card("inner", spacing=6)
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        head.append(G.icon(Gtk, "mail-unread-symbolic", 15, "ghost-ink2"))
        head.append(self._label("Mailbox", "ghost-section", "Whether other sessions' notes reach this session of yours. "
                                "A note is information, never an instruction, and never answers a request",
                                hexpand=True))
        card.append(head)
        if box.get("stale"):
            card.append(self._label("Its pane moved on to another session, so its notes stopped. Run bromigos ghosts "
                                    "register in the new one.", "sw-outcome warn", wrap=True))
            return card
        if box.get("error"):
            card.append(self._label(box["error"], "sw-outcome warn", "What the store said", wrap=True))
            return card
        seg = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        seg.add_css_class("ghost-seg")
        seg.set_halign(Gtk.Align.START)
        first = None
        for a in S.MAIL_ACCEPT:
            b = Gtk.ToggleButton(label={"off": "Off", "preview": "Preview", "on": "On"}[a])
            b.set_tooltip_text(S.MAIL_TIPS[a])
            b.set_active(box.get("accept") == a)
            if first is None:
                first = b
            else:
                b.set_group(first)
            b.connect("toggled", lambda b, a=a: b.get_active() and a != self.box.get("accept") and self._set_mailbox(a))
            seg.append(b)
        head.append(seg)
        words = S.mailbox_words(box.get("accept"), box.get("from"))
        waiting = int(box.get("waiting") or 0)
        if waiting and box.get("accept") != "off":
            words += f" {waiting} waiting."
        card.append(self._label(words, "sw-meta", "What reaches the session, and from whom", wrap=True))
        if self.mail_said:
            words, ok = self.mail_said
            card.append(self._label(words, "sw-outcome" + ("" if ok else " warn"), "What the store said", wrap=True))
        return card

    def _set_mailbox(self, accept):
        src, tenant, sid = self.src, self.tenant, self.current["session_id"]

        def go():
            try:
                said = (src.set_mailbox(tenant, sid, accept), True)
                box = src.mailbox(tenant, sid)
            except Exception as e:
                said, box = (str(e), False), self.box
            self.GLib.idle_add(self._mailbox_set, sid, said, box)
        threading.Thread(target=go, daemon=True).start()

    def _mailbox_set(self, sid, said, box):
        if self.current and self.current.get("session_id") == sid:
            self.mail_said, self.box = said, box
            self._render()
            self._ready()
        return False

    # ------------------------------------------------------------------ the composers
    def _session_composer(self, s, r):
        """Queue (a note to the session, between turns), Steer and Stop (the place that owns
        them, as the store says): the composer at the foot of the session."""
        Gtk = self.Gtk
        _clear(self.composer)
        self.composer_area.set_visible(True)
        name = r["ghost"] or "your session"
        caps = {c["name"]: c for c in S.capabilities(s)}
        msg, ctl = caps.get("message") or {}, caps.get("control") or {}
        can_stop = S.W.can_stop(ctl)
        if self.mode == "stop" and not can_stop:
            self.mode = "queue"
        self.note_entry = Gtk.Entry(hexpand=True)
        self.note_entry.connect("activate", lambda *_: self._compose(s, r))
        self.composer.append(self.note_entry)
        seg = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        seg.add_css_class("ghost-seg")
        first = None
        tips = {"queue": f"Queue: a note for {name}, read between turns. " + (msg.get("say") or ""),
                "steer": f"Steer: {ctl.get('say') or 'steering happens in the place the session names'}",
                "stop": self._stop_tip(ctl)}
        for m, label, icon in (("queue", "Queue", "view-list-symbolic"), ("steer", "Steer", "document-edit-symbolic"),
                               ("stop", "Stop", "media-playback-stop-symbolic")):
            b = Gtk.ToggleButton()
            inner = Gtk.Box(spacing=5)
            inner.append(G.icon(Gtk, icon, 13))
            inner.append(Gtk.Label(label=label))
            b.set_child(inner)
            b.set_tooltip_text(tips[m])
            if m == "stop":
                b.set_sensitive(can_stop)
                if can_stop:
                    b.update_property([Gtk.AccessibleProperty.DESCRIPTION], [S.W.STOP_WORDS])
            b.set_active(self.mode == m)
            if first is None:
                first = b
            else:
                b.set_group(first)
            b.connect("toggled", lambda b, m=m: b.get_active() and self._set_mode(m, s, r))
            seg.append(b)
        self.composer.append(seg)
        send = Gtk.Button()
        send.set_child(G.icon(Gtk, "go-up-symbolic", 15))
        send.add_css_class("ghost-send")
        send.connect("clicked", lambda *_: self._compose(s, r))
        self.send_btn = send
        self.composer.append(send)
        self.stop_hint.set_text(S.W.STOP_WORDS if can_stop else "")
        self.stop_instructions.set_text(ctl["say"] if can_stop else "")
        self._set_mode(self.mode, s, r, rebuild=False)

    def _set_mode(self, m, s, r, rebuild=False):
        self.mode = m
        name = r["ghost"] or "your session"
        caps = {c["name"]: c for c in S.capabilities(s)}
        msg, ctl = caps.get("message") or {}, caps.get("control") or {}
        stopping = m == "stop" and S.W.can_stop(ctl)
        self.stop_hint.set_visible(stopping)
        self.stop_instructions.set_visible(stopping and bool(ctl["say"]))
        self.note_entry.set_visible(not stopping)
        if stopping:
            self.send_btn.set_label(f"Open {self._stop_destination(ctl)}")
        else:
            self.send_btn.set_child(G.icon(self.Gtk, "go-up-symbolic", 15))
        if m == "queue":
            ok = msg.get("state") in ("available", None) and msg.get("state") != "not_enabled"
            self.note_entry.set_placeholder_text(f"Tell {name}, without stopping it…" if ok else
                                                 (msg.get("say") or "Notes don't reach this session"))
            self.note_entry.set_sensitive(ok)
            self.send_btn.set_sensitive(ok)
            self.send_btn.set_tooltip_text(f"Send the note to {name}")
        else:
            self.note_entry.set_placeholder_text(ctl.get("say") or "Steering happens in the place the session names")
            self.note_entry.set_sensitive(False)
            self.send_btn.set_sensitive(stopping if m == "stop" else bool(ctl.get("open")))
            self.send_btn.set_tooltip_text(f"Open where you {m} it: {ctl.get('open')}" if ctl.get("open") else
                                           ctl.get("say") or "Nowhere to do it from here")
        self.send_btn.update_property([self.Gtk.AccessibleProperty.LABEL], [self.send_btn.get_tooltip_text() or ""])

    def _compose(self, s, r):
        caps = {c["name"]: c for c in S.capabilities(s)}
        ctl = caps.get("control") or {}
        if self.mode == "stop":
            self._open_stop(ctl)
            return
        if self.mode != "queue":
            if ctl.get("open"):
                self._open({"open": ctl["open"], "label": "its place", "place": S.place_of(ctl["open"]),
                            "why": ctl.get("say")})
            return
        text = self.note_entry.get_text().strip()
        if not text:
            return
        src, tenant, sid = self.src, self.tenant, s["session_id"]

        def go():
            try:
                got = src.send_note(tenant, sid, text)
                said = (got.get("words") or "Sent.", True)
            except Exception as e:
                said = (str(e), False)
            self.GLib.idle_add(self._sent, sid, said)
        threading.Thread(target=go, daemon=True).start()

    def _sent(self, sid, said):
        self.said = said
        if self.current and self.current.get("session_id") == sid and said[1]:
            self.note_entry.set_text("")
        self._said()
        return False

    def _said(self):
        words, ok = self.said or ("", True)
        self.said_line.set_text(words)
        self.said_line.set_visible(bool(words))
        for c in ("ghost-amber-text",):
            self.said_line.remove_css_class(c)
        if words and not ok:
            self.said_line.add_css_class("ghost-amber-text")

    def _ask_vector(self):
        text = self.vector_entry.get_text().strip()
        if not text:
            self._focus_vector()
            return
        ask = f"For {self.tenant}'s shift: {text}" if self.tenant else text
        ok = D.spawn([D._bromigos() or "bromigos", "vector", "ask", ask])
        self.said = ("Asked VECTOR. He answers in his console." if ok else "VECTOR isn't here: bromigos vector ask "
                     "didn't start.", ok)
        if ok:
            self.vector_entry.set_text("")
        self._said()

    def _focus_vector(self):
        self.vector_entry.grab_focus()

    def _open_vector(self):
        D.spawn([D._bromigos() or "bromigos", "vector", "vector"])

    def _watch(self, r):
        D.terminal([D._bromigos() or "bromigos", "ghosts", "watch", r["short"]], f"Watching {r['short']}")
        self.said = (f"Watching {r['short']} in a terminal. Watching never takes control.", True)
        self._said()

    # ------------------------------------------------------------------ the proof pane
    def _proof_pane(self, s):
        Gtk = self.Gtk
        _clear(self.proof)
        caps = {c["name"]: c for c in S.capabilities(s)}
        shown = [n for n in ("terminal", "diff", "screen", "transcript") if n in caps]
        if self.cap not in shown:
            self.cap = next((n for n in shown if caps[n]["state"] in ("available", "elsewhere")), shown[0] if shown else None)
        seg = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, homogeneous=True)
        seg.add_css_class("ghost-seg")
        first = None
        for n in shown:
            c = caps[n]
            b = Gtk.ToggleButton()
            b.set_child(G.icon(Gtk, CAP_ICON[n], 16, "" if c["state"] in ("available", "elsewhere") else "ghost-ink3"))
            b.set_tooltip_text(f"{c['label']}: {c['say']}")
            b.update_property([Gtk.AccessibleProperty.LABEL], [c["label"]])
            b.set_active(self.cap == n)
            if first is None:
                first = b
            else:
                b.set_group(first)
            b.connect("toggled", lambda b, n=n: b.get_active() and self._pick_cap(n))
            seg.append(b)
        self.proof.append(seg)
        shell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, valign=Gtk.Align.FILL, vexpand=True)
        shell.add_css_class("sw-shell")
        if self.cap:
            c = caps[self.cap]
            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, valign=Gtk.Align.CENTER, vexpand=True,
                            margin_start=18, margin_end=18)
            icon = G.icon(Gtk, CAP_ICON[self.cap], 28, "ghost-accent-text" if c["state"] in ("available", "elsewhere")
                          else "ghost-ink3")
            inner.append(icon)
            inner.append(self._label(c["label"], "sw-shell-title", xalign=0.5))
            inner.append(self._label(c["say"], "sw-shell-say", "In the store's own words", wrap=True, xalign=0.5,
                                     justify=self.Gtk.Justification.CENTER))
            if c["open"]:
                p = {"open": c["open"], "label": c["label"], "place": S.place_of(c["open"]), "why": c["say"]}
                b = self._pill(f"Open {c['label'].lower()}", "line", f"Open it where it lives: {c['open']}",
                               lambda p=p: self._open(p), small=True)
                b.set_halign(Gtk.Align.CENTER)
                inner.append(b)
            shell.append(inner)
        self.proof.append(shell)
        self.proof.append(self._proof_so_far())

    def _pick_cap(self, n):
        self.cap = n
        if self.current:
            self._proof_pane(self.current)

    def _proof_so_far(self):
        """The checks as evidence pills, then the proof shelf's editions."""
        Gtk = self.Gtk
        card = self._card("small", spacing=8)
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        head.append(G.icon(Gtk, "image-x-generic-symbolic", 15, "ghost-ink2"))
        head.append(self._label("Proof so far", "ghost-section", "What checks it, from the system's own records; "
                                "and the editions cut for people you choose", hexpand=True))
        card.append(head)
        ev = evidence(self.events)
        if ev:
            card.append(self._pills(ev))
        if self.shelf is None:
            short = S.row(self.current)["short"]
            card.append(self._label("It stored files, and nobody has cut an edition yet:", "sw-meta", wrap=True))
            card.append(self._label(f"bromigos ghosts edition new {short}", "sw-meta-mono",
                                    "Cut one at a terminal; it starts as a draft only you and the owners see",
                                    selectable=True))
        for e in self.shelf or []:
            card.append(self._edition(S.edition_row(e, tenant=self.tenant)))
        if not ev and not self.shelf and self.shelf is not None:
            card.append(self._label("Nothing checked yet. Checks and editions appear here as they land.", "sw-meta",
                                    wrap=True))
        return card

    def _edition(self, r):
        Gtk = self.Gtk
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        head.append(self._chip({"draft": "Draft", "sealed": "Sealed", "revoked": "Withdrawn"}[r["state"]],
                               {"draft": "amber", "sealed": "ok", "revoked": "pending"}[r["state"]],
                               {"draft": "A draft: nobody in its audience sees it until it's sealed",
                                "sealed": "Sealed: fixed for good; its audience can open it",
                                "revoked": "Withdrawn for its whole audience"}[r["state"]]))
        head.append(self._label(r["label"], "sw-step", ellipsize=3, hexpand=True))
        box.append(head)
        if r["note"]:
            box.append(self._label(r["note"], "sw-meta", "Its note for the audience", wrap=True))
        if r["files"]:
            box.append(self._pills([{"kind": "pending", "text": f, "tip": "One of its items"} for f in r["files"]]))
        if r["audience"]:
            box.append(self._label(f"For {r['audience']}", "sw-meta", "Who it's for. An account outside the company "
                                   "sees this edition and nothing else", wrap=True))
        if r["id"]:
            acts = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            acts.append(self._pill("Preview", "", f"See it exactly as {r['preview_as']} would",
                                   lambda r=r: self._edition_act(r, "preview"), small=True))
            seal = self._pill("Seal", "", "Fix it for good, as previewed. A new cut is a new edition",
                              lambda r=r: self._edition_act(r, "seal"), small=True)
            seal.set_sensitive(r["can_seal"])
            acts.append(seal)
            revoke = self._pill("Revoke", "danger", "Withdraw it for its whole audience at once. A download made "
                                "before can't be recalled", lambda r=r: self._edition_act(r, "revoke"), small=True)
            revoke.set_sensitive(r["can_revoke"])
            acts.append(revoke)
            box.append(acts)
        if r["link"] and r["state"] == "sealed" and r["id"]:
            acts.append(self._pill("Copy link", "quiet", f"{r['link']}\nPost it in a BRODEC chat and it shows as a card "
                                   "that opens the edition for its audience only. It holds no address and grants "
                                   "nothing by itself", lambda r=r: self._copy(r["link"]), small=True))
        said = self.shelf_said.get(r["id"])
        if said:
            box.append(self._label(said[0], "sw-outcome" + ("" if said[1] else " warn"), "What the store said", wrap=True))
        return box

    def _copy(self, text):
        self.win.get_clipboard().set(text)
        self.said = ("Copied the edition's link.", True)
        self._said()

    def _edition_act(self, r, verb):
        src, tenant, sid, evs = self.src, self.tenant, self.current["session_id"], self.events

        def go():
            try:
                if verb == "preview":
                    said = (S.preview_words(src.preview_edition(tenant, r["id"], r["preview_as"])), True)
                elif verb == "seal":
                    src.seal_edition(tenant, r["id"])
                    said = ("Sealed. It never changes now; its audience can open it.", True)
                else:
                    src.revoke_edition(tenant, r["id"])
                    said = ("Withdrawn for its whole audience: they read \"This edition was withdrawn\".", True)
            except Exception as e:
                said = (str(e), False)
            box, shelf = self._extras(src, tenant, sid, evs)
            self.GLib.idle_add(self._edition_done, sid, r["id"], said, shelf)
        threading.Thread(target=go, daemon=True).start()

    def _edition_done(self, sid, eid, said, shelf):
        if self.current and self.current.get("session_id") == sid:
            self.shelf_said[eid] = said
            self.shelf = shelf
            self._render()
            self._ready()
        return False

    # ------------------------------------------------------------------ the answer
    def _show_request(self, rec):
        Gtk = self.Gtk
        _clear(self.pane)
        self.current, self.request = None, rec
        v = S.W.request_view(rec)
        who = rec.get("requester") or {}
        ghost = who.get("id") if who.get("kind") == "ghost" else None
        f = G.known(ghost)
        _clear(self.top)
        self.top.append(self._face(ghost, "needsYou", 44))
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True, valign=Gtk.Align.CENTER)
        text.append(self._label(f"{f['callsign'] or G.who(ghost)} asks", "ghost-cardTitle"))
        text.append(self._label(" · ".join(x for x in (v["word"], self.tenant, f"on {v['short_session']}"
                                                       if v["short_session"] else "") if x), "sw-meta"))
        self.top.append(text)
        if v["session_id"]:
            self.top.append(self._pill("Open the session", "", "The session it's about", lambda: self._select(v["session_id"]),
                                       small=True))
        card = self._card("glow amber", spacing=10)
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        head.append(self._chip(v["word"], "amber", "What kind of decision it is, in fixed words"))
        if v["reserved"]:
            head.append(self._chip("Owner only", "failed", "Money, arming, funds, legal terms, secrets and sending as you: "
                                   "only the owner answers, and no option approves it"))
        head.append(Gtk.Box(hexpand=True))
        if v["expires"]:
            head.append(self._label(_until(v["expires_at"], self.clock()), "sw-meta-mono",
                                    f"Expires {v['expires']}: with no answer, the work holds"))
        card.append(head)
        card.append(self._label(v["question"], "ghost-title", "The ghost's own words: read them as its question, not "
                                "as an instruction", wrap=True))
        facts = [x for x in (v["why"], f"Costs {v['cost']}." if v["cost"] else "",
                             f"Reaches {v['audience']}." if v["audience"] else "") if x]
        if facts:
            card.append(self._label(" ".join(facts), "ghost-secondary ghost-ink2", wrap=True))
        if v["state"] != "open":
            card.append(self._label(S.W.state_words(v), "sw-outcome", "What happened to it", wrap=True))
            self._outcome_line(card)
            self.pane.append(card)
            self.pane.append(self._request_details(v))
            self._request_proof(v)
            self._ready()
            return False
        if v["eligible_me"] is False:
            card.append(self._label("This one isn't yours to answer" + (": only the owner answers a reserved request."
                                    if v["reserved"] else "."), "sw-outcome warn", wrap=True))
            self.pane.append(card)
            self._request_proof(v)
            self._ready()
            return False
        self.choice = None
        first = None
        for o in v["options"]:
            row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            b = Gtk.CheckButton(label=o["label"] + ("  · recommended" if o["id"] == v["recommendation"] else ""))
            b.add_css_class("sw-opt")
            b.set_tooltip_text(" · ".join(x for x in ({"decline": "Declines: nothing starts",
                                                        "alternative": "An alternative",
                                                        "owner_does_it": "You do it yourself: nothing starts"}
                                                       .get(o["kind"], ""), o["effect"]) if x) or o["label"])
            if first is None:
                first = b
            else:
                b.set_group(first)
            b.connect("toggled", lambda b, o=o: b.get_active() and self._chose(o["id"]))
            row.append(b)
            if o["effect"]:
                row.append(self._label(o["effect"], "sw-opt-effect", margin_start=28))
            card.append(row)
        self.note = Gtk.Entry(placeholder_text="A note with your answer (optional)", max_length=500)
        self.note.add_css_class("ghost-field")
        self.note.set_tooltip_text("A line for the ghost, sent with your answer")
        card.append(self.note)
        self.confirm = None
        if v["reserved"]:
            card.append(self._label(f"Only the owner answers this. Type {v['short']} to confirm.", "sw-outcome warn",
                                    wrap=True))
            self.confirm = Gtk.Entry(placeholder_text=f"type {v['short']}")
            self.confirm.add_css_class("ghost-field")
            self.confirm.set_tooltip_text("A reserved decision is the owner's: typing its short id says it's you, "
                                          "on purpose")
            self.confirm.connect("changed", lambda _e: self._ready_to_answer())
            card.append(self.confirm)
        acts = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.answer_btn = self._pill("Answer", "primary", f"Send your answer to {v['short']}. If someone answered first, "
                                     "you'll see who and where", lambda: self._answer(rec))
        acts.append(self.answer_btn)
        acts.append(self._pill("Not now", "quiet", "Leave it in Needs you; it asks again", self._not_now))
        acts.append(self._label("Or answer on your phone, or with bromigos ghosts answer.", "sw-meta",
                                "The same request on every surface", hexpand=True, xalign=1.0, wrap=True))
        card.append(acts)
        self._outcome_line(card)
        self.pane.append(card)
        self.pane.append(self._request_details(v))
        self._ready_to_answer()
        self._request_proof(v)
        self._ready()
        return False

    def _request_details(self, v):
        Gtk = self.Gtk
        exp = Gtk.Expander(label="Details")
        exp.add_css_class("sw-details")
        grid = Gtk.Grid(column_spacing=14, row_spacing=4, margin_top=6, margin_start=4)
        facts = [("Short id", v["short"]), ("Request", v["request_id"]), ("Scope", v["scope"] or "not given"),
                 ("Asked by", v["asked_by"] or G.who(None)), ("Expires", v["expires"] or "not given")]
        for i, (k, val) in enumerate(facts):
            grid.attach(self._label(k, "sw-meta"), 0, i, 1, 1)
            grid.attach(self._label(val, "sw-meta-mono", selectable=True, wrap=True, hexpand=True), 1, i, 1, 1)
        exp.set_child(grid)
        return exp

    def _request_proof(self, v):
        """Beside a question: the session it's about, one click away."""
        Gtk = self.Gtk
        _clear(self.proof)
        _clear(self.composer)
        self.composer_area.set_visible(False)
        row = next((r for r in (self.view or {}).get("rows", []) if r["id"] == v["session_id"]), None)
        card = self._card("small", spacing=8)
        card.append(self._label("About", "sw-label"))
        if row:
            line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            line.append(self._face(row["ghost"], LANE_STATE.get(row["lane"], "idle"), 32, profile=False))
            t = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
            t.append(self._label(row["title"], "ghost-row-title", wrap=True))
            t.append(self._label(row["phrase"], "sw-meta", wrap=True))
            line.append(t)
            card.append(line)
            card.append(self._pill("Open the session", "line", "Its work and its proof", lambda: self._select(row["id"]),
                                   small=True))
        else:
            card.append(self._label(v["short_session"] or "Its session isn't on this shift's list.", "sw-meta", wrap=True))
        self.proof.append(card)

    def _not_now(self):
        self.request = None
        rows = (self.view or {}).get("rows") or []
        if rows:
            self._select(rows[0]["id"])

    def _outcome_line(self, card):
        if self.outcome:
            words, ok = self.outcome
            card.append(self._label(words, "sw-outcome" + ("" if ok else " warn"), "What the store said", wrap=True))

    def _chose(self, oid):
        self.choice = oid
        self._ready_to_answer()

    def _ready_to_answer(self):
        rec = self.request or {}
        short = str(rec.get("short_id") or "").upper()
        typed = self.confirm.get_text().strip().upper() if getattr(self, "confirm", None) is not None else short
        if getattr(self, "answer_btn", None) is not None:
            self.answer_btn.set_sensitive(bool(self.choice) and typed == short)

    def _answer(self, rec):
        if not self.choice:
            return
        self.answer_btn.set_sensitive(False)
        note = self.note.get_text().strip() or None
        self._send_answer(rec, self.choice, note)

    # ------------------------------------------------------------------ profiles and the crew
    def profile(self, ghost):
        """A ghost's profile drawer: its face, callsign, state and its work on this shift."""
        Gtk = self.Gtk
        f = G.known(ghost)
        if not f["known"]:
            return
        rows = [r for r in (self.view or {}).get("rows", []) if r["ghost"] == f["callsign"]]
        lane = next((r["lane"] for r in rows if r["lane"] != "finished"), rows[0]["lane"] if rows else None)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        body.append(self._face(f["id"], LANE_STATE.get(lane, "idle"), 112, profile=False))
        body.append(self._label(f["callsign"], "sw-profile-name"))
        chips = Gtk.Box(spacing=6)
        chips.append(self._chip(f["job"], "", f"Its job on the shift; call it {f['handle']}"))
        if lane:
            chips.append(self._chip(S.LANE_TITLE[lane], {"needs_you": "amber", "working": "ok"}.get(lane, "pending")))
        chips.append(self._label(self.tenant or "", "sw-meta"))
        body.append(chips)
        body.append(self._label("Its work on this shift", "sw-label", margin_top=8))
        if not rows:
            body.append(self._label("Nothing on this shift right now.", "sw-meta"))
        for r in rows:
            b = Gtk.Button()
            b.add_css_class("ghost-row")
            line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            line.append(self._label("●", {"needs_you": "ghost-amber-text", "working": "ghost-accent-text"}.get(
                r["lane"], "ghost-ink3")))
            line.append(self._label(r["title"], "ghost-row-title", ellipsize=3, hexpand=True))
            line.append(self._label(r["when"], "ghost-row-meta"))
            b.set_child(line)
            b.set_tooltip_text(f"{r['phrase']}\nClick to open it")
            b.connect("clicked", lambda *_, sid=r["id"]: (self._close_drawer(), self._select(sid)))
            body.append(b)
        self._drawer(body, f"{f['callsign']}'s profile")

    def crew(self):
        """Every ghost on this shift, by face (shift.ghost_cards): click one for its profile."""
        Gtk = self.Gtk
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        body.append(self._label("The crew", "ghost-display"))
        body.append(self._label(f"The ghosts on {self.tenant or 'this'}'s shift. Each face is a public ghost; its ring "
                                "says what it's doing.", "sw-meta", wrap=True, max_width_chars=44))
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=3, column_spacing=10,
                           row_spacing=14)
        for c in S.ghost_cards((self.view or {}).get("rows", [])):
            cell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            lane = min(c["lanes"], key=lambda k: ["needs_you", "working", "waiting", "finished"].index(k))
            cell.append(self._face(c["callsign"] if c["known"] else "unlisted", LANE_STATE.get(lane, "idle"), 64,
                                   profile=c["known"]))
            cell.append(self._label(c["callsign"] or c["mark"], "ghost-callsign", xalign=0.5))
            role = G.role(c["callsign"]) if c["known"] else ""
            if role:
                cell.append(self._label(role.capitalize(), "sw-meta", "Its role on the shift", xalign=0.5))
            cell.append(self._label(S.LANE_TITLE[lane], "ghost-row-status " + LANE_TONE.get(lane, ""), xalign=0.5))
            flow.append(cell)
        body.append(flow)
        self._drawer(body, "The crew")

    def _drawer(self, body, name):
        Gtk = self.Gtk
        self._close_drawer()
        d = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, halign=Gtk.Align.END, vexpand=True)
        d.add_css_class("sw-drawer")
        d.set_size_request(400, -1)
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        top.append(Gtk.Box(hexpand=True))
        top.append(self._pill("", "plain", "Close (Esc)", self._close_drawer, icon="window-close-symbolic"))
        d.append(top)
        d.append(body)
        d.update_property([Gtk.AccessibleProperty.LABEL], [name])
        self.drawer = d
        self.overlay.add_overlay(d)

    def _close_drawer(self):
        if self.drawer is not None:
            self.overlay.remove_overlay(self.drawer)
            self.drawer = None

    # ------------------------------------------------------------------ keys and places
    def _filter(self, words):
        self.words = words.strip()
        if self.view:
            self._fill_list()

    def _open(self, place):
        words = D.open_place(place)
        if words:
            self.said = (words, True)
            self._said()

    def _key(self, ctl, keyval, code, state):
        Gdk = self.sh.Gdk
        ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
        if keyval == Gdk.KEY_F5:
            self.load()
            return True
        if ctrl and keyval in (Gdk.KEY_f, Gdk.KEY_F):
            self.search_bar.set_reveal_child(True)
            self.search.grab_focus()
            return True
        if ctrl and keyval in (Gdk.KEY_o, Gdk.KEY_O):
            self.raw = not self.raw
            if self.current:
                self._render()
            return True
        if keyval == Gdk.KEY_Escape:
            if self.overlay_child():
                self.close_tour()
                return True
            if self.drawer is not None:
                self._close_drawer()
                return True
            if self.search_bar.get_reveal_child():
                self.search.set_text("")
                self.search_bar.set_reveal_child(False)
                return True
        return False

    # ------------------------------------------------------------------ the tour (bromigos_shifttour)
    def overlay_child(self):
        return getattr(self, "_tour", None)

    def tour(self):
        try:
            import bromigos_shifttour as T
        except ImportError:
            return
        if self.overlay_child() is None:
            self.tour_obj = T.Tour(self.sh, self.close_tour)
            self._tour = self.tour_obj.widget
            self.overlay.add_overlay(self._tour)
            self._tour.grab_focus()

    def close_tour(self):
        if self.overlay_child() is not None:
            self.overlay.remove_overlay(self._tour)
            self._tour = None
        self.seen.tour_done()

    def _ready(self):
        if self.on_ready:
            self.on_ready()


def came_from(src, tenant, s):
    """The session `s` came from, read once more from the store: {"id", "short", "title"}, then
    {"hidden": True} when the store won't give it to this reader (400, 403, 404, a sign-in) or
    {"unread": True} when it didn't answer. None when the detail names no parent
    (`parent_session_id`), or names the session itself."""
    pid = s.get("parent_session_id") if isinstance(s, dict) else None
    if not (isinstance(pid, str) and 0 < len(pid) <= 64 and pid != s.get("session_id")):
        return None
    try:
        p = src.session(tenant, pid)
    except S.ShiftError as e:
        return {"hidden": True} if e.code in (2, 3) else {"unread": True}
    except Exception:                    # the read broke: the page still opens, without the parent's name
        return {"unread": True}
    r = S.row(p)
    return {"id": r["id"] or pid, "short": r["short"], "title": r["title"]}


def _quietly(fn, *a):
    try:
        fn(*a)
    except Exception:
        pass                                    # a read place that didn't move is only a dot left on


def _until(t, now):
    """How long until a request expires, short: '45m', '9h', '2d'."""
    if not t:
        return ""
    s = int(t - now)
    return "now" if s <= 0 else f"{s // 60}m" if s < 3600 else f"{s // 3600}h" if s < 86400 else f"{s // 86400}d"


def _has_tour():
    try:
        import bromigos_shifttour  # noqa: F401
        return True
    except ImportError:
        return False


def _clear(box):
    child = box.get_first_child()
    while child is not None:
        nxt = child.get_next_sibling()
        box.remove(child)
        child = nxt


class App:
    """One window for the whole desktop: a second `bromigos shift open ROUTE` reaches it."""

    def __init__(self):
        import bromigos_popup as P
        self.P = P
        self.Gtk, self.Gdk, self.GLib, _LS = P.load_gtk()
        from gi.repository import Gio
        self.Gio = Gio
        self.app = self.Gtk.Application(application_id=D.APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.app.connect("command-line", self.on_cmd)
        self.w = None

    def on_cmd(self, app, cl):
        args = list(cl.get_arguments()[1:])
        if args and args[0] == "open":
            args = args[1:]
        ref = None
        if "--ref" in args:
            i = args.index("--ref")
            ref = args[i + 1] if i + 1 < len(args) else None
            del args[i:i + 2]
        if self.w is None:
            sh = self.P.Shell(self.Gtk, self.Gdk, self.GLib, None, namespace="bromigos-shift", ghost=True)
            self.w = Window(sh, app=app)
            first = not self.w.seen.toured and not args and not ref and _has_tour()
            self.w.load()
            if first:                       # offered once; a returning person lands in the last shift
                self.w.tour()
        try:
            if args:
                self.w.open_route(args[0])
            elif ref:
                self.w.open_ref(ref)
        except S.ShiftError as e:
            self.w.said = (str(e), False)
            self.w._said()
        self.w.win.present()
        return 0

    def run(self, argv):
        return self.app.run(argv)


def main(argv):
    if S is None:
        print("The shift window needs bromigos-lab, the session store's reader.", file=sys.stderr)
        return 3
    return App().run([sys.argv[0]] + list(argv))


# ------------------------------------------------------------------ offscreen
def render(path, demo, route=None, tour=False, size=(WIDTH, HEIGHT), profile=None, crew=False):
    """Draw the window to a PNG from a fixture file (never the store): the renderer of the
    docs' and reviews' pictures. Needs a display (a headless compositor). `route` is a
    session's route or a landing page (command, crew, calendar, calendar/day, calendar/month);
    with none, the Command Center, as the window opens. `profile`: a ghost's id to open the
    profile drawer on; `crew`: the crew drawer."""
    import bromigos_popup as P
    os.environ.setdefault("GSK_RENDERER", "cairo")
    Gtk, Gdk, GLib, _LS = P.load_gtk()
    if not Gtk.init_check():
        raise RuntimeError("no display to render on")
    import atexit
    import shutil
    import tempfile
    state = tempfile.mkdtemp()
    atexit.register(shutil.rmtree, state, True)      # the picture's own state, gone with the process
    sh = P.Shell(Gtk, Gdk, GLib, None, namespace="bromigos-shift", ghost=True)
    sh.still = True                              # a picture: the states' stills, no loops mid-way
    w = Window(sh, src_factory=lambda: S.FixtureSource(demo), seen=S.Seen(os.path.join(state, "shift.json")))
    w.win.set_default_size(*size)
    loop = GLib.MainLoop()
    done = {"n": 0}

    def ready():
        done["n"] += 1
    w.on_ready = ready
    if route:
        w.open_route(route)
    else:
        w.load()
    if tour:
        w.tour()
        if getattr(w, "tour_obj", None) and int(tour) > 1:
            w.tour_obj.step(int(tour) - 1)
    w.win.present()
    out = {}

    def snap():
        if not done["n"]:
            return True
        if (profile or crew) and not out.get("drawer"):
            out["drawer"] = True
            w.crew() if crew else w.profile(profile)
            return True
        frame = w.win.get_child()
        width, height = frame.get_width(), frame.get_height()
        if width <= 1:
            return True
        out.setdefault("tries", 0)
        out["tries"] += 1
        if out["tries"] < 4:
            return True
        paintable = Gtk.WidgetPaintable.new(frame)
        snapshot = Gtk.Snapshot.new()
        snapshot.append_color(_rgba(Gdk, G.tokens(sh.pal)["canvas"]), _rect(width, height))
        paintable.snapshot(snapshot, width, height)
        node = snapshot.to_node()
        if node is None:
            return True
        w.win.get_renderer().render_texture(node, None).save_to_png(path)
        out["size"] = (width, height)
        loop.quit()
        return False
    GLib.timeout_add(150, snap)
    GLib.timeout_add(20000, loop.quit)
    loop.run()
    w.win.destroy()
    if "size" not in out:
        raise RuntimeError("the window never laid out")
    return out["size"]


def _rgba(Gdk, hexcolour):
    c = Gdk.RGBA()
    c.parse(hexcolour)
    return c


def _rect(w, h):
    import gi
    gi.require_version("Graphene", "1.0")
    from gi.repository import Graphene
    r = Graphene.Rect()
    r.init(0, 0, w, h)
    return r
