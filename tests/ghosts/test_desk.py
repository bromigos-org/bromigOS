"""`bromigos desk sign-in`: the owner's one command to sign VECTOR's Google seat in on its desk,
against a stand-in store and a stand-in live view (no network).

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_desk.py
"""
import contextlib
import importlib.machinery
import importlib.util
import io
import pathlib
import sys
import unittest
import urllib.parse

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "lib"))

import bromigos_ghosts as G  # noqa: E402


def load_desk():
    loader = importlib.machinery.SourceFileLoader("desk_cli", str(REPO / "bin" / "bromigos-desk"))
    spec = importlib.util.spec_from_loader("desk_cli", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


DESK = load_desk()
RID = "dsr_" + "a" * 24
VIEW = "https://desk.example.test"


class Store:
    def __init__(self, states=("queued", "carried"), refuse=None):
        self.sent, self.states, self.refuse = [], list(states), refuse

    def send(self, method, path, body, params=None):
        self.sent.append((method, path, body))
        if path.endswith("/desk/requests"):
            if self.refuse:
                raise self.refuse
            return {"status": "queued", "request_id": RID, "state": "queued",
                    "say": "Starting VECTOR's desk with no call, for its seat's sign-in: its machine is up in a few minutes."}
        if path.endswith("/desk/grant"):
            return {"grant": f"g-{body['kind']}+/=", "sig": "ed25519:s+/=", "view": VIEW}
        raise AssertionError(path)

    def get(self, path, params=None, cached=True):
        assert path == f"/v1/t/example-co/desk/requests/{RID}" and cached is False
        state = self.states.pop(0) if len(self.states) > 1 else self.states[0]
        return {"state": state, "line": {"queued": "", "carried": "Asked GitHub to start VECTOR's desk for its seat's sign-in.",
                                         "refused": "The events App needs Actions write."}.get(state, "")}


class View:
    def __init__(self, desks, signs_in=True):
        self.desks, self.signs_in, self.grants = list(desks), signs_in, []

    def __call__(self, base):
        assert base == VIEW
        return self

    def sign_in(self, grant):
        self.grants.append(grant)
        return self.signs_in

    def desk(self):
        return self.desks.pop(0) if len(self.desks) > 1 else self.desks[0]


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


def sign_in_desk(seat, state="signing in"):
    return {"mode": "sign_in", "state": state, "seat": seat, "business": "example-co"}


class SignIn(unittest.TestCase):
    def run_it(self, store, view, *argv, opened=None):
        clock, out, err = Clock(), io.StringIO(), io.StringIO()
        opened = [] if opened is None else opened
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = DESK.sign_in(list(argv) or ["--company", "example-co"], store=store,
                                open_browser=lambda url: opened.append(url) or True, make_view=view, sleep=clock.sleep, clock=clock)
        return code, out.getvalue(), err.getvalue(), opened

    def test_it_starts_a_sign_in_desk_opens_the_wheel_and_waits_for_the_seat(self):
        store = Store()
        view = View([{"state": "away"}, sign_in_desk("signing_in"), sign_in_desk("signing_in"), sign_in_desk("signed_in", "signed in")])
        code, out, err, opened = self.run_it(store, view)
        self.assertEqual((code, err), (0, ""), out)
        method, path, body = store.sent[0]
        self.assertEqual((method, path, body["action"], body["mode"], body["schema"]), ("POST", "/v1/t/example-co/desk/requests", "start", "sign_in", 1))
        self.assertRegex(body["key"], r"^[0-9a-f]{32}$")
        self.assertEqual([b["kind"] for _m, p, b in store.sent if p.endswith("/desk/grant")], ["wheel", "view"])
        # the browser gets the wheel grant in the fragment, encoded; this command reads with a view grant of its own
        (url,) = opened
        frag = urllib.parse.parse_qs(urllib.parse.urlsplit(url).fragment)
        self.assertEqual((url.split("#")[0], frag["grant"], frag["sig"]), (VIEW + "/", ["g-wheel+/="], ["ed25519:s+/="]))
        self.assertEqual(view.grants[0]["grant"], "g-view+/=")
        for words in ("for its seat's sign-in", "Asked GitHub", "Waiting for the desk's machine", "Google's sign-in is open",
                      "Done: VECTOR's seat is signed in"):
            self.assertIn(words, out)
        self.assertEqual(out.count("Google's sign-in is open"), 1, "each change once")

    def test_no_browser_prints_the_address(self):
        code, out, _err, opened = self.run_it(Store(), View([sign_in_desk("signed_in", "signed in")]), "--company", "example-co", "--no-browser")
        self.assertEqual((code, opened), (0, []))
        self.assertIn(VIEW + "/#grant=", out)

    def test_a_seat_not_signed_in_in_time_or_a_closed_desk_fails(self):
        code, _out, err, _o = self.run_it(Store(), View([sign_in_desk("signing_in")]), "--company", "example-co", "--wait", "5")
        self.assertEqual(code, DESK.FAILED)
        self.assertIn("wasn't signed in within 5 minutes", err)
        code, out, _err, _o = self.run_it(Store(), View([sign_in_desk("unknown", "not signed in")]))
        self.assertEqual(code, DESK.FAILED, out)

    def test_the_labs_refusal_is_said(self):
        code, _out, err, opened = self.run_it(Store(states=("queued", "refused")), View([{}]))
        self.assertEqual((code, opened), (DESK.FAILED, []))
        self.assertIn("the lab refused the start: The events App needs Actions write.", err)

    def test_a_desk_run_that_failed_is_said_in_one_line_not_waited_on(self):
        """2026-12-09: the run failed 20 s in, and this said "Waiting for the desk's machine to come up" on. The broker
        refuses the request with the run's error; the wait reads it while the machine isn't up and stops at once."""
        line = ("VECTOR's desk didn't start: its run failed in Prepare the call: bromigos-lab-events[bot] may start VECTOR's desk "
                "only for an owner's start from the app, and its request is another company's.")
        store = Store(states=("queued", "carried", "carried", "run_failed"))
        real = store.get

        def get(path, params=None, cached=True):
            found = real(path, params, cached)
            return {"state": "refused", "line": line} if found["state"] == "run_failed" else found

        store.get = get
        clock = Clock()
        view = View([{"state": "away"}])
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = DESK.sign_in(["--company", "example-co", "--no-browser"], store=store, make_view=view, sleep=clock.sleep, clock=clock)
        self.assertEqual(code, DESK.FAILED)
        self.assertEqual(err.getvalue(), "bromigos desk: " + line + "\n", "one plain line")
        self.assertEqual(out.getvalue().count("Waiting for the desk's machine"), 1)
        self.assertLess(clock.t, 60, "said at once, not after the wait")
        # once the sign-in desk is up, the request is not read again; an unreadable request is waited past
        store = Store()
        reads = []
        store.get = lambda path, params=None, cached=True: reads.append(path) or {"state": "carried", "line": ""}
        code, _out, err, _o = self.run_it(store, View([sign_in_desk("signing_in"), sign_in_desk("signed_in", "signed in")]))
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(len(reads), 1, "only wait_carried's read")
        store, asked = Store(), []

        def flaky(path, params=None, cached=True):
            asked.append(path)
            if len(asked) > 1:
                raise G.Unreachable("the lab didn't answer")
            return {"state": "carried", "line": ""}

        store.get = flaky
        code, _out, _err, _o = self.run_it(store, View([{"state": "away"}, sign_in_desk("signed_in", "signed in")]))
        self.assertEqual((code, len(asked)), (0, 2))

    def test_a_member_an_older_store_and_a_busy_desk_say_so(self):
        until = "2026-12-10T22:07:01Z"
        local = DESK.local_time(until)
        self.assertRegex(local, r"^[0-2][0-9]:[0-5][0-9]$")
        for problem, words, code in ((G.Denied("no", 403, {"error": {"code": "owners_only"}}), "only an owner of example-co", G.DENIED),
                                     (G.Bad("bad", 400, {}), "doesn't know a desk with no call yet", DESK.FAILED),
                                     (G.Conflict("busy", 409, {"error": {"code": "desk_request_pending"}}), "by itself within ten minutes", DESK.FAILED),
                                     (G.Conflict("busy", 409, {"error": {"code": "desk_request_pending"}, "until": until}),
                                      f"It clears as soon as your lab says how it went, and by itself at {local} at the latest", DESK.FAILED)):
            got, _out, err, _o = self.run_it(Store(refuse=problem), View([{}]))
            self.assertIn(words, err)
            self.assertEqual(got, code)

    def test_it_says_it_is_asking_before_the_lab_answers(self):
        """2026-12-10: 36 minutes passed with nothing on the screen but the start line. The first line is printed before
        anything is asked of the lab, so a wait there is never mistaken for the lab's."""
        store, order = Store(), []
        real = store.send
        store.send = lambda method, path, body, params=None: order.append(("send", path)) or real(method, path, body, params)
        out = io.StringIO()
        real_tell = DESK.tell
        DESK.tell = lambda words: order.append(("tell", words)) or real_tell(words)
        try:
            self.run_it(store, View([sign_in_desk("signed_in", "signed in")]))
        finally:
            DESK.tell = real_tell
        self.assertEqual(order[0], ("tell", "Asking your lab to start VECTOR's desk for its seat's sign-in ..."))
        self.assertEqual(order[1], ("send", "/v1/t/example-co/desk/requests"))

    def test_waiting_on_the_broker_is_said_every_minute_and_gives_up_at_ten(self):
        code, out, err, opened = self.run_it(Store(states=("queued",)), View([{}]))
        self.assertEqual((code, opened), (DESK.FAILED, []))
        self.assertIn("didn't take the start within ten minutes", err)
        self.assertEqual(out.count("Still waiting for your lab: its broker to take the start"), 9, out)
        self.assertIn("(9 min so far; it gives up at ten)", out)

    def test_a_desk_that_never_comes_up_is_said_not_waited_on_for_the_whole_wait(self):
        clock = Clock()
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = DESK.sign_in(["--company", "example-co", "--no-browser"], store=Store(), make_view=View([{"state": "away"}]),
                                sleep=clock.sleep, clock=clock)
        self.assertEqual(code, DESK.FAILED)
        self.assertIn("VECTOR's desk didn't come up within 15 minutes", err.getvalue())
        self.assertLess(clock.t, 16 * 60, "not the whole 40 minutes")

    def test_run_again_after_ctrl_c_it_follows_the_same_start(self):
        """Ctrl-C while waiting: it says the start is still the lab's and how it clears, and ends 130. Run again, the store
        hands back the same open start (`status: open`), and this follows it to the lab's answer."""
        store = Store()

        def interrupted(path, params=None, cached=True):
            raise KeyboardInterrupt

        store.get = interrupted
        code, _out, err, _o = self.run_it(store, View([{}]))
        self.assertEqual(code, DESK.INTERRUPTED)
        self.assertIn("stopped waiting. Your lab still has this start: run this command again to follow it", err)
        self.assertIn("ten minutes after you asked at the latest", err)
        again = Store(states=("carried", "refused"))
        real = again.send

        def send(method, path, body, params=None):
            found = real(method, path, body, params)
            return {**found, "status": "open", "state": "carried", "at": "2026-12-10T21:57:01Z"} if path.endswith("/desk/requests") else found

        again.send = send
        code, out, err, _o = self.run_it(again, View([{}]))
        self.assertIn(f"Following the sign-in start you already asked for at {DESK.local_time('2026-12-10T21:57:01Z')}", out)
        self.assertNotIn("its machine is up in a few minutes", out, "not said as a new start")
        self.assertEqual(code, DESK.FAILED)
        # Ctrl-C before any start was asked
        store = Store()
        store.send = lambda *a, **k: (_ for _ in ()).throw(KeyboardInterrupt())
        code, _out, err, _o = self.run_it(store, View([{}]))
        self.assertEqual((code, err.strip()), (DESK.INTERRUPTED, "bromigos desk: stopped."))

    def test_without_its_own_view_it_still_follows_the_start_to_its_end(self):
        """This computer can't open its own view of the desk: it still says a run that failed before its ticket."""
        code, _out, err, _o = self.run_it(Store(states=("queued", "carried", "carried", "refused")), View([{}], signs_in=False))
        self.assertEqual(code, DESK.FAILED)
        self.assertIn("the lab refused the start: The events App needs Actions write.", err)
        code, _out, err, _o = self.run_it(Store(states=("carried", "done")), View([{}], signs_in=False))
        self.assertEqual((code, err), (0, ""))

    def test_no_start_only_opens_the_view_and_waits(self):
        store = Store()
        code, _out, err, opened = self.run_it(store, View([sign_in_desk("signed_in", "signed in")]), "--company", "example-co", "--no-start")
        self.assertEqual((code, err, len(opened)), (0, "", 1))
        self.assertEqual([b["kind"] for _m, _p, b in store.sent], ["wheel", "view"], "no start request")

    def test_bad_options(self):
        for argv in (["--company", "Example Co"], ["--wait", "500", "--company", "example-co"], ["--colour"], []):
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(DESK.sign_in(argv, store=Store()), G.BAD, argv)


REPORT = {"schema": 1, "ok": False, "checks": [
    {"id": "desk", "ok": True, "line": "VECTOR's desk is running."},
    {"id": "wheel", "ok": False, "line": "The wheel's screen does not answer a VNC handshake on 5902.", "fix": "Stop and start the desk."},
    {"id": "meet_test", "ok": None, "line": "Test join skipped: VECTOR is in a call now."},
    {"id": "seat", "ok": True, "line": "Signed in as \x1b[31magent@example.org."}]}


class DoctorView(View):
    def __init__(self, report, signs_in=True):
        super().__init__([{}], signs_in)
        self.report, self.asked = report, []

    def doctor(self, meet_test=False):
        self.asked.append(meet_test)
        return self.report


class Doctor(unittest.TestCase):
    def run_it(self, store, view, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = DESK.doctor(list(argv) or ["--company", "example-co"], store=store, make_view=view)
        return code, out.getvalue(), err.getvalue()

    def test_one_line_per_part_and_the_fix_for_each_red_one(self):
        store, view = Store(), DoctorView(REPORT)
        code, out, err = self.run_it(store, view)
        self.assertEqual((code, err), (DESK.FAILED, ""))
        self.assertEqual([b["kind"] for _m, _p, b in store.sent], ["view"], "a view grant of the person's own, never the wheel")
        self.assertEqual(view.grants[0]["grant"], "g-view+/=")
        self.assertEqual(view.asked, [False])
        lines = out.splitlines()
        self.assertEqual(lines[:4], ["  ok  VECTOR's desk is running.", "  RED The wheel's screen does not answer a VNC handshake on 5902.",
                                     "        fix: Stop and start the desk.", "  --  Test join skipped: VECTOR is in a call now."])
        self.assertNotIn("\x1b", out, "the lab's words are cleaned before they are printed")
        self.assertIn("1 part of VECTOR's desk needs a fix.", out)

    def test_all_green_is_zero_and_the_test_join_is_asked_for(self):
        green = {"checks": [c for c in REPORT["checks"] if c["ok"] is not False]}
        view = DoctorView(green)
        code, out, _err = self.run_it(Store(), view, "--company", "example-co", "--meet-test")
        self.assertEqual((code, view.asked), (0, [True]))
        self.assertIn("Test-joining Meet", out)
        self.assertIn("Every part of VECTOR's desk is working.", out)

    def test_json(self):
        code, out, _err = self.run_it(Store(), DoctorView(REPORT), "--company", "example-co", "--json")
        self.assertEqual(code, DESK.FAILED)
        self.assertEqual([c["id"] for c in __import__("json").loads(out)["checks"]], ["desk", "wheel", "meet_test", "seat"])

    def test_an_older_view_or_one_that_refuses_says_so(self):
        code, _out, err = self.run_it(Store(), DoctorView(None))
        self.assertEqual(code, DESK.FAILED)
        self.assertIn("has no doctor yet", err)
        code, _out, err = self.run_it(Store(), DoctorView(REPORT, signs_in=False))
        self.assertEqual(code, DESK.FAILED)
        self.assertIn("didn't take this computer's view grant", err)

    def test_bad_options(self):
        for argv in (["--company", "Example Co"], ["--company", "example-co", "--fix-it"], []):
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(DESK.doctor(argv, store=Store()), G.BAD, argv)

    def test_main_names_every_action(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(DESK.main(["repair"]), G.BAD)
        self.assertIn("`sign-in`, `doctor` and `sso`", err.getvalue())


if __name__ == "__main__":
    unittest.main()


CERT = "-----BEGIN CERTIFICATE-----\nMIIBfake\n-----END CERTIFICATE-----\n"
SHA = "ab12" * 16


class SsoStore:
    """The receiver's seat-sso answer and the connections list's seat_sso row."""

    def __init__(self, refuse=None, detail=f"The lab signs ghost@example.test in to Google by itself; certificate SHA-256 {SHA[:16]}.",
                 seat="ghost@example.test"):
        self.sent, self.refuse, self.detail, self.seat = [], refuse, detail, seat

    def send(self, method, path, body, params=None):
        self.sent.append((method, path, body))
        if path == "/v1/connect/seat-sso/profile":
            return {"schema": 1, "company": "example-co", "state": "made", "seat": body["seat"],
                    "words": f"Recorded: the lab signs in {body['seat']} with this profile only."}
        assert (method, path) == ("POST", "/v1/connect/seat-sso")
        if self.refuse:
            raise self.refuse
        return {"schema": 1, "company": "example-co", "sign_in_url": "https://seat-sso.bromigos.org/example-co/sso",
                "entity_id": "https://seat-sso.bromigos.org/example-co", "certificate": CERT, "certificate_sha256": SHA}

    def get(self, path, params=None, cached=True):
        assert path == "/v1/connections" and params == {"companies": "example-co"}
        rows = [{"id": "seat_sso", "as_whom": self.seat, "detail": self.detail}] if self.seat else []
        return {"connections": [{"company": "example-co", "entries": [{"id": "google"}] + rows}]}


class Sso(unittest.TestCase):
    """`bromigos desk sso`: the owner's one-time Google Admin steps for the seat's sign-in with no password."""

    ENTITY, ACS = "https://accounts.google.com/samlrp/metadata?rpid=03abc", "https://accounts.google.com/samlrp/acs?rpid=03abc"

    def run_it(self, store, *argv, browser=True, answers=None):
        import tempfile
        out, err, opened, asked = io.StringIO(), io.StringIO(), [], []
        answers = list(answers if answers is not None else ["", "", "", self.ENTITY, self.ACS, ""])
        folder = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, folder)
        args = list(argv) or ["--company", "example-co"]
        if not browser:
            args.append("--no-browser")
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = DESK.sso(args, store=store, open_browser=lambda url: opened.append(url) or True, ask=lambda words: asked.append(words) or (answers.pop(0) if answers else ""),
                            cwd=folder)
        return code, out.getvalue(), err.getvalue(), opened, asked, folder

    def test_saves_the_certificate_prints_the_values_and_opens_each_admin_page(self):
        store = SsoStore()
        code, out, err, opened, asked, folder = self.run_it(store)
        self.assertEqual((code, err), (0, ""), out)
        with open(pathlib.Path(folder) / "example-co-agent-seats-sso.pem", encoding="ascii") as handle:
            self.assertEqual(handle.read(), CERT)
        for words in ("ghost@example.test", "IdP entity ID:      https://seat-sso.bromigos.org/example-co",
                      "Sign-in page URL:   https://seat-sso.bromigos.org/example-co/sso", f"SHA-256 {SHA}", "Never the legacy SSO profile",
                      "Founders keep Google's own sign-in", "must not be an admin", "Leave the top unit on None"):
            self.assertIn(words, out)
        self.assertEqual(opened, [DESK.ADMIN["orgunits"], DESK.ADMIN["users"], DESK.ADMIN["sso"], DESK.ADMIN["sso"]])
        self.assertEqual(len(asked), 6, "it waits for each step, and asks for the SP details")
        self.assertNotIn("PRIVATE", out)
        (recorded,) = [b for _m, p, b in store.sent if p == "/v1/connect/seat-sso/profile"] if hasattr(store, "sent") else [None]
        self.assertEqual((recorded["seat"], recorded["sp_entity_id"], recorded["acs"]), ("ghost@example.test", self.ENTITY, self.ACS))
        self.assertIn("Recorded: the lab signs in ghost@example.test", out)

    def test_no_browser_prints_the_pages_and_waits_for_nothing(self):
        store = SsoStore()
        code, out, _err, opened, asked, _f = self.run_it(store, browser=False)
        self.assertEqual((code, opened, asked), (0, [], []))
        self.assertIn("Open: https://admin.google.com/ac/security/sso", out)
        self.assertIn("--entity-id <Entity ID> --acs <ACS URL>", out, "how to record the profile afterwards")
        self.assertFalse([p for _m, p, _b in store.sent if p.endswith("/profile")])
        code, out, _err, _o, asked, _f = self.run_it(store, "--company", "example-co", "--entity-id", self.ENTITY, "--acs", self.ACS, browser=False)
        self.assertEqual((code, asked), (0, []))
        self.assertIn("Recorded:", out)

    def test_a_broker_without_the_key_yet_is_noted_not_refused(self):
        code, out, _err, _o, _a, _f = self.run_it(SsoStore(detail=None))
        self.assertEqual(code, 0)
        self.assertIn("doesn't show this certificate yet", out)

    def test_no_seat_a_member_and_a_key_not_made_say_so(self):
        code, _out, err, _o, _a, _f = self.run_it(SsoStore(seat=""))
        self.assertEqual(code, DESK.FAILED)
        self.assertIn("names no agent seat", err)
        code, _out, err, _o, _a, _f = self.run_it(SsoStore(refuse=G.Denied("no", 403, {"error": {"code": "not_company_owner"}})))
        self.assertIn("only an owner of example-co", err)
        made = G.Conflict("no", 409, {"error": {"code": "no_certificate", "message": "`bromigos company setup example-co` makes it"}})
        code, _out, err, _o, _a, _f = self.run_it(SsoStore(refuse=made))
        self.assertEqual(code, DESK.FAILED)
        self.assertIn("bromigos company setup example-co", err)
        self.assertEqual(self.run_it(SsoStore(), "--company", "Bad Name")[0], G.BAD)
