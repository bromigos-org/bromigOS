"""Staying signed in while refresh tokens rotate (lib/bromigos_account.py), against the stand-in
issuer (mockaccount.py) set up as the real one: each refresh returns a new refresh token, the old
one stops working, and reusing an old one revokes the whole sign-in.

- a week of renewals (every 15 minutes) from three programs at once never loses the sign-in,
  and rotates once per renewal, not once per program;
- a program that kept an old access token gets the newer one after a 401, rotating nothing;
- a refresh refused for good (the sign-in revoked, signed out elsewhere, off too long) is said
  once and kept: status says the sign-in expired, and nothing asks the issuer again;
- two programs that couldn't see each other's lock keep the sign-in, with the issuer's grace
  period; and one that read the keyring just before the winner saved takes the winner's token;
- a refresh the network ate isn't an expired sign-in.

The keyring is a file each program reads and writes, as the login keyring is shared.

    PYTHONPATH=lib python -m unittest discover -s tests/account
"""
import contextlib
import fcntl
import io
import json
import multiprocessing
import os
import shutil
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "lib"))
sys.path.insert(0, HERE)
import bromigos_account as A  # noqa: E402
import mockaccount  # noqa: E402

CLEAN = ("BROMIGOS_TOKEN", "BROMIGOS_AUTH_URL", "BROMIGOS_ACCOUNT_URL", "BROMIGOS_CLIENT_ID", "BROMIGOS_SCOPES")
WEEK = 7 * 24 * 4            # renewals in a week, one each 15 minutes


class FileKeyring:
    """The login keyring as several programs see it: one store, read and written by each."""

    def __init__(self, path):
        self.path = path

    def _all(self):
        try:
            with open(self.path) as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _change(self, key, value):
        """One entry changes and every other stays, however many programs write at once, as in the real one."""
        with open(self.path + ".lock", "a") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            doc = {k: v for k, v in {**self._all(), key: value}.items() if v is not None}
            tmp = f"{self.path}.{os.getpid()}.tmp"
            with open(tmp, "w") as f:
                json.dump(doc, f)
            os.replace(tmp, self.path)

    def get(self, service, account):
        return self._all().get(f"{service}/{account}")

    def set(self, service, account, label, value):
        self._change(f"{service}/{account}", value)

    def delete(self, service, account):
        self._change(f"{service}/{account}", None)


def expire_now():
    """Make the stored access token due for renewal, as 15 minutes passing would."""
    rec = A._load("bromigos", fresh=True)
    rec["expires_at"] = time.time() - 1
    A._save("bromigos", rec)


def program(n, ring, start, done, rounds, results, nolock):
    """One bromigOS program: the bar, the notices follower, a hook. Each round it needs a token,
    as each does: by its expiry (token), or after the store answered 401 to the token it kept
    (refresh with the one it used)."""
    A.KEYRING = FileKeyring(ring)
    A._cache.clear()
    if nolock:
        A._refresh_lock = lambda *a, **k: __import__("contextlib").nullcontext()
    kept = None
    ok = 0
    for _ in range(rounds):
        start.wait()
        A._cache.clear()                     # a new round is minutes later: the 30 s cache is gone
        if n % 2:
            got = A.refresh("bromigos", used=kept) if kept else A.token("bromigos")
        else:
            got = A.token("bromigos")
        if got:
            ok += 1
            kept = got
        done.wait()
    results.put((n, ok))


class Rotation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bromigos-rotation-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.srv = mockaccount.Server().__enter__()
        self.addCleanup(self.srv.__exit__, None, None, None)
        self.acct = self.srv.account
        self.acct.revoke_on_reuse = True
        self.acct.access_ttl = 900
        env = {k: v for k, v in os.environ.items() if k not in CLEAN}
        env.update(HOME=self.tmp, XDG_CONFIG_HOME=os.path.join(self.tmp, "config"), XDG_RUNTIME_DIR=os.path.join(self.tmp, "run"),
                   BROMIGOS_AUTH_URL=self.srv.issuer, BROMIGOS_ACCOUNT_URL=self.srv.base)
        patcher = mock.patch.dict(os.environ, env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.ring = os.path.join(self.tmp, "keyring.json")
        self.saved = A.KEYRING
        A.KEYRING = FileKeyring(self.ring)
        self.addCleanup(setattr, A, "KEYRING", self.saved)
        A._cache.clear()
        self.addCleanup(A._cache.clear)
        # signed in, as `bromigos login` leaves it
        self.acct.refresh = "ref-0"
        rec = A._record("bromigos", {"access_token": "acc-0", "refresh_token": "ref-0", "expires_in": 900}, who="tester")
        rec["how"] = "device"
        A._save("bromigos", rec)

    def week(self, programs=3, rounds=WEEK, nolock=False):
        ctx = multiprocessing.get_context("fork")
        start, done, results = ctx.Barrier(programs + 1), ctx.Barrier(programs + 1), ctx.Queue()
        procs = [ctx.Process(target=program, args=(n, self.ring, start, done, rounds, results, nolock)) for n in range(programs)]
        for p in procs:
            p.start()
        try:
            for _ in range(rounds):
                expire_now()
                start.wait(timeout=30)
                done.wait(timeout=30)
            out = dict(results.get(timeout=30) for _ in procs)
        finally:
            for p in procs:
                p.join(timeout=30)
        return out

    def test_a_week_of_renewals_from_three_programs_keeps_the_sign_in(self):
        ok = self.week()
        self.assertEqual(self.acct.reused, [], "a refresh token was traded in twice")
        self.assertEqual(ok, {0: WEEK, 1: WEEK, 2: WEEK}, "every program had a token every time")
        # one rotation per renewal: a program that kept an old token took the newer one instead
        self.assertEqual(len(self.acct.used_refresh), WEEK)
        A._cache.clear()
        self.assertTrue(A.status("bromigos")["signed_in"])
        self.assertIsNotNone(A.token("bromigos"))

    def test_a_program_that_lost_the_race_without_the_lock_takes_the_winners_token(self):
        """Two programs that can't see each other's lock (a sandbox, another runtime folder):
        the issuer's grace period (rotation_grace_period) lets the loser trade the old token in
        once more. This is the case that ended the sign-in when the grace period was 0 s.

        Both trades give a new refresh token, and either program may save its own last. The
        real issuer keeps both new tokens valid (checked 1 Dec 2026, bromigOS#259), and so does
        the stand-in: it once kept only the newest, so whichever saved last could hold a token
        the stand-in refused, and this test failed about one run in four."""
        self.acct.grace = 60
        ok = self.week(programs=2, rounds=50, nolock=True)
        self.assertEqual(self.acct.reused, [])
        self.assertEqual(ok, {0: 50, 1: 50})
        A._cache.clear()
        self.assertTrue(A.status("bromigos")["signed_in"])

    def test_the_stand_in_keeps_both_tokens_from_a_trade_twice_in_the_grace_period(self):
        """As the real issuer (checked 1 Dec 2026, bromigOS#259): R0 traded twice inside the
        grace period gives R1 and R2, and both then trade in."""
        self.acct.grace = 60

        def trade(r):
            body = urllib.parse.urlencode({"grant_type": "refresh_token", "refresh_token": r,
                                           "client_id": "bromigos-cli"}).encode()
            with urllib.request.urlopen(self.srv.issuer + "/token", body) as resp:
                return json.load(resp)["refresh_token"]

        r1, r2 = trade("ref-0"), trade("ref-0")
        self.assertNotEqual(r1, r2)
        self.assertTrue(trade(r1))
        self.assertTrue(trade(r2))
        self.assertEqual(self.acct.reused, [])

    def test_the_stand_in_still_ends_earlier_tokens_on_a_new_device_sign_in(self):
        """Only trades inside the grace period changed (bromigOS#259): a new device sign-in
        still leaves only its own refresh token live, as the stand-in did before."""
        def post(path, fields):
            body = urllib.parse.urlencode(dict(fields, client_id="bromigos-cli")).encode()
            try:
                with urllib.request.urlopen(self.srv.issuer + path, body) as resp:
                    return resp.status, json.load(resp)
            except urllib.error.HTTPError as e:
                return e.code, json.load(e)

        _, first = post("/token", {"grant_type": "refresh_token", "refresh_token": "ref-0"})
        self.acct.auto_approve_after = 1
        _, dev = post("/device/code", {"scope": "openid offline_access"})
        status, signin = post("/token", {"grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                                         "device_code": dev["device_code"]})
        self.assertEqual(status, 200)
        self.assertEqual(post("/token", {"grant_type": "refresh_token",
                                         "refresh_token": first["refresh_token"]})[0], 400)
        self.assertEqual(post("/token", {"grant_type": "refresh_token",
                                         "refresh_token": signin["refresh_token"]})[0], 200)

    def test_a_kept_old_token_after_a_401_gets_the_newer_one_and_rotates_nothing(self):
        expire_now()
        first = A.token("bromigos")
        self.assertEqual(len(self.acct.used_refresh), 1)
        self.assertEqual(A.refresh("bromigos", used="acc-0"), first)
        self.assertEqual(len(self.acct.used_refresh), 1, "an old copy's 401 rotated the token again")
        # the stored one itself refused: then it is renewed
        self.assertNotEqual(A.refresh("bromigos", used=first), first)
        self.assertEqual(len(self.acct.used_refresh), 2)

    def test_a_refresh_refused_for_good_is_an_expired_sign_in_said_once(self):
        self.acct.refresh = None                      # revoked: signed out elsewhere, the device removed
        expire_now()
        self.assertIsNone(A.token("bromigos"))
        st = A.status("bromigos")
        self.assertEqual((st["signed_in"], st["expired"], st["who"]), (False, True, "tester"))
        asked = len(self.acct.requests)
        for _ in range(5):
            A._cache.clear()
            self.assertIsNone(A.token("bromigos"))
            self.assertIsNone(A.refresh("bromigos", used="acc-0"))
        self.assertEqual(len(self.acct.requests), asked, "an expired sign-in kept asking the issuer")
        with self.assertRaises(A.SignInError):
            A.authed_json("bromigos", self.srv.base + "/api/me/ssh-keys")
        # a new sign-in clears it
        rec = A._record("bromigos", {"access_token": "acc-n", "refresh_token": "ref-n", "expires_in": 900}, who="tester")
        A._save("bromigos", rec)
        self.assertEqual(A.status("bromigos")["expired"], False)
        self.assertTrue(A.status("bromigos")["signed_in"])

    def test_a_refresh_the_network_ate_is_not_an_expired_sign_in(self):
        expire_now()
        with mock.patch.object(A, "http_json", side_effect=OSError("no route to host")):
            self.assertIsNone(A.token("bromigos"))
        self.assertFalse(A.status("bromigos")["expired"])
        A._cache.clear()
        self.assertIsNotNone(A.token("bromigos"))     # back online: renewed

    def test_without_a_grace_period_a_race_ends_the_sign_in_and_says_so(self):
        """The issuer as it was configured (rotation_grace_period 0 s): two programs without a
        shared lock trade the same refresh token in, the issuer revokes the sign-in, and every
        program then says it expired instead of quietly showing nothing."""
        self.week(programs=2, rounds=20, nolock=True)
        if self.acct.reused:                              # the race happened (it nearly always does)
            A._cache.clear()
            self.assertTrue(A.status("bromigos")["expired"])

    def test_a_lost_race_takes_the_newer_token_from_the_keyring(self):
        """The refresh token this program held was traded in by another a moment ago, with no
        grace period: the issuer refuses it, and the keyring already holds the winner's."""
        expire_now()
        stale = A._load("bromigos", fresh=True)
        winner = A.token("bromigos")                  # another program renews first
        A._cache.clear()
        with mock.patch.object(A, "_load", side_effect=[stale, A._load("bromigos", fresh=True)]):
            got = A._refresh("bromigos", stale)       # this one read the keyring before the winner saved
        self.assertEqual(got["access_token"], winner)
        self.assertFalse(A.status("bromigos")["expired"])

    def noted(self, provider, rec, account="default"):
        """Another sign-in, kept and noted as `_save` and `sign_out` do it."""
        if rec:
            A._ring().set(A._service(provider), account, "x", json.dumps(rec))
        else:
            A._ring().delete(A._service(provider), account)
        A._note(provider, rec, account)

    def test_how_the_sign_in_stands_is_noted_without_a_token(self):
        """What `bromigos doctor` reads, so it never opens the keyring."""
        def noted():
            with open(A.note_path()) as f:
                return f.read()
        rec = A._load("bromigos", fresh=True)
        self.assertEqual(json.loads(noted()), {"bromigos": {"default": {"state": "signed-in", "at": rec["got"], "until": None, "title": "Bromigos"}}})
        os.remove(A.note_path())
        A.status("bromigos")                          # a sign-in from before the note was kept
        self.assertEqual(os.stat(A.note_path()).st_mode & 0o777, 0o600)
        A._save("bromigos", dict(rec, refresh_failed={"at": 1793390400.0, "error": "invalid_grant"}))
        self.assertEqual(json.loads(noted())["bromigos"]["default"], {"state": "ended", "at": 1793390400.0, "until": None, "title": "Bromigos"})
        self.noted("bromigos", {"access_token": "x", "got": 5.0, "expires_at": 9.0}, "short")      # it can't renew itself
        self.assertEqual(json.loads(noted())["bromigos"]["short"], {"state": "signed-in", "at": 5.0, "until": 9.0, "title": "Bromigos"})
        self.noted("bromigos", None, "short")
        for secret in ("acc-0", "ref-0", "tester"):
            self.assertNotIn(secret, noted())
        A.sign_out("bromigos")
        self.assertEqual(json.loads(noted()), {})

    def test_asking_for_the_status_never_puts_an_older_line_back(self):
        """Another program renewed, ended or removed the sign-in while this one still keeps what it saw before."""
        def line():
            with open(A.note_path()) as f:
                return json.load(f).get("bromigos", {}).get("default")
        A._save("bromigos", {"access_token": "one", "refresh_token": "r1", "got": 100.0})
        old = A._cache[("bromigos", "default")][1]
        key = (A._service("bromigos"), "default")
        for newer, want in (({"access_token": "two", "refresh_token": "r2", "got": 200.0}, ("signed-in", 200.0)),
                            ({"access_token": "two", "refresh_token": "r2", "got": 200.0, "refresh_failed": {"at": 300.0}}, ("ended", 300.0))):
            A._save("bromigos", newer)
            A._cache[("bromigos", "default")] = (time.monotonic(), old)
            A.status("bromigos")
            self.assertEqual((line()["state"], line()["at"]), want)
        A.sign_out("bromigos")
        A._cache[("bromigos", "default")] = (time.monotonic(), old)
        A.status("bromigos")
        self.assertIsNone(line())
        # the other way round: the keyring has the newer one, and its line couldn't be written then
        A._save("bromigos", old)
        A._ring().set(*key, "x", json.dumps({"access_token": "two", "refresh_token": "r2", "got": 400.0}))
        os.remove(A.note_path())
        A._cache[("bromigos", "default")] = (time.monotonic(), old)
        A.status("bromigos")
        self.assertEqual(line()["at"], 400.0)

    def test_a_save_or_a_sign_out_that_comes_late_says_how_it_is_now(self):
        """Each changes the keyring first and the note after it. Here the other program does both in between."""
        def line():
            with open(A.note_path()) as f:
                return json.load(f).get("bromigos", {}).get("default")
        one, two = ({"access_token": a, "refresh_token": r, "got": g} for a, r, g in (("one", "r1", 100.0), ("two", "r2", 200.0)))
        note = A._note

        def between(other):
            """The next note waits until `other` is through."""
            def late(*args):
                A._note = note
                other()
                note(*args)
            A._note = late
            self.addCleanup(setattr, A, "_note", note)
        A._save("bromigos", two)
        between(lambda: A.sign_out("bromigos"))
        A._save("bromigos", one)
        self.assertIsNone(line(), "signed out after that save: no line comes back")
        between(lambda: A._save("bromigos", two))
        A._save("bromigos", one)
        self.assertEqual(line()["at"], 200.0)
        between(lambda: A._save("bromigos", one))
        A.sign_out("bromigos")
        self.assertEqual(line()["at"], 100.0, "signed in again after that sign-out: its line stays")

    def test_a_keyring_without_an_answer_changes_neither_the_note_nor_what_is_kept(self):
        A._save("bromigos", {"access_token": "one", "refresh_token": "r1", "got": 100.0})
        os.remove(A.note_path())
        with mock.patch.object(A, "_kept", return_value=None):
            self.assertTrue(A.status("bromigos")["signed_in"])
            self.assertTrue(A.status("bromigos")["signed_in"])
        self.assertFalse(os.path.exists(A.note_path()))

    def test_a_note_that_cant_be_written_stops_no_sign_in(self):
        rec = A._load("bromigos", fresh=True)
        said = io.StringIO()
        with mock.patch.object(A, "note_path", lambda: "/dev/null/sign-ins.json"), mock.patch.object(A, "_note_told", False), \
                contextlib.redirect_stderr(said):
            A._save("bromigos", rec)
            A._save("bromigos", rec)
        self.assertTrue(A.status("bromigos")["signed_in"])
        self.assertEqual(said.getvalue().count("\n"), 1, "said, and once")
        self.assertIn("/dev/null/sign-ins.json can't be kept up to date", said.getvalue())
        for secret in ("acc-0", "ref-0", "tester"):
            self.assertNotIn(secret, said.getvalue())

    def test_a_link_or_a_pipe_in_the_notes_place(self):
        path = A.note_path()
        mine = os.path.join(os.path.dirname(path), "mine")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(mine, "w") as f:
            f.write("{}")
        for name in (path, path + ".lock"):
            for put in (lambda: os.symlink(mine, name), lambda: os.mkfifo(name)):
                if os.path.lexists(name):
                    os.remove(name)
                put()
                began = time.monotonic()
                with mock.patch.object(A, "_note_told", False), contextlib.redirect_stderr(io.StringIO()) as said:
                    self.noted("bromigos", {"access_token": "x"}, "n")
                self.assertLess(time.monotonic() - began, 1, "nobody writes into that pipe: it isn't waited for")
                self.assertTrue(said.getvalue())
                os.remove(name)
        with open(mine) as f:
            self.assertEqual(f.read(), "{}")

    def test_sign_ins_noted_at_once_lose_no_line(self):
        names = [f"n{i}" for i in range(12)]
        fork = multiprocessing.get_context("fork")
        gate = fork.Barrier(len(names))
        def note(name):
            gate.wait()
            self.noted("bromigos", {"access_token": "x"}, name)
        jobs = [fork.Process(target=note, args=(n,)) for n in names]
        for j in jobs:
            j.start()
        for j in jobs:
            j.join(30)
        with open(A.note_path()) as f:
            self.assertLessEqual(set(names), set(json.load(f)["bromigos"]))

    def test_a_link_beside_the_note_is_never_written_through(self):
        folder = os.path.dirname(A.note_path())
        mine = os.path.join(folder, "mine")
        with open(mine, "w") as f:
            f.write("keep")
        os.remove(A.note_path())
        os.symlink(mine, A.note_path() + ".new")
        self.noted("bromigos", {"access_token": "x"}, "linked")
        with open(A.note_path()) as f:
            self.assertIn("linked", json.load(f)["bromigos"])
        lock = A.note_path() + ".lock"
        os.remove(lock)
        os.symlink(mine, lock)
        self.noted("bromigos", {"access_token": "x"}, "by-the-lock")       # not written, and nothing raised
        with open(mine) as f:
            self.assertEqual(f.read(), "keep")
        self.assertEqual([n for n in os.listdir(folder) if n.startswith(".sign-ins-")], [])

    def test_a_note_that_cant_be_read_stays_as_it_is(self):
        os.makedirs(os.path.dirname(A.note_path()), exist_ok=True)
        for held in ('{"gitlab": {"work": {"state": "sig', "[]"):
            with open(A.note_path(), "w") as f:
                f.write(held)
            self.noted("bromigos", {"access_token": "x"})
            with open(A.note_path()) as f:
                self.assertEqual(f.read(), held)

    def test_a_sign_in_or_a_note_of_another_shape_stops_nothing(self):
        for over in ("invalid_grant", ["x"], 7):
            self.noted("bromigos", {"access_token": "x", "refresh_failed": over}, "odd")
            with open(A.note_path()) as f:
                self.assertEqual(json.load(f)["bromigos"]["odd"]["state"], "ended")
            self.noted("bromigos", None, "odd")
        with open(A.note_path(), "w") as f:
            f.write("[" * 100_000)
        self.noted("bromigos", {"access_token": "x"}, "odd")     # it stays as it is, and the doctor says it can't be read

    def test_a_note_another_program_holds_waits_only_a_moment(self):
        os.makedirs(os.path.dirname(A.note_path()), exist_ok=True)
        with open(A.note_path() + ".lock", "w") as held, mock.patch.object(A, "NOTE_WAIT_S", 0.1):
            fcntl.flock(held, fcntl.LOCK_EX)
            began = time.monotonic()
            self.noted("bromigos", {"access_token": "x"}, "late")
            self.assertLess(time.monotonic() - began, 2)
        self.noted("bromigos", {"access_token": "x"}, "late")
        with open(A.note_path()) as f:
            self.assertIn("late", json.load(f)["bromigos"])

    def test_logout_revokes_the_refresh_token_at_the_issuer(self):
        A.sign_out("bromigos", revoke=True)
        self.assertEqual(self.acct.revoked, ["ref-0"])
        self.assertIsNone(A.KEYRING.get(A._service("bromigos"), "default"))


if __name__ == "__main__":
    unittest.main()
