"""`bromigos connect stripe`: a company's Stripe test key, read hidden, refused here when it is a
live key or no test key, proved against a stand-in for Stripe's API, then handed to the lab's
receiver (the stand-in store, fake_command.py). The key is never printed.

    PYTHONPATH=lib python3 -m unittest discover -s tests/ghosts -p test_connect_stripe.py

The stand-in for Stripe (StripeStandIn) serves only GET /v1/balance and refuses what Stripe
refuses, after Stripe's documentation (read 2026-12-27): https://docs.stripe.com/api/authentication
(Bearer or Basic auth with the secret key), https://docs.stripe.com/api/balance/balance_retrieve
(the balance object, `"livemode": false` in a sandbox), https://docs.stripe.com/api/errors (401 no
valid key, 403 a key without the permission) and https://docs.stripe.com/keys (an unknown key is an
invalid_request_error). Its answer to a request with no key is NO_KEY, recorded from
https://api.stripe.com/v1/balance on 2026-12-27 (GET with no Authorization header: 401, the
`www-authenticate: Basic realm="Stripe"` header and this body). Its answer to another route is
mirrored from the same error shape, not recorded.

The keys are made up and put together at run time, so no key-shaped text sits in this file.
"""
import base64
import contextlib
import io
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

import bromigos_stripe_connect as SK
from test_connect import CONNECT
from test_ghosts import Base, G  # noqa: F401

# Made-up keys, assembled here so that no key-shaped literal is in the source.
TEST_KEY = "sk" + "_test_" + "Ex4mple" * 4 + "wxyz"
RESTRICTED_KEY = "rk" + "_test_" + "Ex4mple" * 4 + "rstu"
RESTRICTED_NO_BALANCE = "rk" + "_test_" + "N0balance" * 3 + "abcd"
UNKNOWN_KEY = "sk" + "_test_" + "Unkn0wn" * 4 + "zzzz"
LIVE_KEYS = ("sk" + "_live_" + "Ex4mple" * 4 + "wxyz", "rk" + "_live_" + "Ex4mple" * 4 + "wxyz")
PUBLISHABLE_KEY = "pk" + "_test_" + "Ex4mple" * 4 + "wxyz"

NO_KEY = {"error": {"message": "You did not provide an API key. You need to provide your API key in the Authorization header, using "
                               "Bearer auth (e.g. 'Authorization: Bearer YOUR_SECRET_KEY'). See https://stripe.com/docs/api#authentication "
                               "for details, or we can help at https://support.stripe.com/.",
                    "type": "invalid_request_error"}}
BALANCE = {"object": "balance", "available": [{"amount": 0, "currency": "usd", "source_types": {"card": 0}}],
           "connect_reserved": [{"amount": 0, "currency": "usd"}], "livemode": False,
           "pending": [{"amount": 0, "currency": "usd", "source_types": {"card": 0}}]}


class StripeStandIn:
    """A stand-in for api.stripe.com: GET /v1/balance only, for the keys it knows."""

    def __init__(self):
        self.keys = {TEST_KEY: "full", RESTRICTED_KEY: "full", RESTRICTED_NO_BALANCE: "no_balance"}
        self.seen = []           # (method, path, the key it was sent, or None)
        self.not_balance = False  # answer 200 with a page that isn't Stripe's (a captive portal)
        stand_in = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_a):
                pass

            def answer(self, status, doc, headers=()):
                raw = json.dumps(doc).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                for k, v in headers:
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def key(self):
                auth = self.headers.get("Authorization", "")
                if auth.startswith("Bearer "):
                    return auth[7:]
                if auth.startswith("Basic "):
                    try:
                        return base64.b64decode(auth[6:]).decode().split(":", 1)[0]
                    except ValueError:
                        return ""
                return None

            def handle_any(self):
                key = self.key()
                path = self.path.split("?", 1)[0]
                stand_in.seen.append((self.command, path, key))
                if key is None:
                    self.answer(401, NO_KEY, [("www-authenticate", 'Basic realm="Stripe"')])
                elif key not in stand_in.keys:
                    masked = key[:8] + "*" * 4 + key[-4:] if len(key) > 12 else "****"
                    self.answer(401, {"error": {"message": f"Invalid API Key provided: {masked}", "type": "invalid_request_error"}},
                                [("www-authenticate", 'Basic realm="Stripe"')])
                elif self.command != "GET" or path != "/v1/balance":
                    self.answer(404, {"error": {"message": f"Unrecognized request URL ({self.command}: {path}).",
                                                "type": "invalid_request_error"}})
                elif stand_in.keys[key] == "no_balance":
                    self.answer(403, {"error": {"message": "The provided key does not have the required permissions for this endpoint.",
                                                "type": "invalid_request_error"}})
                elif stand_in.not_balance:
                    raw = b"<html>Sign in to the network</html>"
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                else:
                    self.answer(200, BALANCE)

            do_GET = do_POST = do_DELETE = handle_any

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


class Pipe(io.StringIO):
    def isatty(self):
        return False


class Tty(io.StringIO):
    def isatty(self):
        return True


class StandIn(Base):
    """The stand-in refuses what Stripe refuses."""

    def setUp(self):
        super().setUp()
        self.stripe = StripeStandIn()
        self.addCleanup(self.stripe.close)

    def get(self, path, auth=None, method="GET"):
        import urllib.error
        import urllib.request
        req = urllib.request.Request(self.stripe.url + path, method=method, headers={"Authorization": auth} if auth else {})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_stand_in_refuses_no_key_like_stripe(self):
        self.assertEqual(self.get("/v1/balance"), (401, NO_KEY))

    def test_stand_in_refuses_an_unknown_key(self):
        status, doc = self.get("/v1/balance", "Bearer " + UNKNOWN_KEY)
        self.assertEqual((status, doc["error"]["type"]), (401, "invalid_request_error"))
        self.assertNotIn(UNKNOWN_KEY, json.dumps(doc))

    def test_stand_in_serves_only_the_balance_read(self):
        self.assertEqual(self.get("/v1/charges", "Bearer " + TEST_KEY)[0], 404)
        self.assertEqual(self.get("/v1/balance", "Bearer " + TEST_KEY, method="POST")[0], 404)
        self.assertEqual(self.get("/v1/balance", "Bearer " + RESTRICTED_NO_BALANCE)[0], 403)
        status, doc = self.get("/v1/balance", "Basic " + base64.b64encode((TEST_KEY + ":").encode()).decode())
        self.assertEqual((status, doc["object"], doc["livemode"]), (200, "balance", False))


class ConnectStripe(Base):
    def setUp(self):
        super().setUp()
        self.stripe = StripeStandIn()
        self.addCleanup(self.stripe.close)
        p = mock.patch.object(SK, "API", self.stripe.url)
        p.start()
        self.addCleanup(p.stop)
        # The lab's settings name the company's stripe_test connection, which takes a token.
        self.store.command.tools_names["example-co"]["connections"]["stripe_test"] = "token"

    def run_connect(self, *argv, stdin=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch("sys.stdin", stdin or Pipe("")):
            code = CONNECT.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def lab_heard(self):
        return [p for p, _h in self.store.requests if "/v1/connect/" in p]

    def test_a_test_key_stripe_accepts_is_stored_and_never_printed(self):
        asked = []

        def hidden(prompt):
            asked.append(prompt)
            return TEST_KEY + "\n"
        with mock.patch("getpass.getpass", hidden):
            code, out, err = self.run_connect("stripe", "--company", "example-co", stdin=Tty(""))
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(asked, ["Stripe test key (not shown): "])
        self.assertEqual(self.store.command.tools[("example-co", "tool.stripe_test")], {"token": TEST_KEY})
        self.assertEqual(self.stripe.seen, [("GET", "/v1/balance", TEST_KEY)])
        self.assertIn("Stripe accepts it, in test mode.", out)
        self.assertIn("token ending ••••wxyz", out)
        self.assertIn("Connected: the lab reports the Stripe test key of example-co connected", out)
        self.assertNotIn(TEST_KEY, out + err)
        self.assertNotIn(TEST_KEY[8:-4], out + err)

    def test_a_restricted_test_key_from_a_pipe_is_stored(self):
        code, out, err = self.run_connect("stripe", "--company", "example-co", "--no-wait", stdin=Pipe(RESTRICTED_KEY + "\n"))
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.store.command.tools[("example-co", "tool.stripe_test")], {"token": RESTRICTED_KEY})
        self.assertNotIn("Waiting", out)
        self.assertNotIn(RESTRICTED_KEY, out + err)

    def test_a_live_key_is_refused_before_anything_is_sent(self):
        for key in LIVE_KEYS:
            code, out, err = self.run_connect("stripe", "--company", "example-co", stdin=Pipe(key + "\n"))
            self.assertEqual(code, G.BAD, err)
            self.assertIn("that is a live key", err)
            self.assertIn("Nothing was sent or stored", err)
            self.assertNotIn(key, out + err)
        self.assertEqual(self.stripe.seen, [])
        self.assertEqual(self.lab_heard(), [])
        self.assertFalse(self.store.command.tools)

    def test_anything_but_a_secret_test_key_is_refused_before_anything_is_sent(self):
        for value, said in ((PUBLISHABLE_KEY, "publishable key"), ("whsec" + "_" + "Ex4mple" * 4, "isn't a Stripe secret test key"),
                            ("sk" + "_test_" + "short", "isn't a Stripe secret test key")):
            code, out, err = self.run_connect("stripe", "--company", "example-co", stdin=Pipe(value + "\n"))
            self.assertEqual(code, G.BAD, err)
            self.assertIn(said, err)
            self.assertNotIn(value, out + err)
        self.assertEqual(self.stripe.seen, [])
        self.assertEqual(self.lab_heard(), [])
        self.assertFalse(self.store.command.tools)

    def test_a_key_stripe_rejects_is_not_stored(self):
        code, out, err = self.run_connect("stripe", "--company", "example-co", stdin=Pipe(UNKNOWN_KEY + "\n"))
        self.assertEqual(code, G.DENIED, out)
        self.assertIn("Stripe doesn't accept this key (401", err)
        self.assertIn("Nothing was stored", err)
        self.assertEqual(self.stripe.seen, [("GET", "/v1/balance", UNKNOWN_KEY)])
        self.assertEqual(self.lab_heard(), [])
        self.assertFalse(self.store.command.tools)
        self.assertNotIn(UNKNOWN_KEY, out + err)
        self.assertNotIn(UNKNOWN_KEY[-4:] + ".", err)   # Stripe's own message, which repeats part of the key, isn't passed on

    def test_a_key_without_the_balance_read_is_not_stored(self):
        code, _out, err = self.run_connect("stripe", "--company", "example-co", stdin=Pipe(RESTRICTED_NO_BALANCE + "\n"))
        self.assertEqual(code, G.DENIED)
        self.assertIn("(403)", err)
        self.assertFalse(self.store.command.tools)

    def test_an_answer_that_is_not_stripes_balance_is_not_stored(self):
        self.stripe.not_balance = True
        code, _out, err = self.run_connect("stripe", "--company", "example-co", stdin=Pipe(TEST_KEY + "\n"))
        self.assertEqual(code, G.DENIED)
        self.assertIn("wasn't a balance", err)
        self.assertFalse(self.store.command.tools)

    def test_a_balance_in_live_mode_is_not_stored(self):
        live = dict(BALANCE, livemode=True)
        with mock.patch.object(SK.json, "loads", lambda _raw: live):
            ok, why = SK.accepts(TEST_KEY, base=self.stripe.url)
        self.assertEqual((ok, why), (False, "Stripe says this key is not in test mode"))

    def test_stripe_unreachable_is_not_stored(self):
        self.stripe.close()
        code, _out, err = self.run_connect("stripe", "--company", "example-co", stdin=Pipe(TEST_KEY + "\n"))
        self.assertEqual(code, G.DENIED)
        self.assertIn("Stripe couldn't be reached", err)
        self.assertNotIn(TEST_KEY, err)
        self.assertFalse(self.store.command.tools)

    def test_options(self):
        self.assertEqual(self.run_connect("stripe")[0], G.BAD)                                      # no company
        self.assertEqual(self.run_connect("stripe", "--company", "example-co", "--key", TEST_KEY)[0], G.BAD)  # a key is never an option
        self.assertEqual(self.stripe.seen, [])
        self.assertFalse(self.store.command.tools)

    def test_another_companys_key_is_checked_then_refused_by_the_lab(self):
        code, _out, err = self.run_connect("stripe", "--company", "other-co", stdin=Pipe(TEST_KEY + "\n"))
        self.assertNotEqual(code, G.OK)
        self.assertFalse(self.store.command.tools)
        self.assertNotIn(TEST_KEY, err)
