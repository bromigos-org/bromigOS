"""Shift: the shift pinned to the desktop. What your company's ghosts are doing, from the
session store, grouped by who moves next (docs/shift.md, "On the desktop").

It wears the Ghost UI (desktop/lib/bromigos_ghostui; docs/DRIFTGLASS.md, "Shape and type"),
like the shift window it opens: a rounded card in the theme's Ghost UI colours, each row a
ghost's round face with its state's ring and dot, a plain title, one line of state and the
time, in Geist. At its compact size it collapses to one line: the faces, then who moves next.

It reads the snapshot the bar keeps (bromigos_shiftdesk.snapshot), every 30 seconds while
the panel is on screen, so the bar, Peek and this panel always agree. Each row opens its
session in the shift window, at the same route every entry point uses. Read-only.

No store set up: the panel says so and offers Settings › Lab › Shift. Account windows show
available, resting with the reset time, or unknown with the report's age; never a made-up
percentage. Demo pictures read the example-co fixture, never the store.
"""
import os
import sys
import time

sys.path.append(os.path.dirname(os.path.realpath(__file__)))   # after the standard library
import _kit as K  # noqa: E402

import draw as D  # noqa: E402

_HERE = os.path.dirname(os.path.realpath(__file__))
for _p in (os.path.join(_HERE, "..", "..", "desktop", "lib"), "/usr/lib/bromigos/lib"):
    _p = os.path.normpath(_p)
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.append(_p)
try:
    import bromigos_shiftdesk as SD
except Exception:                                          # noqa: BLE001 - the panel says so
    SD = None
try:
    import bromigos_ghostui as G
except Exception:                                          # noqa: BLE001 - faces are a nicety
    G = None

import math  # noqa: E402

import gi  # noqa: E402

gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Pango, PangoCairo  # noqa: E402

SANS = "Geist"
LANE_TONE = {"needs_you": "amber", "working": "accent", "waiting": "ink3", "finished": "done"}

S_LANE = {"needs_you": "Needs you", "working": "Working", "waiting": "Waiting", "finished": "Finished"}


def _demo_path():
    p = os.path.normpath(os.path.join(_HERE, "..", "..", "homelab", "tests", "fixtures", "shift", "example-co.json"))
    return p if os.path.exists(p) else None


class ShiftPanel(K.KitPanel):
    name, title = "shift", "Shift"
    description = "The shift: what your company's ghosts are doing, by who moves next. Click a row to open it"
    category, reads = "notes", "the session store, through the bar's snapshot, every 30 seconds while shown"
    width, height = 420, 300
    interval = 5.0
    fit = "content"
    sizes = {
        "compact": ((220, 110), (380, 190), (280, 140)),
        "standard": ((340, 220), (620, 420), (420, 300)),
        "tall": ((300, 440), (560, 960), (400, 600)),
    }
    default_size = "standard"
    settings = [{"key": "rows", "label": "Sessions shown", "kind": "number", "default": 8,
                 "hint": "How many sessions the panel lists, needs you first"},
                {"key": "finished", "label": "Show finished work", "kind": "bool", "default": False,
                 "hint": "Also list finished sessions under the rest"}]

    def __init__(self, cfg=None, wake=None):
        super().__init__(cfg, wake)
        self.poll = None
        self.demo = None
        if SD is None:
            return
        if K.demo():
            path = _demo_path()
            self.demo = SD.fetch(demo=path) if path and SD.S is not None else None
        else:
            self.poll = self.poller(lambda: SD.snapshot(max_age=25), every=30, name="shift")

    def available(self):
        return SD is not None

    def snap(self):
        if self.demo is not None:
            return self.demo
        return self.poll.data if self.poll else None

    def refresh(self):
        if self.poll:
            self.poll.kick()

    # ---- the Ghost UI on cairo: its colours from the theme in force, Geist, round faces
    def tok(self):
        import bromigos_theme as T
        if G is None:
            return {}
        return G.tokens(T.colors())

    def _rgba(self, t, name, a=1.0):
        if name.startswith("#"):
            v = name
        else:
            v = t.get(name) or "#7e927e"
        if v.startswith("rgba("):
            r, g, b, al = (float(x) for x in v[5:-1].split(","))
            return r / 255, g / 255, b / 255, al * a
        return (*(int(v.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)), a)

    def _text(self, cr, t, x, y, s, size, color="ink", weight="regular", width=None, align="left", mono=False):
        lay = PangoCairo.create_layout(cr)
        fd = Pango.FontDescription.from_string(f"{'Geist Mono' if mono else SANS} {size}px")
        fd.set_absolute_size(size * Pango.SCALE)
        fd.set_weight({"regular": Pango.Weight.NORMAL, "medium": Pango.Weight.MEDIUM,
                       "semibold": Pango.Weight.SEMIBOLD, "bold": Pango.Weight.BOLD}[weight])
        lay.set_font_description(fd)
        lay.set_text(s, -1)
        if width:
            lay.set_width(int(width * Pango.SCALE))
            lay.set_ellipsize(Pango.EllipsizeMode.END)
        tw, th = lay.get_pixel_size()
        if align == "right":
            x -= tw
        cr.set_source_rgba(*self._rgba(t, color))
        cr.move_to(x, y)
        PangoCairo.show_layout(cr, lay)
        return tw, th

    def _round(self, cr, x, y, w, h, r):
        cr.new_sub_path()
        cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
        cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
        cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
        cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
        cr.close_path()

    def _face(self, cr, t, ghost, lane, cx, cy, size):
        """A ghost's round face (bromigos_ghostui's face set), its ring in the lane's tone and
        a corner dot: the panel's GhostAvatar, drawn still (EMBER: no motion on the desktop)."""
        r = size / 2
        cr.save()
        cr.arc(cx, cy, r, 0, 2 * math.pi)
        cr.set_source_rgba(*self._rgba(t, "stage"))
        cr.fill_preserve()
        cr.clip()
        path = G.face_path(ghost, size * 2) if G and ghost else None
        pic = K.picture(path, (size * 2, size * 2)) if path else None
        if pic is not None:
            cr.translate(cx - r, cy - r)
            cr.scale(size / pic.get_width(), size / pic.get_height())
            cr.set_source_surface(pic, 0, 0)
            cr.paint()
        elif ghost:                                # a cast ghost with no portrait yet: its job's monogram
            f = G.known(ghost) if G else {"known": False}
            mark = G.monogram(f) if f.get("known") else "◇"
            cr.restore()
            cr.save()
            px = round(size * (0.45 if len(mark) == 1 else 0.36))
            self._text(cr, t, cx - px * 0.3 * len(mark), cy - size * 0.3, mark, px, "accent" if f.get("known") else "ink2")
        else:                                      # your own session: a person
            cr.set_source_rgba(*self._rgba(t, "ink2"))
            cr.arc(cx, cy - size * 0.1, size * 0.14, 0, 2 * math.pi)
            cr.fill()
            cr.arc(cx, cy + size * 0.32, size * 0.26, math.pi, 2 * math.pi)
            cr.fill()
        cr.restore()
        if lane == "waiting":
            cr.arc(cx, cy, r, 0, 2 * math.pi)
            cr.set_source_rgba(*self._rgba(t, "canvas", 0.38))
            cr.fill()
        tone = LANE_TONE.get(lane, "ink3")
        ring = {"accent": ("accent", 0.55), "done": ("done", 0.6), "amber": ("amber", 1.0)}.get(tone, ("ink3", 1.0))
        cr.set_line_width(2 if size >= 24 else 1.5)
        cr.arc(cx, cy, r - 1, 0, 2 * math.pi)
        cr.set_source_rgba(*self._rgba(t, ring[0], ring[1]))
        cr.stroke()
        if size >= 24:
            d = max(8, round(size * 0.3))
            dx, dy = cx + r * 0.72, cy + r * 0.72
            cr.arc(dx, dy, d / 2 + 2, 0, 2 * math.pi)
            cr.set_source_rgba(*self._rgba(t, "s1"))
            cr.fill()
            cr.arc(dx, dy, d / 2, 0, 2 * math.pi)
            if tone == "accent":                   # working: a dotted ring, the shape and not only the colour
                cr.set_source_rgba(*self._rgba(t, "accentText"))
                cr.set_line_width(1.6)
                cr.set_dash([1.6, 1.6])
                cr.stroke()
                cr.set_dash([])
            else:
                cr.set_source_rgba(*self._rgba(t, {"amber": "amber", "done": "done"}.get(tone, "ink3")))
                cr.fill()

    def _pill(self, cr, t, x, y, label, tip, action):
        lay_w = self._measure(cr, label, 12.5, "semibold")
        bw, bh = lay_w + 24, 28
        self._round(cr, x, y, bw, bh, bh / 2)
        cr.set_source_rgba(*self._rgba(t, "s3"))
        cr.fill()
        self._text(cr, t, x + 12, y + 6, label, 12.5, "ink", "semibold")
        self.region(x, y, bw, bh, tip, action)
        return bw

    def _measure(self, cr, s, size, weight):
        lay = PangoCairo.create_layout(cr)
        fd = Pango.FontDescription.from_string(f"{SANS} {size}px")
        fd.set_absolute_size(size * Pango.SCALE)
        fd.set_weight(Pango.Weight.SEMIBOLD if weight == "semibold" else Pango.Weight.NORMAL)
        lay.set_font_description(fd)
        lay.set_text(s, -1)
        return lay.get_pixel_size()[0]

    def _empty(self, cr, t, w, h, top, title, body, button=None, action=None):
        self._text(cr, t, 18, top, title, 14, "ink", "semibold", width=w - 36)
        y = top + 24
        if body:
            lay = PangoCairo.create_layout(cr)
            fd = Pango.FontDescription.from_string(f"{SANS} 12.5px")
            fd.set_absolute_size(12.5 * Pango.SCALE)
            lay.set_font_description(fd)
            lay.set_width(int((w - 36) * Pango.SCALE))
            lay.set_wrap(Pango.WrapMode.WORD)
            lay.set_text(body, -1)
            cr.set_source_rgba(*self._rgba(t, "ink2"))
            cr.move_to(18, y)
            PangoCairo.show_layout(cr, lay)
            y += lay.get_pixel_size()[1] + 10
        self.region(0, top, w, h - top, f"{title}. {body}", action)
        if button:
            self._pill(cr, t, 18, min(y, h - 40), *button)

    def draw(self, cr, w, h):
        cls = self.size_class(w, h)
        s = self.snap()
        t = self.tok()
        hc = K.high_contrast()
        c = (s or {}).get("counts") or {}
        # the card: s1, round, no frame (high contrast: opaque, with a solid edge)
        self._round(cr, 0.5, 0.5, w - 1, h - 1, 20 if cls != "compact" else 18)
        cr.set_source_rgba(*self._rgba(t, "s1", 1.0 if hc else 0.92))
        cr.fill_preserve()
        cr.set_line_width(2 if hc else 1)
        cr.set_source_rgba(*self._rgba(t, "ink3" if hc else "ring"))
        cr.stroke()
        x0, x1 = 16, w - 16
        if cls != "compact":
            self._text(cr, t, x0, 14, "Shift", 15, "ink", "semibold")
            if s and not s.get("error"):
                rx = x1
                for key, tone in (("unread", "info"), ("working", "accent"), ("needs_you", "amber")):
                    n = c.get(key)
                    if not n or (key == "unread" and not SD.prefs().get("unread", True)):
                        continue
                    tw, _ = self._text(cr, t, rx, 16, str(n), 12.5, "ink", "semibold", align="right")
                    cr.arc(rx - tw - 8, 24, 4, 0, 2 * math.pi)
                    cr.set_source_rgba(*self._rgba(t, tone))
                    cr.fill()
                    rx -= tw + 22
            top = 44
        else:
            top = 12
        self.region(0, 0, w, 40 if cls != "compact" else 0, (SD.sentence(s) if SD and s and not s.get("error") else
                    "The shift") + ". Read from the session store every 30 seconds while this is on screen. Click to "
                    "read it now; a row opens its session.", self.refresh)
        if SD is None or SD.S is None:
            self._empty(cr, t, w, h, top, "Needs bromigos-lab", "The shift's reader comes with bromigos-lab.")
            return
        if s is None:
            self._empty(cr, t, w, h, top, "Reading…", "Asking the session store.")
            return
        if s.get("setup"):
            self._empty(cr, t, w, h, top, "No session store yet", "Set its address in Settings › Lab › Shift.",
                        button=("Open Settings", "Settings › Lab › Shift", SD.open_settings))
            return
        if s.get("error") and not s.get("rows"):
            self._empty(cr, t, w, h, top, "Can't read the shift", s["error"],
                        button=("Try again", "Read the session store again now", self.refresh))
            return
        rows = [r for r in s.get("rows") or [] if self.conf.get("finished", False) or r["lane"] != "finished"]
        if cls == "compact":
            # one line: the faces of who moves next, then the sentence
            fx = x0 + 13
            for r in [r for r in rows if r["ghost"]][:4]:
                self._face(cr, t, r["ghost"], r["lane"], fx, h / 2, 26)
                fx += 20
            words = s.get("headline") or "Nothing needs you"
            self._text(cr, t, fx + 10, h / 2 - 9, words, 13, "amberText" if c.get("needs_you") else "ink", "semibold",
                       width=x1 - fx - 10)
            self.region(0, 0, w, h, f"{SD.sentence(s)}. Click to open the shift", lambda: SD.open_route(None))
            return
        limit = int(self.conf.get("rows", 8) or 8)
        row_h = 48
        room = max(1, int((h - 30 - top) // row_h))
        y = top
        for r in rows[:min(limit, room)]:
            self._face(cr, t, r["ghost"], r["lane"], x0 + 16, y + 18, 32)
            tx = x0 + 44
            when_w, _ = self._text(cr, t, x1, y + 4, r["when"], 12, "ink3", mono=True, align="right")
            cs_w = 0
            if r["ghost"]:
                cs_w, _ = self._text(cr, t, tx, y + 4, r["ghost"], 11.5, "ink2", "semibold")
                cs_w += 6
            self._text(cr, t, tx + cs_w, y + 3, r["title"], 13.5, "ink", "semibold", width=x1 - tx - cs_w - when_w - 10)
            tone = LANE_TONE.get(r["lane"], "ink3")
            self._text(cr, t, tx, y + 21, r["phrase"] or S_LANE.get(r["lane"], ""), 12.5,
                       {"amber": "amberText", "accent": "accentText", "done": "done"}.get(tone, "ink2"),
                       "semibold" if tone in ("amber", "accent") else "regular", width=x1 - tx - 16)
            if r["unread"]:
                cr.arc(x1 - 4, y + 29, 3.5, 0, 2 * math.pi)
                cr.set_source_rgba(*self._rgba(t, "info"))
                cr.fill()
            self.region(x0 - 6, y - 2, x1 - x0 + 12, row_h - 4, self._tip(r), lambda r=r: SD.open_route(r["route"]))
            y += row_h
        if not rows:
            self._text(cr, t, x0, y, "Nothing on this shift yet.", 13, "ink2")
            self.region(x0, y, x1 - x0, 18, "Sessions appear here as the store records them")
            y += 22
        if y + 18 <= h:
            accts = s.get("usage") or []
            line = " · ".join(f"{a['label']} {a['words']}" for a in accts)
            age = f"{s.get('tenant')} · read {SD.age_words(s)}" + (" · stale" if s.get("stale") else "")
            self._text(cr, t, x0, h - 24, line or age, 11.5, "ink3", width=x1 - x0)
            self.region(x0, h - 26, x1 - x0, 18, (f"Account windows from the fleet report; an unknown one says how old "
                        f"the report is. {age}" if line else "The company on shift and when the store was last read")
                        + (f". {s['error']}" if s.get("error") else ""), self.refresh)

    @staticmethod
    def _tip(r):
        return (f"{r['ghost'] or 'Your session'}: {r['title']}. {r['phrase']}" + (f" · next: {r['next']}" if r["next"] else "")
                + (" · unread" if r["unread"] else "") + ". Click to open it in the shift window.")


PANEL = ShiftPanel
LAYOUT = {"visible": False}
