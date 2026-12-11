"""Flow: every company's work in motion, pinned to the desktop (docs/shift.md, "Flow").

One line a company, its stations in the order work meets them (Queued, Picked up, Coding, Checks,
Review, Merge, Pin, Live), each with how many pieces of work are there and the face of the ghost
that got there last. The Checks station wears a ring for the GitHub Actions running now in that
company's repositories: jobs done of jobs. What stopped is counted beside the line. At the foot,
the runner sets with their running and waiting runs.

It draws bromigos_homelab.flowline's answer, the same the Lab board's Flow tab draws, read with
your own sign-in from the session store every minute while the panel is on screen: the Command
Center, the statistics and the live checks. Nothing here polls GitHub. A station opens its first
piece of work in the shift window. Read-only, and still (EMBER on the desktop: the Lab board's Flow
is where trains move). Demo pictures read the example-co fixture, never the store.
"""
import math
import os
import sys

sys.path.append(os.path.dirname(os.path.realpath(__file__)))   # after the standard library
import _kit as K  # noqa: E402
import shift as SP  # noqa: E402  (the Shift panel: its Ghost UI drawing on cairo)

try:
    from bromigos_homelab import flowline as FL
except Exception:                                          # noqa: BLE001 - the panel says so
    FL = None

HUES = ("#3fe0c5", "#b48cff", "#ff8fb1", "#7ab8ff", "#c6f06a", "#ffa05c", "#4fd1d9", "#e6d29a")   # the companies' hues, every surface's
SHORT = {"queued": "Queued", "picked": "Picked", "coding": "Coding", "checks": "Checks", "review": "Review", "merge": "Merge",
         "pin": "Pin", "live": "Live"}


class FlowPanel(SP.ShiftPanel):
    name, title = "flow", "Flow"
    description = "Every company's work moving down its line, from picked up to live, with the checks running now. Click a station to open its work"
    category, reads = "notes", "the session store's Command Center, statistics and live checks, every minute while shown"
    width, height = 480, 250
    interval = 10.0
    fit = "content"
    sizes = {
        "compact": ((300, 90), (560, 170), (420, 120)),
        "standard": ((400, 180), (760, 420), (480, 250)),
        "tall": ((400, 430), (760, 900), (480, 520)),
    }
    default_size = "standard"
    settings = [{"key": "runners", "label": "Show the runners", "kind": "bool", "default": True,
                 "hint": "The runner sets at the foot: runs going and waiting for a runner"}]

    def __init__(self, cfg=None, wake=None):
        K.KitPanel.__init__(self, cfg, wake)
        self.poll = None
        self.demo = None
        if FL is None or SP.SD is None or SP.SD.S is None:
            return
        if K.demo():
            path = SP._demo_path()
            self.demo = self._read(path) if path else None
        else:
            self.poll = self.poller(self._read, every=60, name="flow")

    def available(self):
        return FL is not None and SP.SD is not None

    @staticmethod
    def _read(demo=None):
        S = SP.SD.S
        try:
            return {"line": FL.read(S.source(demo=demo)), "error": None}
        except S.NotSetUp:
            return {"line": None, "error": None, "setup": True}
        except S.ShiftError as e:
            return {"line": None, "error": str(e)}
        except Exception as e:                             # noqa: BLE001 - a store that answers nonsense
            return {"line": None, "error": f"Couldn't read the line: {S.clean(e, 120)}"}

    def snap(self):
        if self.demo is not None:
            return self.demo
        return self.poll.data if self.poll else None

    def _hue(self, i):
        return HUES[(i or 0) % len(HUES)]

    def draw(self, cr, w, h):
        cls = self.size_class(w, h)
        s = self.snap()
        t = self.tok()
        hc = K.high_contrast()
        self._round(cr, 0.5, 0.5, w - 1, h - 1, 20 if cls != "compact" else 18)
        cr.set_source_rgba(*self._rgba(t, "s1", 1.0 if hc else 0.92))
        cr.fill_preserve()
        cr.set_line_width(2 if hc else 1)
        cr.set_source_rgba(*self._rgba(t, "ink3" if hc else "ring"))
        cr.stroke()
        x0, x1 = 16, w - 16
        line = (s or {}).get("line")
        top = 12
        if cls != "compact":
            self._text(cr, t, x0, 14, "Flow", 15, "ink", "semibold")
            if line:
                moving = sum(st["count"] for c in line["companies"] for st in c["stations"] if st["id"] != "live")
                on = sum(c["runs_on_line"] for c in line["companies"])
                self._text(cr, t, x1, 16, f"{moving} in motion · {on} Actions runs for it", 12.5, "ink2", align="right")
            top = 44
        self.region(0, 0, w, 40 if cls != "compact" else 0, "Flow: every company's work moving down its line. Read from the session "
                    "store every minute while this is on screen. Click to read it now", self.refresh)
        if FL is None or SP.SD is None or SP.SD.S is None:
            self._empty(cr, t, w, h, top, "Needs bromigos-lab", "The line's reader comes with bromigos-lab.")
            return
        if s is None:
            self._empty(cr, t, w, h, top, "Reading…", "Asking the session store.")
            return
        if s.get("setup"):
            self._empty(cr, t, w, h, top, "No session store yet", "Set its address in Settings › Lab › Shift.",
                        button=("Open Settings", "Settings › Lab › Shift", SP.SD.open_settings))
            return
        if not line:
            self._empty(cr, t, w, h, top, "Can't read the line", s.get("error") or "The store gave nothing.",
                        button=("Try again", "Read the session store again now", self.refresh))
            return
        name_w = 0 if cls == "compact" else 86
        lx0, lx1 = x0 + name_w + 10, x1 - 8
        n = len(line["stations"])
        step = (lx1 - lx0) / max(1, n - 1)
        hint = {st["id"]: st for st in line["stations"]}
        if cls != "compact":
            for i, st in enumerate(line["stations"]):
                label = SHORT.get(st["id"], st["label"])
                self._text(cr, t, lx0 + i * step - self._measure(cr, label, 10.5, "regular") / 2, top, label, 10.5, "ink3")
            top += 20
        row_h = 52 if cls != "compact" else max(30, (h - 24) / max(1, len(line["companies"])))
        foot = 26 if cls != "compact" and self.conf.get("runners", True) and line["runners"] else 0
        y = top + (12 if cls == "compact" else 4)
        for c in line["companies"]:
            if y + row_h - 18 > h - foot:
                break
            hue = self._hue(c.get("color") if "color" in c else None)
            co_name = c.get("name") or c["company"]
            ry = y + 14
            if cls != "compact":
                cr.arc(x0 + 5, ry, 4.5, 0, 2 * math.pi)
                cr.set_source_rgba(*self._rgba(t, hue))
                cr.fill()
                self._text(cr, t, x0 + 14, ry - 9, co_name, 12.5, "ink", "semibold", width=name_w - 12)
                if c["siding_count"]:
                    self._text(cr, t, x0 + 14, ry + 7, f"{c['siding_count']} stopped", 11, "amberText")
            # the rail, in the company's hue
            cr.set_line_width(3)
            cr.move_to(lx0, ry)
            cr.line_to(lx1, ry)
            cr.set_source_rgba(*self._rgba(t, hue, 0.4))
            cr.stroke()
            # the runs for work on this line (the ring and the hint agree with the station's count); the
            # company's other runs are pull requests no ghost on the line opened, said apart in the hint
            here = {tr.get("open") for st in c["stations"] for tr in st["trains"]} - {None}
            runs = [r for r in line["runs"] if r.get("company") == c["company"] and r.get("state") in ("running", "queued") and r.get("open") in here]
            off = c["runs_running"] - c["runs_on_line"]
            jobs = [j for r in runs for j in r.get("jobs") or []]
            for i, st in enumerate(c["stations"]):
                cx = lx0 + i * step
                on = st["count"] > 0
                if st["id"] == "checks" and runs:
                    done = sum(1 for j in jobs if j.get("state") in ("passed", "failed", "skipped"))
                    frac = max(0.05, min(0.95, done / len(jobs))) if jobs else 0.05
                    cr.set_line_width(2.5)
                    cr.arc(cx, ry, 11, -math.pi / 2, -math.pi / 2 + 2 * math.pi * frac)
                    cr.set_source_rgba(*self._rgba(t, "accent"))
                    cr.stroke()
                cr.arc(cx, ry, 7 if on else 4.5, 0, 2 * math.pi)
                cr.set_source_rgba(*self._rgba(t, ("done" if st["id"] == "live" else hue) if on else "s3"))
                cr.fill()
                face = next((tr for tr in st["trains"] if tr.get("ghost")), None)
                if face and cls != "compact" and st["id"] != "queued":
                    self._face(cr, t, face["ghost"], "working" if st["id"] != "live" else "finished", cx, ry - 21, 18)
                if on:
                    self._text(cr, t, cx - self._measure(cr, str(st["count"]), 11, "semibold") / 2, ry + 9, str(st["count"]), 11, "ink", "semibold")
                first = st["trains"][0] if st["trains"] else None
                tip = (f"{co_name} · {hint[st['id']]['label']}: {st['count']}. {hint[st['id']]['hint']}"
                       + (f". {c['runs_on_line']} Actions runs going for work on this line, {sum(1 for j in jobs if j.get('state') == 'passed')} of {len(jobs)} jobs done"
                          + (f"; the company's other {off} are for pull requests no ghost on this line opened" if off else "")
                          if st["id"] == "checks" else "")
                       + (f". First: {first['title']}. Click to open it" if first and first.get("open") else ""))
                rx0, rx1 = max(2, cx - step / 2), min(w - 2, cx + step / 2)
                ry0 = max(2, ry - 30)
                self.region(rx0, ry0, rx1 - rx0, min(h - 2, ry + 22) - ry0, tip,
                            (lambda r=first["open"]: SP.SD.open_route(r)) if first and first.get("open") else None)
            y += row_h
        if foot:
            words = " · ".join(f"{r['label']} {r['running'] if r['running'] is not None else '?'}"
                               + (f"/{r['max']}" if r["max"] is not None else "") + (f", {r['queued']} waiting" if r["queued"] else "")
                               for r in line["runners"])
            self._text(cr, t, x0, h - 24, words, 11.5, "ink3", width=x1 - x0)
            self.region(x0, h - 26, x1 - x0, 18, "Runner sets: runs going (of the set's size) and waiting for a runner, from the "
                        "fleet's last tick", self.refresh)


PANEL = FlowPanel
LAYOUT = {"visible": False}
