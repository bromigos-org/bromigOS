"""PHOTO BACKUP: when the homelab's photo library last took in a photo, as one line:
"Last photo backed up: 2026-12-25 14:03" (bromigos-homelab's photos capability: an
`immich` source, adapters/labphotos.py).

A panel generator (widgets/plugins.py): it offers the "photos" panel only while something
provides photos, so the widget gallery lists it only then. It asks every minute while it's
on screen, so a photo the Immich app backs up shows within a minute.
"""
import os
import sys
import time

_HERE = os.path.dirname(os.path.realpath(__file__))
for _p in (os.path.join(os.path.dirname(_HERE), "lib"),):        # a bromigOS checkout's homelab/lib
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(1, _p)

import panels  # noqa: E402

sys.path.append(os.path.join(os.path.dirname(os.path.realpath(panels.__file__)), "plugins"))
import _kit as K  # noqa: E402

import draw as D  # noqa: E402

NAME = "photos"
EVERY = 60                     # seconds between asks while the panel is seen
FRESH = 86400                  # an upload within a day lights the line


def _demo_lab():
    return os.environ.get("BROMIGOS_WIDGETS_DEMO_LAB") == "1"


def names():
    return {NAME: 1} if available()[0] else {}


def available():
    """(True, "") when the panel has a source, else (False, why): names()' check, no network."""
    if _demo_lab():
        return True, ""
    try:
        import bromigos_homelab as H
    except ImportError:
        return False, "bromigos-homelab isn't installed"
    return (True, "") if H.available("photos") else (False, "no [[source]] in homelab.toml provides photos (immich)")


def panel(name):
    return PhotosPanel, {"visible": False}


# ------------------------------------------------------------------ the data
def stamp(t):
    """The upload's time on this machine's clock: "2026-12-25 14:03"."""
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(t))


def line(rec):
    """The tile's sentence for one library's record."""
    t = (rec or {}).get("last_upload")
    if t:
        return f"Last photo backed up: {stamp(t)}"
    return f"Last photo backed up: none in the last {(rec or {}).get('within_days') or 365} days"


def order(items):
    """Newest upload first; a library with none last."""
    return sorted(items or [], key=lambda r: -(r.get("last_upload") or 0))


def demo_result(now=None):
    now = now or time.time()
    return {"ok": True, "sources": ["photos"], "errors": {}, "items": [
        {"name": "photos", "kind": "immich", "up": True, "last_upload": now - 12 * 60, "last_file": "IMG_4021.HEIC",
         "last_type": "IMAGE", "within_days": 365, "link": "https://photos.example.org", "source": "photos"}]}


# ------------------------------------------------------------------ the panel
class PhotosPanel(K.KitPanel):
    name, title = NAME, "PHOTO BACKUP"
    description = "When your homelab's photo library last backed up a photo"
    category, reads = "homelab", "your homelab's photo library (Immich), every minute while shown"
    width, height = 380, 110
    interval = 10.0                    # the draw refresh ("12m ago" moves); Immich is asked every minute
    sizes = {
        "compact": ((240, 80), (379, 139), (300, 100)),
        "standard": ((380, 96), (620, 220), (380, 110)),
        "wide": ((621, 96), (1100, 220), (700, 120)),
    }
    default_size = "standard"
    settings = []

    @classmethod
    def available(cls):
        return available()

    def __init__(self, cfg=None, wake=None):
        super().__init__(cfg, wake)
        self.poll = None
        if K.demo():
            self.res = demo_result()
        else:
            self.poll = self.poller(self.fetch, every=EVERY)

    def fetch(self):
        import bromigos_homelab as H
        return H.photos()

    def result(self):
        return self.res if self.poll is None else self.poll.data

    def draw(self, cr, w, h):
        r = self.result()
        items = order((r or {}).get("items"))
        top = D.frame(cr, w, h, self.title, "IMMICH" if items else None)
        self.region(0, 0, w, 34, "When your homelab's photo library (Immich) last took in a photo from a phone or "
                    "anything else that uploads to it. Asked every minute while this panel is on screen.")
        if r is None:
            err = self.poll.error if self.poll else None
            self.empty(cr, w, h, top, "CAN'T READ THE LIBRARY" if err else "ASKING…",
                       err or "Asking Immich for its newest upload.", color="amber" if err else "static")
            return
        if not r.get("sources"):
            self.empty(cr, w, h, top, "NO PHOTO LIBRARY SET UP",
                       "Add one to ~/.config/bromigos/homelab.toml: [[source]] type = \"immich\" with its endpoint and "
                       "auth_ref, an API key with the asset.read permission.")
            return
        if not items:
            why = "; ".join(f"{k}: {v}" for k, v in (r.get("errors") or {}).items())
            self.empty(cr, w, h, top, "IMMICH UNREACHABLE", why or "No library answered.")
            return
        x0, x1 = 16, w - 16
        cls = self.size_class(w, h)
        size = 12 if cls == "compact" else 14
        sub = cls != "compact" or h >= 100        # under the line: how long ago, and the file
        row = 40 if sub else 22
        y = top + 2
        shown = 0
        for rec in items:
            if y + row > h - 6 and shown:
                break
            self._row(cr, rec, x0, x1, y, size, sub=sub, many=len(items) > 1)
            y += row + 4
            shown += 1
        if shown < len(items):
            more = len(items) - shown
            D.label(cr, x1, h - 18, f"+{more} MORE", "static", size=10, align="right")
            self.region(x1 - 90, h - 20, 90, 16, f"{more} more librar{'y' if more == 1 else 'ies'}: "
                        + ", ".join(str(x.get("name")) for x in items[shown:]) + ". Make the panel taller.")
        errs = r.get("errors") or {}
        if errs and y + 14 <= h - 4:
            D.label(cr, x0, y, f"{len(errs)} UNREACHABLE", "amber", size=10)
            self.region(x0, y - 2, x1 - x0, 16, "; ".join(f"{k}: {v}" for k, v in errs.items()))

    def _row(self, cr, rec, x0, x1, y, size, sub, many):
        t = rec.get("last_upload")
        col = "phosphor" if t and time.time() - t < FRESH else "soft"
        text = line(rec) + (f" ({rec['name']})" if many else "")
        D.dot(cr, x0 + 4, y + size * 0.7, 3.2, col, glow=col == "phosphor")
        D.text(cr, x0 + 16, y, text, size, col, "semibold", width=x1 - x0 - 16)
        if sub:
            a = K.ago(t) if t else None
            bits = [("JUST NOW" if a == "now" else f"{a} AGO") if t else "NOTHING THIS YEAR"]
            if rec.get("last_file"):
                bits.append(str(rec["last_file"]))
            D.label(cr, x0 + 16, y + size + 8, " · ".join(bits), "static", size=10, width=x1 - x0 - 16)
        tip = (f"{rec.get('name')}: the newest upload is {rec.get('last_file') or 'a photo'}, backed up at {stamp(t)} "
               f"({K.ago(t)} ago). Click to open it in Immich." if t else
               f"{rec.get('name')}: Immich has taken in nothing in the last {rec.get('within_days') or 365} days. "
               "Click to open Immich.")
        link = rec.get("link")
        self.region(x0, y - 2, x1 - x0, (size + 24) if sub else (size + 6), tip,
                    (lambda u=link: panels.open_url(u)) if link else None)
