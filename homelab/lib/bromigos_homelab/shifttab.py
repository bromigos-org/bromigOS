"""The dashboard's SHIFT tab: what a company's ghosts are doing, read from the session store
(shift.py; docs/shift.md).

Dense, keyboard first, and the same words as every other surface:

  example-co · 1 needs you · 3 working · read 12:03
  NEEDS YOU                         │ GS-226 Fix the signup confirm link     REDLINE
   ● DEEPWIRE   a music licence…    │ Checks running · next: redline · 3m
   ● DEEPWIRE   tests fail on main  │
  WORKING                           │ PLAN  ✓ Reproduce … ▸ Check token expiry
   ○ REDLINE    fix the signup…  3m │ CAN   ● Events  ○ Transcript: No transcript …
   ○ CHIMERA    sort the tickets 4m │ EVENTS / RAW (Tab switches)
  account 1 available               │ 12:01 Review  lynx  The confirm token is …
  space peek · ↵ attach · s steer · q queue · a answer · m mail · p profile · n next unseen

Above them, the Command Center's band (when the store has one): every company you belong to at
once, a line a section, each item with its company's colour and name:

  ALL COMPANIES · 6 need you · 4 running                                   c expands
  NEEDS YOU  ● Example Co Q-42 A music licence…  9h · ● Other Co Q-7 Add the job…
  NOW        ◌ REDLINE Fix the signup confirm link 31m · ◌ STORM RONIN Fix the checkout…
  COMING UP  Sat ▇ 14  Sun ▂ 2  Mon ▃ 4 …   next 20:31 Agent summary · Example Co
  DONE       ✓ GS-214 Keep captions inside the portrait cut · ▤ GS-8 Founders brief

`c` opens it to a few items a section and the week's calendar strip, and closes it again.

It follows the Ghost UI's terminal form (docs/DRIFTGLASS.md, "Shape and type"; the approved
design's TUI): no boxes, the lanes as captions in their colour, each row the ghost's presence
glyph in its state's colour (● needs you, ○ working or waiting, ✓ done), its callsign, the title
and the time; ids live in the session pane. The cursor is a muted band, not a lit bar.

On a narrow terminal (under 100 columns) the list fills the screen and Space opens the
session as a page of its own; Escape comes back with the list and its filter as they were.
A ghost's open requests (Q-n) head Needs you; on one, `a` answers it with one of its
options. On a session, `a` attaches: it opens the session's native place (a Herdr pane,
BRODEC, GitHub), as the store's capabilities name it. `q` leaves the session a note (or an
ask) from you: information for it, never an instruction. On a session registered on this
computer, `m` (or `b`) sets its mailbox (off, preview or on). `e` opens the session's proof shelf:
each edition's state, items and audience, with preview, seal and revoke. The only writes are
yours: an answer, your read place (opening a session moves it on the store, so your phone
stops telling you about what you've read here), your notes, your sessions' mailboxes and
your editions.
"""
import os
import shutil
import subprocess
import time

from rich.text import Text
from textual import on, work
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, DataTable, Input, Label, RichLog, Static

from . import shift as S
from .tuiux import Dialog


def W_view(rec):  # noqa: N802
    return S.W.request_view(rec)


def W_chip(view, slug):  # noqa: N802
    return S.W.chip(view["by_slug"], slug)["name"]

NARROW = 100                            # columns: below this the list and the session take turns
MODES = ("events", "raw")
LANE_STYLE = {"needs_you": "yellow", "working": "green", "waiting": "dim", "finished": "cyan"}
CAP_STYLE = {"available": "green", "elsewhere": "cyan", "unavailable": "dim", "not_enabled": "dim"}
COMPANY_STYLE = ("#3fe0c5", "#b48cff", "#ff8fb1", "#7ab8ff", "#c6f06a", "#ffa05c", "#4fd1d9", "#e6d29a")
STATE_GLYPH = {"planned": "○", "paused": "‖", "running": "◌", "filed": "✓", "failed": "!", "missed": "!", "due": "⧗"}
BARS = " ▁▂▃▄▅▆▇█"
KEYS = ("space peek · ↵ attach · s steer · q queue · a answer · m mail · p profile · n next unseen")
REQ = "req:"                            # a list row that is a request, not a session
REQ_STYLE = "bold magenta"


def _t(text, style=""):
    return Text(str(text), style=style)


def _cut(text, n):
    text = str(text or "")
    return text if len(text) <= n else text[:max(1, n - 1)] + "…"


class ShiftList(DataTable):
    """The sessions, grouped by who moves next. Its keys are the SHIFT tab's own."""

    BINDINGS = [
        Binding("j", "cursor_down", "Down", show=False),
        Binding("k", "cursor_up", "Up", show=False),
        Binding("g", "scroll_top", "First", show=False),
        Binding("G", "scroll_bottom", "Last", show=False),
        Binding("space", "open_session", "Peek", tooltip="Open the session under the cursor beside the list"),
        Binding("enter", "attach_session", "Attach", key_display="↵", tooltip="Open its own place, or answer a question"),
    ]

    def __init__(self, **kw):
        super().__init__(cursor_type="row", zebra_stripes=False, show_header=False, **kw)
        self.ids = []                   # one per table row; "" for a lane heading
        self.hints = []

    def watch_hover_coordinate(self, old, new):
        super().watch_hover_coordinate(old, new)
        r = new.row if new is not None else -1
        hint = self.hints[r] if 0 <= r < len(self.hints) else ""
        self.tooltip = _t(hint) if hint else None

    def action_cursor_up(self):
        if self.cursor_row <= 1 and len(self.app.screen_stack) == 1:
            try:
                from textual.widgets import Tabs
                self.app.query_one("#tabs Tabs", Tabs).focus()
                return
            except Exception:
                pass
        super().action_cursor_up()
        self._skip(-1)

    def action_cursor_down(self):
        super().action_cursor_down()
        self._skip(1)

    def _skip(self, step):
        """Lane headings aren't sessions: the cursor steps over them."""
        r = self.cursor_row
        while 0 <= r < len(self.ids) and not self.ids[r]:
            r += step
        if 0 <= r < len(self.ids):
            self.move_cursor(row=r)
        elif step < 0:
            self._skip(1)

    def selected(self):
        r = self.cursor_row
        return self.ids[r] if 0 <= r < len(self.ids) else ""

    def select_id(self, sid):
        if sid in self.ids:
            self.move_cursor(row=self.ids.index(sid))

    def action_open_session(self):
        self.pane.open_selected()

    def action_attach_session(self):
        self.pane.attach()

    @property
    def pane(self):
        return next(a for a in self.ancestors if isinstance(a, ShiftPane))


class Attach(Dialog):
    """Pick the place to open when a session has more than one."""

    def __init__(self, places, title):
        super().__init__()
        self.places, self.title_ = places, title

    def compose(self):
        with Vertical(id="attach-box"):
            yield Label(f"Open {self.title_} in…", classes="title", markup=False)
            for i, p in enumerate(self.places):
                b = Button(p["label"], id=f"place-{i}")
                b.tooltip = _t(p.get("why") or p["open"])
                yield b
            yield Button("Cancel", id="place-cancel")
            yield Static("Tab or ↑/↓ choose · Enter open · Esc go back", classes="dialog-keys", markup=False)

    def on_mount(self):
        self.query(Button).first().focus()

    @on(Button.Pressed)
    def choose(self, ev):
        bid = ev.button.id or ""
        self.dismiss(self.places[int(bid.split("-")[1])] if bid.startswith("place-") and bid != "place-cancel" else None)


class Profile(Dialog):
    """A ghost's profile: its name ("Builder · Max"), its job and handle, its work on this shift."""

    def __init__(self, name, role, work):
        super().__init__()
        self.name_, self.role, self.work = name, role, work

    def compose(self):
        with Vertical(id="profile-box"):
            yield Label(self.name_, classes="title", markup=False)
            yield Static(_t((self.role + " · " if self.role else "") + "on this shift", "dim"))
            for r in self.work:
                line = Text(f"{'●' if r['lane'] == 'needs_you' else '○'} ", style=LANE_STYLE[r["lane"]])
                line.append(r["title"])
                line.append(f"  {r['phrase']}", style="dim")
                yield Static(line)
            yield Button("Close", id="profile-close")
            yield Static("Esc closes", classes="dialog-keys", markup=False)

    def on_mount(self):
        self.query_one("#profile-close", Button).focus()

    @on(Button.Pressed)
    def close(self, _ev):
        self.dismiss(None)


class Filter(Dialog):
    AUTO_FOCUS = "#filter-words"

    def __init__(self, words):
        super().__init__()
        self.words = words

    def compose(self):
        with Vertical(id="filter-box"):
            yield Label("Show sessions with these words", classes="title")
            yield Input(value=self.words, placeholder="title or id; empty shows all", id="filter-words")
            yield Static("Enter applies · Esc go back", classes="dialog-keys")

    @on(Input.Submitted)
    def done(self, ev):
        self.dismiss(ev.value.strip())


class Answer(Dialog):
    """Answer one request: its options as buttons, a note, and for a reserved request the short
    id typed back. It dismisses with (choice, note), or None."""

    AUTO_FOCUS = ""

    def __init__(self, view):
        super().__init__()
        self.v = view

    def compose(self):
        v = self.v
        with Vertical(id="answer-box"):
            yield Label(f"Answer {v['short']} · {v['word']}" + (" · reserved" if v["reserved"] else ""),
                        classes="title", markup=False)
            yield Static(_t("\n".join(request_text(v))), id="answer-what", markup=False)
            if v["reserved"]:
                yield Static(_t(f"Only the owner answers this. Type {v['short']} to confirm, then choose.", "yellow"),
                             markup=False)
                yield Input(placeholder=f"type {v['short']}", id="answer-confirm")
            yield Input(placeholder="a note with your answer (optional)", id="answer-note", max_length=500)
            for i, o in enumerate(v["options"]):
                b = Button(o["label"] + (" (recommended)" if o["id"] == v["recommendation"] else ""), id=f"opt-{i}",
                           variant="primary" if o["id"] == v["recommendation"] else "default")
                b.tooltip = _t(" · ".join(x for x in (KIND_WORDS.get(o["kind"], ""), o["effect"]) if x) or o["label"])
                yield b
            yield Button("Leave it", id="opt-cancel")
            yield Static("Tab or ↑/↓ choose · Enter answers · Esc leaves it open", classes="dialog-keys", markup=False)

    def on_mount(self):
        first = "#answer-confirm" if self.v["reserved"] else None
        (self.query_one(first) if first else self.query(Button).first()).focus()

    @on(Button.Pressed)
    def choose(self, ev):
        bid = ev.button.id or ""
        if not bid.startswith("opt-") or bid == "opt-cancel":
            self.dismiss(None)
            return
        if self.v["reserved"]:
            typed = self.query_one("#answer-confirm", Input).value.strip().upper()
            if typed != self.v["short"].upper():
                self.app.notify(f"Type {self.v['short']} first: only the owner answers this.", severity="warning")
                self.query_one("#answer-confirm", Input).focus()
                return
        note = self.query_one("#answer-note", Input).value.strip() or None
        self.dismiss((self.v["options"][int(bid.split("-")[1])]["id"], note))


class Note(Dialog):
    """A note (or an ask) for one session, from you. It dismisses with (kind, text), or None."""

    AUTO_FOCUS = "#note-text"

    def __init__(self, short):
        super().__init__()
        self.short = short

    def compose(self):
        with Vertical(id="note-box"):
            yield Label(f"A note for {self.short}", classes="title", markup=False)
            yield Static(_t("It reaches the session between its turns, if its mailbox takes notes. It's information "
                            "for it, never an instruction, and never answers a request.", "dim"), markup=False)
            yield Input(placeholder="what the session should know", id="note-text", max_length=2000)
            yield Button(S.MESSAGE_WORD["note"], id="note-send", variant="primary")
            yield Button(f"{S.MESSAGE_WORD['note']}, asking for a reply", id="note-ask")
            yield Button("Leave it", id="note-cancel")
            yield Static("Enter sends a note · Tab choose · Esc leaves it", classes="dialog-keys", markup=False)

    @on(Input.Submitted)
    def submitted(self, ev):
        self._done("note")

    @on(Button.Pressed)
    def choose(self, ev):
        self._done({"note-send": "note", "note-ask": "ask"}.get(ev.button.id or ""))

    def _done(self, kind):
        text = self.query_one("#note-text", Input).value.strip()
        if kind and not text:
            self.app.notify("Write the note first.", severity="warning")
            return
        self.dismiss((kind, text) if kind else None)


class Mailbox(Dialog):
    """Off, preview or on for a session registered on this computer. Dismisses with the choice."""

    AUTO_FOCUS = ""

    def __init__(self, short, box):
        super().__init__()
        self.short, self.box = short, box

    def compose(self):
        with Vertical(id="mailbox-box"):
            yield Label(f"{self.short}'s mailbox", classes="title", markup=False)
            yield Static(_t(S.mailbox_words(self.box.get("accept"), self.box.get("from"))), markup=False)
            for a in S.MAIL_ACCEPT:
                b = Button(a.capitalize() + ("  (now)" if a == self.box.get("accept") else ""), id=f"mail-{a}",
                           variant="primary" if a == self.box.get("accept") else "default")
                b.tooltip = _t(S.MAIL_TIPS[a])
                yield b
            yield Button("Leave it", id="mail-cancel")
            yield Static("Tab or ↑/↓ choose · Enter sets it · Esc leaves it", classes="dialog-keys", markup=False)

    def on_mount(self):
        self.query(Button).first().focus()

    @on(Button.Pressed)
    def choose(self, ev):
        a = (ev.button.id or "").removeprefix("mail-")
        self.dismiss(a if a in S.MAIL_ACCEPT else None)


class Shelf(Dialog):
    """A session's proof shelf: each edition with preview, seal and revoke. Dismisses with
    (verb, edition row), or None."""

    AUTO_FOCUS = ""
    ONLY = "You can open it; only who cut it, or an owner, previews, seals or revokes it."

    def __init__(self, short, rows):
        super().__init__()
        self.short, self.rows = short, rows

    def compose(self):
        with VerticalScroll(id="shelf-box"):
            yield Label(f"{self.short} · proof shelf", classes="title", markup=False)
            for i, r in enumerate(self.rows):
                t = Text()
                t.append(r["label"], style={"sealed": "bold cyan", "draft": "bold yellow", "revoked": "dim"}[r["state"]])
                if r["note"]:
                    t.append(f"\n{r['note']}")
                if r["audience"]:
                    t.append(f"\nFor {r['audience']}", style="dim")
                if r["files"]:
                    t.append("\n" + " · ".join(r["files"]), style="dim")
                if r["link"] and r["state"] == "sealed":
                    t.append(f"\nIn BRODEC: {r['link']}", style="cyan")
                if not r["manage"]:
                    t.append(f"\n{self.ONLY}", style="dim")
                yield Static(t, markup=False)
                with Horizontal(classes="shelf-acts"):
                    b = Button("Preview", id=f"ed-preview-{i}", disabled=not r["can_preview"])
                    b.tooltip = _t(f"See it exactly as {r['preview_as']} would" if r["manage"] else self.ONLY)
                    yield b
                    b = Button("Seal", id=f"ed-seal-{i}", disabled=not r["can_seal"])
                    b.tooltip = _t("Fix it for good, as previewed. A new cut is a new edition" if r["manage"] else self.ONLY)
                    yield b
                    b = Button("Revoke", id=f"ed-revoke-{i}", disabled=not r["can_revoke"])
                    b.tooltip = _t("Withdraw it for its whole audience at once. A download made before can't be recalled"
                                   if r["manage"] else self.ONLY)
                    yield b
            yield Button("Close", id="ed-close")
            yield Static("Tab choose · Enter does it · Esc closes. A shared edition never grants control.",
                         classes="dialog-keys", markup=False)

    def on_mount(self):
        next(b for b in self.query(Button) if not b.disabled).focus()       # Close, when nothing else is yours

    @on(Button.Pressed)
    def choose(self, ev):
        parts = (ev.button.id or "").split("-")
        if len(parts) == 3 and parts[0] == "ed":
            self.dismiss((parts[1], self.rows[int(parts[2])]))
        else:
            self.dismiss(None)


KIND_WORDS = {"choose": "", "decline": "Declines: nothing starts", "alternative": "An alternative",
              "owner_does_it": "You do it yourself: nothing starts"}


def until(t, now):
    """How long until a request expires, short, for the list's right edge: '45m', '9h', '2d'."""
    if not t:
        return ""
    s = int(t - now)
    if s <= 0:
        return "now"
    return f"{s // 60}m" if s < 3600 else f"{s // 3600}h" if s < 86400 else f"{s // 86400}d"


def request_text(v):
    """A request's fields, each in its own place: who asked, the question as text, scope, cost,
    audience and expiry. Never a heading made of the ghost's words."""
    out = [f"Asked by {v['asked_by']}" if v["asked_by"] and not v["asked_by"].startswith("on ") else
           (f"Asked {v['asked_by']}" if v["asked_by"] else "Asked by a ghost"),
           f"Question  {v['question']}", f"Scope     {v['scope'] or '(not given)'}",
           f"Cost      {v['cost'] or 'none given'}"]
    if v["audience"]:
        out.append(f"Audience  {v['audience']}")
    if v["expires"]:
        out.append(f"Expires   {v['expires']} · with no answer, the work holds")
    if v["why"]:
        out.append(f"Why       {v['why']}")
    return out


class ShiftLog(RichLog):
    """The selected session's events or raw stream; it takes the keys on a narrow terminal's
    session page (arrows scroll)."""

    BINDINGS = [Binding("j", "scroll_down", "Down", show=False), Binding("k", "scroll_up", "Up", show=False)]


class ShiftPane(Vertical):
    """Everything on the SHIFT tab. `src_factory()` returns a shift.Source (or raises
    ShiftError); reads run in worker threads and the screen never waits on the store. The
    tab's keys are bound here, so they work from the list and from a session's page."""

    # one key line, as the approved design's TUI has it; the rest are in ? (help) and the docs
    BINDINGS = [
        Binding("space", "peek", "Peek", tooltip="Open the session or question under the cursor beside the list"),
        Binding("enter", "attach", "Attach", key_display="↵",
                tooltip="On a session: open its own place (a Herdr pane, BRODEC, GitHub). On a question: answer it"),
        Binding("s", "steer", S.MESSAGE_WORD["steer"], tooltip="Open the place where this session is steered, as the store says"),
        Binding("q", "note", S.MESSAGE_WORD["queue"], tooltip="Queue a note for the session, read between its turns: information, "
                                              "never an instruction"),
        Binding("a", "attach", "Answer", tooltip="On a question: answer it. On a session: open its own place"),
        Binding("m", "mailbox", "Mail", tooltip="Its mailbox: off, preview or on (a session registered here)"),
        Binding("p", "profile", "Profile", tooltip="The ghost on this session: callsign, role and its work on the shift"),
        Binding("n", "next_unread", "Next unseen", tooltip="Go to the next session with events you haven't read"),
        Binding("tab", "cycle_mode", "Events/raw", show=False, tooltip="Switch the session between its events and "
                                                                     "the raw stream"),
        Binding("ctrl+o", "raw", "Raw", show=False, tooltip="The raw event stream, as the store sends it"),
        Binding("b", "mailbox", "Mailbox", show=False, tooltip="Off, preview or on (the old key for Mail)"),
        Binding("e", "shelf", "Proof", show=False, tooltip="The session's proof shelf: editions, with preview, seal and "
                                                           "revoke"),
        Binding("o", "browser", "Web link", show=False, tooltip="Open the session's main link in the browser"),
        Binding("slash", "filter", "Filter", show=False, tooltip="Show only sessions whose title or id has these words"),
        Binding("r", "app.refresh", "Refresh", show=False, tooltip="Read the store again now"),
        Binding("c", "command_center", "Command Center", show=False,
                tooltip="Open or close the Command Center's band: every company's needs, work, calendar and results"),
        Binding("escape", "back", "Back", show=False, tooltip="Back to the list"),
    ]

    DEFAULT_CSS = """
    ShiftPane { height: 1fr; }
    TabPane#shift { padding: 0; }
    #shift-top { height: 1; padding: 0 1; color: $text-muted; }
    #shift-cc { height: auto; max-height: 16; padding: 0 1; border-bottom: hkey $panel; }
    #shift-cc.-none { display: none; }
    #shift-split { height: 1fr; }
    #shift-left { width: 52; min-width: 30; border-right: vkey $panel; }
    ShiftList { height: 1fr; background: transparent; scrollbar-size-horizontal: 0; }
    ShiftList:focus { border: none; }
    ShiftList > .datatable--cursor { background: $boost; color: $text; text-style: bold; }
    ShiftList:focus > .datatable--cursor { background: $foreground 12%; color: $text; text-style: bold; }
    ShiftList > .datatable--hover { background: $boost; }
    #shift-usage { height: 6; padding: 0 1; color: $text-muted; }
    #shift-right { width: 1fr; }
    #shift-head { height: auto; padding: 0 1; }
    #shift-caps { height: auto; padding: 0 1; }
    #shift-modes { height: 1; padding: 0 1; color: $text-muted; }
    #shift-log { height: 1fr; padding: 0 1; }
    #shift-empty { padding: 1 2; color: $text-muted; }
    ShiftPane.-narrow #shift-left { width: 1fr; border-right: none; }
    ShiftPane.-narrow #shift-right { display: none; }
    ShiftPane.-narrow.-detail #shift-left { display: none; }
    ShiftPane.-narrow.-detail #shift-right { display: block; }
    #attach-box, #filter-box, #note-box, #mailbox-box, #profile-box { width: 64; }
    #shelf-box { width: 76; max-height: 30; }
    #note-box Button, #mailbox-box Button, #shelf-box > Button { width: 100%; margin: 0 0 1 0; }
    #note-box Input { margin: 1 0; }
    .shelf-acts { height: auto; margin: 0 0 1 0; }
    .shelf-acts Button { margin: 0 1 0 0; }
    #attach-box Button, #answer-box Button { width: 100%; margin: 0 0 1 0; }
    #answer-box Input { margin: 0 0 1 0; }
    #answer-what { margin: 1 0; }
    """

    def __init__(self, src_factory, clock=None, seen=None, opener=None, company=None, **kw):
        super().__init__(**kw)
        self.src_factory = src_factory
        self.clock = clock or time.time
        self.seen = seen if seen is not None else S.Seen()
        self.opener = opener or open_place
        self.asked_company = company
        self.src = None
        self.tenant = None
        self.sessions = []
        self.view = None
        self.usage = None
        self.current = None              # the full session on the right
        self.events = []
        self.mode = "events"
        self.words = ""
        self.error = None
        self.read_at = None
        self.requests = []               # open requests, as shift.requests_view shows them
        self.request = None              # the request on the right (its full record)
        self.box = None                  # the session's mailbox, when it's registered on this computer
        self.shelf = []                  # its editions (proof shelf), in full when this reader may see them
        self.cc = None                   # the Command Center's answer (every company), or None
        self.cc_week = None              # the 7 days from today, for the week strip
        self.cc_full = False             # the band opened (c): a few items a section and the week strip

    def compose(self):
        yield Static("SHIFT · reading the session store…", id="shift-top")
        yield Static("", id="shift-cc", classes="-none")
        with Horizontal(id="shift-split"):
            with Vertical(id="shift-left"):
                yield ShiftList(id="shift-list")
                yield Static("", id="shift-usage")
            with Vertical(id="shift-right"):
                yield Static("", id="shift-head")
                yield Static("", id="shift-caps")
                yield Static("", id="shift-modes")
                yield ShiftLog(id="shift-log", wrap=True, markup=False, highlight=False)

    def on_mount(self):
        self.query_one("#shift-top").tooltip = ("The company on shift, its sessions by who moves next, and when the "
                                                "store was last read. r reads it again.")
        self.query_one("#shift-usage").tooltip = ("Account windows from the company's fleet report. A window the report "
                                                  "doesn't know says how old the report is, never a made-up number.")
        self.query_one("#shift-cc").tooltip = ("The Command Center: what needs you, what's going on, what's coming up "
                                               "and what finished, in every company you belong to. c opens or closes it.")
        self.query_one("#shift-caps").tooltip = ("What this session can show, in the store's own words. ↗ means it's "
                                                 "in another place: a attaches.")
        self.on_resize()

    def focus_list(self):
        self.query_one("#shift-list", ShiftList).focus()

    def on_resize(self, event=None):
        w = self.size.width or (self.app.size.width if self.app else 0)
        self.set_class(0 < w < NARROW, "-narrow")

    # ------------------------------------------------------------------ reads
    def load(self):
        self._read()

    @work(thread=True, exclusive=True, group="shift")
    def _read(self):
        try:
            src = self.src or self.src_factory()
            try:                                # every company at once; an older store has none
                cc = src.command(days=7)
                try:
                    wstart, wend, _ = S.cal_window("week", self.clock())
                    self.cc_week = src.calendar(wstart, wend)
                except Exception:
                    self.cc_week = None
            except Exception:
                cc = None
            self.app.call_from_thread(self._show_cc, cc)
            tenant = self.tenant or S.company(src, S.config(), self.seen, self.asked_company)
            rows = src.sessions(tenant)
            try:
                usage = src.usage(tenant)
            except Exception:
                usage = None
            try:
                reqs = src.requests(tenant, "open")
            except Exception:                   # an older store: the shift without them
                reqs = []
        except Exception as e:                  # ShiftError's words, or what broke
            self.app.call_from_thread(self._show, None, None, [], None, e)
            return
        self.requests = S.requests_view(reqs)
        self.app.call_from_thread(self._show, src, tenant, rows, usage, None)

    @work(thread=True, exclusive=True, group="shift-session")
    def _read_session(self, sid, after=0):
        try:
            full = self.src.session(self.tenant, sid)
            evs, nxt = [], after
            while True:
                page = self.src.events(self.tenant, sid, after=nxt)
                evs += page.get("events") or []
                if not page.get("next") or page["next"] == nxt:
                    break
                nxt = page["next"]
            extras = S.extras(self.src, self.tenant, sid, evs)
            self.app.call_from_thread(self._show_session, sid, full, evs, after, None, extras)
        except Exception as e:
            self.app.call_from_thread(self._show_session, sid, None, [], after, e)

    @work(thread=True, exclusive=True, group="shift-session")
    def _read_request(self, short, then=None):
        try:
            rec = self.src.request(self.tenant, short)
            self.app.call_from_thread(self._show_request, short, rec, None, then)
        except Exception as e:
            self.app.call_from_thread(self._show_request, short, None, e, None)

    @work(thread=True, exclusive=True, group="shift-answer")
    def _send_answer(self, rec, choice, note):
        try:
            got = self.src.answer(self.tenant, rec, choice, note, surface="tui")
            words, ok = got["words"], got["outcome"] in ("applied", "duplicate")
        except Exception as e:                  # ShiftError's words
            words, ok = str(e), False
        self.app.call_from_thread(self._answered, words, ok)

    def _answered(self, words, ok):
        self.app.notify(words, severity="information" if ok else "warning", timeout=10)
        self.request = None
        self._read()

    def _show_request(self, short, rec, error, then):
        lst = self.query_one("#shift-list", ShiftList)
        if lst.selected() != REQ + short:
            return
        if error is not None:
            self._detail_message(f"Can't read {short}: {error}", "r reads it again.")
            return
        self.current, self.events, self.request = None, [], rec
        v = W_view(rec)
        head = Text()
        head.append(f"{v['short']} ", style="dim")
        head.append(v["word"], style=REQ_STYLE)
        if v["reserved"]:
            head.append(" · reserved: only the owner answers", style="yellow")
        head.append("\n" + "\n".join(request_text(v)))
        self.query_one("#shift-head", Static).update(head)
        opts = Text()
        for o in v["options"]:
            opts.append(f"{o['id']}  ", style="bold")
            opts.append(o["label"] + (" (recommended)" if o["id"] == v["recommendation"] else ""))
            if KIND_WORDS.get(o["kind"]):
                opts.append(f" · {KIND_WORDS[o['kind']]}", style="dim")
            opts.append("\n")
        opts.append("a answers it" if v["state"] == "open" else S.W.state_words(v), style="dim")
        self.query_one("#shift-caps", Static).update(opts)
        self.query_one("#shift-modes", Static).update("")
        self.query_one("#shift-log", ShiftLog).clear()
        if then:
            then(rec)

    # ------------------------------------------------------------------ the picture
    def _show(self, src, tenant, rows, usage, error):
        self.read_at = self.clock()
        top = self.query_one("#shift-top", Static)
        lst = self.query_one("#shift-list", ShiftList)
        if error is not None:
            self.error = error
            code = getattr(error, "code", None)
            top.update(_t(f"SHIFT · {error}", "yellow" if code == 4 else "red"))
            lst.clear(columns=True)
            lst.add_columns("")
            lst.ids, lst.hints = [], []
            self._detail_message(str(error), "Settings › Lab › Shift sets the store's address. "
                                 "bromigos login signs you in. Nothing here is made up while it can't read.")
            self.query_one("#shift-usage", Static).update("")
            return
        self.error = None
        self.src, self.tenant, self.sessions, self.usage = src, tenant, rows, usage
        if self.seen is not None:
            self.seen.remember(tenant, self.current.get("session_id") if self.current else None)
        seen = self.seen.all(tenant) if self.seen is not None else {}
        self.view = S.shift_view(rows, seen=seen)
        when = time.strftime("%H:%M", time.localtime(self.read_at))
        where = getattr(src, "label", "") or "store"
        stopped = S.source_words(src.sources(tenant))
        asks = len(self.requests)
        line = _t(f"{tenant} · " + (f"{asks} request{'' if asks == 1 else 's'} · " if asks else "")
                  + f"{self.view['headline']} · read {when} from {where}", "bold")
        if stopped:                     # a writer that stopped: the rows may be old, though the read worked
            line.append(" · " + "; ".join(stopped), style="yellow")
        top.update(line)
        top.tooltip = ("The company on shift, its sessions by who moves next, and when the store was last read. "
                       + ("A writer stopped reporting, so some rows may be old. " if stopped else "") + "r reads it again.")
        self._fill_list()
        self._fill_usage()
        sid = lst.selected()
        if sid.startswith(REQ):
            self._read_request(sid[len(REQ):])
        elif sid and (not self.current or self.current.get("session_id") != sid):
            self._read_session(sid)
        elif self.current and sid:
            self._read_session(sid, after=self.current.get("last_seq_shown") or 0)

    # ------------------------------------------------------------------ the Command Center's band
    def _show_cc(self, cc):
        self.cc = cc
        band = self.query_one("#shift-cc", Static)
        band.set_class(cc is None, "-none")
        if cc is not None:
            band.update(self.cc_text(cc))

    def action_command_center(self):
        self.cc_full = not self.cc_full
        self._show_cc(self.cc)

    def cc_text(self, doc):
        """The band, as Rich text: a line a section (more with c), each item with its company."""
        now = self.clock()
        v = S.command_view(doc, now)
        width = max(60, (self.size.width or 120) - 2)
        per = 3 if self.cc_full else 1

        def co(c):
            return (f"● {c['name']} ", COMPANY_STYLE[c["color"] % 8])

        out = Text()
        head = S.command_headline(v).upper().replace(" · ", " · ", 9)
        out.append(head, style="bold")
        out.append("    c " + ("closes" if self.cc_full else "opens it wider"), style="dim")
        if v["stale"]:
            out.append("   not reporting: " + ", ".join(W_chip(v, s) for s in v["stale"]), style="yellow")

        def section(name, items, style, render):
            out.append("\n")
            out.append(f"{name:<10} ", style=f"bold {style}")
            if not items:
                out.append({"NEEDS YOU": "nothing needs you", "NOW": "nothing running",
                            "DONE": "you're up to date"}.get(name, "nothing"), style="dim")
                return
            rows = [items[i:i + per] for i in range(0, min(len(items), per * 2), per)] if self.cc_full else [items[:3]]
            for n, row in enumerate(rows):
                if n:
                    out.append("\n" + " " * 11)
                for k, it in enumerate(row):
                    if k:
                        out.append(" · ", style="dim")
                    render(it, max(18, (width - 11) // max(1, len(row)) - 3))
            more = len(items) - sum(len(r) for r in rows)
            if more > 0:
                out.append(f"  +{more}", style="dim")

        def need(n, room):
            out.append(*co(n["company"]))
            ref = (n["request"]["short"] if n["request"] else n["short_id"]) or ""
            due = n["due"].replace("in ", "") if n["due"] else ""
            out.append(ref + " ", style=REQ_STYLE if n["request"] else "yellow")
            out.append(_cut(n["title"], max(10, room - len(n["company"]["name"]) - len(ref) - len(due) - 5)))
            if due:
                out.append(f"  {due}", style="yellow" if n["urgency"] >= 3 else "dim")

        def going(n, room):
            out.append("◌ ", style="green")
            out.append((n["ghost"] or "") + " ", style="bold")
            out.append(_cut(n["title"], max(10, room - len(n["ghost"] or "") - len(n["for"]) - 5)),
                       style=COMPANY_STYLE[n["company"]["color"] % 8])
            out.append(f"  {n['for']}", style="dim")

        def done(d, room):
            out.append(S.W.DONE_GLYPHS.get(d["kind"], "✓") + " ", style="cyan")
            out.append((d["short_id"] or "") + " ", style="dim")
            out.append(_cut(d["title"], max(8, room - 10)), style=COMPANY_STYLE[d["company"]["color"] % 8])

        section("NEEDS YOU", v["needs"], "yellow", need)
        section("NOW", v["now"], "green", going)
        out.append("\n")
        out.append(f"{'COMING UP':<10} ", style="bold cyan")
        start, _end, _ = S.cal_window("week", now)
        items = S.cal_items(self.cc_week)[0] if self.cc_week else v["upcoming"]
        days = S.week_counts(items, start)
        top = max([1] + [d["jobs"] for d in days])
        today = S.W.day_key(now)
        for d in days:
            on = d["key"] == today
            out.append(f"{d['day']} {d['date']:>2} ", style="bold green" if on else "")
            out.append(BARS[min(8, max(1, round(8 * d["jobs"] / top)))] if d["jobs"] else " ", style="green" if on else "cyan")
            out.append(f"{d['jobs']:<3} ", style="dim")
        nxt = next((c for c in v["upcoming"] if c["at"] and c["at"] >= now), None)
        if nxt:
            out.append(" next ", style="dim")
            out.append(time.strftime("%H:%M ", time.localtime(nxt["at"])))
            out.append(_cut(nxt["title"], 28) + " ")
            out.append(*co(nxt["company"]))
        if self.cc_full:
            for c in [c for c in v["today"] if c["at"] and c["at"] >= now][:6]:
                out.append("\n" + " " * 11)
                out.append(time.strftime("%H:%M ", time.localtime(c["at"])), style="dim")
                out.append(STATE_GLYPH.get(c["state"], "○") + " ")
                out.append(_cut(c["title"], 34) + " ")
                if c["count"]:
                    out.append(f"×{c['count']} ", style="dim")
                out.append(*co(c["company"]))
        section("DONE", v["done"], "cyan", done)
        return out

    def _fill_list(self):
        lst = self.query_one("#shift-list", ShiftList)
        keep = lst.selected()
        words = self.words.lower()
        lst.clear(columns=True)
        lst.add_columns("", "who", "session", "when")
        room = max(16, (lst.size.width or 50) - 22)          # the session column: the rest of the list
        ids, hints = [], []
        for lane in self.view["lanes"]:
            rows = [r for r in lane["rows"] if not words or words in (r["title"] + " " + r["short"]).lower()]
            if not rows and lane["id"] != "needs_you":
                continue
            n = len(rows) + (len(self.requests) if lane["id"] == "needs_you" else 0)
            title = "DONE" if lane["id"] == "finished" else lane["title"].upper()
            lst.add_row(_t(""), _t(title, LANE_STYLE[lane["id"]]), _t(f"{n}", "dim"), _t(""))
            ids.append("")
            hints.append({"needs_you": "Sessions waiting for you, and the ghosts' questions", "working": "Ghosts at work",
                          "waiting": "Queued, scheduled or blocked on something outside",
                          "finished": "Finished work, newest first"}[lane["id"]])
            reqs = [v for v in self.requests if not words or words in (v["question"] + " " + v["short"]).lower()] \
                if lane["id"] == "needs_you" else []
            for v in reqs:
                who = (v["asked_by"] or "").split(" on ")[0] or S.W.who_words(None)
                lst.add_row(_t(" ●", "yellow"), _t(_cut(who, 20), "bold"),
                            _t(_cut(v["question"], room), "yellow"), _t(until(v["expires_at"], self.clock()), "dim"))
                ids.append(REQ + v["short"])
                hints.append(f"{v['short']}: {v['word']} asked by {v['asked_by'] or S.W.who_words(None)}"
                             + (f", {v['cost']}" if v["cost"] else "") + (f", expires {v['expires']}" if v["expires"] else "")
                             + (". Only the owner answers it" if v["reserved"] else "") + ". a answers it.")
            if not rows and not reqs and lane["id"] == "needs_you":
                lst.add_row(_t(""), _t(""), _t("Nothing needs you", "dim"), _t(""))
                ids.append("")
                hints.append("Nothing needs you right now.")
            for r in rows:
                glyph = {"needs_you": " ●", "finished": " ✓"}.get(r["lane"], " ○")
                cellt = Text()
                if r["unread"]:
                    cellt.append("• ", style="bold cyan")
                cellt.append(_cut(r["title"], room - (2 if r["unread"] else 0)),
                             style="" if r["lane"] not in ("finished", "waiting") else "dim")
                lst.add_row(_t(glyph, LANE_STYLE[r["lane"]]), _t(_cut(r["ghost"] or "you", 12),
                                                                    "bold" if r["ghost"] else "dim"),
                            cellt, _t(r["when"] or "", "dim"))
                ids.append(r["id"])
                hints.append(f"{r['short']} {r['title']}: {r['phrase']}" + (f" · next: {r['next']}" if r["next"] else "")
                             + (" · unread" if r["unread"] else "") + ". Space peeks, Enter attaches.")
        lst.ids, lst.hints = ids, hints
        if keep and keep in ids:
            lst.select_id(keep)
        else:
            first = next((i for i in ids if i), "")
            if first:
                lst.select_id(first)

    def _fill_usage(self):
        lines = S.usage_lines(self.usage)
        t = Text()
        if not lines:
            t.append("Account windows: no fleet report for this company", style="dim")
        for ln in lines:
            style = {"available": "green", "resting": "yellow"}.get(ln["state"], "dim")
            t.append(f"{ln['label']:<10} ", style="bold")
            t.append(f"{ln['words']}\n", style=style)
        sch = S.schedule_lines(self.usage)
        if sch:
            more = f" (+{len(sch) - 1} on the board)" if len(sch) > 1 else ""
            t.append(_cut(f"{sch[0]['name']} · last: {sch[0]['outcome']}{more}", 48), style="dim")
        t.rstrip()
        self.query_one("#shift-usage", Static).update(t)

    def _detail_message(self, title, body):
        self.current, self.events = None, []
        self.query_one("#shift-head", Static).update(_t(title, "bold"))
        self.query_one("#shift-caps", Static).update(_t(body, "dim"))
        self.query_one("#shift-modes", Static).update("")
        self.query_one("#shift-log", ShiftLog).clear()

    def _show_session(self, sid, full, evs, after, error, extras=None):
        lst = self.query_one("#shift-list", ShiftList)
        if lst.selected() != sid:
            return                              # the cursor moved on while this was read
        if error is not None:
            self._detail_message(f"Can't read this session: {error}", "r reads it again.")
            return
        if after and self.current and self.current.get("session_id") == sid:
            self.events += evs
        else:
            self.events = evs
        self.current = full
        self.request = None
        if extras is not None:
            self.box, self.shelf = extras
            if self.shelf == [] and S.has_files(self.events):
                self.shelf = None               # a follow-up read sees only new events: the files are in the earlier ones
        last = max([e.get("seq") or 0 for e in self.events] + [0])
        self.current["last_seq_shown"] = last
        if self.seen is not None and last:
            self.seen.mark(self.tenant, sid, last)
            self.seen.remember(self.tenant, sid)
        if last:
            self._mark_seen(sid, last)
        self._render_session()

    @work(thread=True, group="shift-seen")
    def _mark_seen(self, sid, seq):
        """Your read place on the store, on every device: opening a session here moves it."""
        try:
            self.src.seen(self.tenant, sid, seq)
        except Exception:
            pass                                # a read place that didn't move is only a dot left on

    def _render_session(self):
        s = self.current
        r = S.row(s)
        head = Text()
        head.append(f"{r['short']} ", style="dim")
        head.append(r["title"], style="bold")
        if r["ghost"]:
            head.append(f"   {r['ghost']}", style="cyan")
        head.append(f"\n{r['phrase'] or S.LANE_TITLE[r['lane']]}", style=LANE_STYLE[r["lane"]])
        if r["next"]:
            head.append(f" · next: {r['next']}", style="dim")
        if r["when"]:
            head.append(f" · {r['when']}", style="dim")
        steps = S.plan(s)
        if steps:
            head.append("\nPLAN  ", style="bold dim")
            for st in steps:
                mark = {"done": "✓", "current": "▸", "todo": "·"}[st["state"]]
                head.append(f"{mark} {st['text']}  ", style={"done": "dim", "current": "bold green", "todo": ""}[st["state"]])
        finding = S.top_finding(s, self.events)
        if finding and finding["verb"] != "Now":
            head.append(f"\n{finding['verb']}", style="bold yellow")
            if finding["who"]:
                head.append(f" · {finding['who']}", style="dim")
            head.append(f": {finding['text']}")
        places = S.places(s)
        if places:
            head.append("\nOPEN  ", style="bold dim")
            head.append("  ".join(p["label"] for p in places), style="cyan")
            head.append("  (a)", style="dim")
        if self.box is not None:
            head.append("\nMAILBOX  ", style="bold dim")
            if self.box.get("stale"):
                head.append("its pane moved on to another session: register again", style="yellow")
            elif self.box.get("error"):
                head.append(str(self.box["error"]), style="yellow")
            else:
                head.append(S.mailbox_words(self.box.get("accept"), self.box.get("from")),
                            style="green" if self.box.get("accept") != "off" else "dim")
                if self.box.get("waiting") and self.box.get("accept") != "off":
                    head.append(f" {self.box['waiting']} waiting.")
                head.append("  (b)", style="dim")
        if self.shelf is None:
            head.append("\nPROOF  ", style="bold dim")
            head.append(f"stored files, no edition yet: bromigos ghosts edition new {r['short']}", style="dim")
        elif self.shelf:
            head.append("\nPROOF  ", style="bold dim")
            head.append("; ".join(x["label"] for x in (S.edition_row(e) for e in self.shelf)), style="cyan")
            head.append("  (e)", style="dim")
        self.query_one("#shift-head", Static).update(head)
        caps = Text()
        for c in S.capabilities(s):
            caps.append(f"{S.CAP_GLYPH[c['state']]} ", style=CAP_STYLE[c["state"]])
            caps.append(f"{c['label']}: ", style="bold" if c["state"] == "available" else "")
            if c["name"] == "control" and S.W.can_stop(c):
                caps.append(f"{S.W.STOP_WORDS}\n  ")
            caps.append(f"{c['say']}\n", style="" if c["state"] in ("available", "elsewhere") else "dim")
        self.query_one("#shift-caps", Static).update(caps)
        self._render_log()

    def _render_log(self):
        modes = Text()
        for m in MODES:
            modes.append(f" {m.upper()} ", style="reverse" if m == self.mode else "dim")
        modes.append("  Tab switches", style="dim")
        self.query_one("#shift-modes", Static).update(modes)
        log = self.query_one("#shift-log", ShiftLog)
        log.clear()
        if not self.events:
            cap = next((c for c in S.capabilities(self.current) if c["name"] == "events"), None)
            log.write(_t(cap["say"] if cap and cap["state"] != "available" else "No events yet.", "dim"))
            return
        for e in self.events:
            if self.mode == "raw":
                log.write(_t(S.raw_line(e), "dim"))
                continue
            ln = S.event_line(e)
            t = Text()
            t.append(f"{ln['when']:>5} ", style="dim")
            t.append(f"{ln['verb']:<12} ", style="bold")
            if ln["who"]:
                t.append(f"{ln['who']}  ", style="cyan")
            t.append(ln["text"])
            log.write(t)

    # ------------------------------------------------------------------ actions
    @on(DataTable.RowHighlighted, "#shift-list")
    def _highlighted(self, ev):
        lst = self.query_one("#shift-list", ShiftList)
        sid = lst.selected()
        if sid.startswith(REQ) and self.src and not self.has_class("-narrow"):
            self._read_request(sid[len(REQ):])
        elif sid and self.src and (not self.current or self.current.get("session_id") != sid) \
                and not self.has_class("-narrow"):
            self._read_session(sid)

    def action_cycle_mode(self):
        self.cycle_mode()

    def action_raw(self):
        self.set_mode("raw")

    def action_next_unread(self):
        self.next_unread()

    def action_attach(self):
        self.attach()

    def action_browser(self):
        self.browser()

    def action_note(self):
        self.note()

    def action_peek(self):
        self.open_selected()

    def action_steer(self):
        """The place that owns steering, as the store's `control` capability names it."""
        s = self.current
        if not s:
            self.app.notify("Pick a session first.", severity="warning")
            return
        ctl = next((c for c in S.capabilities(s) if c["name"] == "control"), None)
        if ctl and ctl.get("open"):
            words = self.opener({"open": ctl["open"], "label": "where it's steered", "place": S.place_of(ctl["open"]),
                                 "why": ctl["say"]})
            self.app.notify(words or ctl["say"])
        else:
            self.app.notify(ctl["say"] if ctl else "The store names no place to steer this session from.",
                            severity="warning")

    def action_profile(self):
        """The ghost on the session under the cursor: its name, job and work on this shift."""
        sid = self.query_one("#shift-list", ShiftList).selected()
        row = next((r for r in (self.view or {}).get("rows", []) if r["id"] == sid), None)
        name = row["ghost"] if row else ""
        if not name or name == S.W.PLAIN_MARK:
            self.app.notify("No ghost on this one: it is a person's own session." if row else "Pick a session first.",
                            severity="warning")
            return
        gid = next((k for k, v in S.W.ROSTER.items() if v == name), None)
        role = f"{S.W.CAST[gid][0]} ({S.W.CAST[gid][2]})" if gid else ""
        work = [r for r in self.view["rows"] if r["ghost"] == name]
        self.app.push_screen(Profile(name, role, work))

    def action_mailbox(self):
        self.mailbox()

    def action_shelf(self):
        self.proof_shelf()

    def action_filter(self):
        self.ask_filter()

    def action_back(self):
        self.back()

    def open_selected(self):
        sid = self.query_one("#shift-list", ShiftList).selected()
        if not sid:
            return
        self.add_class("-detail")
        if self.has_class("-narrow"):
            self.call_after_refresh(self.query_one("#shift-log", ShiftLog).focus)
        if sid.startswith(REQ):
            self._read_request(sid[len(REQ):])
        elif not self.current or self.current.get("session_id") != sid:
            self._read_session(sid)

    def back(self):
        if self.has_class("-detail"):
            self.remove_class("-detail")
            self.query_one("#shift-list", ShiftList).focus()

    def cycle_mode(self):
        self.set_mode(MODES[(MODES.index(self.mode) + 1) % len(MODES)])

    def set_mode(self, mode):
        self.mode = mode
        if self.current:
            self._render_log()

    def next_unread(self):
        if not self.view:
            return
        lst = self.query_one("#shift-list", ShiftList)
        nxt = S.next_unread(self.view, after=lst.selected())
        if nxt:
            lst.select_id(nxt)
            self._read_session(nxt)
        else:
            self.app.notify("Nothing unread on this shift.")

    def attach(self):
        sid = self.query_one("#shift-list", ShiftList).selected()
        if sid.startswith(REQ):
            self.answer(sid[len(REQ):])
            return
        if not self.current:
            return
        places = S.places(self.current)
        if not places:
            self.app.notify("This session has no other place to open: the store names none.", severity="warning")
            return
        if len(places) == 1:
            self._open(places[0])
            return
        self.app.push_screen(Attach(places, S.row(self.current)["title"]), lambda p: p and self._open(p))

    def answer(self, short):
        """`a` on a request: read it in full, then the Answer dialog."""
        if self.request is not None and self.request.get("short_id") == short:
            self._ask(self.request)
        else:
            self._read_request(short, then=self._ask)

    def _ask(self, rec):
        v = W_view(rec)
        if v["state"] != "open":
            self.app.notify(f"{v['short']} isn't open: {S.W.state_words(v)}", severity="warning")
            return
        if v["eligible_me"] is False:
            self.app.notify(f"{v['short']} isn't yours to answer.", severity="warning")
            return
        self.app.push_screen(Answer(v), lambda got: got and self._send_answer(rec, got[0], got[1]))

    # ------------------------------------------------------------------ notes, mailboxes, editions (slice 2b)
    def note(self):
        """`q`: a note (or an ask) from you for the session under the cursor. It goes to the session
        the dialog names, whatever the pane reads while the dialog is open."""
        if not self.current:
            self.app.notify("Open a session first: a note goes to one session.", severity="warning")
            return
        r, sid = S.row(self.current), self.current["session_id"]
        self.app.push_screen(Note(r["short"]), lambda got: got and self._send_note(sid, *got))

    @work(thread=True, group="shift-write")
    def _send_note(self, sid, kind, text):
        try:
            got = self.src.send_note(self.tenant, sid, text, kind)
            words, ok = got["words"], got.get("state") != "refused"
        except Exception as e:
            words, ok = str(e), False
        self.app.call_from_thread(self._wrote, sid, words, ok)     # the MAILBOX line counts the note waiting

    def mailbox(self):
        if not self.current:
            return
        if self.box is None:
            self.app.notify("Only a session registered on this computer has its mailbox here: bromigos ghosts register "
                            "in it.", severity="warning")
            return
        if self.box.get("stale") or self.box.get("error"):
            self.app.notify("Its mailbox can't be set from here now: register the session again.", severity="warning")
            return
        r, sid = S.row(self.current), self.current["session_id"]
        self.app.push_screen(Mailbox(r["short"], self.box), lambda a: a and self._set_mailbox(sid, a))

    @work(thread=True, group="shift-write")
    def _set_mailbox(self, sid, accept):
        try:
            words, ok = self.src.set_mailbox(self.tenant, sid, accept), True
        except Exception as e:
            words, ok = str(e), False
        self.app.call_from_thread(self._wrote, sid, words, ok)

    def proof_shelf(self):
        if not self.current:
            return
        if not self.shelf:
            self.app.notify("No edition of this session yet." + (" Cut one with bromigos ghosts edition new "
                                                                  f"{S.row(self.current)['short']}." if self.shelf is None
                                                                  else ""), severity="warning")
            return
        # the session and company the dialog was opened on, whatever the pane reads while it is open
        sid, tenant = self.current["session_id"], self.tenant
        rows = [S.edition_row(e, tenant=tenant) for e in self.shelf]
        self.app.push_screen(Shelf(S.row(self.current)["short"], rows),
                             lambda got: got and self._edition(tenant, sid, *got))

    @work(thread=True, group="shift-write")
    def _edition(self, tenant, sid, verb, r):
        try:
            if verb == "preview":
                words = S.preview_words(self.src.preview_edition(tenant, r["id"], r["preview_as"]))
            elif verb == "seal":
                self.src.seal_edition(tenant, r["id"])
                words = "Sealed. It never changes now; its audience can open it."
            else:
                self.src.revoke_edition(tenant, r["id"])
                words = "Withdrawn for its whole audience: they read \"This edition was withdrawn\"."
            ok = True
        except Exception as e:
            words, ok = str(e), False
        self.app.call_from_thread(self._wrote, sid, words, ok)

    def _wrote(self, sid, words, ok):
        self.app.notify(words, severity="information" if ok else "warning", timeout=10)
        if self.current and self.current.get("session_id") == sid:
            self._read_session(sid)

    def browser(self):
        if not self.current:
            return
        web = [p for p in S.places(self.current) if p["open"].startswith("http")]
        if web:
            self._open(web[0])
        else:
            self.app.notify("This session has no web link.", severity="warning")

    def _open(self, place):
        words = self.opener(place, self.app)
        if words:
            self.app.notify(words, timeout=8)

    def ask_filter(self):
        self.app.push_screen(Filter(self.words), self._filtered)

    def _filtered(self, words):
        if words is None:
            return
        self.words = words
        if self.view:
            self._fill_list()


def open_place(place, app):
    """Open a session's native place; returns words for a notice, or "".

    http(s): the browser. herdr:pane/N: the pane zoomed in your Herdr session, in this terminal
    (the dashboard steps aside and comes back when you detach). brodec:…: the BRODEC desktop app
    when it's installed, with the words to find the job there."""
    addr = place["open"]
    if addr.startswith(("http://", "https://")):
        from . import opener                   # nothing from the browser in this terminal
        if not opener.launch(addr):
            return f"Open {addr}"
        return f"Opening {place['label']}… ({addr})"
    if addr.startswith("herdr:"):
        herdr = shutil.which("herdr") or next((p for p in (os.path.expanduser("~/.local/bin/herdr"),)
                                              if os.path.exists(p)), "")
        if not herdr:
            return "Herdr isn't installed here: the session runs in a Herdr pane on its own machine."
        pane = addr.split("pane/", 1)[-1]
        subprocess.run([herdr, "pane", "zoom", pane, "--on"], capture_output=True, timeout=5)
        app.notify("Attaching to the Herdr pane. Detach with Herdr's own key to come back here.")
        with app.suspend():
            subprocess.run([herdr])
        return ""
    if addr.startswith("brodec:"):
        return open_brodec(addr)
    return ""


BRODEC_APP = "ai.brodec.Desktop"


def open_brodec(addr):
    """BRODEC owns its jobs and their signed controls. Its desktop app takes no address yet, so
    this starts it (when it's installed) and says which job to pick."""
    what = addr.split(":", 1)[1].replace("job/", "job ")
    launch = shutil.which("gtk-launch")
    have = any(os.path.exists(os.path.join(d, "applications", BRODEC_APP + ".desktop"))
               for d in [os.path.expanduser("~/.local/share")] + (os.environ.get("XDG_DATA_DIRS") or
                                                                 "/usr/local/share:/usr/share").split(":"))
    if launch and have:
        subprocess.Popen([launch, BRODEC_APP], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
        return f"Opening BRODEC: it's {what} there."
    return f"It's in BRODEC: {what}. BRODEC desktop isn't installed here; open it on your phone."
