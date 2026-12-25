"""The photos capability and the PHOTO BACKUP widget: Immich's newest upload (not its newest
photo by date taken), found again after a new upload, across pages and wider windows, and
the tile's line "Last photo backed up: <time>".

The Immich here is a stand-in HTTP server on a local port that answers and refuses as
Immich does, read from its source at two releases: v3.3.5 (commit 8303cb11, the version the
provision catalogue pins) and v4.0.1 (commit 276e3c4d), both read on 2026-12-25:
  * routes: GET /api/server/ping answers {"res": "pong"} (server.controller.ts:66,
    server.service.ts:84-85); POST /api/search/metadata searches (search.controller.ts,
    @Post('metadata'), permission asset.read). Any other route or verb is Nest's 404.
  * auth: the `x-api-key` header (enum.ts:20); a missing or unknown key is 401 "Invalid API
    key" (auth.service.ts:539). The AuthGuard is a global guard (app.module.ts:53), and Nest
    runs guards before pipes, so it answers before the body is looked at.
  * body: parsed by the global ZodValidationPipe (app.module.ts:47) before the handler runs
    (FakeImmich.validate here, with a line for each rule; dtos/search.dto.ts, zod): size an
    integer 1..1000 (default 250), page an integer >= 1, createdAfter an ISO 8601 date and
    time with Z or an offset (validation.ts isoDatetimeToDate); the flat fields can't be
    mixed with filter/orderBy/cursor (withShapeExclusivity); unknown keys are dropped (z.object). A bad body is 400.
  * the answer: createdAt >= createdAfter (utils/database.ts), sorted by fileCreatedAt (when
    the photo was taken) newest first, then id (search.repository.ts); one page of `size`,
    nextPage the next page's number as a string, or null (search.service.ts searchMetadata);
    {"assets": {"total", "count", "items", "facets", "nextPage"}, "albums": {...}}; each
    item's createdAt (the upload) as toISOString() gives it (asset-response.dto.ts).

    PYTHONPATH=lib:../lib:tests python -m unittest tests.test_photos
"""
import datetime as dt
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import types
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

import bromigos_homelab as H
from bromigos_homelab import caps, registry
from bromigos_homelab.adapters import labphotos as LP
from bromigos_homelab.registry import Unreachable

KEY = "test-immich-key"
HERE = os.path.dirname(os.path.abspath(__file__))
HOMELAB = os.path.dirname(HERE)
WIDGETS = os.path.join(os.path.dirname(HOMELAB), "widgets")
ISO = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})$")


def iso(t):
    """Immich's createdAt: Date.toISOString(), milliseconds and Z."""
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + \
        f"{int(t * 1000) % 1000:03d}Z"


class FakeImmich(ThreadingHTTPServer):
    """A local Immich: its assets are (id, uploaded at, taken at, file name)."""

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.assets, self.asked, self.searched = [], [], []
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server_address[1]}"

    def add(self, uploaded, taken=None, name=None):
        i = len(self.assets) + 1
        self.assets.append({"id": f"00000000-0000-4000-8000-{i:012d}", "createdAt": iso(uploaded),
                            "fileCreatedAt": iso(taken if taken is not None else uploaded),
                            "originalFileName": name or f"IMG_{i:04d}.HEIC", "type": "IMAGE", "_up": uploaded,
                            "_taken": taken if taken is not None else uploaded})

    # The DTO layer (v3.3.5): app.module.ts:47 makes nestjs-zod's ZodValidationPipe the global pipe, so
    # MetadataSearchDto (dtos/search.dto.ts:366) is parsed before the controller or the service run. It runs
    # after the AuthGuard (app.module.ts:53, an APP_GUARD; Nest runs guards before pipes): no key is 401
    # whatever the body. A body that fails it is 400 and reaches no search.
    FLAT = ("createdAfter", "page", "order")            # DEPRECATED_FLAT_FIELD ones this client could send
    NEW = ("filter", "orderBy", "cursor")               # search.dto.ts NEW_SHAPE_FIELDS

    def validate(self, body):
        """(the parsed DTO, None), or (None, why) when Immich's validation answers 400."""
        if not isinstance(body, dict):
            return None, "Invalid input: expected object"
        new = [k for k in self.NEW if body.get(k) is not None]
        flat = [k for k in self.FLAT if body.get(k) is not None]
        if new and flat:                                # withShapeExclusivity, search.dto.ts:329-349
            return None, f"Deprecated field {flat[0]} cannot be combined with {'/'.join(new)}"
        size, page = body.get("size", 250), body.get("page", 1)
        # size: z.int().min(1).max(1000).default(250) (search.dto.ts:73); page: z.int().min(1) (:377)
        for k, v, lo, hi in (("size", size, 1, 1000), ("page", page, 1, None)):
            if not isinstance(v, int) or isinstance(v, bool) or v < lo or (hi and v > hi):
                return None, f"{k}: invalid"
        after = body.get("createdAfter")
        # createdAfter: isoDatetimeToDate (search.dto.ts:34), z.iso.datetime({offset: true}) (validation.ts:148-153)
        if after is not None and not (isinstance(after, str) and ISO.match(after)):
            return None, "createdAfter: Invalid input: expected ISO 8601 datetime string"
        if new:
            return None, "the structured search (filter/orderBy/cursor) isn't modelled by this stand-in"
        # z.object drops keys it doesn't name; the defaults fill in
        return {"createdAfter": after, "size": size, "page": page}, None

    def search(self, dto):
        """The service on a validated DTO (search.service.ts searchMetadata, the flat branch): createdAt >=
        createdAfter (utils/database.ts:446), sorted by fileCreatedAt then id, newest first
        (search.repository.ts:246-247 at v4.0.1), one page and nextPage as a string or null; the response shape
        is search.dto.ts:445-456."""
        after, size, page = dto["createdAfter"], dto["size"], dto["page"]
        start = dt.datetime.fromisoformat(after.replace("Z", "+00:00")).timestamp() if after else None
        hits = [a for a in self.assets if start is None or a["_up"] >= start]
        hits.sort(key=lambda a: (a["_taken"], a["id"]), reverse=True)
        chunk = hits[(page - 1) * size:(page - 1) * size + size + 1]
        more = len(chunk) > size
        items = [{k: v for k, v in a.items() if not k.startswith("_")} for a in chunk[:size]]
        self.searched.append(dto)
        return {"albums": {"total": 0, "count": 0, "items": [], "facets": [], "nextPage": None},
                "assets": {"total": len(items), "count": len(items), "items": items, "facets": [],
                           "nextPage": str(page + 1) if more else None}}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, doc):
        b = json.dumps(doc).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _route(self, verb):
        path = self.path.split("?")[0]
        if verb == "GET" and path == "/api/server/ping":
            return self._send(200, {"res": "pong"})
        if not (verb == "POST" and path == "/api/search/metadata"):
            return self._send(404, {"message": f"Cannot {verb} {path}", "error": "Not Found", "statusCode": 404})
        if self.headers.get("x-api-key") != KEY:
            return self._send(401, {"message": "Invalid API key", "error": "Unauthorized", "statusCode": 401})
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return self._send(400, {"message": "Unexpected token", "error": "Bad Request", "statusCode": 400})
        self.server.asked.append(body)
        dto, why = self.server.validate(body)          # the global ZodValidationPipe, before the handler
        if why:
            return self._send(400, {"message": [why], "error": "Bad Request", "statusCode": 400})
        self._send(200, self.server.search(dto))

    def do_GET(self):  # noqa: N802
        self._route("GET")

    def do_POST(self):  # noqa: N802
        self._route("POST")


def raw(fake, path, body=None, key=KEY, method=None):
    """(status, answer) straight from the stand-in, for its own checks."""
    import urllib.error
    import urllib.request
    h = {"Content-Type": "application/json"}
    if key:
        h["x-api-key"] = key
    req = urllib.request.Request(fake.url + path, data=None if body is None else json.dumps(body).encode(),
                                 headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        with e:
            return e.code, json.loads(e.read())


class ImmichAdapter(unittest.TestCase):
    def setUp(self):
        self.fake = FakeImmich()
        self.addCleanup(self.fake.server_close)
        self.addCleanup(self.fake.shutdown)
        self.now = time.time()

    def adapter(self, key=KEY):
        a = LP.Immich({"type": "immich", "name": "photos", "endpoint": self.fake.url + "/", "auth_ref": "@test"})
        a.auth_headers = (lambda: {"x-api-key": key}) if key else (lambda: {})
        return a

    def test_a_capability_and_a_source_type(self):
        self.assertIn("photos", registry.CAPABILITIES)
        self.assertIn("last_upload", caps.SCHEMAS["photos"])
        self.assertIn("immich", registry.ADAPTERS)
        self.assertEqual(registry.ADAPTERS["immich"].provides, ("photos",))
        with mock.patch.object(registry, "providers", lambda cap: []):
            self.assertEqual(H.photos(), {"ok": False, "items": [], "errors": {}, "sources": []})

    def test_the_key_goes_in_immichs_header(self):
        a = LP.Immich({"type": "immich", "name": "photos", "endpoint": "https://photos.example"})
        with mock.patch.object(LP, "_secret", lambda ref: KEY):
            self.assertEqual(a.auth_headers(), {"x-api-key": KEY})
        with mock.patch.object(LP, "_secret", lambda ref: ""):
            self.assertEqual(a.auth_headers(), {})
        self.assertFalse(LP.Immich({"type": "immich", "name": "x"}).configured())    # it needs its endpoint

    def test_the_stand_in_refuses_what_immich_refuses(self):
        ok = {"createdAfter": "2026-12-25T10:00:00Z", "size": 10, "page": 1}
        self.assertEqual(raw(self.fake, "/api/search/metadata", ok)[0], 200)
        self.assertEqual(raw(self.fake, "/api/search/metadata", ok, key=None)[0], 401)
        self.assertEqual(raw(self.fake, "/api/search/metadata", ok, key="wrong")[0], 401)
        self.assertEqual(raw(self.fake, "/api/search/metadata")[0], 404)                  # a GET
        self.assertEqual(raw(self.fake, "/api/search/assets", ok)[0], 404)
        for bad in ({"size": 0}, {"size": 1001}, {"size": "10"}, {"page": 0}, {"createdAfter": "2026-12-25"},
                    {"createdAfter": "2026-12-25T10:00:00"}, {"createdAfter": 1766656800},
                    {"createdAfter": "2026-12-25T10:00:00Z", "orderBy": {"field": "fileCreatedAt"}}):
            self.assertEqual(raw(self.fake, "/api/search/metadata", bad)[0], 400, bad)
        self.assertEqual(raw(self.fake, "/api/server/ping", key=None), (200, {"res": "pong"}))

    def test_the_stand_in_checks_the_key_then_the_body_then_searches(self):
        mixed = {"createdAfter": "2026-12-25T10:00:00Z", "size": 10, "orderBy": {"field": "fileCreatedAt"}}
        self.assertEqual(raw(self.fake, "/api/search/metadata", mixed, key=None)[0], 401)   # guard before pipe
        self.assertEqual(raw(self.fake, "/api/search/metadata", {"size": 0}, key=None)[0], 401)
        code, doc = raw(self.fake, "/api/search/metadata", mixed)
        self.assertEqual(code, 400)
        self.assertIn("cannot be combined with orderBy", doc["message"][0])
        for bad in ({"size": 1001}, {"createdAfter": "2026-12-25"}, {"filter": {"type": {"eq": "IMAGE"}}}, [1]):
            self.assertEqual(raw(self.fake, "/api/search/metadata", bad)[0], 400, bad)
        self.assertEqual(self.fake.searched, [])         # nothing refused reached the search
        code, doc = raw(self.fake, "/api/search/metadata", {"size": 5, "unknown": 1})
        self.assertEqual(code, 200)                      # z.object drops a key it doesn't name
        self.assertEqual(self.fake.searched, [{"createdAfter": None, "size": 5, "page": 1}])

    def test_probe(self):
        self.assertTrue(self.adapter().probe())

    def test_reads_the_newest_upload_not_the_newest_photo(self):
        self.fake.add(self.now - 600, taken=self.now - 300, name="newest-taken.jpg")      # taken last, uploaded first
        self.fake.add(self.now - 120, taken=self.now - 40 * 86400, name="old-scan.jpg")   # an old photo, uploaded now
        t, a = self.adapter().last_upload(now=self.now)
        self.assertAlmostEqual(t, self.now - 120, delta=0.01)
        self.assertEqual(a["originalFileName"], "old-scan.jpg")
        for body in self.fake.asked:                       # only the fields every Immich takes
            self.assertLessEqual(set(body), {"createdAfter", "size", "page"})

    def test_a_new_upload_moves_the_time_forward(self):
        a = self.adapter()
        self.fake.add(self.now - 2 * 3600, name="IMG_0001.HEIC")
        first = H.caps._norm("photos", a.photos()[0], a.name)
        self.assertAlmostEqual(first["last_upload"], self.now - 2 * 3600, delta=0.01)
        self.assertEqual(first["last_file"], "IMG_0001.HEIC")
        self.fake.asked.clear()
        self.fake.add(time.time(), taken=self.now - 5 * 86400, name="IMG_0002.HEIC")      # the phone backs one up
        second = a.photos()[0]
        self.assertGreater(second["last_upload"], first["last_upload"])
        self.assertEqual(second["last_file"], "IMG_0002.HEIC")
        self.assertTrue(second["link"].endswith("/photos/" + self.fake.assets[-1]["id"]))
        self.assertEqual(len(self.fake.asked), 1)          # one ask from the last upload it saw

    def test_widens_the_window_until_it_finds_one(self):
        self.fake.add(self.now - 3 * 86400)
        t, _ = self.adapter().last_upload(now=self.now)
        self.assertAlmostEqual(t, self.now - 3 * 86400, delta=0.01)
        self.assertEqual(len(self.fake.asked), 3)          # an hour, a day, then a week finds it (a page each)

    def test_none_in_a_year(self):
        self.fake.add(self.now - 400 * 86400)
        rec = self.adapter().photos()[0]
        self.assertIsNone(rec["last_upload"])
        self.assertEqual(rec["within_days"], 365)

    def test_a_deleted_last_upload_looks_again(self):
        a = self.adapter()
        self.fake.add(self.now - 3 * 3600)
        self.fake.add(self.now - 60)
        a.last_upload(now=self.now)
        self.fake.assets.pop()                             # the newest went to the trash
        t, _ = a.last_upload(now=self.now)
        self.assertAlmostEqual(t, self.now - 3 * 3600, delta=0.01)

    def test_pages_through_a_full_window(self):
        for i in range(7):                                 # uploaded in order, taken in reverse
            self.fake.add(self.now - 3000 + i * 60, taken=self.now - i * 86400)
        with mock.patch.object(LP, "PAGE", 2):
            t, a = self.adapter().last_upload(now=self.now)
        self.assertAlmostEqual(t, self.now - 3000 + 6 * 60, delta=0.01)
        self.assertEqual([b["page"] for b in self.fake.asked], [1, 2, 3, 4])

    def test_a_refused_key_says_what_it_needs(self):
        with self.assertRaises(Unreachable) as e:
            self.adapter(key="wrong").photos()
        self.assertIn("asset.read", str(e.exception))

    def test_through_the_capability(self):
        a = self.adapter()
        self.fake.add(self.now - 30)
        with mock.patch.object(registry, "providers", lambda cap: [a] if cap == "photos" else []):
            r = H.photos()
        self.assertTrue(r["ok"])
        self.assertEqual(r["sources"], ["photos"])
        self.assertEqual(r["items"][0]["source"], "photos")
        self.assertEqual(list(r["items"][0])[:len(caps.SCHEMAS["photos"])], list(caps.SCHEMAS["photos"]))


# ------------------------------------------------------------------ the widget
def _real():
    try:
        import cairo  # noqa: F401
        import gi
        gi.require_version("Pango", "1.0")
        gi.require_version("PangoCairo", "1.0")
        from gi.repository import PangoCairo  # noqa: F401
    except (ImportError, ValueError):
        return False
    return os.path.isdir(WIDGETS)


REAL = _real()
_TMP = []


def tearDownModule():  # noqa: N802 (unittest's name)
    while _TMP:
        shutil.rmtree(_TMP.pop(), ignore_errors=True)


def load():
    path = os.path.join(HOMELAB, "widgets", "photos_panels.py")
    spec = importlib.util.spec_from_file_location("home_widget_photos_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    if REAL:
        for p in (WIDGETS, os.path.join(WIDGETS, "plugins"), os.path.join(WIDGETS, "tests")):
            if p not in sys.path:
                sys.path.insert(0, p)
        spec.loader.exec_module(mod)
        return mod
    # without cairo: stand-ins for the drawing modules, enough to load the file's data code
    P = types.ModuleType("panels")
    _TMP.append(tempfile.mkdtemp())
    P.__file__ = os.path.join(_TMP[-1], "panels.py")
    P.open_url = lambda *a: None
    K = types.ModuleType("_kit")
    K.KitPanel = type("KitPanel", (), {})
    K.demo = lambda: False
    K.ago = lambda t: "?"
    stubs = {"panels": P, "_kit": K, "draw": types.ModuleType("draw")}
    saved = {m: sys.modules.get(m) for m in stubs}
    sys.modules.update(stubs)
    try:
        spec.loader.exec_module(mod)
    finally:
        for m, v in saved.items():
            if v is None:
                sys.modules.pop(m, None)
            else:
                sys.modules[m] = v
    return mod


PH = load()


class Tile(unittest.TestCase):
    def test_the_line_reads_last_photo_backed_up(self):
        t = time.mktime((2026, 12, 25, 14, 3, 0, 0, 0, -1))
        self.assertEqual(PH.line({"last_upload": t}), "Last photo backed up: 2026-12-25 14:03")
        self.assertEqual(PH.line({"last_upload": None, "within_days": 365}),
                         "Last photo backed up: none in the last 365 days")

    def test_newest_library_first(self):
        got = PH.order([{"name": "a", "last_upload": None}, {"name": "b", "last_upload": 5}, {"name": "c",
                                                                                              "last_upload": 9}])
        self.assertEqual([r["name"] for r in got], ["c", "b", "a"])

    def test_offered_only_with_a_source(self):
        asked = []
        off = types.SimpleNamespace(available=lambda cap: asked.append(cap) or False)
        with mock.patch.dict(sys.modules, {"bromigos_homelab": off}), \
                mock.patch.dict(os.environ, {"BROMIGOS_WIDGETS_DEMO_LAB": ""}):
            self.assertEqual(PH.names(), {})
            ok, why = PH.available()
            self.assertFalse(ok)
            self.assertIn("immich", why)
        self.assertEqual(set(asked), {"photos"})
        on = types.SimpleNamespace(available=lambda cap: cap == "photos")
        with mock.patch.dict(sys.modules, {"bromigos_homelab": on}):
            self.assertEqual(list(PH.names()), ["photos"])
            self.assertEqual(PH.panel("photos")[1], {"visible": False})

    @unittest.skipUnless(REAL, "needs cairo and PyGObject (the desktop has them)")
    def test_drawn(self):
        import plugintest   # makes a throwaway config home when it is imported
        self.addCleanup(shutil.rmtree, plugintest._HOME, True)
        kit = sys.modules["_kit"]
        with mock.patch.dict(os.environ, {"BROMIGOS_WIDGETS_DEMO": "1"}):
            p = PH.PhotosPanel({})
            plugintest.every_class(self, p)
        drawn = []
        real_text = PH.D.text

        def record(cr, x, y, s, *a, **k):              # every string drawn, then drawn for real
            drawn.append(s)
            return real_text(cr, x, y, s, *a, **k)
        with mock.patch.object(PH.D, "text", record):
            plugintest.draw(p, 380, 110)
        want = PH.line(p.res["items"][0])
        self.assertTrue(want.startswith("Last photo backed up: "))
        self.assertIn(want, drawn)
        self.assertTrue(any("Click to open it in Immich" in t for t in (r[4] for r in p.regions)))

        with mock.patch.object(kit.KitPanel, "poller", lambda self, fn, every, idle=None, name="poll", start=True:
                               kit.Poller(self, fn, every, idle, name, start=False)):
            bare = PH.PhotosPanel({})
        for data, want in (({"ok": False, "items": [], "errors": {}, "sources": []}, "homelab.toml"),
                           ({"ok": False, "items": [], "errors": {"photos": "unreachable: refused"},
                             "sources": ["photos"]}, "refused")):
            bare.poll.data = data
            self.assertIn(want, " ".join(plugintest.draw(bare, 380, 110)))
        bare.poll.data = {"ok": True, "sources": ["photos"], "errors": {}, "items": [
            {"name": "photos", "last_upload": None, "within_days": 365, "link": "https://photos.example"}]}
        drawn.clear()
        with mock.patch.object(PH.D, "text", record):
            plugintest.every_class(self, bare)
        self.assertIn("Last photo backed up: none in the last 365 days", drawn)


if __name__ == "__main__":
    unittest.main()
