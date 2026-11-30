"""Acting from the board (acting.py, api.py, bromigos_labjobs.Follower.handle_acts): an owner's
choice on a card sent under the owner's own sign-in, against a stand-in account system and a
stand-in session store, never the network.

The tokens are known strings, so every place they could leak is searched for them: each /api/*
answer's body and headers, every log line, and every file under the stand-in root (the session
record holds them sealed, never in clear). A member can't act; signing out removes the tokens; a
refused refresh drops them and the page says to sign in again; the follower sends a direction and
an answer with the person's token and writes a receipt without it."""
import base64
import contextlib
import importlib.util
import io
import json
import logging
import os
import sys
from unittest import mock

from common import REPO, mock_env

sys.path.insert(0, str(REPO / "tests" / "activity"))

from test_account import ISSUER, MEMBER, OWNER, TOML, AccountSystem  # noqa: E402
from test_api import PAGE, Clock, client  # noqa: E402
import test_shift  # noqa: E402
from test_shift import NOW  # noqa: E402

import bromigos_activity as A  # noqa: E402
import bromigos_labjobs as L  # noqa: E402
from bromigos_board import account, acting, api, auth  # noqa: E402
from bromigos_homelab import shift as S  # noqa: E402

ACCESS = "at-SEALED-access-7f3a91c2"
REFRESH = "rt-SEALED-refresh-b84d02e6"
ACCESS2 = "at-SEALED-access-second-55e1"
KEY = bytes(range(32))
SECRETS = (ACCESS, REFRESH, ACCESS2)


class Issuer(AccountSystem):
    """The account system, now giving the acting sign-in: an access token with `ghosts:answer`,
    a refresh token, and a refresh that answers `refresh` (ok or an error)."""

    def __init__(self):
        super().__init__()
        self.refresh = "ok"

    def __call__(self, url, data=None, headers=None, timeout=None):
        if url.endswith("/oauth2/token") and data and data.get("grant_type") == "refresh_token":
            self.calls.append((url, data, headers))
            if self.refresh == "ok" and data.get("refresh_token") == REFRESH:
                return 200, {"access_token": ACCESS2, "refresh_token": REFRESH, "expires_in": 900,
                             "scope": "openid profile offline_access ghosts:answer"}
            return 400, {"error": "invalid_grant"}
        if url.endswith("/oauth2/token") and self.answer == "ok":
            self.calls.append((url, data, headers))
            return 200, {"access_token": ACCESS, "refresh_token": REFRESH, "token_type": "bearer", "expires_in": 900,
                         "scope": "openid profile offline_access ghosts:answer"}
        if url.endswith("/userinfo"):
            self.calls.append((url, data, headers))
            assert headers["Authorization"] == f"Bearer {ACCESS}"
            return 200, {"sub": self.who, "preferred_username": "LANTERN" if self.who == OWNER else "SPARROW", "name": "A person"}
        return super().__call__(url, data, headers, timeout)


class Store:
    """The session store's writer, as the follower reaches it: who sent what, with which token."""

    def __init__(self, fixture):
        self.fixture, self.sent = fixture, []

    def __call__(self, url, token=None, opener=None, person=False):
        store = self
        if not person:
            store.sent.append(("read", url, token))
            return S.FixtureSource(str(store.fixture))

        class Person:
            def direct(self, tenant, text, surface="desktop", voice=False, key=None, device=None):
                store.sent.append(("direction", url, token, tenant, text, key, device))
                return {"status": "queued", "direction_id": "dir_0001"}

            def answer(self, tenant, rec, choice, note=None, surface="desktop", key=None, device=None):
                store.sent.append(("answer", url, token, tenant, rec.get("short_id"), choice, note, key))
                return {"outcome": "applied", "words": f"Answered {rec.get('short_id')}: {choice}."}
        return Person()


class Acting(test_shift.Shift):
    def setUp(self):
        super().setUp()
        # the fixture's company with a ticket the shift stopped, whose card asks what's next (the
        # page's contract's placeholder, make-shift-contract.py)
        spec = importlib.util.spec_from_file_location("make_shift_contract", REPO / "board/web/scripts/make-shift-contract.py")
        contract = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(contract)
        store = json.loads(self.store.read_text())
        contract.add_stuck(store["tenants"]["example"])
        self.store.write_text(json.dumps(store))
        # (over Shift's own stand-in store: this one records the writes too)
        self.store_src = Store(self.store)
        p = mock.patch.object(S, "StoreSource", self.store_src)
        p.start()
        self.addCleanup(p.stop)
        self.config.write_text(self.config.read_text() + 'act_url = "https://people.store.example.com"\n')
        self.path("etc/bromigos/server.toml").write_text(TOML)
        (self.root / "etc/bromigos/board").mkdir(parents=True)
        self.key = self.root / "etc/bromigos/board/act.key"
        self.key.write_text(base64.b64encode(KEY).decode() + "\n")
        os.chmod(self.key, 0o640)
        (self.root / "run/bromigos-board-acts").mkdir()
        self.issuer = Issuer()
        self.flows = account.Flows(ask=self.issuer, clock=Clock())
        self.app = api.make_app(tries=self.tries, poll=0.05, stream_s=0.6, sleep=self.sleep, flows=self.flows)
        self.c = client(self.app)
        self.snapshot()
        self.logs = []
        self.follower = L.Follower(L.Where(A.Env(), system=True), websocket=False, log=self.logs.append)

    def follow(self):
        self.follower.pass_once()

    def sign_in_account(self, who=OWNER, c=None):
        c = c or self.c
        self.issuer.who, self.issuer.answer = who, "authorization_pending"
        r = c.post("/api/session/account", json={}, headers=PAGE)
        self.assertEqual(r.status_code, 200, r.text)
        flow = r.json()["flow"]
        self.issuer.answer = "ok"
        self.flows.clock.t += 6
        r = c.post("/api/session/account/poll", json={"flow": flow}, headers=PAGE)
        self.assertEqual((r.status_code, r.json().get("state")), (200, "approved"), r.text)
        return r

    def record(self):
        (f,) = list(self.path("var/lib/bromigos-board/sessions").glob("*.json"))
        return f, json.loads(f.read_text())

    def stuck(self):
        """The room's card with a question the follower made, as the page shows it."""
        doc = self.c.get("/api/shift").json()
        rows = [r for c in doc["companies"] for lane in c["lanes"] for r in lane["rows"] if r.get("ask")]
        self.assertTrue(rows, "the fixture has a card that asks")
        return rows[0]

    def act(self, **body):
        return self.c.post("/api/shift/act", json=body, headers=PAGE)

    def no_secret_anywhere(self, *answers):
        for r in answers:
            text = r.text + json.dumps(dict(r.headers))
            for s in SECRETS:
                self.assertNotIn(s, text, r.request.url)
        for line in self.logs:
            for s in SECRETS:
                self.assertNotIn(s, line)
        for dirpath, _dirs, files in os.walk(self.root):
            for name in files:
                with open(os.path.join(dirpath, name), "rb") as f:
                    data = f.read()
                for s in SECRETS:
                    self.assertNotIn(s.encode(), data, os.path.join(dirpath, name))


# (Shift's own tests aren't this suite's)
for _name in [n for n in vars(test_shift.Shift) if n.startswith("test_")]:
    setattr(Acting, _name, None)


class Sealed(Acting):
    def test_an_owners_tokens_are_kept_sealed_and_never_shown(self):
        out, err = io.StringIO(), io.StringIO()
        handler = logging.StreamHandler(out)
        logging.getLogger().addHandler(handler)
        logging.getLogger().setLevel(logging.DEBUG)
        self.addCleanup(logging.getLogger().removeHandler, handler)
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
            self.follow()
            answers = [self.sign_in_account()]
            f, rec = self.record()
            self.assertEqual(set(rec["act"]), {"nonce", "blob"})            # sealed, in the record only
            self.assertEqual(oct(f.stat().st_mode & 0o777), "0o600")
            for path in ("/api/session", "/api/shift", "/api/overview", "/api/board", "/api/lab", "/api/fleet", "/api/door",
                         "/api/health", "/api/metrics"):
                answers.append(self.c.get(path))
            doc = answers[2].json()
            self.assertEqual((doc["can_act"], doc["act_why"], doc["act_companies"]), (True, "", ["example"]))
            self.assertEqual(answers[3].json()["can_act"], True)
            row = self.stuck()
            r = self.act(company="example", session=row["id"], choice=row["ask"]["choices"][0]["id"], words="Only the first point.")
            self.assertEqual(r.status_code, 202, r.text)
            answers += [r, self.c.get(f"/api/shift/act/{r.json()['id']}")]
            self.assertEqual(answers[-1].json()["status"], "queued")
            # the queued file holds the token sealed for that action only
            (queued,) = list((self.root / "run/bromigos-board-acts").glob("*.json"))
            self.assertEqual(oct(queued.stat().st_mode & 0o777), "0o640")
            self.no_secret_anywhere(*answers)
            self.follow()
            answers.append(self.c.get(f"/api/shift/act/{r.json()['id']}"))
            self.assertEqual(answers[-1].json()["status"], "sent")
            self.assertEqual(answers[-1].json()["words"], "Sent to VECTOR: he'll do it and tell you here.")
            # nor any seal: the record's and the queued action's nonces and blobs are in no answer
            seals = [rec["act"]["nonce"], rec["act"]["blob"]]
            answers += [self.c.get("/api/health"), self.c.get("/api/metrics")]
            for a in answers:
                for seal in seals:
                    self.assertNotIn(seal, a.text)
            answers.append(self.c.delete("/api/session", headers=PAGE))
        self.logs += out.getvalue().splitlines() + err.getvalue().splitlines()
        self.no_secret_anywhere(*answers)
        # it went under the person's token, to the store's people's API, with the card's own words
        (sent,) = [s for s in self.store_src.sent if s[0] == "direction"]
        self.assertEqual(sent[1:5], ("https://people.store.example.com", ACCESS, "example",
                                     row["ask"]["choices"][0]["direction"] + " Only the first point."))
        self.assertEqual(sent[5], r.json()["id"])           # the action's id is the store's key: a repeat is the same one

    def test_a_member_cant_act_and_keeps_no_token(self):
        self.follow()
        self.sign_in_account(MEMBER)
        _, rec = self.record()
        self.assertNotIn("act", rec)
        doc = self.c.get("/api/shift").json()
        self.assertEqual((doc["can_act"], doc["act_why"]), (False, api.OWNER_ACTS))
        r = self.act(company="example", session="GS-226", choice="retry")
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (403, "owner-only"))
        self.assertEqual(list((self.root / "run/bromigos-board-acts").iterdir()), [])

    def test_a_code_session_cant_act(self):
        self.follow()
        self.sign_in()
        doc = self.c.get("/api/shift").json()
        self.assertEqual((doc["can_act"], doc["act_why"]), (False, api.CODE_ACTS))
        row = self.stuck()
        r = self.act(company="example", session=row["id"], choice=row["ask"]["choices"][0]["id"])
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (409, "cant-act"))

    def test_sign_out_removes_the_token(self):
        self.follow()
        self.sign_in_account()
        f, rec = self.record()
        self.assertIn("act", rec)
        self.assertEqual(self.c.delete("/api/session", headers=PAGE).status_code, 200)
        self.assertFalse(f.exists())
        self.assertEqual(auth.read_act(rec["id"]), None)
        # and ending every session (the server's `sessions --end-all`) does the same
        self.sign_in_account()
        self.assertEqual(auth.end_all(), 1)
        self.assertEqual(list(self.path("var/lib/bromigos-board/sessions").glob("*.json")), [])

    def test_a_refused_refresh_drops_the_token_and_says_sign_in_again(self):
        self.follow()
        self.sign_in_account()
        row = self.stuck()
        # 11 minutes on: the access token (15 minutes) ends within five
        os.environ["BROMIGOS_BOARD_NOW_MS"] = str(NOW + 11 * 60_000)
        self.issuer.refresh = "refused"
        r = self.act(company="example", session=row["id"], choice=row["ask"]["choices"][1]["id"])
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (409, "sign-in-again"))
        self.assertEqual(r.json()["error"]["words"], "Sign in again to act.")
        _, rec = self.record()
        self.assertNotIn("act", rec)
        # still signed in to read; the page says to sign in again to act
        doc = self.c.get("/api/shift").json()
        self.assertEqual((doc["can_act"], doc["act_why"]), (False, "Sign in again to act."))
        self.assertEqual(list((self.root / "run/bromigos-board-acts").iterdir()), [])

    def test_a_refresh_that_works_is_kept_sealed_and_used(self):
        self.follow()
        self.sign_in_account()
        row = self.stuck()
        _, before = self.record()
        os.environ["BROMIGOS_BOARD_NOW_MS"] = str(NOW + 11 * 60_000)
        r = self.act(company="example", session=row["id"], choice=row["ask"]["choices"][1]["id"])
        self.assertEqual(r.status_code, 202, r.text)
        _, after = self.record()
        self.assertNotEqual(after["act"], before["act"])
        refreshes = [c for c in self.issuer.calls if c[1] and c[1].get("grant_type") == "refresh_token"]
        self.assertEqual(len(refreshes), 1)
        # (the board's own clock and the follower's agree, as on a server)
        os.environ["BROMIGOS_ACTIVITY_NOW_MS"] = str(NOW + 11 * 60_000)
        self.follower = L.Follower(L.Where(A.Env(), system=True), websocket=False, log=self.logs.append)
        self.follow()
        (sent,) = [s for s in self.store_src.sent if s[0] == "direction"]
        self.assertEqual(sent[2], ACCESS2)
        # within the next ten minutes no refresh is needed
        self.act(company="example", session=row["id"], choice=row["ask"]["choices"][1]["id"])
        self.assertEqual(len([c for c in self.issuer.calls if c[1] and c[1].get("grant_type") == "refresh_token"]), 1)

    def test_no_key_no_acting(self):
        self.follow()
        self.key.unlink()
        self.sign_in_account()
        _, rec = self.record()
        self.assertNotIn("act", rec)                    # nothing to seal it with: nothing kept
        doc = self.c.get("/api/shift").json()
        self.assertEqual((doc["can_act"], doc["act_why"]), (False, acting.NO_KEY))
        # a key anyone may read isn't used
        self.key.write_bytes(KEY)
        os.chmod(self.key, 0o644)
        self.assertEqual(self.c.get("/api/shift").json()["act_why"], acting.BAD_KEY)
        os.chmod(self.key, 0o640)
        self.assertEqual(self.c.get("/api/shift").json()["act_why"], "Sign in again to act.")

    def test_a_key_changed_under_a_live_session_says_sign_in_again_up_front(self):
        self.follow()
        self.sign_in_account()
        self.assertTrue(self.c.get("/api/shift").json()["can_act"])
        self.key.write_text(base64.b64encode(bytes(reversed(KEY))).decode() + "\n")       # rotated
        doc = self.c.get("/api/shift").json()
        self.assertEqual((doc["can_act"], doc["act_why"], doc["act_companies"]), (False, "Sign in again to act.", []))
        self.assertEqual(self.c.get("/api/overview").json()["act_why"], "Sign in again to act.")
        _, rec = self.record()
        self.assertNotIn("act", rec)                    # dropped: of no use under the new key
        row = self.stuck()
        r = self.act(company="example", session=row["id"], choice=row["ask"]["choices"][1]["id"])
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (409, "cant-act"))
        self.assertEqual(list((self.root / "run/bromigos-board-acts").iterdir()), [])
        # still signed in to read
        me = self.c.get("/api/session")
        self.assertEqual((me.status_code, me.json()["signed_in"]), (200, True))
        self.assertEqual(self.c.get("/api/shift").status_code, 200)

    def test_only_the_cards_own_choices_and_words_are_sent(self):
        self.follow()
        self.sign_in_account()
        row = self.stuck()
        for body, code in (({"company": "example", "session": row["id"], "choice": "approve_everything"}, "not-a-choice"),
                           ({"company": "example", "session": "GS-9999", "choice": "retry"}, "no-card"),
                           ({"company": "other-co", "session": row["id"], "choice": row["ask"]["choices"][0]["id"]}, "no-card"),
                           ({"company": "example", "session": row["id"], "choice": row["ask"]["choices"][0]["id"],
                             "words": "x" * 301}, "too-long"),
                           ({"company": "example", "choice": "retry"}, "bad-request")):
            r = self.act(**body)
            self.assertEqual(r.json()["error"]["code"], code, body)
        self.assertEqual(list((self.root / "run/bromigos-board-acts").iterdir()), [])
        # without the page's header it's refused before anything is read
        r = self.c.post("/api/shift/act", json={"company": "example"}, headers={"origin": PAGE["origin"]})
        self.assertEqual(r.status_code, 403)


class Follower(Acting):
    def queued(self, choice=0, words=""):
        self.sign_in_account()
        row = self.stuck()
        r = self.act(company="example", session=row["id"], choice=row["ask"]["choices"][choice]["id"], words=words)
        self.assertEqual(r.status_code, 202, r.text)
        return r.json()["id"]

    def receipt(self, aid):
        return json.loads((self.root / "run/bromigos-labjobs/acts" / f"{aid}.json").read_text())

    def test_the_follower_sends_a_direction_and_writes_a_receipt_without_the_token(self):
        self.follow()
        aid = self.queued()
        self.assertTrue(self.follower.acts_waiting())
        self.follow()
        self.assertFalse(self.follower.acts_waiting())          # taken once
        got = self.receipt(aid)
        self.assertEqual((got["status"], got["kind"], got["direction_id"]), ("sent", "direction", "dir_0001"))
        for s in SECRETS:
            self.assertNotIn(s, json.dumps(got))
        (sent,) = [s for s in self.store_src.sent if s[0] == "direction"]
        self.assertEqual(sent[2], ACCESS)
        self.assertRegex(sent[6], r"^dev_[0-9a-f]{32}$")
        # the company acted on is read again in the same pass, so its timeline shows the change
        reads = [s for s in self.store_src.sent if s[0] == "read"]
        self.assertGreaterEqual(len(reads), 2)
        # taken once: another pass sends nothing more
        self.follow()
        self.assertEqual(len([s for s in self.store_src.sent if s[0] == "direction"]), 1)

    def test_an_answer_goes_to_the_requests_current_option(self):
        self.follow()
        self.sign_in_account()
        r = self.act(company="example", request="Q-42", choice="option-1")
        self.assertEqual(r.status_code, 202, r.text)
        self.follow()
        got = self.receipt(r.json()["id"])
        self.assertEqual(got["status"], "sent", got)
        (sent,) = [s for s in self.store_src.sent if s[0] == "answer"]
        rec = next(q for q in S.FixtureSource(str(self.store)).requests("example", "open") if q["short_id"] == "Q-42")
        self.assertEqual(sent[1:6], ("https://people.store.example.com", ACCESS, "example", "Q-42", rec["options"][1]["id"]))
        # an option that isn't one is refused by the board itself
        self.assertEqual(self.act(company="example", request="Q-42", choice="option-7").json()["error"]["code"], "not-a-choice")

    def test_an_action_left_too_long_or_from_anyone_else_isnt_sent(self):
        self.follow()
        aid = self.queued()
        os.environ["BROMIGOS_ACTIVITY_NOW_MS"] = str(NOW + L.ACT_MAX_AGE_MS + 1)
        self.follower = L.Follower(L.Where(A.Env(), system=True), websocket=False, log=self.logs.append)
        self.follow()
        got = self.receipt(aid)
        self.assertEqual(got["status"], "failed")
        self.assertIn("waited too long", got["words"])
        self.assertEqual([s for s in self.store_src.sent if s[0] == "direction"], [])
        r = self.c.get(f"/api/shift/act/{aid}")
        self.assertEqual((r.json()["status"], r.json()["words"]), ("failed", got["words"]))
        # a receipt is the asking session's only
        other = client(self.app)
        self.sign_in_account(c=other)
        self.assertEqual(other.get(f"/api/shift/act/{aid}").json()["status"], "queued")

    def test_a_token_sealed_for_another_action_isnt_opened(self):
        self.follow()
        aid = self.queued()
        q = self.root / "run/bromigos-board-acts" / f"{aid}.json"
        doc = json.loads(q.read_text())
        other = "0" * 32
        (self.root / "run/bromigos-board-acts" / f"{other}.json").write_text(json.dumps(dict(doc, id=other)))
        q.unlink()
        self.follow()
        self.assertEqual(self.receipt(other)["status"], "failed")
        self.assertEqual([s for s in self.store_src.sent if s[0] == "direction"], [])

    def test_the_drop_in_hands_the_follower_the_key(self):
        where = L.Where(A.Env(), system=True)
        self.assertIn("LoadCredential=act-key:/etc/bromigos/board/act.key", L.allow_dropin(where, lambda h: {"192.0.2.7"}))
        self.key.unlink()
        self.assertNotIn("LoadCredential", L.allow_dropin(where, lambda h: {"192.0.2.7"}))
        # and the follower reads systemd's copy when it has one
        creds = self.root / "creds"
        creds.mkdir()
        (creds / "act-key").write_bytes(KEY)
        env = mock_env({"CREDENTIALS_DIRECTORY": str(creds)})
        env.start()
        self.addCleanup(env.stop)
        self.assertEqual(L._act_key(L.Where(A.Env(), system=True)), KEY)


class Keys(Acting):
    def test_the_key_file_in_each_form(self):
        for raw in (KEY, KEY.hex().encode() + b"\n", base64.b64encode(KEY), base64.urlsafe_b64encode(KEY).rstrip(b"=")):
            self.assertEqual(acting.parse_key(raw), KEY, raw)
        for bad in (b"", b"short", b"z" * 64, base64.b64encode(KEY[:16])):
            with self.assertRaises(acting.NoKey):
                acting.parse_key(bad)

    def test_a_link_in_the_keys_place_isnt_followed(self):
        real = self.root / "elsewhere.key"
        real.write_bytes(KEY)
        os.chmod(real, 0o640)
        self.key.unlink()
        self.key.symlink_to(real)
        self.assertEqual(acting.key_trouble(), acting.BAD_KEY)


class Health(Acting):
    """Whether the board could act, from /api/health and /api/metrics, without signing in, and
    never a byte of the key, a token or a seal."""

    def acting(self):
        r = self.c.get("/api/health")
        self.assertEqual(r.status_code, 200)
        return r.json()["acting"]

    def metric(self, name):
        text = self.c.get("/api/metrics").text
        return {ln.split(" ")[0]: ln.split(" ")[1] for ln in text.splitlines() if ln.startswith(name)}

    def test_ready_with_the_key_the_library_a_company_and_the_followers_copy(self):
        self.follow()                                   # the follower says it read its copy of the key
        self.assertEqual(self.acting(), {"key": "ok", "lib": True, "companies": ["example"], "follower_key": True, "ready": True})
        self.assertEqual(self.metric("bromigos_board_act_ready"), {'bromigos_board_act_ready{company="example"}': "1"})
        self.assertEqual(self.metric("bromigos_board_acts_total"), {f'bromigos_board_acts_total{{result="{r}"}}': "0"
                                                                    for r in ("sent", "refused", "failed")})
        for text in (self.c.get("/api/health").text, self.c.get("/api/metrics").text):
            self.assertNotIn(base64.b64encode(KEY).decode(), text)
            self.assertNotIn(KEY.hex(), text)

    def test_what_is_missing_is_said(self):
        self.key.unlink()
        self.follow()
        got = self.acting()
        self.assertEqual((got["key"], got["follower_key"], got["ready"]), ("missing", False, False))
        self.assertEqual(self.metric("bromigos_board_act_ready"), {'bromigos_board_act_ready{company="example"}': "0"})
        self.key.write_bytes(KEY)
        os.chmod(self.key, 0o644)                       # anyone may read it: not used
        self.assertEqual((self.acting()["key"], self.acting()["ready"]), ("bad", False))
        os.chmod(self.key, 0o640)
        self.assertEqual(self.acting()["follower_key"], False)        # as the follower last said, until it runs again
        self.follow()
        self.assertTrue(self.acting()["ready"])

    def test_the_followers_copy_in_a_container(self):
        self.assertIsNone(self.acting()["follower_key"])               # the follower hasn't run: it hasn't said
        copy = self.root / "run/credentials/bromigos-board-lab"
        copy.mkdir(parents=True)
        (copy / "act-key").write_bytes(KEY)
        self.assertTrue(self.acting()["follower_key"])

    def test_the_acts_are_counted_by_result(self):
        self.follow()
        self.sign_in_account()
        row = self.stuck()
        for _ in range(2):
            self.assertEqual(self.act(company="example", session=row["id"], choice=row["ask"]["choices"][1]["id"]).status_code, 202)
        self.follow()
        aid = self.act(company="example", session=row["id"], choice=row["ask"]["choices"][1]["id"]).json()["id"]
        os.environ["BROMIGOS_ACTIVITY_NOW_MS"] = str(NOW + L.ACT_MAX_AGE_MS + 1)
        L.Follower(L.Where(A.Env(), system=True), websocket=False, log=self.logs.append).pass_once()
        self.assertEqual(json.loads((self.root / "run/bromigos-labjobs/acts" / f"{aid}.json").read_text())["result"], "failed")
        self.assertEqual(self.metric("bromigos_board_acts_total"), {'bromigos_board_acts_total{result="sent"}': "2",
                                                                    'bromigos_board_acts_total{result="refused"}': "0",
                                                                    'bromigos_board_acts_total{result="failed"}': "1"})
