"""Photos: Immich, and when it last took in a photo. Capability: photos. The PHOTO BACKUP
widget (homelab/widgets/photos_panels.py) reads it: "Last photo backed up: <time>".

    [[source]]
    name = "photos"
    type = "immich"
    endpoint = "https://photos.lab"     # Immich's web address (port 2283 on a Server)
    auth_ref = "@file:~/.local/share/bromigos/immich-key"   # an API key (Account Settings ›
                                        # API Keys) with the asset.read permission

What it asks: POST /api/search/metadata, Immich's own search, with the fields every Immich
from v1 to v4 takes (`createdAfter`, `size`, `page`; server/src/dtos/search.dto.ts) and the
key in the `x-api-key` header. Immich sorts a search by when a photo was taken, never by
when it was uploaded, but `createdAfter` filters on the upload (`asset.createdAt >=`,
server/src/utils/database.ts). So the newest upload is the latest `createdAt` among the
photos uploaded since a moment: the last upload this source saw, else the last hour, day,
week, month and year, the first that holds any. It sees what the key's user sees: their
photos and videos, and partners' they show in their timeline. Nothing here writes.
"""
import time
import urllib.error

from ..registry import Unreachable, register
from . import labcommon as L

# where to look for the newest upload, widest last: an hour, a day, a week, a month, a year
WINDOWS = (3600, 86400, 7 * 86400, 30 * 86400, 365 * 86400)
PAGE = 1000          # Immich's largest page (search.dto.ts: size max 1000)
PAGES = 10           # at most this many pages in one window; past that, the newest of those


def _secret(ref):
    from .. import config
    return config.resolve(ref or "")


def newest(items):
    """(upload time in unix seconds, the asset) of the newest upload in a search's items, or None."""
    best = None
    for it in items or []:
        if not isinstance(it, dict):
            continue
        t = L.ts(it.get("createdAt"))
        if t is not None and (best is None or t > best[0]):
            best = (t, it)
    return best


@register
class Immich(L.LabAdapter):
    """Immich's photo library: when the last photo was uploaded (backed up), and which."""
    type = "immich"
    hints = ("immich", "photos")
    provides = ("photos",)
    default_ports = (2283,)
    local = False                     # it needs its endpoint

    def __init__(self, source):
        super().__init__(source)
        self.seen = None              # the newest upload time this source has found

    def configured(self):
        return bool(self.endpoint)

    def auth_headers(self):
        tok = _secret(self.opts.get("auth_ref"))
        return {"x-api-key": tok} if tok else {}

    def probe(self):
        d = self.request("/api/server/ping", timeout=3)
        return isinstance(d, dict) and d.get("res") == "pong"

    def _search(self, body):
        try:
            return self.request("/api/search/metadata", data=body, method="POST", timeout=15) or {}
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise Unreachable(f"{self.name}: Immich refused the API key ({e.code}); it needs one with the "
                                  "asset.read permission in auth_ref") from None
            raise Unreachable(f"{self.name}: Immich answered {e.code} to its search") from None

    def newest_since(self, start):
        """The newest upload at or after `start` (unix seconds), or None."""
        best, page = None, 1
        for _ in range(PAGES):
            d = self._search({"createdAfter": L.iso(start), "size": PAGE, "page": page})
            assets = (d or {}).get("assets") or {}
            got = newest(assets.get("items"))
            if got and (best is None or got[0] > best[0]):
                best = got
            nxt = assets.get("nextPage")
            if not nxt:
                break
            try:
                page = int(nxt)
            except (TypeError, ValueError):
                break
        return best

    def last_upload(self, now=None):
        """(time, asset) of the newest upload, or None when there's none in the last year."""
        now = now or time.time()
        starts = [self.seen] if self.seen else []
        starts += [now - w for w in WINDOWS if not self.seen or now - w < self.seen]
        for start in starts:
            got = self.newest_since(start)
            if got:
                self.seen = got[0]
                return got
        self.seen = None
        return None

    def photos(self):
        got = self.last_upload()
        t, a = got if got else (None, {})
        link = f"{self.endpoint}/photos/{a['id']}" if a.get("id") else self.endpoint
        return [{"name": self.name, "kind": "immich", "up": True, "last_upload": t,
                 "last_file": a.get("originalFileName"), "last_type": a.get("type"),
                 "within_days": WINDOWS[-1] // 86400, "link": link}]
