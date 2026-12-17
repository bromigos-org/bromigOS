"""`bromigos connect stripe`: a company's Stripe test key, checked with a stand-in for Stripe, then
handed to the stand-in lab receiver (fake_command.py). No key is ever printed or put in an argument.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_connect_stripe.py

The stand-in for Stripe is a local HTTP server that answers as Stripe's API reference says
(read 2026-12-17): https://docs.stripe.com/api/authentication (HTTP Basic auth, the key as the
user name; no key or an unknown key: 401), https://docs.stripe.com/api/balance/balance_retrieve
(GET /v1/balance answers a `balance` object with `livemode`), https://docs.stripe.com/api/errors
(403 when the key may not make the request; an unknown route or verb: 404). Every error body has
Stripe's shape, {"error": {"type", "message"}}, and the message quotes the key's ends, as Stripe's
does. The live service is never called.

The keys are made here from pieces, so no whole key is written in this file.
"""
import base64
import contextlib
import getpass
import io
import json
import socket
import threading
import time
import warnings
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from test_connect import CONNECT
from test_ghosts import Base, G  # noqa: F401

import bromigos_stripe_connect as SK

TEST_KEY = "sk_" + "test_" + "51Example" + "Ab3x" * 20 + "Q9wz"
RESTRICTED_KEY = "rk_" + "test_" + "51Example" + "Rr7y" * 20 + "K2mn"
NO_BALANCE_KEY = "rk_" + "test_" + "51Example" + "Nb0p" * 20 + "L5tu"
UNKNOWN_KEY = "sk_" + "test_" + "51Example" + "Zz9z" * 20 + "Gone"
LIVE_KEYS = ("sk_" + "live_" + "51Example" + "Lv1x" * 20 + "R3al", "rk_" + "live_" + "51Example" + "Lv2y" * 20 + "R4al")
PUBLISHABLE = "pk_" + "test_" + "51Example" + "Pb4q" * 20 + "Op3n"


class FakeStripe(ThreadingHTTPServer):
    """api.stripe.com's GET /v1/balance, and its refusals, on 127.0.0.1."""

    def __init__(self):
        super().__init__(("127.0.0.1", 0), StripeHandler)
        self.known = {TEST_KEY: "full", RESTRICTED_KEY: "full", NO_BALANCE_KEY: "no_balance"}
        self.requests = []          # (method, path, the key it carried), in order
        self.schemes = []           # the Authorization scheme of each request ("Basic", "Bearer", "")
        self.answer_status = None   # set to answer every request with this status (a 5xx, a 429)
        self.redirect_to = None     # set to an address: answer every request with a 302 there
        self.cut_off = False        # True: promise a longer body than is sent, then close
        self.oversized = False      # True: a whole balance padded past SK.MAX_ANSWER, with its length
        self.endless = False        # True: no length, and bytes until the client hangs up
        self.trickle = False        # True: no length, one byte every tenth of a second
        self.balance_override = None
        self.raw_balance = None
        self.length_override = None
        self.late_eof = False
        self.closed_late = threading.Event()
        self.thread = threading.Thread(target=self.serve_forever, daemon=True)
        self.thread.start()

    @property
    def base(self):
        return f"http://127.0.0.1:{self.server_address[1]}"

    def stop(self):
        self.shutdown()
        self.server_close()


class StripeHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def key(self):
        """The key from HTTP Basic auth, the key as the user name and no password, as
        https://docs.stripe.com/api/authentication (read 2026-12-17) says requests authenticate.
        Stripe's page also offers a Bearer header for cross-origin requests; bromigos connect
        never sends one, so this stand-in takes Basic alone and treats any other scheme as no
        key (Stripe's 401 "You did not provide an API key."). A client that drifted to another
        scheme fails here."""
        got = self.headers.get("Authorization", "")
        self.server.schemes.append(got.partition(" ")[0])
        if got.startswith("Basic "):
            # RFC 7617 section 2: the credentials are base64 of user-id ":" password; anything
            # else (not base64, no colon) is no credentials at all.
            try:
                user, sep, _password = base64.b64decode(got[len("Basic "):], validate=True).decode().partition(":")
            except ValueError:
                return ""
            return user if sep else ""
        return ""

    def send(self, status, doc):
        raw = json.dumps(doc).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def error(self, status, kind, message):
        self.send(status, {"error": {"type": kind, "message": message}})

    def answer(self, method):
        srv, key = self.server, self.key()
        srv.requests.append((method, self.path, key))
        if srv.redirect_to:
            self.send_response(302)
            self.send_header("Location", srv.redirect_to)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return None
        if srv.cut_off:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", "500")
            self.end_headers()
            self.wfile.write(b'{"object": "bal')
            self.close_connection = True
            return None
        if srv.oversized:
            raw = json.dumps({"object": "balance", "livemode": False, "available": [], "pending": [],
                              "pad": "x" * (SK.MAX_ANSWER + 10)}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            with contextlib.suppress(OSError):
                self.wfile.write(raw)
            return None
        if srv.endless or srv.trickle:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.close_connection = True
            with contextlib.suppress(OSError):
                self.wfile.write(b'{"object": "balance", "livemode": false, "pad": "')
                for _ in range(100000 if srv.endless else 100):
                    self.wfile.write(b"x" * 4096 if srv.endless else b"x")
                    self.wfile.flush()
                    if srv.trickle:
                        time.sleep(0.1)
            return None
        if srv.answer_status:
            return self.error(srv.answer_status, "api_error", "Something went wrong on Stripe's end.")
        if not key:
            return self.error(401, "invalid_request_error", "You did not provide an API key.")
        if key not in srv.known:
            return self.error(401, "invalid_request_error", f"Invalid API Key provided: {key[:8]}****{key[-4:]}")
        if (method, self.path) != ("GET", "/v1/balance"):
            return self.error(404, "invalid_request_error", f"Unrecognized request URL ({method}: {self.path}).")
        if srv.known[key] == "no_balance":
            return self.error(403, "invalid_request_error",
                              f"The provided key '{key[:8]}***{key[-4:]}' does not have the required permissions for this endpoint.")
        balance = {"object": "balance", "livemode": False,
                   "available": [{"amount": 0, "currency": "usd", "source_types": {"card": 0}}],
                   "pending": [{"amount": 0, "currency": "usd", "source_types": {"card": 0}}]}
        if srv.raw_balance is not None or srv.length_override is not None or srv.late_eof:
            raw = srv.raw_balance if srv.raw_balance is not None else json.dumps(balance).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            if not srv.late_eof:
                self.send_header("Content-Length", srv.length_override or str(len(raw)))
            self.end_headers()
            if srv.late_eof:
                # Each pause is shorter than the client's socket timeout, but together they
                # put EOF past the request deadline. The JSON itself arrives in time.
                time.sleep(0.4)
            self.wfile.write(raw)
            if srv.late_eof:
                time.sleep(0.6)
                srv.closed_late.set()
        else:
            self.send(200, srv.balance_override if srv.balance_override is not None else balance)

    def do_GET(self):
        self.answer("GET")

    def do_POST(self):
        self.answer("POST")


class Pipe(io.StringIO):
    def isatty(self):
        return False


class Tty(io.StringIO):
    def isatty(self):
        return True


class StripeCheck(Base):
    """SK.accepted against the stand-in: Stripe's own answers, reduced to yes or no and a reason."""

    def setUp(self):
        super().setUp()
        self.stripe = FakeStripe()
        self.addCleanup(self.stripe.stop)

    def test_the_call_is_get_balance_with_the_key_as_basic_auth(self):
        self.assertEqual(SK.accepted(TEST_KEY, base=self.stripe.base), (True, ""))
        self.assertEqual(SK.accepted(RESTRICTED_KEY, base=self.stripe.base), (True, ""))
        self.assertEqual(self.stripe.requests, [("GET", "/v1/balance", TEST_KEY), ("GET", "/v1/balance", RESTRICTED_KEY)])
        self.assertEqual(self.stripe.schemes, ["Basic", "Basic"])

    def test_the_stand_in_refuses_what_stripe_refuses(self):
        """No key, another auth scheme, an unknown route or verb: Stripe's refusals (docs/api/errors)."""
        import urllib.error
        import urllib.request

        def status(path="/v1/balance", method="GET", auth=None):
            req = urllib.request.Request(self.stripe.base + path, method=method, headers={"Authorization": auth} if auth else {})
            try:
                with urllib.request.urlopen(req, timeout=5) as answer:
                    return answer.status
            except urllib.error.HTTPError as error:
                return error.code
        basic = "Basic " + base64.b64encode((TEST_KEY + ":").encode()).decode()
        self.assertEqual(status(), 401)
        self.assertEqual(status(auth="Token " + TEST_KEY), 401)
        self.assertEqual(status(auth="Bearer " + TEST_KEY), 401, "a scheme bromigos never sends is no key here")
        self.assertEqual(status(auth="Basic " + base64.b64encode(TEST_KEY.encode()).decode()), 401, "no colon: not Basic credentials")
        self.assertEqual(status(auth="Basic " + TEST_KEY), 401, "not base64")
        self.assertEqual(status(path="/v1/nothing", auth=basic), 404)
        self.assertEqual(status(method="POST", auth=basic), 404)
        self.assertEqual(status(auth=basic), 200)
        self.assertEqual(SK.API, "https://api.stripe.com", "the real Stripe, by default")

    def test_refusals_are_said_without_the_key(self):
        for key, words in ((UNKNOWN_KEY, "doesn't accept this key (401"), (NO_BALANCE_KEY, "may not read the balance (403")):
            ok, why = SK.accepted(key, base=self.stripe.base)
            self.assertFalse(ok, key[-4:])
            self.assertIn(words, why)
            self.assertNotIn(key[-4:], why, "nothing of Stripe's message, which quotes the key's ends")
        for status in (429, 500, 503):
            self.stripe.answer_status = status
            self.assertEqual(SK.accepted(TEST_KEY, base=self.stripe.base), (False, f"Stripe answered {status}, not the balance: try again in a minute"))

    def test_a_live_mode_answer_or_no_answer_is_not_accepted(self):
        class Answer(io.BytesIO):
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False
        live = json.dumps({"object": "balance", "livemode": True, "available": [], "pending": []}).encode()
        ok, why = SK.accepted(TEST_KEY, opener=lambda req, timeout: Answer(live))
        self.assertEqual((ok, "live mode" in why), (False, True))
        with socket.socket() as closed:
            closed.bind(("127.0.0.1", 0))
            port = closed.getsockname()[1]
        ok, why = SK.accepted(TEST_KEY, base=f"http://127.0.0.1:{port}", timeout=2)
        self.assertFalse(ok)
        self.assertIn("couldn't be reached", why)

    def test_a_redirect_is_never_followed_with_the_key(self):
        elsewhere = FakeStripe()
        self.addCleanup(elsewhere.stop)
        self.stripe.redirect_to = elsewhere.base + "/v1/balance"
        ok, why = SK.accepted(TEST_KEY, base=self.stripe.base)
        self.assertFalse(ok)
        self.assertIn("a redirect, which is never followed", why)
        self.assertEqual(len(self.stripe.requests), 1)
        self.assertEqual(elsewhere.requests, [], "the redirect's target never saw the key")

    def test_a_cut_off_answer_is_refused_in_fixed_words(self):
        self.stripe.cut_off = True
        ok, why = SK.accepted(TEST_KEY, base=self.stripe.base)
        self.assertEqual((ok, why), (False, "Stripe's answer was cut off or malformed: try again in a minute"))

    def test_an_answer_too_big_or_endless_is_refused(self):
        for mode in ("oversized", "endless"):
            setattr(self.stripe, mode, True)
            started = time.monotonic()
            ok, why = SK.accepted(TEST_KEY, base=self.stripe.base, timeout=5)
            self.assertEqual((ok, why), (False, "Stripe's answer was too long to be a balance: try again in a minute"), mode)
            self.assertLess(time.monotonic() - started, 5, mode)
            setattr(self.stripe, mode, False)

    def test_an_answer_that_trickles_past_the_time_limit_is_refused(self):
        self.stripe.trickle = True
        started = time.monotonic()
        ok, why = SK.accepted(TEST_KEY, base=self.stripe.base, timeout=1)
        self.assertEqual((ok, why), (False, "Stripe couldn't be reached (no connection, or no answer in time)"))
        self.assertLess(time.monotonic() - started, 3, "the whole read is held to the time limit")

    def test_complete_balance_with_late_eof_is_refused(self):
        self.stripe.late_eof = True
        ok, why = SK.accepted(TEST_KEY, base=self.stripe.base, timeout=0.75)
        self.assertEqual((ok, why), (False, "Stripe couldn't be reached (no connection, or no answer in time)"))
        self.assertFalse(self.stripe.closed_late.is_set(), "the client returned before the server sent EOF")

    def test_the_shape_of_a_test_key(self):
        self.assertEqual(SK.refusal(TEST_KEY), "")
        self.assertEqual(SK.refusal(RESTRICTED_KEY), "")
        for key in LIVE_KEYS:
            self.assertIn("live key", SK.refusal(key))
        self.assertIn("publishable", SK.refusal(PUBLISHABLE))
        for key in ("sk_" + "test_", "sk_" + "test_short", "whsec_" + "x" * 30, "sk_" + "test_" + "a b" * 10):
            self.assertIn("isn't a Stripe test key", SK.refusal(key), key)


class ConnectStripe(Base):
    def setUp(self):
        super().setUp()
        self.stripe = FakeStripe()
        self.addCleanup(self.stripe.stop)
        # The lab's settings name the company's stripe connection, a token (as they name studio).
        self.store.command.tools_names["example-co"]["connections"]["stripe"] = "token"

    def run_stripe(self, *argv, stdin=None, key=None):
        out, err = io.StringIO(), io.StringIO()
        real = SK.accepted
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                mock.patch("sys.stdin", stdin or Pipe((key or "") + "\n")), \
                mock.patch.object(SK, "accepted", lambda k: real(k, base=self.stripe.base)):
            code = CONNECT.main(["stripe", *argv])
        return code, out.getvalue(), err.getvalue()

    def stored(self):
        return self.store.command.tools.get(("example-co", "tool.stripe"))

    def test_a_test_key_stripe_accepts_is_stored_and_never_printed(self):
        asked = []

        def hidden(prompt):
            asked.append(prompt)
            return TEST_KEY + "\n"
        with mock.patch("getpass.getpass", hidden):
            code, out, err = self.run_stripe("--company", "example-co", stdin=Tty(""))
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(asked, ["Stripe test key (not shown): "])
        self.assertEqual(self.stripe.requests, [("GET", "/v1/balance", TEST_KEY)])
        self.assertEqual(self.stored(), {"token": TEST_KEY})
        self.assertIn("Stripe accepts the key (test mode).", out)
        self.assertIn("token ending ••••Q9wz", out)
        self.assertIn("the Stripe test key of example-co connected", out)
        for piece in (TEST_KEY, TEST_KEY[:20], TEST_KEY[20:-4]):
            self.assertNotIn(piece, out + err)

    def test_a_restricted_test_key_from_a_pipe(self):
        code, out, err = self.run_stripe("--company", "example-co", "--no-wait", key=RESTRICTED_KEY)
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.stored(), {"token": RESTRICTED_KEY})
        self.assertNotIn(RESTRICTED_KEY, out + err)

    def test_refuses_to_prompt_if_terminal_echo_cannot_be_disabled(self):
        def visible(_prompt):
            warnings.warn("Can not control echo on the terminal.", getpass.GetPassWarning)
            return TEST_KEY

        with mock.patch("getpass.getpass", visible):
            code, _out, err = self.run_stripe("--company", "example-co", stdin=Tty(""))
        self.assertEqual(code, G.DENIED)
        self.assertIn("can't hide", err)
        self.assertEqual(self.stripe.requests, [])
        self.assertEqual(self.store.requests, [])

    def test_a_live_key_is_refused_before_anything_is_sent(self):
        for key in LIVE_KEYS:
            code, out, err = self.run_stripe("--company", "example-co", key=key)
            self.assertEqual(code, G.DENIED, out + err)
            self.assertIn("that is a live key", err)
            self.assertIn("Nothing was sent to Stripe or the lab", err)
            self.assertNotIn(key, out + err)
        self.assertEqual(self.stripe.requests, [], "Stripe never heard of it")
        self.assertEqual(self.store.requests, [], "the lab received no request at all")
        self.assertIsNone(self.stored(), "the lab never got it")
        self.assertEqual(self.store.command.tools, {})

    def test_a_key_stripe_rejects_is_not_stored(self):
        for key, words in ((UNKNOWN_KEY, "doesn't accept this key"), (NO_BALANCE_KEY, "may not read the balance")):
            code, out, err = self.run_stripe("--company", "example-co", key=key)
            self.assertEqual(code, G.DENIED, out + err)
            self.assertIn(words, err)
            self.assertIn("Nothing was stored.", err)
            self.assertNotIn(key[-4:], out + err)
        self.assertEqual([r[2] for r in self.stripe.requests], [UNKNOWN_KEY, NO_BALANCE_KEY])
        self.assertIsNone(self.stored())
        self.assertEqual(self.store.command.tools, {})

    def test_an_oversized_answer_stores_nothing(self):
        self.stripe.oversized = True
        code, out, err = self.run_stripe("--company", "example-co", key=TEST_KEY)
        self.assertEqual(code, G.DENIED, out + err)
        self.assertIn("too long to be a balance", err)
        self.assertIn("Nothing was stored.", err)
        self.assertIsNone(self.stored())
        self.assertEqual(self.store.command.tools, {})

    def test_an_incomplete_balance_stores_nothing(self):
        # Stripe Balance attributes, API version 2024-06-20:
        # https://docs.stripe.com/api/balance/balance_object
        for fields in ({}, {"available": []}, {"pending": []},
                       {"available": {}, "pending": []},
                       {"available": [], "pending": [{"currency": "usd"}]}):
            with self.subTest(fields=fields):
                self.stripe.balance_override = {"object": "balance", "livemode": False, **fields}
                code, _out, err = self.run_stripe("--company", "example-co", key=TEST_KEY)
                self.assertEqual(code, G.DENIED)
                self.assertIn("wasn't a balance", err)
                self.assertEqual(self.store.requests, [])

    def test_a_malformed_content_length_stores_nothing(self):
        self.stripe.length_override = "9" * 5000
        code, _out, err = self.run_stripe("--company", "example-co", key=TEST_KEY)
        self.assertEqual(code, G.DENIED)
        self.assertIn("cut off or malformed", err)
        self.assertEqual(self.store.requests, [])

    def test_deeply_nested_json_stores_nothing(self):
        self.stripe.raw_balance = b"[" * 20000 + b"0" + b"]" * 20000
        code, _out, err = self.run_stripe("--company", "example-co", key=TEST_KEY)
        self.assertEqual(code, G.DENIED)
        self.assertIn("wasn't a balance", err)
        self.assertEqual(self.store.requests, [])

    def test_not_a_test_key_or_wrong_options_send_nothing(self):
        for argv, key in ((("--company", "example-co"), PUBLISHABLE), (("--company", "example-co"), "not-a-stripe-key"),
                          (("--company", "example-co", "--name", "studio"), TEST_KEY),
                          (("--company", "example-co", "--test"), TEST_KEY), ((), TEST_KEY),
                          (("--company", "example-co", "--key", TEST_KEY), TEST_KEY)):
            code, out, err = self.run_stripe(*argv, key=key)
            self.assertNotEqual(code, 0, argv)
            self.assertNotIn(TEST_KEY, out + err)
        self.assertEqual(self.stripe.requests, [])
        self.assertEqual(self.store.command.tools, {})

    def test_a_key_passed_as_an_argument_is_never_echoed(self):
        for argv in ((TEST_KEY,), ("--company", "example-co", TEST_KEY), ("--company", "example-co", "--no-wait", TEST_KEY)):
            code, out, err = self.run_stripe(*argv, key=TEST_KEY)
            self.assertEqual(code, G.BAD, argv)
            self.assertIn("not shown, in case it was the key", err)
            for piece in (TEST_KEY[:8], TEST_KEY[:12], TEST_KEY[-4:]):
                self.assertNotIn(piece, out + err, argv)
        self.assertEqual(self.stripe.requests, [])
        self.assertEqual(self.store.requests, [])

    def test_a_lab_without_a_stripe_connection_says_so(self):
        del self.store.command.tools_names["example-co"]["connections"]["stripe"]
        code, _out, err = self.run_stripe("--company", "example-co", key=TEST_KEY)
        self.assertNotEqual(code, 0)
        self.assertIn("no connection 'stripe'", err)
        self.assertEqual(self.store.command.tools, {})

    def test_the_help_names_it(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(CONNECT.main(["--help"]), 0)
        self.assertIn("bromigos connect stripe --company NAME", out.getvalue())
