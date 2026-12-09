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

    def test_a_member_an_older_store_and_a_busy_desk_say_so(self):
        for problem, words, code in ((G.Denied("no", 403, {"error": {"code": "owners_only"}}), "only an owner of example-co", G.DENIED),
                                     (G.Bad("bad", 400, {}), "doesn't know a desk with no call yet", DESK.FAILED),
                                     (G.Conflict("busy", 409, {"error": {"code": "desk_request_pending"}}), "being carried out", None)):
            got, _out, err, _o = self.run_it(Store(refuse=problem), View([{}]))
            self.assertIn(words, err)
            if code is not None:
                self.assertEqual(got, code)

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

    def test_main_names_both_actions(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(DESK.main(["repair"]), G.BAD)
        self.assertIn("`sign-in` and `doctor`", err.getvalue())


if __name__ == "__main__":
    unittest.main()
