"""This computer's own pages (lib/bromigos_localpage.py) and what `bromigos vector status` says
when the session store refuses VECTOR's delegation (2026-12-14: the owner saw a bare page after
`bromigos vector connect`, and a refused delegation told them to run `bromigos login`)."""

import base64
import http.server
import importlib.machinery
import importlib.util
import json
import pathlib
import re
import sys
import threading
import unittest
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "lib"))

import bromigos_delegate as D  # noqa: E402
import bromigos_ghosts as G  # noqa: E402
import bromigos_localpage as P  # noqa: E402
from bromigos_localpage_logo import BIG_SHOULDERS_WOFF2_B64, LOGO_PNG_B64  # noqa: E402


def delegation_bin():
    loader = importlib.machinery.SourceFileLoader("bromigos_delegation_bin", str(REPO / "bin" / "bromigos-delegation"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def jwt(claims):
    part = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()  # noqa: E731
    return f"{part({'alg': 'RS256'})}.{part(claims)}.sig"


class Page(unittest.TestCase):
    def test_the_emblem_is_the_brand_png(self):
        self.assertEqual(base64.b64decode(LOGO_PNG_B64), (REPO / "brand" / "logos" / "bromigos-favicon-180.png").read_bytes(),
                         "regenerate lib/bromigos_localpage_logo.py from the PNG")

    def test_the_display_face_is_inline(self):
        self.assertEqual(base64.b64decode(BIG_SHOULDERS_WOFF2_B64)[:4], b"wOF2")
        text = P.page("t", "H").decode()
        self.assertIn("src:url(data:font/woff2;base64,", text)
        self.assertIn("font-src data:", text)
        self.assertNotIn("__BIG_SHOULDERS__", text)

    def test_looks_like_the_account_pages_and_loads_nothing(self):
        text = P.page("t", "Heading", ["first", "second"], note="a note").decode()
        for token in ("#000500", "#39ff14", "Big Shoulders", "Geist", "Geist Mono", "class=frame", "data:image/png;base64,"):
            self.assertIn(token, text)
        self.assertIn("Content-Security-Policy", text)
        self.assertIn("default-src 'none'", text)
        self.assertIn("form-action 'none'", text)
        self.assertNotRegex(text, r"(?i)(src|href)=[\"']?https?:")
        self.assertNotRegex(text, r"(?i)url\(\s*['\"]?https?:|@import|<link ")
        self.assertNotIn("<script", text)

    def test_every_word_is_escaped(self):
        text = P.page("<t>", "<h>", ["<script>alert(1)</script>"], note="\"&'", label="<l>").decode()
        self.assertNotIn("<script>alert", text)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", text)
        self.assertIn("&lt;h&gt;", text)
        self.assertIn("&lt;l&gt;", text)

    def test_a_failure_reads_as_one(self):
        self.assertIn("gate bad", P.page("t", "Not connected", ["x"], ok=False).decode())
        self.assertNotIn("gate bad", P.page("t", "Connected", ["x"]).decode())


class VectorCallback(unittest.TestCase):
    def serve(self):
        srv = http.server.HTTPServer(("127.0.0.1", 0), D._Callback)
        srv.result, srv.done = {}, threading.Event()
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return f"http://127.0.0.1:{srv.server_address[1]}{D.CALLBACK_PATH}"

    def test_allowed(self):
        with urllib.request.urlopen(self.serve() + "?code=c&state=s", timeout=10) as r:
            text = r.read().decode()
            self.assertEqual(r.headers["Cache-Control"], "no-store")
        self.assertIn("VECTOR acts as you", text)
        self.assertIn("data:image/png;base64,", text)
        self.assertIn("bromigos vector disconnect", text)
        self.assertNotIn("gate bad", text)

    def test_refused(self):
        with urllib.request.urlopen(self.serve() + "?error=access_denied&state=s", timeout=10) as r:
            text = r.read().decode()
        self.assertIn("Not connected", text)
        self.assertIn("gate bad", text)


class GithubManifest(unittest.TestCase):
    def test_posts_to_github_alone(self):
        text = G.manifest_page("https://github.com/organizations/example-co/settings/apps/new?state=x",
                               {"name": "<App>", "url": "https://example.test"}).decode()
        csp = re.search(r'Content-Security-Policy content="([^"]+)"', text).group(1)
        self.assertIn("form-action https://github.com", csp)
        self.assertIn("script-src 'unsafe-inline'", csp)
        self.assertIn("id=manifest method=post", text)
        self.assertIn("&quot;&lt;App&gt;&quot;", text, "the manifest is escaped into the form")
        self.assertIn("Continue to GitHub", text)
        self.assertNotIn("font/woff2", text, "a page gone in a moment carries no face")


class StatusWords(unittest.TestCase):
    """A refusal by the store is of VECTOR's delegation, never of `bromigos login`."""

    def setUp(self):
        self.bin = delegation_bin()

    def test_a_refused_delegation_names_the_delegation_and_its_step(self):
        body = {"error": {"code": "delegation_ended", "message": "this person's delegation to VECTOR was disconnected or has ended"}}
        out = self.bin._refusal_words(G.Denied("the store refused your sign-in. Run `bromigos login` again.", 401, body))
        self.assertIn("VECTOR's delegation (delegation_ended)", out["problem"])
        self.assertIn("not your `bromigos login`", out["problem"])
        self.assertNotIn("Run `bromigos login` again", out["problem"])
        self.assertEqual((out["refused"], out["next"]), ("delegation_ended", "bromigos vector connect"))

    def test_a_reserved_act_is_not_a_reconnect(self):
        out = self.bin._refusal_words(G.Denied("x", 403, {"error": {"code": "needs_person", "message": "the person's own"}}))
        self.assertEqual(out["refused"], "needs_person")
        self.assertNotIn("next", out)

    def test_anything_else_is_said_as_it_is(self):
        self.assertEqual(self.bin._refusal_words(OSError("down")), {"problem": "OSError: down"})

    def test_the_token_facts_never_the_token(self):
        class Del:
            _access = jwt({"sub": "acct-1", "client_id": "vector", "cnf": {"jkt": "J" * 43}, "exp": 4_000_000_000})

        facts = self.bin._token_facts(Del(), {"jkt": "J" * 43})
        self.assertEqual((facts["sub"], facts["client_id"], facts["bound_to_key"]), ("acct-1", "vector", True))
        self.assertGreater(facts["expires_in_s"], 0)
        self.assertNotIn(Del._access, json.dumps(facts))
        self.assertFalse(self.bin._token_facts(Del(), {"jkt": "K" * 43})["bound_to_key"])
        self.assertIsNone(self.bin._token_facts(None, {}))


if __name__ == "__main__":
    unittest.main()
