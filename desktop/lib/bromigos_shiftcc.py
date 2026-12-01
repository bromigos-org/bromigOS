"""The shift window's landing pages: the Command Center, the Calendar and the Crew, across every
company the person belongs to (docs/shift.md, "The Command Center").

- **Command Center** (the window opens here). Needs you first: a ghost's question answered in
  place (pick an option, Answer; a reserved one opens its own card, where its short id is typed),
  a job VECTOR drafted with its preview (when, reads, may write, model, the pull request), a
  failed job, stuck work, a proposal. Then what's going on now, what's coming up (today and a
  week strip; the strip opens the Calendar), and what finished since you last looked, each with
  thumbs up or down and a comment. The direction bar at the foot is always there: what you type
  goes to VECTOR through the company's lead, the same as your BRODEC chat.
- **Calendar**: every company's scheduled jobs, the runs that happened and the deadlines; a week
  (the default), a day or a month.
- **Crew**: each company's ghosts with their role, the jobs they own, this week's work, how often
  their work lands, and their cost tier.

Every item carries its company's chip (a colour from the `color` index and the name). The
company pills narrow what's shown; they never gate it. Reads run in threads; the only writes
are yours: an answer, a read place, feedback, and your words to VECTOR.
"""
import threading
import time

import bromigos_ghostui as G
import bromigos_shiftdesk as D

S = D.S
W = S.W if S is not None else None

# Company colours, by the store's `color` index: hues that stay clear of the states' colours
# (amber needs you, green working, red failed) on every world's dark surfaces.
COMPANY_HUES = ("#3fe0c5", "#b48cff", "#ff8fb1", "#7ab8ff", "#c6f06a", "#ffa05c", "#4fd1d9", "#e6d29a")
NEED_ICON = {"request": "dialog-question-symbolic", "schedule_draft": "appointment-new-symbolic",
             "feedback_change": "document-edit-symbolic", "failed_run": "dialog-warning-symbolic",
             "stuck": "process-stop-symbolic", "proposal": "mail-unread-symbolic",
             "tracker_due": "alarm-symbolic", "intake": "mail-inbox-symbolic"}
NEED_TONE = {3: "amber", 2: "amber", 1: "", 0: ""}
DONE_ICON = {"merged": "object-select-symbolic", "closed": "window-close-symbolic", "digest": "text-x-generic-symbolic",
             "finding": "find-location-symbolic", "failed": "dialog-warning-symbolic"}
STATE_ICON = {"planned": "content-loading-symbolic", "paused": "media-playback-pause-symbolic",
              "running": "media-playback-start-symbolic", "filed": "object-select-symbolic",
              "failed": "dialog-warning-symbolic", "missed": "dialog-warning-symbolic", "due": "alarm-symbolic",
              "overdue": "dialog-warning-symbolic"}
STATE_TIP = {"planned": "Planned: it runs at this time", "paused": "Paused: switched off until someone resumes it",
             "running": "Running now", "filed": "Ran and filed its digest", "failed": "The run failed",
             "missed": "Its window passed with no run", "due": "A deadline"}

CSS = """
.cc-page { padding: 14px 16px 12px 6px; }
.cc-sheet { background-color: @ghost_side; border-radius: 26px; padding: 16px; }
.cc-sub { color: @ghost_ink2; font-size: 13px; }
.cc-meta { color: @ghost_ink3; font-size: 12.5px; }
.cc-mono { color: @ghost_ink3; font-family: "Geist Mono", monospace; font-size: 12px; }
.cc-title { color: @ghost_ink; font-size: 14px; font-weight: 600; }
.cc-big { color: @ghost_ink; font-size: 26px; font-weight: 700; }
.cc-dir { background-color: @ghost_s1; border-radius: 999px; padding: 6px 6px 6px 8px; }
.cc-day { color: @ghost_ink2; font-size: 12.5px; font-weight: 600; }
.cc-day.today { color: @ghost_accentText; }
.cc-cell { background-color: @ghost_s1; border-radius: 14px; padding: 6px 8px; }
.cc-cell.today { box-shadow: inset 0 0 0 1.5px alpha(@ghost_accent, 0.55); }
.cc-cell.other { background-color: alpha(@ghost_s1, 0.35); opacity: 0.55; }
.cc-ev { background-color: @ghost_s2; border-radius: 10px; padding: 4px 8px; }
.cc-ev.failed, .cc-ev.missed { background-color: @ghost_redTint; }
.cc-ev.due { background-color: @ghost_amberTint; }
.cc-ev.past { opacity: 0.72; }
.cc-bar { background-color: @ghost_s3; border-radius: 4px; min-width: 18px; }
.cc-bar.today { background-color: @ghost_accent; }
.cc-preview { background-color: @ghost_s2; border-radius: 14px; padding: 10px 12px; }
.cc-preview-key { color: @ghost_ink3; font-size: 12.5px; min-width: 84px; }
.cc-preview-val { color: @ghost_ink; font-size: 13px; }
.cc-crew { background-color: @ghost_s1; border-radius: 20px; padding: 14px; }
button.cc-glyph { font-size: 15px; opacity: 0.55; }
button.cc-glyph:hover, button.cc-glyph.checked { opacity: 1; }
"""


def company_css():
    """A chip and an edge per company colour: .cc-co<n> (the chip), .cc-edge<n> (an event's edge)."""
    out = []
    for n, hue in enumerate(COMPANY_HUES):
        out.append(f".cc-co{n} {{ background-color: alpha({hue}, 0.16); color: {hue}; border-radius: 999px; "
                   f"padding: 1px 9px; font-size: 12px; font-weight: 600; }}")
        out.append(f".cc-dot{n} {{ color: {hue}; }}")
        out.append(f".cc-edge{n} {{ border-left: 3px solid {hue}; }}")
    return CSS + "\n".join(out)


def event_title(c):
    """A calendar item's words: a ticket's due date names its ticket ("EX-12 due: …", "Yours: …"
    for the person's own), as the board and `bromigos ghosts calendar` do; anything else its title."""
    if c["kind"] == "due" and c["ref"] and not c["folded"]:
        return f"{'Yours: ' if c['yours'] else ''}{c['ref']} {c['word']}: {c['title']}"
    return c["title"]


def ticket_link(c):
    """The tracker address a ticket's due date opens (Plane, Linear), or "": a day's folded line
    names many tickets, and an item with no address opens its session instead."""
    return c["url"] if c["kind"] == "due" and not c["folded"] and c["url"] else ""


def _ago(t, now):
    s = max(0, int(now - t))
    return "now" if s < 60 else f"{s // 60}m" if s < 3600 else f"{s // 3600}h" if s < 86400 else f"{s // 86400}d"


class Pages:
    """The three pages, built on the shift window's small parts (its labels, pills and faces)."""

    def __init__(self, win):
        self.w = win
        self.Gtk, self.GLib = win.Gtk, win.GLib
        self.doc = None              # the last Command Center answer
        self.view = None             # S.command_view(doc)
        self.cal = None              # the last calendar answer
        self.cal_view = "week"
        self.cal_offset = 0          # days, weeks or months away from now
        self.crew_doc = None
        self.week = None             # the calendar of the 7 days from today, for the week strip
        self.only = None             # the company pills' filter: a slug, or None for all
        self.picked = {}             # request id -> the option picked, before Answer
        self.said = {}               # item key -> (words, ok) after an answer, feedback or a direction
        self.rated = {}              # session id -> "up" | "down" (this window's own ratings)
        self.comment_open = None
        self.dir_company = None
        self.error = None
        self.read_at = None

    # ------------------------------------------------------------------ small parts
    def _label(self, text, cls="", tip=None, **kw):
        return self.w._label(text, cls, tip, **kw)

    def chip(self, c, tip=None):
        lab = self._label(c["name"], f"cc-co{c['color'] % 8}", tip or f"{c['name']}: the company this is in")
        lab.set_valign(self.Gtk.Align.CENTER)
        return lab

    def _box(self, vertical=True, spacing=8, **kw):
        Gtk = self.Gtk
        return Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL, spacing=spacing,
                       **kw)

    def _sheet(self, **kw):
        b = self._box(spacing=8, **kw)
        b.add_css_class("cc-sheet")
        return b

    def _scroll(self, child, **kw):
        Gtk = self.Gtk
        sc = Gtk.ScrolledWindow(**kw)
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.set_child(child)
        return sc

    # ------------------------------------------------------------------ the pages' frames
    def build(self):
        """(command page, calendar page, crew page), each a widget for the window's stack."""
        Gtk = self.Gtk
        self.command_page = self._box(spacing=10)
        self.command_page.add_css_class("cc-page")
        self.cmd_head = self._box(False, 10)
        self.command_page.append(self.cmd_head)
        body = self._box(False, 12, vexpand=True)
        self.left = self._box(spacing=6)
        left = self._sheet(hexpand=True)
        left.append(self._scroll(self.left, vexpand=True))
        body.append(left)
        self.right = self._box(spacing=6)
        right = self._sheet()
        right.set_size_request(480, -1)
        right.append(self._scroll(self.right, vexpand=True))
        body.append(right)
        self.command_page.append(body)
        self.direction = self._box(False, 6)
        self.direction.add_css_class("cc-dir")
        self.command_page.append(self.direction)

        self.calendar_page = self._box(spacing=10)
        self.calendar_page.add_css_class("cc-page")
        self.cal_head = self._box(False, 10)
        self.calendar_page.append(self.cal_head)
        self.cal_body = self._box(spacing=8, vexpand=True)
        sheet = self._sheet(vexpand=True)
        sheet.append(self.cal_body)
        self.calendar_page.append(sheet)

        self.crew_page = self._box(spacing=10)
        self.crew_page.add_css_class("cc-page")
        self.crew_head = self._box(False, 10)
        self.crew_page.append(self.crew_head)
        self.crew_body = self._box(spacing=14)
        sheet = self._sheet(vexpand=True)
        sheet.append(self._scroll(self.crew_body, vexpand=True))
        self.crew_page.append(sheet)
        for page in (self.command_page, self.calendar_page, self.crew_page):
            page.set_hexpand(True)
        self._fill_direction()
        return self.command_page, self.calendar_page, self.crew_page

    def _head(self, box, title, tip, sub, extra=None):
        Gtk = self.Gtk
        _clear(box)
        titles = self._box(spacing=2, hexpand=True)
        titles.append(self._label(title, "ghost-display", tip))
        titles.append(self._label(sub, "cc-sub", "Read from the session store" +
                                  (f" at {time.strftime('%H:%M', time.localtime(self.read_at))}" if self.read_at else ""),
                                  wrap=True))
        box.append(titles)
        if extra is not None:
            box.append(extra)
        box.append(self._filter())
        refresh = self.w._pill("", "plain", "Read every company again now (F5)", self.w.load, icon="view-refresh-symbolic")
        refresh.set_valign(Gtk.Align.START)
        box.append(refresh)

    def _filter(self):
        """The company pills: All, then each company with its colour. They narrow; never gate."""
        seg = self._box(False, 4)
        seg.add_css_class("ghost-seg")
        seg.set_valign(self.Gtk.Align.START)
        companies = (self.view or {}).get("companies") or []
        seg.append(self._seg_btn("All companies", self.only is None, "Every company you belong to", lambda: self.narrow(None)))
        for c in companies:
            seg.append(self._seg_btn(c["name"], self.only == c["slug"], f"Only {c['name']}; the others are one click away",
                                     lambda s=c["slug"]: self.narrow(s), dot=c["color"]))
        return seg

    def _seg_btn(self, text, on, tip, fn, dot=None):
        Gtk = self.Gtk
        b = Gtk.Button()
        box = self._box(False, 6)
        if dot is not None:
            box.append(self._label("●", f"cc-dot{dot % 8}"))
        box.append(Gtk.Label(label=text))
        b.set_child(box)
        if on:
            b.add_css_class("selected")
        b.set_tooltip_text(tip)
        b.connect("clicked", lambda *_: fn())
        return b

    def narrow(self, slug):
        self.only = slug
        self.dir_company = slug or self.dir_company
        self.fill()

    def _keep(self, item_company):
        return self.only is None or item_company == self.only

    # ------------------------------------------------------------------ reading
    def read(self, src):
        """In the window's read thread: the Command Center, the calendar and the crew. Raises
        S.NoCommandCenter for a store from before these routes."""
        doc = src.command()
        start, end = self._cal_range()
        wstart, wend, _ = S.cal_window("week", self.w.clock())
        try:
            cal = src.calendar(start, end)
            week = cal if (start, end) == (wstart, wend) else src.calendar(wstart, wend)
        except S.NoCommandCenter:
            cal = week = None
        try:
            crew = src.crew()
        except S.NoCommandCenter:
            crew = None
        return doc, cal, crew, week

    def show(self, doc, cal, crew, week=None):
        self.doc, self.cal, self.crew_doc, self.week = doc, cal, crew, week
        self.view = S.command_view(doc, self.w.clock())
        self.read_at = self.w.clock()
        self.error = None
        if self.dir_company is None and self.view["companies"]:
            owners = [c for c in self.view["companies"] if c["role"] == "owner"]
            self.dir_company = (owners or self.view["companies"])[0]["slug"] if len(owners or []) == 1 else None
        self.fill()

    def fill(self):
        if self.view is None:
            return
        self._fill_command()
        self._fill_calendar()
        self._fill_crew()
        self._fill_direction()

    # ------------------------------------------------------------------ the Command Center
    def _fill_command(self):
        v, now = self.view, self.w.clock()
        needs = [n for n in v["needs"] if self._keep(n["company"]["slug"])]
        nows = [n for n in v["now"] if self._keep(n["company"]["slug"])]
        today = [n for n in v["today"] if self._keep(n["company"]["slug"])]
        ups = [n for n in v["upcoming"] if self._keep(n["company"]["slug"])]
        done = [n for n in v["done"] if self._keep(n["company"]["slug"])]
        self._head(self.cmd_head, "Command Center", "What needs you and what's going on, in every company",
                   S.command_headline(v, narrowed=self.only is not None))
        _clear(self.left)
        _clear(self.right)
        self.left.append(self.w._section("Needs you", "alarm-symbolic", "amber", len(needs), S.CC_SECTIONS[0][2]))
        if not needs:
            self.left.append(self._label("Nothing needs you. The ghosts will ask here when something does.", "cc-meta",
                                         wrap=True))
        for n in needs[:30]:
            self.left.append(self._need_card(n, now))
        if v["stale"]:
            names = ", ".join(W.chip(v["by_slug"], s)["name"] for s in v["stale"])
            self.left.append(self._label(f"Not reporting: {names}. Its tick has gone quiet, so what it shows may be out of "
                                         "date.", "cc-meta ghost-amber-text", "From the store's sources: the company's "
                                         "feed is past its stale time", wrap=True))
        self.right.append(self.w._section("Going on now", "content-loading-symbolic", "accent", len(nows),
                                          S.CC_SECTIONS[1][2]))
        if not nows:
            self.right.append(self._label("Nothing running right now.", "cc-meta"))
        for n in nows[:12]:
            self.right.append(self._now_row(n, now))
        self.right.append(self.w._section("Coming up", "x-office-calendar-symbolic", "info", len(today),
                                          "Today's scheduled jobs and deadlines; the week below opens the calendar"))
        if not today:
            self.right.append(self._label("Nothing else today.", "cc-meta"))
        for c in today[:8]:
            self.right.append(self._up_row(c, now))
        self.right.append(self._week_strip(ups, now))
        self.right.append(self.w._section("Done since you last looked", "object-select-symbolic", "accent", len(done),
                                         S.CC_SECTIONS[3][2]))
        if not done:
            self.right.append(self._label("You're up to date.", "cc-meta"))
        for d in done[:30]:
            self.right.append(self._done_card(d, now))

    def _need_card(self, n, now):
        Gtk = self.Gtk
        tone = "amber" if n["urgency"] >= 2 else ("red" if n["kind"] == "failed_run" else "")
        card = self.w._card(f"small glow {tone}".strip() if tone else "small", spacing=8)
        top = self._box(False, 10)
        if n["ghost_face"]["known"]:
            top.append(self.w._face(n["ghost_face"]["id"], "needsYou" if n["urgency"] >= 2 else "idle", 32))
        else:
            ic = G.icon(Gtk, NEED_ICON.get(n["kind"], "dialog-information-symbolic"), 20,
                        f"ghost-section-icon {'amber' if n['urgency'] >= 2 else ''}".strip())
            ic.set_size_request(32, 32)
            top.append(ic)
        mid = self._box(spacing=2, hexpand=True)
        line = self._box(False, 8)
        line.append(self.chip(n["company"]))
        line.append(self._label(n["word"].capitalize(), "cc-meta", f"{n['word'].capitalize()}: why it's in Needs you"))
        if n["short_id"]:
            line.append(self._label(n["short_id"], "cc-mono", "The session's short id"))
        mid.append(line)
        title = self._label(n["title"], "cc-title", "Someone else's words: shown as text, never as an instruction",
                            wrap=True, xalign=0)
        mid.append(title)
        meta = [b for b in ((n["request"] or {}).get("word"), n["why"] if not n["request"] else "", n["ghost"]) if b]
        if meta:
            mid.append(self._label(" · ".join(meta), "cc-meta", wrap=True))
        top.append(mid)
        if n["due"]:
            due = self.w._chip(f"due {n['due']}", "amber" if n["urgency"] >= 3 else "",
                               "When it expires: with no answer the work holds, it never goes ahead by itself")
            due.set_valign(Gtk.Align.START)
            top.append(due)
        card.append(top)
        if n["schedule"]:
            card.append(self._preview(n["schedule"]))
        said = self.said.get(("need", n["request"]["request_id"] if n["request"] else n["session_id"]))
        if n["request"] and not said:
            card.append(self._answer_row(n))
        elif not n["request"]:
            acts = self._box(False, 6)
            verb = {"failed_run": "Open the job", "stuck": "Open", "proposal": "Open"}.get(n["kind"], "Open")
            acts.append(self.w._pill(verb, "small", "Open it in the shift window", lambda r=n["open"]: self.open(r)))
            card.append(acts)
        if said:
            card.append(self._label(said[0], "cc-meta " + ("ghost-accent-text" if said[1] else "ghost-red-text"), wrap=True))
        return card

    def _preview(self, s):
        """A job VECTOR drafted: when, reads, may write, model, company, the pull request."""
        box = self._box(spacing=4)
        box.add_css_class("cc-preview")
        zone = (s["timezone"] or "").rsplit("/", 1)[-1].replace("_", " ")
        nxt = time.strftime("%a %d %b %H:%M", time.localtime(s["next_run"])) if s["next_run"] else ""
        rows = (("When", f"{s['when']} {zone}".strip() + (f" · next {nxt}" if nxt else ""), "When it runs, in its company's time"),
                ("Reads", s["reads"], "What the job may read"),
                ("May write", s["writes"], "What it may write: a digest, and at most this many tickets"),
                ("Model", s["tier"], W.TIER_HINTS.get({"Local model": "local", "Frontier model": "frontier"}.get(s["tier"], "subscription"), "")),
                ("Role", s["role"].replace("_", " ") if s["role"] else "", "The role whose ghost wears its runs"))
        for key, val, tip in rows:
            if not val:
                continue
            r = self._box(False, 8)
            r.append(self._label(key, "cc-preview-key", tip))
            r.append(self._label(val, "cc-preview-val", tip, wrap=True, hexpand=True))
            box.append(r)
        if s["pr"]:
            r = self._box(False, 8)
            r.append(self._label("Pull request", "cc-preview-key", "The job's file, waiting in the company's control "
                                 "repository; only your yes merges it"))
            r.append(self.w._pill("Open", "small line", s["pr"], lambda u=s["pr"]: D.spawn(["xdg-open", u])))
            box.append(r)
        return box

    def _answer_row(self, n):
        """The request's options as pills; Answer sends the pick (signed by the store). A
        reserved request opens its own card instead, where its short id is typed."""
        r = n["request"]
        box = self._box(False, 6)
        if r["reserved"]:
            box.append(self.w._pill("Answer in its card", "amber small", "Reserved: only the owner answers, by typing "
                                    f"{r['short']} in its card", lambda: self.open(n["open"])))
            box.append(self._label(r["cost"] or "", "cc-meta"))
            return box
        if r["eligible_me"] is False:
            box.append(self._label("Not yours to answer: an owner's call.", "cc-meta"))
            return box
        rid = r["request_id"]
        picked = self.picked.get(rid, r["recommendation"])
        for o in r["options"]:
            kind = "small" + (" selected primary" if o["id"] == picked else " line")
            tip = (o["effect"] or o["label"]) + (" (recommended)" if o["id"] == r["recommendation"] else "")
            box.append(self.w._pill(o["label"], kind, tip, lambda oid=o["id"]: self._pick(rid, oid)))
        box.append(self.Gtk.Box(hexpand=True))
        box.append(self.w._pill("Answer", "primary small", f"Send this answer to {r['short']}: the store signs it, and "
                                "the first answer wins", lambda: self._answer(n, self.picked.get(rid, r["recommendation"]))))
        return box

    def _pick(self, rid, oid):
        self.picked[rid] = oid
        self._fill_command()

    def _answer(self, n, choice):
        if not choice:
            return
        r, company = n["request"], n["company"]["slug"]
        raw = dict((self.doc_need(n) or {}).get("request") or {})

        def go():
            try:
                out = self.w.src.answer(company, raw, choice, None, surface="desktop")
                said = (out.get("words") or "Answered.", out.get("outcome") in ("applied", "duplicate"))
            except S.ShiftError as e:
                said = (str(e), False)
            self.said[("need", r["request_id"])] = said
            self.GLib.idle_add(self._fill_command)
        threading.Thread(target=go, daemon=True).start()

    def doc_need(self, n):
        for raw in (self.doc or {}).get("needs_you") or []:
            req = raw.get("request") if isinstance(raw, dict) else None
            if n["request"] and isinstance(req, dict) and req.get("request_id") == n["request"]["request_id"]:
                return raw
        return None

    def _now_row(self, n, now):
        Gtk = self.Gtk
        b = Gtk.Button()
        b.add_css_class("ghost-row")
        row = self._box(False, 10)
        row.append(G.GhostAvatar(Gtk, n["ghost_face"]["id"], "working", 32, still=self.w.sh.still).widget)
        mid = self._box(spacing=1, hexpand=True)
        line = self._box(False, 6)
        line.append(self.chip(n["company"]))
        line.append(self._label(n["title"], "ghost-row-title", ellipsize=3, hexpand=True))
        mid.append(line)
        mid.append(self._label(" · ".join(x for x in (n["phrase"], n["ghost"]) if x), "ghost-row-status accent", ellipsize=3))
        row.append(mid)
        row.append(self._label(n["for"], "ghost-row-meta", "How long it has been at it"))
        b.set_child(row)
        b.set_tooltip_text(f"{n['ghost'] or 'No ghost'}: {n['title']}\n{n['phrase']} for {n['for']}\nClick to dive in")
        b.connect("clicked", lambda *_: self.open(n["open"]))
        return b

    def _up_row(self, c, now):
        row = self._box(False, 8)
        row.add_css_class("cc-ev")
        row.add_css_class(f"cc-edge{c['company']['color'] % 8}")
        row.append(self._label(time.strftime("%H:%M", time.localtime(c["at"])), "cc-mono", "This computer's time"))
        row.append(self._label(c["title"], "cc-title", c["company"]["name"], ellipsize=3, hexpand=True))
        if c["count"]:
            row.append(self._label(f"×{c['count']}", "cc-mono", f"Every {c['every'].removeprefix('hourly ')}: {c['count']} runs today"))
        if c["ghost_face"]["known"]:
            row.append(G.GhostAvatar(self.Gtk, c["ghost_face"]["id"], "idle", 20, still=True).widget)
        row.append(G.icon(self.Gtk, STATE_ICON.get(c["state"], "content-loading-symbolic"), 14, "ghost-ink3",
                          STATE_TIP.get(c["state"])))
        row.set_tooltip_text(self._ev_tip(c))
        return row

    def _week_strip(self, ups, now):
        """The 7 days from today, each with its own date: a bar of its jobs, the count over it,
        today in the accent. A click opens the calendar."""
        Gtk = self.Gtk
        start, _end, _ = S.cal_window("week", now)
        items = ups
        if self.week is not None:                       # the whole week's calendar, today's past runs too
            items, _cos = S.cal_items(self.week)
        items = [i for i in items if self._keep(i["company"]["slug"])]
        days = S.week_counts(items, start)
        today = W.day_key(now)
        b = Gtk.Button()
        b.add_css_class("ghost-row")
        box = self._box(spacing=6)
        box.append(self._label("This week", "cc-day"))
        bars = self._box(False, 10)
        top = max([1] + [d["jobs"] for d in days])
        for d in days:
            on = d["key"] == today
            col = self._box(spacing=3)
            col.set_valign(Gtk.Align.END)
            col.append(self._label(str(d["jobs"]), "cc-mono", xalign=0.5))
            bar = Gtk.Box()
            bar.add_css_class("cc-bar")
            if on:
                bar.add_css_class("today")
            bar.set_size_request(26, max(4, int(40 * d["jobs"] / top)))
            bar.set_halign(Gtk.Align.CENTER)
            col.append(bar)
            col.append(self._label(d["day"], "cc-day" + (" today" if on else ""), xalign=0.5))
            col.append(self._label(str(d["date"]), "cc-day" + (" today" if on else ""), xalign=0.5))
            bits = [f"{d['jobs']} job{'' if d['jobs'] == 1 else 's'}"]
            if d["runs"] != d["jobs"]:
                bits.append(f"{d['runs']} runs with the hourly ones")
            if d["failed"]:
                bits.append(f"{d['failed']} failed")
            if d["deadlines"]:
                bits.append(f"{d['deadlines']} deadline{'' if d['deadlines'] == 1 else 's'}")
            col.set_tooltip_text(time.strftime("%A %d %B", time.localtime(start + (days.index(d)) * 86400 + 3 * 3600))
                                 + ("  (today)" if on else "") + ": " + ", ".join(bits))
            bars.append(col)
        box.append(bars)
        b.set_child(box)
        b.set_tooltip_text("Each day's scheduled jobs this week (an hourly job counts once). Click for the calendar")
        b.connect("clicked", lambda *_: self.w.show_page("calendar"))
        return b

    def _done_card(self, d, now):
        Gtk = self.Gtk
        card = self.w._card("small inner", spacing=6)
        top = self._box(False, 10)
        top.append(G.icon(Gtk, DONE_ICON.get(d["kind"], "object-select-symbolic"), 16,
                          "ghost-section-icon " + ("accent" if d["kind"] in ("merged", "digest") else "info"),
                          d["word"].capitalize()))
        mid = self._box(spacing=1, hexpand=True)
        line = self._box(False, 8)
        line.append(self.chip(d["company"]))
        line.append(self._label(d["word"].capitalize(), "cc-meta"))
        if d["short_id"]:
            line.append(self._label(d["short_id"], "cc-mono"))
        if d["at"]:
            line.append(self._label(_ago(d["at"], now), "cc-mono", time.strftime("%Y-%m-%d %H:%M", time.localtime(d["at"]))))
        mid.append(line)
        title = self._label(d["title"], "cc-title", "Open it" + (" and mark it read" if d["seq"] else ""), ellipsize=3)
        click = Gtk.GestureClick()
        click.connect("released", lambda *_: self.open_done(d))
        title.add_controller(click)
        title.set_cursor_from_name("pointer")
        mid.append(title)
        top.append(mid)
        rating = self.rated.get(d["session_id"]) or d["rating"]
        owner = d["company"]["role"] == "owner"      # feedback is an owner's; a member or viewer reads
        for r, glyph, tip in () if not owner else (("up", "👍", "Good: more like this"),
                              ("down", "👎", "Not good: when it keeps happening, VECTOR proposes a change and asks you")):
            b = self._glyph_btn(glyph, rating == r, tip, lambda r=r: self._rate(d, r, None))
            top.append(b)
        if owner:
            top.append(self._glyph_btn("💬", self.comment_open == d["session_id"],
                                       "Say why, in a few words (\"too long\", \"don't file these\", \"good catch\")",
                                       lambda: self._toggle_comment(d)))
        card.append(top)
        if self.comment_open == d["session_id"]:
            row = self._box(False, 6)
            row.add_css_class("ghost-composer")
            e = Gtk.Entry(placeholder_text="Too long, don't file these, good catch…", hexpand=True)
            e.set_max_length(500)
            e.set_tooltip_text("At most 500 characters. Only the company's owners read it")
            e.connect("activate", lambda en: self._rate(d, rating, en.get_text()))
            row.append(e)
            row.append(self.w._pill("Send", "primary small", "Send the comment with your rating",
                                    lambda: self._rate(d, rating, e.get_text())))
            card.append(row)
        said = self.said.get(("done", d["session_id"]))
        if said:
            card.append(self._label(said[0], "cc-meta " + ("ghost-accent-text" if said[1] else "ghost-red-text"), wrap=True))
        return card

    def _glyph_btn(self, glyph, on, tip, fn):
        Gtk = self.Gtk
        b = Gtk.Button(label=glyph)
        for c in ("ghost-pill", "icon", "plain", "cc-glyph"):
            b.add_css_class(c)
        if on:
            b.add_css_class("checked")
        b.set_tooltip_text(tip)
        b.update_property([Gtk.AccessibleProperty.LABEL], [tip.split(":")[0]])
        b.set_valign(Gtk.Align.START)
        b.connect("clicked", lambda *_: fn())
        return b

    def _toggle_comment(self, d):
        self.comment_open = None if self.comment_open == d["session_id"] else d["session_id"]
        self._fill_command()

    def _rate(self, d, rating, comment):
        comment = (comment or "").strip() or None
        if rating is None and not comment:
            return
        kind, ref = ("schedule", d["schedule_id"]) if d["schedule_id"] and d["kind"] in ("digest", "finding") else \
            ("session", d["short_id"] or d["session_id"])
        company = d["company"]["slug"]
        self.rated[d["session_id"]] = rating

        def go():
            try:
                out = self.w.src.feedback(company, kind, ref, rating, comment)
                said = ("Kept. It changes nothing by itself; when it repeats, VECTOR proposes a change and asks you."
                        if out.get("status") != "duplicate" else "You'd said that already.", True)
            except S.ShiftError as e:
                said = (str(e), False)
            self.said[("done", d["session_id"])] = said
            if comment:
                self.comment_open = None
            self.GLib.idle_add(self._fill_command)
        threading.Thread(target=go, daemon=True).start()

    def open_done(self, d):
        if d["seq"]:
            company, sid, seq = d["company"]["slug"], d["session_id"], d["seq"]
            threading.Thread(target=lambda: _quietly(self.w.src.seen, company, sid, seq), daemon=True).start()
        self.open(S.route(d["company"]["slug"], d["session_id"]))

    def open(self, route):
        if route:
            self.w.show_page("shift")
            try:
                self.w.open_route(route)
            except S.ShiftError as e:
                self.w.said = (str(e), False)
                self.w._said()

    # ------------------------------------------------------------------ the direction bar
    def _fill_direction(self):
        Gtk = self.Gtk
        box = self.direction
        _clear(box)
        companies = (self.view or {}).get("companies") or []
        owners = [c for c in companies if c["role"] == "owner"]
        to = next((c for c in owners if c["slug"] == self.dir_company), None)
        pick = Gtk.Button()
        pick.add_css_class("ghost-pill")
        pick.add_css_class("small")
        inner = self._box(False, 6)
        inner.append(G.icon(Gtk, "microphone-sensitivity-high-symbolic", 14))
        inner.append(self.chip(to, "Who it's for: click to pick another company") if to else
                     Gtk.Label(label="Which company?"))
        pick.set_child(inner)
        pick.set_tooltip_text("Which company's VECTOR this goes to. Click to switch between the companies you own")
        pick.connect("clicked", lambda *_: self._next_company(owners))
        box.append(pick)
        self.dir_entry = Gtk.Entry(placeholder_text="Tell VECTOR: do X, pause the research job, tell GS-12 to skip the docs…",
                                   hexpand=True)
        self.dir_entry.add_css_class("ghost-field")
        self.dir_entry.set_tooltip_text("Your words go to VECTOR through the company's lead, the same as your BRODEC "
                                        "chat: read twice, the same rules; what starts is the tick's decision")
        self.dir_entry.connect("activate", lambda *_: self._direct())
        box.append(self.dir_entry)
        said = self.said.get(("direction",))
        if said:
            box.append(self._label(said[0], "cc-meta " + ("ghost-accent-text" if said[1] else "ghost-red-text"),
                                   ellipsize=3, max_width_chars=48))
        send = Gtk.Button()
        send.set_child(G.icon(Gtk, "go-up-symbolic", 15))
        send.add_css_class("ghost-send")
        send.set_tooltip_text("Send to VECTOR (Enter)")
        send.update_property([Gtk.AccessibleProperty.LABEL], ["Send to VECTOR"])
        send.connect("clicked", lambda *_: self._direct())
        box.append(send)

    def _next_company(self, owners):
        if not owners:
            return
        slugs = [c["slug"] for c in owners]
        i = slugs.index(self.dir_company) + 1 if self.dir_company in slugs else 0
        self.dir_company = slugs[i % len(slugs)]
        self._fill_direction()

    def _direct(self):
        text = self.dir_entry.get_text().strip()
        if not text:
            return
        if not self.dir_company:
            self.said[("direction",)] = ("Pick the company first (the pill on the left): your words go to one company only.",
                                         False)
            return self._fill_direction()
        company = self.dir_company

        def go():
            try:
                out = self.w.src.direct(company, text)
                said = (f"Sent to VECTOR for {W.chip(self.view['by_slug'], company)['name']}"
                        + (" (already sent)." if out.get("status") == "duplicate" else ". He answers in your chat."), True)
            except S.ShiftError as e:
                said = (str(e), False)
            self.said[("direction",)] = said
            self.GLib.idle_add(self._fill_direction)
        threading.Thread(target=go, daemon=True).start()

    # ------------------------------------------------------------------ the calendar
    def _cal_range(self):
        now = self.w.clock()
        if self.cal_view == "day":
            now += self.cal_offset * 86400
        elif self.cal_view == "week":
            now += self.cal_offset * 7 * 86400
        else:
            lt = time.localtime(now)
            now = time.mktime((lt.tm_year, lt.tm_mon + self.cal_offset, 15, 12, 0, 0, 0, 0, -1))
        return S.cal_window(self.cal_view, now)[:2]

    def set_cal(self, view=None, step=None):
        if view:
            self.cal_view, self.cal_offset = view, 0
        if step is not None:
            self.cal_offset = 0 if step == 0 else self.cal_offset + step
        start, end = self._cal_range()

        def go():
            try:
                cal = self.w.src.calendar(start, end)
            except S.ShiftError as e:
                cal = {"items": [], "companies": (self.doc or {}).get("companies") or [], "error": str(e)}
            self.cal = cal
            self.GLib.idle_add(self._fill_calendar)
        threading.Thread(target=go, daemon=True).start()

    def _fill_calendar(self):
        Gtk = self.Gtk
        seg = self._box(False, 4)
        seg.add_css_class("ghost-seg")
        seg.set_valign(Gtk.Align.START)
        for v, tip in (("day", "Today, hour by hour"), ("week", "The 7 days from today"), ("month", "This month, by day")):
            seg.append(self._seg_btn(v.capitalize(), self.cal_view == v, tip, lambda v=v: self.set_cal(view=v)))
        nav = self._box(False, 4)
        nav.set_valign(Gtk.Align.START)
        nav.append(self.w._pill("", "plain", "Back", lambda: self.set_cal(step=-1), icon="go-previous-symbolic"))
        nav.append(self.w._pill("Today", "small quiet", "Back to now", lambda: self.set_cal(step=0)))
        nav.append(self.w._pill("", "plain", "On", lambda: self.set_cal(step=1), icon="go-next-symbolic"))
        extra = self._box(False, 8)
        extra.append(nav)
        extra.append(seg)
        start, end = self._cal_range()
        items, _cos = S.cal_items(self.cal or {})
        items = [i for i in items if self._keep(i["company"]["slug"])]
        if self.cal_view == "month":
            sub = time.strftime("%B %Y", time.localtime(start + 15 * 86400))
        elif self.cal_view == "day":
            sub = time.strftime("%A %d %B", time.localtime(start))
        else:
            sub = f"{time.strftime('%a %d %b', time.localtime(start))} to {time.strftime('%a %d %b', time.localtime(end - 1))}"
        runs = sum((i["count"] or 1) for i in items if i["kind"] != "deadline")
        self._head(self.cal_head, "Calendar", "Every company's scheduled jobs, the runs that happened and the deadlines",
                   f"{sub} · {runs} runs · {sum(1 for i in items if i['kind'] == 'deadline')} deadlines", extra)
        _clear(self.cal_body)
        if (self.cal or {}).get("error"):
            self.cal_body.append(self._label(self.cal["error"], "cc-meta", wrap=True))
        if self.cal_view == "week":
            self.cal_body.append(self._week(items, start))
        elif self.cal_view == "day":
            self.cal_body.append(self._scroll(self._day(items, start), vexpand=True))
        else:
            self.cal_body.append(self._scroll(self._month(items, start), vexpand=True))

    def _ev_tip(self, c):
        when = time.strftime("%a %d %b %H:%M", time.localtime(c["at"])) if c["at"] else ""
        lines = [f"{event_title(c)} · {c['company']['name']}", f"{when} · {STATE_TIP.get(c['state'], c['word'])}"]
        if c["count"]:
            lines.append(f"Every {c['every'].removeprefix('hourly ')}: {c['count']} runs this day")
        if c["reads"]:
            lines.append(f"Reads {c['reads']} · {c['writes']}")
        if c["tier"]:
            lines.append(W.TIER_HINTS.get(c["tier"], ""))
        if c["ghost"]:
            lines.append(f"Worn by {c['ghost']}" + (f" ({c['role'].replace('_', ' ')})" if c["role"] else ""))
        return "\n".join(x for x in lines if x)

    def _event(self, c, now, compact=False):
        Gtk = self.Gtk
        b = Gtk.Button()
        b.add_css_class("ghost-row")
        b.set_has_frame(False)
        row = self._box(False, 6)
        row.add_css_class("cc-ev")
        row.add_css_class(f"cc-edge{c['company']['color'] % 8}")
        row.add_css_class(c["state"])
        if c["at"] and c["at"] < now and c["kind"] != "deadline":
            row.add_css_class("past")
        col = self._box(spacing=0, hexpand=True)
        top = self._box(False, 4)
        top.append(self._label(time.strftime("%H:%M", time.localtime(c["at"])) if c["at"] else "", "cc-mono"))
        if c["count"]:
            top.append(self._label(f"×{c['count']}", "cc-mono"))
        top.append(Gtk.Box(hexpand=True))
        top.append(G.icon(Gtk, STATE_ICON.get(c["state"], "content-loading-symbolic"), 12,
                          "ghost-red-text" if c["state"] in ("failed", "missed") else
                          "ghost-amber-text" if c["state"] == "due" else "ghost-ink3"))
        col.append(top)
        col.append(self._label(event_title(c), "cc-title" if not compact else "cc-meta", ellipsize=3, max_width_chars=18))
        row.append(col)
        b.set_child(row)
        b.set_tooltip_text(self._ev_tip(c) + ("\nClick to open it" if not ticket_link(c) else
                                              f"\nClick to open {c['ref']} in the company's tracker"))
        b.connect("clicked", lambda *_: self.open_item(c))
        return b

    def open_item(self, c):
        """A calendar item's click: a ticket's due date opens the ticket in the browser; anything
        else (a day's folded due dates, an item with no address) opens its session."""
        url = ticket_link(c)
        if url:
            D.spawn(["xdg-open", url])
        else:
            self.open(c["open"])

    def _week(self, items, start):
        Gtk = self.Gtk
        now = self.w.clock()
        days = S.by_day(items)
        grid = self._box(False, 8, vexpand=True, homogeneous=True)
        for key, t in S.cal_days(start, 7):
            col = self._box(spacing=6)
            col.add_css_class("cc-cell")
            today = key == W.day_key(now)
            if today:
                col.add_css_class("today")
            col.append(self._label(time.strftime("%a %d", time.localtime(t)), "cc-day" + (" today" if today else ""),
                                   time.strftime("%A %d %B", time.localtime(t))))
            inner = self._box(spacing=4)
            for c in days.get(key, []):
                inner.append(self._event(c, now))
            if not days.get(key):
                inner.append(self._label("Nothing", "cc-meta"))
            col.append(self._scroll(inner, vexpand=True))
            grid.append(col)
        return grid

    def _day(self, items, start):
        now = self.w.clock()
        box = self._box(spacing=6)
        todays = S.by_day(items).get(W.day_key(start), [])
        if not todays:
            box.append(self._label("Nothing scheduled this day.", "cc-meta"))
        for c in todays:
            row = self._box(False, 12)
            ev = self._event(c, now)
            ev.set_hexpand(True)
            row.append(ev)
            chip = self.chip(c["company"])
            chip.set_size_request(110, -1)
            row.append(chip)
            facts = " · ".join(x for x in (c["reads"] and f"reads {c['reads']}", c["writes"],
                                           W.tier_words(c["tier"]) if c["tier"] else "", c["ghost"]) if x)
            lab = self._label(facts, "cc-meta", self._ev_tip(c), ellipsize=3)
            lab.set_size_request(520, -1)
            row.append(lab)
            box.append(row)
        return box

    def _month(self, items, start):
        Gtk = self.Gtk
        now = self.w.clock()
        days = S.by_day(items)
        month = time.localtime(start + 15 * 86400).tm_mon
        outer = self._box(spacing=6)
        names = self._box(False, 6, homogeneous=True)
        for name in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"):
            names.append(self._label(name, "cc-day", xalign=0.5))
        outer.append(names)
        grid = Gtk.Grid(column_spacing=6, row_spacing=6, column_homogeneous=True, row_homogeneous=True, vexpand=True)
        outer.append(grid)
        for n, (key, t) in enumerate(S.cal_days(start, 42)):
            lt = time.localtime(t)
            cell = self._box(spacing=2)
            cell.add_css_class("cc-cell")
            if lt.tm_mon != month:
                cell.add_css_class("other")
            today = key == W.day_key(now)
            if today:
                cell.add_css_class("today")
            todays = days.get(key, [])
            head = self._box(False, 4)
            head.append(self._label(str(lt.tm_mday), "cc-day" + (" today" if today else "")))
            head.append(Gtk.Box(hexpand=True))
            failed = sum(1 for c in todays if c["state"] in ("failed", "missed"))
            if failed:
                head.append(G.icon(Gtk, "dialog-warning-symbolic", 12, "ghost-red-text", f"{failed} failed"))
            runs = sum((c["count"] or 1) for c in todays if c["kind"] != "deadline")
            if runs:
                head.append(self._label(str(runs), "cc-mono", f"{runs} runs"))
            cell.append(head)
            for c in [c for c in todays if not c["count"]][:3]:
                line = self._box(False, 4)
                line.append(self._label("●", f"cc-dot{c['company']['color'] % 8}"))
                line.append(self._label(event_title(c), "cc-meta", ellipsize=3, max_width_chars=14))
                if ticket_link(c):       # a ticket's due date opens its ticket, as in the day and week
                    b = Gtk.Button()
                    b.add_css_class("ghost-row")
                    b.set_has_frame(False)
                    b.set_child(line)
                    b.set_tooltip_text(self._ev_tip(c) + f"\nClick to open {c['ref']} in the company's tracker")
                    b.connect("clicked", lambda *_, c=c: self.open_item(c))
                    cell.append(b)
                else:
                    line.set_tooltip_text(self._ev_tip(c))
                    cell.append(line)
            rest = len([c for c in todays if not c["count"]]) - 3
            if rest > 0:
                cell.append(self._label(f"+{rest} more", "cc-mono"))
            cell.set_tooltip_text(time.strftime("%A %d %B", lt) + f": {runs} runs" + ("" if not todays else
                                  "\n" + "\n".join(f"{time.strftime('%H:%M', time.localtime(c['at']))} {event_title(c)} · "
                                                   f"{c['company']['name']}" for c in todays[:12])))
            grid.attach(cell, n % 7, n // 7, 1, 1)
        return outer

    # ------------------------------------------------------------------ the crew
    def _fill_crew(self):
        Gtk = self.Gtk
        doc = self.crew_doc or {}
        cos = W.companies_of(doc) or (self.view or {}).get("by_slug") or {}
        rows = [W.crew_view(m, cos) for m in doc.get("crew") or [] if isinstance(m, dict)]
        rows = [r for r in rows if self._keep(r["company"]["slug"])]
        self._head(self.crew_head, "Crew", "Who works each company's shift",
                   f"{len(rows)} ghosts · {sum(1 for r in rows if r['now'])} at work now")
        _clear(self.crew_body)
        if not doc:
            self.crew_body.append(self._label("The store has no crew view yet.", "cc-meta"))
        for slug, c in cos.items():
            if not self._keep(slug):
                continue
            mine = [r for r in rows if r["company"]["slug"] == slug]
            head = self._box(False, 8)
            head.append(self.chip(c))
            head.append(self._label(f"{len(mine)} ghost{'' if len(mine) == 1 else 's'}", "cc-meta"))
            self.crew_body.append(head)
            flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, column_spacing=10, row_spacing=10,
                               max_children_per_line=4, min_children_per_line=2, homogeneous=True)
            for r in mine:
                flow.append(self._crew_card(r))
            self.crew_body.append(flow)

    def _crew_card(self, r):
        Gtk = self.Gtk
        card = self._box(spacing=8)
        card.add_css_class("cc-crew")
        top = self._box(False, 10)
        top.append(self.w._face(r["face"]["id"] if r["face"]["known"] else None, "working" if r["now"] else "idle", 48))
        names = self._box(spacing=2, hexpand=True)
        names.append(self._label(r["ghost"], "cc-title", "The ghost's callsign, from the public roster"))
        roles = self._box(False, 4)
        for word in r["roles"] or ["Ghost"]:
            roles.append(self.w._chip(word, "", "Its role on this company's shift"))
        names.append(roles)
        top.append(names)
        if r["now"]:
            top.append(self.w._chip("at work", "ok", f"On {r['now']} session{'' if r['now'] == 1 else 's'} right now"))
        card.append(top)
        stats = self._box(False, 12)
        stats.append(self._label(r["rate_words"], "cc-big", r["basis"] or "Not enough work yet to say how often it lands"))
        sub = self._box(spacing=1)
        sub.append(self._label("lands", "cc-meta", r["basis"] or ""))
        sub.append(self._label(W.week_words(r["week"]), "cc-meta", "This week's work", wrap=True))
        stats.append(sub)
        card.append(stats)
        if r["schedules"]:
            jobs = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, column_spacing=4, row_spacing=4, max_children_per_line=3)
            for j in r["schedules"][:6]:
                jobs.append(self.w._chip(j, "mono", "A scheduled job it owns"))
            card.append(jobs)
        card.append(self.w._chip(r["tier"], "info", W.TIER_HINTS.get(r["tier_key"], "")))
        return card


def _clear(box):
    child = box.get_first_child()
    while child is not None:
        nxt = child.get_next_sibling()
        box.remove(child)
        child = nxt


def _quietly(fn, *a):
    try:
        fn(*a)
    except Exception:
        pass
