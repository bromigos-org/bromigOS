"""The dashboard's SHIFT tab: what a company's ghosts are doing, read from the session store
(shift.py; docs/shift.md).

Dense, keyboard first, and the same words as every other surface:

  ┌ example-co · 1 needs you · 3 working · read 12:03 ────────────────────────────────┐
  │ NEEDS YOU                     │ GS-226 Fix the signup confirm link     REDLINE     │
  │ ● GS-231 Tests fail on main   │ Checks running · next: redline · 3m               │
  │ WORKING                       │ PLAN  ✓ Reproduce … ▸ Check token expiry          │
  │ ◌ GS-226 Fix the signup …     │ CAN   ● Events  ○ Transcript: No transcript …     │
  │ …                             │ EVENTS / RAW (Tab switches)                       │
  │ account 1 available           │ 12:01 Review  lynx  The confirm token is …        │
  └───────────────────────────────┴───────────────────────────────────────────────────┘
  j/k move · Enter open · Tab events/raw · n next unread · a attach · / filter · Esc back

On a narrow terminal (under 100 columns) the list fills the screen and Enter opens the
session as a page of its own; Escape comes back with the list and its filter as they were.
Attach opens the session's native place (a Herdr pane, BRODEC, GitHub), as the store's
capabilities name it; nothing here writes to a session.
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

NARROW = 100                            # columns: below this the list and the session take turns
MODES = ("events", "raw")
LANE_STYLE = {"needs_you": "yellow", "working": "green", "waiting": "dim", "finished": "cyan"}
CAP_STYLE = {"available": "green", "elsewhere": "cyan", "unavailable": "dim", "not_enabled": "dim"}
KEYS = ("j/k move · Enter open · Tab events/raw · n next unread · a attach · o open in browser · "
        "/ filter · Esc back")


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
        Binding("enter", "open_session", "Open", tooltip="Open the session under the cursor"),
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


class ShiftLog(RichLog):
    """The selected session's events or raw stream; it takes the keys on a narrow terminal's
    session page (arrows scroll)."""

    BINDINGS = [Binding("j", "scroll_down", "Down", show=False), Binding("k", "scroll_up", "Up", show=False)]


class ShiftPane(Vertical):
    """Everything on the SHIFT tab. `src_factory()` returns a shift.Source (or raises
    ShiftError); reads run in worker threads and the screen never waits on the store. The
    tab's keys are bound here, so they work from the list and from a session's page."""

    BINDINGS = [
        Binding("tab", "cycle_mode", "Events/raw", tooltip="Switch the session between its events and the raw stream"),
        Binding("ctrl+o", "raw", "Raw", show=False, tooltip="The raw event stream, as the store sends it"),
        Binding("n", "next_unread", "Next unread", tooltip="Go to the next session with events you haven't read"),
        Binding("a", "attach", "Attach", tooltip="Open the session's own place: a Herdr pane, BRODEC or GitHub"),
        Binding("o", "browser", "Web link", show=False, tooltip="Open the session's main link in the browser"),
        Binding("slash", "filter", "Filter", tooltip="Show only sessions whose title or id has these words"),
        Binding("escape", "back", "Back", show=False, tooltip="Back to the list"),
    ]

    DEFAULT_CSS = """
    ShiftPane { height: 1fr; }
    TabPane#shift { padding: 0; }
    #shift-top { height: 1; padding: 0 1; color: $text-muted; }
    #shift-split { height: 1fr; }
    #shift-left { width: 52; min-width: 30; border-right: solid $panel; }
    ShiftList { height: 1fr; }
    ShiftList:focus { border: solid $primary; }
    #shift-usage { height: 6; padding: 0 1; border-top: solid $panel; }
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
    #attach-box, #filter-box { width: 60; }
    #attach-box Button { width: 100%; margin: 0 0 1 0; }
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

    def compose(self):
        yield Static("SHIFT · reading the session store…", id="shift-top")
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
            tenant = self.tenant or S.company(src, S.config(), self.seen, self.asked_company)
            rows = src.sessions(tenant)
            try:
                usage = src.usage(tenant)
            except Exception:
                usage = None
        except Exception as e:                  # ShiftError's words, or what broke
            self.app.call_from_thread(self._show, None, None, [], None, e)
            return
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
            self.app.call_from_thread(self._show_session, sid, full, evs, after, None)
        except Exception as e:
            self.app.call_from_thread(self._show_session, sid, None, [], after, e)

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
        line = _t(f"{tenant} · {self.view['headline']} · read {when} from {where}", "bold")
        if stopped:                     # a writer that stopped: the rows may be old, though the read worked
            line.append(" · " + "; ".join(stopped), style="yellow")
        top.update(line)
        top.tooltip = ("The company on shift, its sessions by who moves next, and when the store was last read. "
                       + ("A writer stopped reporting, so some rows may be old. " if stopped else "") + "r reads it again.")
        self._fill_list()
        self._fill_usage()
        sid = lst.selected()
        if sid and (not self.current or self.current.get("session_id") != sid):
            self._read_session(sid)
        elif self.current and sid:
            self._read_session(sid, after=self.current.get("last_seq_shown") or 0)

    def _fill_list(self):
        lst = self.query_one("#shift-list", ShiftList)
        keep = lst.selected()
        words = self.words.lower()
        lst.clear(columns=True)
        lst.add_columns("", "id", "session", "when")
        room = max(16, (lst.size.width or 50) - 24)          # the session column: the rest of the list
        ids, hints = [], []
        for lane in self.view["lanes"]:
            rows = [r for r in lane["rows"] if not words or words in (r["title"] + " " + r["short"]).lower()]
            if not rows and lane["id"] != "needs_you":
                continue
            lst.add_row(_t(S.LANE_GLYPH[lane["id"]], LANE_STYLE[lane["id"]]),
                        _t(lane["title"].upper(), "bold " + LANE_STYLE[lane["id"]]), _t(f"{len(rows)}", "dim"), _t(""))
            ids.append("")
            hints.append({"needs_you": "Sessions waiting for you", "working": "Ghosts at work",
                          "waiting": "Queued, scheduled or blocked on something outside",
                          "finished": "Finished work, newest first"}[lane["id"]])
            if not rows and lane["id"] == "needs_you":
                lst.add_row(_t(""), _t(""), _t("Nothing needs you", "dim"), _t(""))
                ids.append("")
                hints.append("Nothing needs you right now.")
            for r in rows:
                dot = "•" if r["unread"] else " "
                title = r["title"] if not r["ghost"] else f"{r['ghost']}  {r['title']}"
                cellt = Text(_cut(title, room), style="" if r["lane"] != "finished" else "dim")
                cellt.append("\n" + _cut(r["phrase"], room), style=LANE_STYLE[r["lane"]] if r["lane"] != "waiting" else "dim")
                lst.add_row(_t(dot, "bold cyan"), _t(r["short"] or "", "dim"), cellt, _t(r["when"], "dim"), height=2)
                ids.append(r["id"])
                hints.append(f"{r['short']} {r['title']}: {r['phrase']}" + (f" · next: {r['next']}" if r["next"] else "")
                             + (" · unread" if r["unread"] else "") + ". Enter opens it.")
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

    def _show_session(self, sid, full, evs, after, error):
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
        last = max([e.get("seq") or 0 for e in self.events] + [0])
        self.current["last_seq_shown"] = last
        if self.seen is not None and last:
            self.seen.mark(self.tenant, sid, last)
            self.seen.remember(self.tenant, sid)
        self._render_session()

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
        self.query_one("#shift-head", Static).update(head)
        caps = Text()
        for c in S.capabilities(s):
            caps.append(f"{S.CAP_GLYPH[c['state']]} ", style=CAP_STYLE[c["state"]])
            caps.append(f"{c['label']}: ", style="bold" if c["state"] == "available" else "")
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
        if sid and self.src and (not self.current or self.current.get("session_id") != sid) \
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
        if not self.current or self.current.get("session_id") != sid:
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
        opener = shutil.which("xdg-open")
        if not opener:
            return f"Open {addr}"
        subprocess.Popen([opener, addr], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return f"Opening {place['label']}…"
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
