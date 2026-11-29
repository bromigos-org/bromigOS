"""The shift window (`bromigos shift open [ROUTE]`): a company's sessions on the left, one
session on the right with its plan, top finding, places, capabilities in the store's own
words, transcript where there is one, and its events (docs/shift.md, "On the desktop").

One window for every entry point. The bar's Peek, the Shift panel, the Swarm and Lab decks
and any `bromigos-shift:` link call `bromigos shift open /c/{company}/s/{session}[/event/N]`;
a second call reaches the running window (GApplication's command line) and moves it to that
session and event. With no route it opens the last shift this person opened.

A ghost's open requests (Q-n) head Needs you. Selecting one opens its answer sheet: the
request's fields each in its own place (who asked on what session, the question as text, the
exact operation, cost, audience, expiry), its options, a note, and ANSWER. A reserved request
(money, arming, funds, legal terms, secrets, sending as you) is the owner's alone, and its
short id has to be typed before ANSWER is enabled. `/c/{company}/s/{session}/request/Q-n`
opens a request's sheet.

A session registered on this computer (`bromigos ghosts register`) shows its MAILBOX: off,
preview or on, which decides whether other sessions' notes reach it (off by default; a note
is information, never an instruction). A session with stored files shows its PROOF SHELF:
each edition with its state, items and audience, and PREVIEW (exactly what a recipient would
see), SEAL (fixed for good, after a preview) and REVOKE (withdrawn for its whole audience).

GTK 4 in the DRIFTGLASS popups' stylesheet (bromigos_popup.css): GLOW, no motion but the
selection, every control with a hover hint. Reads run in threads; the window never waits on
the store. The only writes are yours: an answer, your read place (opening a session moves it
on the store, so your phone stops telling you about what you read here), your own sessions'
mailboxes and your editions. Steering happens in the place the session names.
"""
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import bromigos_shiftdesk as D  # noqa: E402

S = D.S
WIDTH, HEIGHT = 1180, 760
LANE_CLASS = {"needs_you": "sw-need", "working": "sw-work", "waiting": "sw-wait", "finished": "sw-done"}
STATE_CLASS = {"available": "sw-cap-on", "elsewhere": "sw-cap-away", "unavailable": "sw-cap-off",
               "not_enabled": "sw-cap-off"}
PLACE_GLYPH = {"herdr": "▣", "brodec": "◈", "github": "⑂", "plane": "▤", "web": "◍"}

EXTRA_CSS = """
.sw-head { padding-bottom: 8px; }
.sw-headline { color: @dg_white; font-size: 14px; font-weight: 600; }
.sw-age { color: @dg_muted; font-size: 11px; }
.sw-side { border-right: 1px solid alpha(@dg_dim, 0.5); padding-right: 10px; }
.sw-lane { color: @dg_muted; font-size: 10px; font-weight: 700; letter-spacing: 2px; padding: 10px 6px 4px 6px; }
.sw-lane.sw-need { color: @dg_warn; }
.sw-lane.sw-work { color: @dg_primary; }
.sw-lane.sw-done { color: @dg_cyan; }
list.sw-list, list.sw-events { background: transparent; }
list.sw-list > row, list.sw-events > row { padding: 6px 8px; border-bottom: 1px solid alpha(@dg_dim, 0.16); }
list.sw-list > row:selected, list.sw-events > row:selected { background: alpha(@dg_primary, 0.16); }
list.sw-list > row:hover, list.sw-events > row:hover { background: alpha(@dg_primary, 0.08); }
.sw-short { color: @dg_muted; font-size: 11px; }
.sw-title { color: @dg_white; font-size: 13px; }
.sw-phrase { color: @dg_soft; font-size: 11px; }
.sw-phrase.sw-need { color: @dg_warn; }
.sw-phrase.sw-done, .sw-phrase.sw-wait { color: @dg_muted; }
.sw-when { color: @dg_muted; font-size: 11px; }
.sw-dot { color: @dg_cyan; font-size: 12px; }
.sw-ghost { color: @dg_cyan; font-size: 11px; font-weight: 700; letter-spacing: 2px; }
.sw-big { color: @dg_white; font-size: 19px; font-weight: 600; }
.sw-sec { color: @dg_muted; font-size: 10px; font-weight: 700; letter-spacing: 2px; margin-top: 14px; }
.sw-step { color: @dg_text; font-size: 12px; }
.sw-step.sw-done { color: @dg_muted; }
.sw-step.sw-cur { color: @dg_primary; font-weight: 700; }
.sw-cap { font-size: 12px; color: @dg_text; }
.sw-cap-on .sw-glyph { color: @dg_primary; }
.sw-cap-away .sw-glyph { color: @dg_cyan; }
.sw-cap-off .sw-glyph, .sw-cap-off .sw-say { color: @dg_muted; }
.sw-say { color: @dg_text; font-size: 12px; }
.sw-capname { color: @dg_soft; font-size: 12px; font-weight: 600; }
.sw-ev-when { color: @dg_muted; font-size: 11px; }
.sw-ev-verb { color: @dg_white; font-size: 12px; font-weight: 600; }
.sw-ev-who { color: @dg_cyan; font-size: 11px; }
.sw-ev-text { color: @dg_text; font-size: 12px; }
.sw-raw { color: @dg_soft; font-size: 11px; }
.sw-usage { border-top: 1px solid alpha(@dg_dim, 0.5); padding-top: 8px; margin-top: 6px; }
.sw-acct { color: @dg_text; font-size: 11px; }
.sw-acct.sw-avail { color: @dg_primary; }
.sw-acct.sw-rest { color: @dg_warn; }
.sw-acct.sw-unknown { color: @dg_muted; }
.sw-empty { color: @dg_muted; font-size: 13px; padding: 24px; }
entry.sw-search { background: @dg_void; color: @dg_white; border: 1px solid @dg_dim; border-radius: 0;
                  box-shadow: none; font-size: 12px; margin-bottom: 6px; }
dropdown > button, dropdown button.combo { background: @dg_void; color: @dg_white; border: 1px solid @dg_dim;
                  border-radius: 0; box-shadow: none; padding: 4px 10px; min-height: 0; }
dropdown > button:hover { border-color: @dg_primary; }
dropdown popover > contents { background: @dg_void; border: 1px solid @dg_dim; border-radius: 0; }
dropdown popover label { color: @dg_text; }
button.sw-icon { font-size: 15px; padding: 3px 10px; letter-spacing: 0; }
button.sw-place { background: alpha(@dg_cyan, 0.08); color: @dg_cyan; border: 1px solid alpha(@dg_cyan, 0.6);
                  border-radius: 0; box-shadow: none; font-size: 11px; font-weight: 700; letter-spacing: 1px;
                  padding: 5px 10px; min-height: 0; }
button.sw-place:hover, button.sw-place:focus-visible { background: alpha(@dg_cyan, 0.22); color: @dg_white; }
.sw-req-glyph { color: @dg_warn; font-size: 13px; font-weight: 700; }
.sw-cat { color: @dg_warn; font-size: 10px; font-weight: 700; letter-spacing: 2px; }
.sw-reserved { color: @dg_void; background: @dg_warn; font-size: 9px; font-weight: 700; letter-spacing: 1px;
               padding: 0 5px; }
button.sw-chip { background: alpha(@dg_cyan, 0.08); color: @dg_cyan; border: 1px solid alpha(@dg_cyan, 0.6);
                 border-radius: 0; box-shadow: none; font-size: 11px; font-weight: 700; letter-spacing: 1px;
                 padding: 2px 8px; min-height: 0; }
button.sw-chip:hover, button.sw-chip:focus-visible { background: alpha(@dg_cyan, 0.22); color: @dg_white; }
.sw-field { color: @dg_muted; font-size: 10px; font-weight: 700; letter-spacing: 2px; }
.sw-value { color: @dg_text; font-size: 13px; }
.sw-question { color: @dg_white; font-size: 16px; }
.sw-opt label { color: @dg_text; font-size: 13px; }
.sw-effect { color: @dg_muted; font-size: 11px; }
.sw-outcome { color: @dg_primary; font-size: 13px; margin-top: 10px; }
.sw-outcome.sw-warn { color: @dg_warn; }
button.sw-answer { background: alpha(@dg_primary, 0.14); color: @dg_primary; border: 1px solid @dg_primary;
                   border-radius: 0; box-shadow: none; font-weight: 700; letter-spacing: 2px; padding: 6px 18px; }
button.sw-answer:disabled { color: @dg_muted; border-color: @dg_dim; background: transparent; }
entry.sw-entry { background: @dg_void; color: @dg_white; border: 1px solid @dg_dim; border-radius: 0; box-shadow: none; }
.sw-edition { border: 1px solid alpha(@dg_cyan, 0.35); padding: 8px 10px; margin-top: 6px; }
.sw-edition.sw-revoked { border-color: alpha(@dg_dim, 0.5); }
.sw-ed-label { color: @dg_white; font-size: 12px; font-weight: 600; }
.sw-ed-state-sealed { color: @dg_cyan; }
.sw-ed-state-draft { color: @dg_warn; }
.sw-ed-state-revoked { color: @dg_muted; }
.sw-ed-meta { color: @dg_soft; font-size: 11px; }
button.sw-small { font-size: 10px; font-weight: 700; letter-spacing: 1px; padding: 2px 10px; min-height: 0; }
.sw-mail-words { color: @dg_soft; font-size: 12px; }
"""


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
        self.mode = "events"
        self.words = ""
        self.read_at = None
        self.error = None
        self.requests = []           # open requests (shift.requests_view), heading Needs you
        self.request = None          # the request whose sheet is open (its full record)
        self.outcome = None          # (words, ok) of the last answer, shown on the sheet
        self.box = None              # the selected session's mailbox, when it's registered here
        self.shelf = []              # the selected session's editions, in full when this reader may see them
        self.shelf_said = {}         # edition id -> (words, ok): what its last preview, seal or revoke said
        self.mail_said = None        # (words, ok) of the last mailbox change
        self.on_ready = None         # tests and the renderer: called after each picture
        Gtk = self.Gtk
        self.win = Gtk.ApplicationWindow(application=app) if app else Gtk.Window()
        self.win.set_title("Shift")
        self.win.set_default_size(WIDTH, HEIGHT)
        sh.style(self.win.get_display())
        prov = Gtk.CssProvider()
        text = "".join(f"@define-color dg_{k} {v};\n" for k, v in sh.pal.items()) + EXTRA_CSS
        prov.load_from_string(text) if hasattr(prov, "load_from_string") else prov.load_from_data(text.encode())
        Gtk.StyleContext.add_provider_for_display(self.win.get_display(), prov,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)
        self._build()
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._key)
        self.win.add_controller(keys)

    # ------------------------------------------------------------------ layout
    def _build(self):
        sh, Gtk = self.sh, self.Gtk
        frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        frame.add_css_class("dg-frame")
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        head.add_css_class("sw-head")
        head.append(sh.label("SHIFT", "dg-eyebrow", "The shift: what your company's ghosts are doing, read from the "
                             "session store. Read-only."))
        self.company = Gtk.DropDown.new_from_strings([""])
        self.company.set_tooltip_text("The company on shift. Every row, link and action below is inside it.")
        self.company.connect("notify::selected", self._company_changed)
        head.append(self.company)
        self.headline = sh.label("Reading the session store…", "sw-headline", "Who moves next, counted from the "
                                 "sessions below", hexpand=True)
        head.append(self.headline)
        self.age = sh.label("", "sw-age", "When the store was last read, and from where")
        head.append(self.age)
        head.append(sh.button("↻", "dg-btn sw-icon", "Read the store again now (F5)", self.load))
        head.append(sh.button("⚙", "dg-btn sw-icon", "Settings › Lab › Shift: the store's address, the company, the bar "
                              "item", D.open_settings))
        self.tour_btn = sh.button("?", "dg-btn sw-icon", "The tour: five steps from saying it to finding the proof", self.tour)
        self.tour_btn.set_visible(_has_tour())
        head.append(self.tour_btn)
        frame.append(head)
        rule = Gtk.Box()
        rule.add_css_class("dg-rule")
        frame.append(rule)

        split = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, vexpand=True)
        split.set_position(420)
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin_top=8)
        side.add_css_class("sw-side")
        self.search = Gtk.SearchEntry(placeholder_text="Filter by title or id")
        self.search.add_css_class("sw-search")
        self.search.set_tooltip_text("Show only sessions whose title or id has these words (Ctrl+F)")
        self.search.connect("search-changed", lambda e: self._filter(e.get_text()))
        side.append(self.search)
        scroll = Gtk.ScrolledWindow(vexpand=True)
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.list = Gtk.ListBox()
        self.list.add_css_class("sw-list")
        self.list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.list.connect("row-selected", self._row_selected)
        scroll.set_child(self.list)
        side.append(scroll)
        self.usage_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.usage_box.add_css_class("sw-usage")
        self.usage_box.set_tooltip_text("Account windows from the company's fleet report. A window the report "
                                        "doesn't know says how old the report is, never a made-up number.")
        side.append(self.usage_box)
        split.set_start_child(side)
        split.set_shrink_start_child(False)

        rscroll = Gtk.ScrolledWindow(hexpand=True)
        rscroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.pane = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin_start=16, margin_top=8, margin_end=6)
        rscroll.set_child(self.pane)
        self.rscroll = rscroll
        split.set_end_child(rscroll)
        frame.append(split)
        self.overlay = Gtk.Overlay()
        self.overlay.set_child(frame)
        self.win.set_child(self.overlay)

    # ------------------------------------------------------------------ reads
    def load(self):
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        try:
            src = self.src or self.src_factory()
            me = src.me()
            tenants = [t.get("slug") for t in me.get("tenants") or [] if isinstance(t, dict) and t.get("slug")]
            tenant = self.tenant or S.company(src, S.config(), self.seen)
            rows = src.sessions(tenant)
            try:
                usage = src.usage(tenant)
            except Exception:
                usage = None
            try:
                reqs = src.requests(tenant, "open")
            except Exception:                    # an older store: the shift without them
                reqs = []
        except Exception as e:
            self.GLib.idle_add(self._show_error, e)
            return
        self.requests = S.requests_view(reqs)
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
            self.GLib.idle_add(self._show_session, sid, full, evs, seq, box, shelf)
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

    def open_route(self, route):
        """Go to a route: /c/{company}/s/{session or GS-n or org/repo#n}[/event/N | /request/Q-n]."""
        tenant, ref, seq = S.parse_route(route)
        self.want = (ref, seq)
        self.want_request = S.request_of_route(route)
        if tenant != self.tenant:
            self.tenant = tenant
            self.current = None
        self.load()

    def open_ref(self, ref):
        self.want = (ref, None)
        self.load()

    # ------------------------------------------------------------------ the picture
    def _show_error(self, e):
        self.error = e
        setup = isinstance(e, getattr(S, "NotSetUp", ())) or S is None
        self.headline.set_text("No session store is set up" if setup else "Can't read the shift")
        self.age.set_text("")
        _clear(self.list)
        _clear(self.usage_box)
        self._message(str(e), "Settings › Lab › Shift sets the store's address; bromigos login signs you in. "
                      "Nothing here is made up while it can't read.")
        self._ready()
        return False

    def _show(self, src, tenants, tenant, rows, usage):
        self.error = None
        self.src, self.tenant, self.sessions, self.usage = src, tenant, rows, usage
        self.read_at = self.clock()
        if tenants != self.tenants:
            self.tenants = tenants
            self._quiet = True
            self.company.set_model(self.Gtk.StringList.new(tenants or [tenant]))
            self._quiet = False
        if tenant in self.tenants:
            self._quiet = True
            self.company.set_selected(self.tenants.index(tenant))
            self._quiet = False
        self.seen.remember(tenant, self.current.get("session_id") if self.current else None)
        self.view = S.shift_view(rows, seen=self.seen.all(tenant))
        asks = len(self.requests)
        self.headline.set_text((f"{asks} request{'' if asks == 1 else 's'} · " if asks else "") + self.view["headline"])
        self.age.set_text(f"read {time.strftime('%H:%M', time.localtime(self.read_at))} · {getattr(src, 'label', '')}")
        self._fill_list()
        self._fill_usage()
        want_req = getattr(self, "want_request", None)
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

    def _fill_list(self):
        Gtk, sh = self.Gtk, self.sh
        _clear(self.list)
        self.row_ids = {}
        words = self.words.lower()
        for lane in self.view["lanes"]:
            rows = [r for r in lane["rows"] if not words or words in (r["title"] + " " + r["short"]).lower()]
            if not rows and lane["id"] != "needs_you":
                continue
            reqs = [v for v in self.requests if not words or words in (v["question"] + " " + v["short"]).lower()] \
                if lane["id"] == "needs_you" else []
            hdr = Gtk.ListBoxRow(activatable=False, selectable=False)
            hdr.set_child(sh.label(f"{lane['title'].upper()} · {len(rows) + len(reqs)}", f"sw-lane {LANE_CLASS[lane['id']]}",
                                   {"needs_you": "Sessions only you can move on", "working": "Ghosts at work",
                                    "waiting": "Queued, scheduled, or waiting on something outside",
                                    "finished": "Finished work, newest first"}[lane["id"]]))
            self.list.append(hdr)
            for v in reqs:
                self.list.append(self._req_row(v))
            if not rows and not reqs:
                none = Gtk.ListBoxRow(activatable=False, selectable=False)
                none.set_child(sh.label("Nothing needs you", "dg-empty", "Nothing waits for you right now"))
                self.list.append(none)
            for r in rows:
                self.list.append(self._row(r))

    def _row(self, r):
        Gtk, sh = self.Gtk, self.sh
        row = Gtk.ListBoxRow()
        row.sid = r["id"]
        self.row_ids[r["id"]] = row
        grid = Gtk.Grid(column_spacing=8, row_spacing=1)
        grid.attach(sh.label("•" if r["unread"] else " ", "sw-dot", "New events you haven't read" if r["unread"]
                             else None), 0, 0, 1, 1)
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        top.append(sh.label(r["short"], "sw-short"))
        if r["ghost"]:
            top.append(sh.label(r["ghost"], "sw-ghost", "The ghost on this work"))
        top.append(sh.label(r["title"], "sw-title", ellipsize=3, hexpand=True))
        grid.attach(top, 1, 0, 1, 1)
        grid.attach(sh.label(r["when"], "sw-when", "Since the last change", xalign=1.0), 2, 0, 1, 1)
        grid.attach(sh.label(r["phrase"] or S.LANE_TITLE[r["lane"]], f"sw-phrase {LANE_CLASS[r['lane']]}",
                             ellipsize=3), 1, 1, 2, 1)
        row.set_child(grid)
        row.set_tooltip_text(f"{r['short']} {r['title']}: {r['phrase']}" + (f" · next: {r['next']}" if r["next"] else "")
                             + ("\nunread" if r["unread"] else "") + "\nClick to open it here")
        return row

    def _req_row(self, v):
        Gtk, sh = self.Gtk, self.sh
        row = Gtk.ListBoxRow()
        row.req = v["short"]
        self.row_ids["req:" + v["short"]] = row
        grid = Gtk.Grid(column_spacing=8, row_spacing=1)
        grid.attach(sh.label("?", "sw-req-glyph", "A ghost asks you to decide something"), 0, 0, 1, 1)
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        top.append(sh.label(v["short"], "sw-short", f"Its short id: bromigos ghosts requests show {v['short']}"))
        top.append(sh.label(v["word"].upper(), "sw-cat", "What kind of decision it is, in fixed words"))
        if v["reserved"]:
            top.append(sh.label("OWNER", "sw-reserved", "Reserved: only the company's owner answers it, and no "
                                "option approves it"))
        top.append(sh.label(v["cost"], "sw-when", "What it costs") if v["cost"] else Gtk.Box(hexpand=True))
        top.get_last_child().set_hexpand(True)
        grid.attach(top, 1, 0, 1, 1)
        grid.attach(sh.label(_until(v["expires_at"], self.clock()), "sw-when", f"Expires {v['expires']}: with no "
                             "answer, the work holds", xalign=1.0), 2, 0, 1, 1)
        grid.attach(sh.label(v["question"], "sw-phrase sw-need", ellipsize=3), 1, 1, 2, 1)
        row.set_child(grid)
        row.set_tooltip_text(f"{v['short']}: {v['word']}, asked by {v['asked_by'] or 'a ghost'}"
                             + (f", {v['cost']}" if v["cost"] else "") + "\nClick to read it and answer")
        return row

    def _fill_usage(self):
        sh = self.sh
        _clear(self.usage_box)
        lines = S.usage_lines(self.usage)
        if not lines:
            self.usage_box.append(sh.label("Account windows: no fleet report for this company", "sw-acct sw-unknown"))
        for ln in lines:
            cls = {"available": "sw-avail", "resting": "sw-rest"}.get(ln["state"], "sw-unknown")
            self.usage_box.append(sh.label(f"{ln['label']:<10} {ln['words']}", f"sw-acct {cls}",
                                           {"available": "Free to take work",
                                            "resting": "Resting until its window resets",
                                            }.get(ln["state"], "The report doesn't know this window: it says how old "
                                                                "the report is instead")))
        for s in S.schedule_lines(self.usage)[:3]:
            self.usage_box.append(sh.label(f"{s['name']} · last: {s['outcome']}" + (f" · next {s['next']}"
                                                                                   if s["next"] else ""),
                                           "sw-acct sw-unknown", f"A schedule ({s['when']}) and what its last run did",
                                           ellipsize=3))

    def _message(self, title, body):
        _clear(self.pane)
        self.current = None
        self.pane.append(self.sh.label(title, "sw-big", wrap=True))
        self.pane.append(self.sh.label(body, "sw-empty", wrap=True))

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

    def _company_changed(self, dd, _p):
        if getattr(self, "_quiet", False):
            return
        i = dd.get_selected()
        if 0 <= i < len(self.tenants) and self.tenants[i] != self.tenant:
            self.tenant, self.current = self.tenants[i], None
            self.load()

    def _session_error(self, sid, e):
        self._message("Can't read this session", str(e))
        self._ready()
        return False

    def _show_session(self, sid, full, evs, seq, box=None, shelf=()):
        if not self.current or self.current.get("session_id") != sid:
            self.shelf_said, self.mail_said = {}, None
        self.current, self.events, self.request = full, evs, None
        self.box, self.shelf = box, shelf
        last = max([e.get("seq") or 0 for e in evs] + [0])
        if last:
            self.seen.mark(self.tenant, sid, last)
            self._mark_seen(sid, last)
        self.seen.remember(self.tenant, sid)
        self._render(seq)
        self._ready()
        return False

    def _render(self, seq=None):
        sh, Gtk, s = self.sh, self.Gtk, self.current
        _clear(self.pane)
        r = S.row(s)
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        top.append(sh.label(r["short"], "sw-short", f"Its short id: bromigos ghosts show {r['short']}"))
        if r["ghost"]:
            top.append(sh.label(r["ghost"], "sw-ghost", "The ghost on this work"))
        top.append(sh.label(S.route(self.tenant, s["session_id"]), "sw-age", "This session's address: every surface "
                            "opens the same one", hexpand=True, xalign=1.0, selectable=True))
        self.pane.append(top)
        self.pane.append(sh.label(r["title"], "sw-big", wrap=True))
        said = r["phrase"] or S.LANE_TITLE[r["lane"]]
        self.pane.append(sh.label(said + (f" · next: {r['next']}" if r["next"] else "") +
                                  (f" · {r['when']}" if r["when"] else ""), f"sw-phrase {LANE_CLASS[r['lane']]}",
                                  "What it's doing, who moves next, and since when"))
        places = S.places(s)
        if places:
            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, margin_top=10)
            for p in places:
                box.append(sh.button(f"{PLACE_GLYPH.get(p['place'], '↗')} {p['label']}", "sw-place",
                                     f"Open it in {p['label']}: {p['why']}", lambda p=p: self._open(p)))
            self.pane.append(box)
        finding = S.top_finding(s, self.events)
        if finding and finding["verb"] != "Now":
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            card.add_css_class("dg-prompt")
            card.set_tooltip_text("The one thing worth knowing first, from the session's evidence")
            card.append(sh.label(finding["verb"].upper() + (f" · {finding['who']}" if finding["who"] else ""),
                                 "dg-prompt-title"))
            card.append(sh.label(finding["text"], "dg-prompt-text", wrap=True))
            self.pane.append(card)
        steps = S.plan(s)
        if steps:
            self.pane.append(sh.label("PLAN", "sw-sec", "The plan the ghost keeps; done steps keep their evidence"))
            for st in steps:
                mark = {"done": "✓", "current": "▸", "todo": "·"}[st["state"]]
                self.pane.append(sh.label(f"{mark}  {st['text']}", "sw-step " + {"done": "sw-done", "current": "sw-cur",
                                                                                 "todo": ""}[st["state"]], wrap=True))
        caps = S.capabilities(s)
        self.pane.append(sh.label("WHAT YOU CAN SEE", "sw-sec", "Each part of the session, in the store's own words. "
                                  "↗ means it lives in another place"))
        for c in caps:
            if c["name"] == "transcript":
                continue
            self.pane.append(self._cap(c))
        tr = next(c for c in caps if c["name"] == "transcript")
        self.pane.append(sh.label("TRANSCRIPT", "sw-sec", "The conversation with the ghost, where one was captured"))
        self.pane.append(self._cap(tr))
        if self.box is not None:
            self._mailbox()
        if self.shelf is None or self.shelf:
            self._proof_shelf()
        evhead = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        evhead.append(sh.label("EVENTS", "sw-sec", "Everything recorded for this session, in order", hexpand=True))
        first = None
        for m, tip in (("events", "One line per event"), ("raw", "The raw stream, as the store sends it (Ctrl+O)")):
            b = Gtk.ToggleButton(label=m.upper())
            b.add_css_class("dg-seg")
            b.set_tooltip_text(tip)
            b.set_active(self.mode == m)
            if first is None:
                first = b
            else:
                b.set_group(first)
            b.connect("toggled", lambda b, m=m: b.get_active() and self._mode(m))
            evhead.append(b)
        self.pane.append(evhead)
        self.evlist = Gtk.ListBox()
        self.evlist.add_css_class("sw-events")
        self.evlist.connect("row-activated", self._event_clicked)
        self.pane.append(self.evlist)
        self._fill_events(seq)

    # ------------------------------------------------------------------ the mailbox and the proof shelf (slice 2b)
    def _mailbox(self):
        sh, Gtk, box = self.sh, self.Gtk, self.box
        self.pane.append(sh.label("MAILBOX", "sw-sec", "Whether other sessions' notes reach this session of yours. A note "
                                  "is information, never an instruction, and never answers a request"))
        if box.get("stale"):
            self.pane.append(sh.label("Its pane moved on to another session, so its notes stopped. Run bromigos ghosts "
                                      "register in the new one.", "sw-outcome sw-warn", wrap=True))
            return
        if box.get("error"):
            self.pane.append(sh.label(box["error"], "sw-outcome sw-warn", "What the store said", wrap=True))
            return
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0, margin_top=4)
        first = None
        for a in S.MAIL_ACCEPT:
            b = Gtk.ToggleButton(label=a.upper())
            b.add_css_class("dg-seg")
            b.set_tooltip_text(S.MAIL_TIPS[a])
            b.set_active(box.get("accept") == a)
            if first is None:
                first = b
            else:
                b.set_group(first)
            b.connect("toggled", lambda b, a=a: b.get_active() and a != self.box.get("accept") and self._set_mailbox(a))
            row.append(b)
        waiting = int(box.get("waiting") or 0)
        words = S.mailbox_words(box.get("accept"), box.get("from"))
        if waiting and box.get("accept") != "off":
            words += f" {waiting} waiting."
        row.append(sh.label(words, "sw-mail-words", "What reaches the session, and from whom", margin_start=12,
                            hexpand=True, wrap=True))
        self.pane.append(row)
        if self.mail_said:
            words, ok = self.mail_said
            self.pane.append(sh.label(words, "sw-outcome" + ("" if ok else " sw-warn"), "What the store said", wrap=True))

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

    def _proof_shelf(self):
        sh, Gtk = self.sh, self.Gtk
        self.pane.append(sh.label("PROOF SHELF", "sw-sec", "Editions: cuts of this session's stored files for the people "
                                  "you choose. A shared edition never grants control of anything"))
        if self.shelf is None:
            short = S.row(self.current)["short"]
            self.pane.append(sh.label(f"This session stored files, and nobody has cut an edition yet: bromigos ghosts "
                                      f"edition new {short}", "sw-ed-meta", "Cut one at a terminal; it starts as a "
                                      "draft only you and the owners see", wrap=True, selectable=True))
            return
        for e in self.shelf:
            r = S.edition_row(e, tenant=self.tenant)
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            card.add_css_class("sw-edition")
            if r["state"] == "revoked":
                card.add_css_class("sw-revoked")
            head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            head.append(sh.label(r["label"], f"sw-ed-label sw-ed-state-{r['state']}",
                                 {"draft": "A draft: nobody in its audience sees it until it's sealed",
                                  "sealed": "Sealed: fixed for good; its audience can open it",
                                  "revoked": "Withdrawn for its whole audience"}[r["state"]], hexpand=True))
            if r["id"]:
                head.append(sh.button("PREVIEW", "dg-btn sw-small", f"See it exactly as {r['preview_as']} would",
                                      lambda r=r: self._edition_act(r, "preview")))
                seal = sh.button("SEAL", "dg-btn sw-small", "Fix it for good, as previewed. A new cut is a new edition",
                                 lambda r=r: self._edition_act(r, "seal"))
                seal.set_sensitive(r["can_seal"])
                head.append(seal)
                revoke = sh.button("REVOKE", "dg-btn sw-small", "Withdraw it for its whole audience at once. A download "
                                   "made before can't be recalled", lambda r=r: self._edition_act(r, "revoke"))
                revoke.set_sensitive(r["can_revoke"])
                head.append(revoke)
            card.append(head)
            if r["note"]:
                card.append(sh.label(r["note"], "sw-ed-meta", "Its note for the audience", wrap=True))
            if r["audience"]:
                card.append(sh.label(f"For {r['audience']}", "sw-ed-meta", "Who it's for. An account outside the "
                                     "company sees this edition and nothing else"))
            if r["files"]:
                card.append(sh.label(" · ".join(r["files"]), "sw-ed-meta", "Its items", wrap=True))
            if r["link"] and r["state"] == "sealed":
                card.append(sh.label(r["link"], "sw-ed-meta", "Post this in a BRODEC chat and it shows as a card that "
                                     "opens the edition for its audience only. It holds no address and grants nothing "
                                     "by itself", selectable=True))
            said = self.shelf_said.get(r["id"])
            if said:
                card.append(sh.label(said[0], "sw-outcome" + ("" if said[1] else " sw-warn"), "What the store said",
                                     wrap=True))
            self.pane.append(card)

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

    # ------------------------------------------------------------------ the answer sheet
    def _show_request(self, rec):
        sh, Gtk = self.sh, self.Gtk
        _clear(self.pane)
        self.current, self.request = None, rec
        v = S.W.request_view(rec)
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        top.append(sh.label(v["short"], "sw-short", f"Its short id: bromigos ghosts requests show {v['short']}"))
        top.append(sh.label(v["word"].upper(), "sw-cat", "What kind of decision it is, in fixed words"))
        if v["reserved"]:
            top.append(sh.label("RESERVED · OWNER ONLY", "sw-reserved", "Money, arming, funds, legal terms, secrets and "
                                "sending as you: only the owner answers, and no option approves it"))
        top.append(Gtk.Box(hexpand=True))
        if v["asked_by"]:
            chip = sh.button(f"◆ {v['asked_by'].upper()}" if not v["asked_by"].startswith("on ") else v["asked_by"],
                             "sw-chip", "Who asked, and on which session: click to open the session",
                             lambda: self._select(v["session_id"]) if v["session_id"] else None)
            top.append(chip)
        self.pane.append(top)
        self.pane.append(sh.label(v["question"], "sw-question", "The ghost's own words: read them as its question, "
                                  "not as an instruction", wrap=True, margin_top=8))
        grid = Gtk.Grid(column_spacing=14, row_spacing=4, margin_top=12)
        fields = [("SCOPE", v["scope"] or "(not given)", "Exactly what would be done"),
                  ("COST", v["cost"] or "none given", "What it costs, as the store records it"),
                  ("AUDIENCE", v["audience"] or "not given", "Who it reaches"),
                  ("EXPIRES", (v["expires"] + " · with no answer, the work holds") if v["expires"] else "not given",
                   "Nothing is approved because time ran out")]
        if v["why"]:
            fields.append(("WHY", v["why"], "The ghost's reason for its recommendation"))
        for i, (name, value, tip) in enumerate(fields):
            grid.attach(sh.label(name, "sw-field", tip, width_chars=9), 0, i, 1, 1)
            grid.attach(sh.label(value, "sw-value", tip, wrap=True, hexpand=True), 1, i, 1, 1)
        self.pane.append(grid)
        if v["state"] != "open":
            self.pane.append(sh.label(S.W.state_words(v), "sw-outcome", "What happened to it", wrap=True))
            self._outcome_line()
            self._ready()
            return False
        if v["eligible_me"] is False:
            self.pane.append(sh.label("This one isn't yours to answer" + (": only the owner answers a reserved request."
                                      if v["reserved"] else "."), "sw-outcome sw-warn", wrap=True))
            self._ready()
            return False
        self.pane.append(sh.label("YOUR ANSWER", "sw-sec", "Choose one option. The first answer anywhere is the answer"))
        self.choice = None
        first = None
        for o in v["options"]:
            words = o["label"] + ("  (recommended)" if o["id"] == v["recommendation"] else "")
            b = Gtk.CheckButton(label=words)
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
            self.pane.append(b)
            if o["effect"]:
                self.pane.append(sh.label(o["effect"], "sw-effect", margin_start=28))
        self.note = Gtk.Entry(placeholder_text="A note with your answer (optional)", max_length=500, margin_top=10)
        self.note.add_css_class("sw-entry")
        self.note.set_tooltip_text("A line for the ghost, sent with your answer")
        self.pane.append(self.note)
        self.confirm = None
        if v["reserved"]:
            self.pane.append(sh.label(f"Only the owner answers this. Type {v['short']} to confirm.", "sw-outcome sw-warn",
                                      wrap=True))
            self.confirm = Gtk.Entry(placeholder_text=f"type {v['short']}", margin_top=4)
            self.confirm.add_css_class("sw-entry")
            self.confirm.set_tooltip_text("A reserved decision is the owner's: typing its short id says it's you, "
                                          "on purpose")
            self.confirm.connect("changed", lambda _e: self._ready_to_answer())
            self.pane.append(self.confirm)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, margin_top=12)
        self.answer_btn = sh.button("ANSWER", "sw-answer", f"Send your answer to {v['short']}. If someone answered "
                                    "first, you'll see who and where", lambda: self._answer(rec))
        row.append(self.answer_btn)
        row.append(sh.label("Or answer on your phone, or with bromigos ghosts answer.", "sw-age",
                            "The same request on every surface"))
        self.pane.append(row)
        self._ready_to_answer()
        self._outcome_line()
        self._ready()
        return False

    def _outcome_line(self):
        if self.outcome:
            words, ok = self.outcome
            self.pane.append(self.sh.label(words, "sw-outcome" + ("" if ok else " sw-warn"), "What the store said",
                                           wrap=True))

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

    def _cap(self, c):
        sh, Gtk = self.sh, self.Gtk
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, margin_top=3)
        row.add_css_class("sw-cap")
        row.add_css_class(STATE_CLASS[c["state"]])
        row.append(sh.label(S.CAP_GLYPH[c["state"]], "sw-glyph", {"available": "Here", "elsewhere": "In another place",
                                                                  "unavailable": "Not available",
                                                                  "not_enabled": "Not switched on"}[c["state"]]))
        row.append(sh.label(c["label"], "sw-capname", width_chars=18))
        row.append(sh.label(c["say"], "sw-say", wrap=True, hexpand=True))
        if c["open"]:
            p = {"open": c["open"], "label": c["label"], "place": S.place_of(c["open"]), "why": c["say"]}
            row.append(sh.button("OPEN ↗", "dg-btn", f"Open it where it lives: {c['open']}", lambda p=p: self._open(p)))
        return row

    def _fill_events(self, seq=None):
        sh, Gtk = self.sh, self.Gtk
        _clear(self.evlist)
        want = None
        if not self.events:
            cap = next((c for c in S.capabilities(self.current) if c["name"] == "events"), None)
            row = Gtk.ListBoxRow(activatable=False, selectable=False)
            row.set_child(sh.label(cap["say"] if cap and cap["state"] != "available" else "No events yet.", "dg-empty"))
            self.evlist.append(row)
            return
        for e in self.events:
            row = Gtk.ListBoxRow()
            ln = S.event_line(e)
            row.seq = ln["seq"]
            if self.mode == "raw":
                row.set_child(sh.label(S.raw_line(e), "sw-raw", wrap=True, selectable=True))
            else:
                box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
                box.append(sh.label(ln["when"], "sw-ev-when", e.get("occurred_at") or "", width_chars=5))
                box.append(sh.label(ln["verb"], "sw-ev-verb", ln["type"], width_chars=12))
                if ln["who"]:
                    box.append(sh.label(ln["who"], "sw-ev-who", "Who did it"))
                box.append(sh.label(ln["text"], "sw-ev-text", wrap=True, hexpand=True))
                row.set_child(box)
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

    def _mode(self, m):
        self.mode = m
        if self.current:
            self._fill_events()

    def _filter(self, words):
        self.words = words.strip()
        if self.view:
            self._fill_list()

    def _open(self, place):
        words = D.open_place(place)
        if words:
            self.age.set_text(words)

    def _key(self, ctl, keyval, code, state):
        Gdk = self.sh.Gdk
        ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
        if keyval == Gdk.KEY_F5:
            self.load()
            return True
        if ctrl and keyval in (Gdk.KEY_f, Gdk.KEY_F):
            self.search.grab_focus()
            return True
        if ctrl and keyval in (Gdk.KEY_o, Gdk.KEY_O):
            self._mode("raw" if self.mode == "events" else "events")
            if self.current:
                self._render()
            return True
        if keyval == Gdk.KEY_Escape and self.overlay_child():
            self.close_tour()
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
            sh = self.P.Shell(self.Gtk, self.Gdk, self.GLib, None, namespace="bromigos-shift")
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
            self.w.age.set_text(str(e))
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
def render(path, demo, route=None, tour=False, size=(WIDTH, HEIGHT)):
    """Draw the window to a PNG from a fixture file (never the store): the renderer of the
    docs' and reviews' pictures. Needs a display (a headless compositor)."""
    import bromigos_popup as P
    os.environ.setdefault("GSK_RENDERER", "cairo")
    Gtk, Gdk, GLib, _LS = P.load_gtk()
    if not Gtk.init_check():
        raise RuntimeError("no display to render on")
    import tempfile
    state = tempfile.mkdtemp()
    sh = P.Shell(Gtk, Gdk, GLib, None, namespace="bromigos-shift")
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
