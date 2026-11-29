"""SHIFT: the shift pinned to the desktop. What your company's ghosts are doing, from the
session store, grouped by who moves next (docs/shift.md, "On the desktop").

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

LANE_COLOR = {"needs_you": "amber", "working": "phosphor", "waiting": "static", "finished": "cyan"}
LANE_GLYPH = {"needs_you": "●", "working": "◌", "waiting": "○", "finished": "✓"}
ACCT_COLOR = {"available": "phosphor", "resting": "amber"}


def _demo_path():
    p = os.path.normpath(os.path.join(_HERE, "..", "..", "homelab", "tests", "fixtures", "shift", "example-co.json"))
    return p if os.path.exists(p) else None


class ShiftPanel(K.KitPanel):
    name, title = "shift", "SHIFT"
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

    def draw(self, cr, w, h):
        cls = self.size_class(w, h)
        s = self.snap()
        c = (s or {}).get("counts") or {}
        right = None
        if s and not s.get("error") and cls != "compact":
            right = (f"{c['needs_you']} NEED{'S' if c['needs_you'] == 1 else ''} YOU" if c.get("needs_you") else
                     f"{c['working']} WORKING" if c.get("working") else "QUIET")
        top = D.frame(cr, w, h, self.title, right,
                      "amber" if s and (s.get("counts") or {}).get("needs_you") else "phosphor")
        self.region(0, 0, w, 34, "The shift: what your company's ghosts are doing, read from the session store every "
                    "30 seconds while this is on screen. Click to read it now; a row opens its session.", self.refresh)
        if SD is None or SD.S is None:
            self.empty(cr, w, h, top, "NEEDS BROMIGOS-LAB", "The shift's reader comes with bromigos-lab.")
            return
        if s is None:
            self.empty(cr, w, h, top, "READING…", "Asking the session store.", color="static")
            return
        if s.get("setup"):
            self.empty(cr, w, h, top, "NO SESSION STORE", "Set your session store's address in Settings › Lab › Shift.",
                       button=("Settings", "Settings › Lab › Shift", SD.open_settings))
            return
        if s.get("error") and not s.get("rows"):
            self.empty(cr, w, h, top, "CAN'T READ THE SHIFT", s["error"],
                       button=("Try again", "Read the session store again now", self.refresh))
            return
        x0, x1 = 16, w - 16
        y = top
        if cls == "compact":
            c = s.get("counts") or {}
            D.text(cr, x0, y, s.get("headline") or "Nothing needs you", 13, "amber" if c.get("needs_you") else "soft",
                   "semibold", width=x1 - x0)
            self.region(x0, y, x1 - x0, 20, f"{s.get('tenant')}: {s.get('headline')}. Click to open the shift",
                        lambda: SD.open_route(None))
            y += 24
        rows = [r for r in s.get("rows") or [] if self.conf.get("finished", False) or r["lane"] != "finished"]
        limit = int(self.conf.get("rows", 8) or 8)
        row_h = 34
        room = max(1, int((h - 30 - y) // row_h)) if cls != "compact" else max(1, int((h - 12 - y) // 18))
        for r in rows[:min(limit, room)]:
            if cls == "compact":
                D.text(cr, x0, y, f"{LANE_GLYPH[r['lane']]} {r['title']}", 11, LANE_COLOR[r["lane"]], "regular",
                       width=x1 - x0)
                self.region(x0, y, x1 - x0, 18, self._tip(r), lambda r=r: SD.open_route(r["route"]))
                y += 18
                continue
            D.text(cr, x0, y, LANE_GLYPH[r["lane"]], 12, LANE_COLOR[r["lane"]], "semibold")
            label = (r["ghost"] + "  " if r["ghost"] else "") + r["title"]
            D.text(cr, x0 + 18, y, label, 12, "soft" if r["lane"] != "finished" else "static", "medium",
                   width=x1 - x0 - 70)
            D.text(cr, x1, y, ("• " if r["unread"] else "") + r["when"], 10, "cyan" if r["unread"] else "static",
                   "regular", align="right")
            D.text(cr, x0 + 18, y + 16, f"{r['short']} · {r['phrase']}", 10,
                   "amber" if r["lane"] == "needs_you" else "static", "regular", width=x1 - x0 - 18)
            self.region(x0, y - 2, x1 - x0, row_h - 2, self._tip(r), lambda r=r: SD.open_route(r["route"]))
            y += row_h
        if not rows:
            D.text(cr, x0, y, "Nothing on this shift yet.", 11, "static", "regular")
            self.region(x0, y, x1 - x0, 18, "Sessions appear here as the store records them")
            y += 20
        if cls != "compact":
            accts = s.get("usage") or []
            if accts:
                y += 4
                D.rule(cr, x0, y, x1, "dim", 0.3)
                y += 6
                cx = x0
                for a in accts:
                    lab = f"{a['label']} {a['words']}"[:44]
                    cw = D.layout(cr, lab.upper(), 9, "semibold", 0.1).get_pixel_size()[0] + 10
                    if cx > x0 and cx + cw > x1:
                        cx, y = x0, y + 19
                    if y + 15 > h - 22 or cx + cw > x1:
                        break
                    self.chip(cr, cx, y, lab, ACCT_COLOR.get(a["state"], "static"),
                              tip=f"{a['label']}: {a['words']}. From the fleet report; an unknown window says how "
                                  "old the report is, never a made-up number")
                    cx += cw + 5
                y += 19
            if y + 16 <= h:
                age = f"{s.get('tenant')} · read {SD.age_words(s)}" + (" · stale" if s.get("stale") else "")
                D.text(cr, x0, y + 2, age, 10, "static", "regular", width=x1 - x0)
                self.region(x0, y, x1 - x0, 16, f"The company on shift and when the store was last read"
                            + (f". {s['error']}" if s.get("error") else ""), self.refresh)

    @staticmethod
    def _tip(r):
        return (f"{r['short']} {r['title']}: {r['phrase']}" + (f" · next: {r['next']}" if r["next"] else "")
                + (" · unread" if r["unread"] else "") + ". Click to open it in the shift window.")


PANEL = ShiftPanel
LAYOUT = {"visible": False}
