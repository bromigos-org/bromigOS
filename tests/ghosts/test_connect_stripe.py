"""`bromigos connect stripe`: a company's Stripe test key, read hidden, refused here when it is a
live key or no test key, proved against a stand-in for Stripe's API, then handed to the lab's
receiver (the stand-in store, fake_command.py). The key is never printed.

    PYTHONPATH=lib python3 -m unittest discover -s tests/ghosts -p test_connect_stripe.py

The stand-in for Stripe (StripeStandIn) serves only GET /v1/balance and refuses what Stripe
refuses. Each answer, and where it comes from (Stripe's API as of version 2026-12-16, the version
its balance page names; pages read 2026-12-27):

  * an unknown route, with or without a key: 404, body NO_ROUTE. Recorded from
    https://api.stripe.com/v1/no_such_route on 2026-12-27 (GET, no Authorization header): Stripe
    checks the route before the key.
  * GET /v1/balance with no key: 401, the `www-authenticate: Basic realm="Stripe"` header and body
    NO_KEY. Recorded from https://api.stripe.com/v1/balance on 2026-12-27 (GET, no Authorization).
  * a key Stripe doesn't know: 401, an invalid_request_error. https://docs.stripe.com/keys ("If a
    request doesn't include a valid key, Stripe returns an invalid request error") and
    https://docs.stripe.com/api/errors (401: "No valid API key provided").
  * a restricted key without the balance permission: 403, an invalid_request_error.
    https://docs.stripe.com/api/errors (403: "The API key doesn't have permissions to perform the
    request"; the error types listed there, of which invalid_request_error fits) and
    https://docs.stripe.com/error-handling?lang=python, "Permission errors" (a restricted key used
    for what it has no access to).
  * another method on /v1/balance: 404 in NO_ROUTE's shape. Not recorded (this machine may only
    GET Stripe); https://docs.stripe.com/api/balance/balance_retrieve documents GET alone.
  * a known key: 200 and the balance object of
    https://docs.stripe.com/api/balance/balance_retrieve. `livemode` is false, as for every
    sandbox key; `live_balance` makes it answer true, as Stripe's live mode does, for the check
    that refuses a balance that isn't in test mode. Bearer and Basic auth are both taken, as
    https://docs.stripe.com/api/authentication says.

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
NO_ROUTE = {"error": {"message": "Unrecognized request URL (GET: /v1/no_such_route). Please see https://stripe.com/docs or we can "
                                 "help at https://support.stripe.com/.",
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
        self.live_balance = False  # answer the balance with "livemode": true, as Stripe's live mode does
        # Failures of the network between here and Stripe, never Stripe's own answers (Stripe's API
        # documents no redirect for GET /v1/balance): a proxy that sends the request elsewhere, and
        # an answer cut off before its end (a dropped connection).
        self.redirect_to = None   # answer 302 with this Location
        self.truncate = None      # answer this status chunked, promise a 500-byte chunk, send 15 bytes, close
        self.short_length = False  # send the whole balance, but promise 100 bytes more in Content-Length, close
        self.padded = 0           # pad the balance's JSON with this many spaces (an answer too long to take)
        self.reflect = None       # answer 500 with this text as the error's type (a body echoing the key back)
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
                if stand_in.redirect_to:
                    self.send_response(302)
                    self.send_header("Location", stand_in.redirect_to)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                elif stand_in.truncate:
                    self.send_response(stand_in.truncate)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Transfer-Encoding", "chunked")
                    self.end_headers()
                    self.wfile.write(b'1f4\r\n{"object": "bal')     # a chunk of 500 bytes, cut off after 15
                    self.wfile.flush()
                    self.close_connection = True
                elif stand_in.short_length:
                    raw = json.dumps(BALANCE).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raw) + 100))
                    self.end_headers()
                    self.wfile.write(raw)
                    self.wfile.flush()
                    self.close_connection = True
                elif stand_in.reflect:
                    self.answer(500, {"error": {"message": "reflected", "type": stand_in.reflect}})
                elif stand_in.padded:
                    raw = json.dumps(BALANCE).encode() + b" " * stand_in.padded
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                elif self.command != "GET" or path != "/v1/balance":
                    self.answer(404, {"error": {"message": NO_ROUTE["error"]["message"].replace("GET: /v1/no_such_route",
                                                                                                f"{self.command}: {path}"),
                                                "type": "invalid_request_error"}})
                elif key is None:
                    self.answer(401, NO_KEY, [("www-authenticate", 'Basic realm="Stripe"')])
                elif key not in stand_in.keys:
                    masked = key[:8] + "*" * 4 + key[-4:] if len(key) > 12 else "****"
                    self.answer(401, {"error": {"message": f"Invalid API Key provided: {masked}", "type": "invalid_request_error"}},
                                [("www-authenticate", 'Basic realm="Stripe"')])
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
                    self.answer(200, dict(BALANCE, livemode=stand_in.live_balance))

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

    def test_stand_in_refuses_an_unknown_route_like_stripe_with_or_without_a_key(self):
        self.assertEqual(self.get("/v1/no_such_route"), (404, NO_ROUTE))
        self.assertEqual(self.get("/v1/no_such_route", "Bearer " + UNKNOWN_KEY), (404, NO_ROUTE))

    def test_stand_in_answers_a_live_balance_only_when_asked(self):
        self.assertIs(self.get("/v1/balance", "Bearer " + TEST_KEY)[1]["livemode"], False)
        self.stripe.live_balance = True
        self.assertIs(self.get("/v1/balance", "Bearer " + TEST_KEY)[1]["livemode"], True)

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
        self.stripe.live_balance = True
        code, out, err = self.run_connect("stripe", "--company", "example-co", stdin=Pipe(TEST_KEY + "\n"))
        self.assertEqual(code, G.DENIED, out)
        self.assertIn("Stripe says this key is not in test mode. Nothing was stored", err)
        self.assertEqual(self.stripe.seen, [("GET", "/v1/balance", TEST_KEY)])
        self.assertEqual(self.lab_heard(), [])
        self.assertFalse(self.store.command.tools)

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

    def test_a_key_typed_as_an_argument_is_refused_and_not_printed(self):
        """A key put on the command line by mistake (alone, after an option, or as --company's
        value) is refused, and none of it is echoed back."""
        for argv in (["--company", "example-co", TEST_KEY], ["--company", "example-co", "--key=" + TEST_KEY],
                     ["--company", "example-co", "--key", TEST_KEY], [TEST_KEY, "--company", "example-co"],
                     ["--company", TEST_KEY], ["--company", "example-co", LIVE_KEYS[0]]):
            code, out, err = self.run_connect("stripe", *argv)
            self.assertEqual(code, G.BAD, argv)
            for key in (TEST_KEY, LIVE_KEYS[0]):
                self.assertNotIn(key[8:16], out + err, argv)
        self.assertEqual(self.stripe.seen, [])
        self.assertEqual(self.lab_heard(), [])

    def test_a_redirect_does_not_carry_the_key_and_is_not_stored(self):
        elsewhere = StripeStandIn()
        self.addCleanup(elsewhere.close)
        self.stripe.redirect_to = elsewhere.url + "/v1/balance"
        code, _out, err = self.run_connect("stripe", "--company", "example-co", stdin=Pipe(TEST_KEY + "\n"))
        self.assertEqual(code, G.DENIED, err)
        self.assertIn("HTTP 302", err)
        self.assertEqual(elsewhere.seen, [])
        self.assertFalse(self.store.command.tools)
        self.assertNotIn(TEST_KEY, err)

    def test_a_redirect_to_another_host_is_not_followed_by_the_check(self):
        elsewhere = StripeStandIn()
        self.addCleanup(elsewhere.close)
        self.stripe.redirect_to = elsewhere.url + "/v1/balance"
        ok, why = SK.accepts(RESTRICTED_KEY, base=self.stripe.url)
        self.assertFalse(ok)
        self.assertIn("302", why)
        self.assertEqual(elsewhere.seen, [])

    def test_a_cut_off_balance_is_not_stored(self):
        self.stripe.truncate = 200
        code, _out, err = self.run_connect("stripe", "--company", "example-co", stdin=Pipe(TEST_KEY + "\n"))
        self.assertEqual(code, G.DENIED, err)
        self.assertIn("cut off", err)
        self.assertFalse(self.store.command.tools)
        self.assertNotIn(TEST_KEY, err)

    def test_a_cut_off_refusal_is_not_stored(self):
        self.stripe.truncate = 401
        code, _out, err = self.run_connect("stripe", "--company", "example-co", stdin=Pipe(TEST_KEY + "\n"))
        self.assertEqual(code, G.DENIED, err)
        self.assertIn("401", err)
        self.assertFalse(self.store.command.tools)

    def test_a_balance_short_of_its_content_length_is_not_stored(self):
        """The whole balance arrives, but fewer bytes than Content-Length promised: the answer is
        incomplete, so the key is not taken as proved."""
        self.stripe.short_length = True
        code, _out, err = self.run_connect("stripe", "--company", "example-co", stdin=Pipe(TEST_KEY + "\n"))
        self.assertEqual(code, G.DENIED, err)
        self.assertIn("cut off", err)
        self.assertFalse(self.store.command.tools)

    def test_a_balance_too_long_to_take_is_not_stored(self):
        self.stripe.padded = 70000
        code, _out, err = self.run_connect("stripe", "--company", "example-co", stdin=Pipe(TEST_KEY + "\n"))
        self.assertEqual(code, G.DENIED, err)
        self.assertIn("too long", err)
        self.assertFalse(self.store.command.tools)

    def test_a_key_reflected_in_the_error_type_is_not_printed(self):
        lower = "sk" + "_test_" + "reflectedkey" * 3
        self.stripe.keys[lower] = "full"
        self.stripe.reflect = lower
        code, _out, err = self.run_connect("stripe", "--company", "example-co", stdin=Pipe(lower + "\n"))
        self.assertEqual(code, G.DENIED, err)
        self.assertIn("HTTP 500", err)
        self.assertNotIn("reflectedkey", err)
        self.assertFalse(self.store.command.tools)

    def test_a_malformed_error_type_is_not_stored(self):
        """A type that is an array or an object (not a string, as Stripe documents it) is a
        refusal like any other, never a crash."""
        for bad in (["api_error"], {"api_error": 1}):
            self.stripe.reflect = bad
            code, _out, err = self.run_connect("stripe", "--company", "example-co", stdin=Pipe(TEST_KEY + "\n"))
            self.assertEqual(code, G.DENIED, err)
            self.assertIn("Stripe answered HTTP 500, so the key wasn't proved", err)
            self.assertFalse(self.store.command.tools)

    def test_a_known_error_type_is_named(self):
        self.stripe.reflect = "api_error"
        ok, why = SK.accepts(TEST_KEY, base=self.stripe.url)
        self.assertEqual((ok, why), (False, "Stripe answered HTTP 500 (api_error), so the key wasn't proved"))

    def test_another_companys_key_is_checked_then_refused_by_the_lab(self):
        code, _out, err = self.run_connect("stripe", "--company", "other-co", stdin=Pipe(TEST_KEY + "\n"))
        self.assertNotEqual(code, G.OK)
        self.assertFalse(self.store.command.tools)
        self.assertNotIn(TEST_KEY, err)
