"""Signing in with a Bromigos account (account.py, api.py), and the door's word for where a code
is made (paths.code_command): against a stand-in account system, never the network. Approve,
deny, an account the lab isn't shared with, a code that runs out, the account system not
answering while the one-time code still works, a member's limits, and a member taken off the
list."""
import base64
import json

from common import LAN

from test_api import PAGE, Base, Clock, client

from bromigos_board import account, api, auth, door, paths

ISSUER = "https://auth.example.test"
OWNER, MEMBER, STRANGER = "uid-owner-0001", "uid-member-0002", "uid-stranger-0003"
TOML = f'''[board]
account_issuer = "{ISSUER}"
members = [{{ sub = "{OWNER}", role = "owner" }}, {{ sub = "{MEMBER}", role = "member" }}]
'''


class AccountSystem:
    """A stand-in for the account system's issuer: discovery, the device flow (RFC 8628) and
    userinfo. `answer` is what the token endpoint says next; `who` the account that approved;
    `down` makes every request fail as an unreachable host does."""

    def __init__(self):
        self.answer, self.who, self.down, self.calls = "authorization_pending", OWNER, False, []

    def __call__(self, url, data=None, headers=None, timeout=None):
        self.calls.append((url, data, headers))
        if self.down:
            raise OSError("unreachable")
        if url == ISSUER + "/.well-known/openid-configuration":
            return 200, {"device_authorization_endpoint": ISSUER + "/oauth2/device/auth", "token_endpoint": ISSUER + "/oauth2/token",
                         "userinfo_endpoint": ISSUER + "/userinfo"}
        if url.endswith("/oauth2/device/auth"):
            return 200, {"device_code": "dev-123", "user_code": "KPGGZFVT", "verification_uri": "https://account.example.test/device",
                         "verification_uri_complete": "https://account.example.test/device?user_code=KPGGZFVT",
                         "expires_in": 600, "interval": 5}
        if url.endswith("/oauth2/token"):
            if self.answer == "ok":
                return 200, {"access_token": "at-xyz", "token_type": "bearer", "expires_in": 900}
            return 400, {"error": self.answer}
        if url.endswith("/userinfo"):
            assert headers["Authorization"] == "Bearer at-xyz"
            return 200, {"sub": self.who, "preferred_username": {OWNER: "LANTERN", MEMBER: "SPARROW"}.get(self.who, "WANDERER"),
                         "name": "A person"}
        return 404, {}


class AccountBase(Base):
    def setUp(self):
        super().setUp()
        self.issuer = AccountSystem()
        self.fclock = Clock()
        self.app = api.make_app(tries=self.tries, poll=0.05, stream_s=0.6, sleep=self.sleep,
                                flows=account.Flows(ask=self.issuer, clock=self.fclock))
        self.c = client(self.app)
        self.settings(TOML)

    def settings(self, toml):
        self.path("etc/bromigos/server.toml").write_text(toml)
        self.snapshot()

    def start(self, c=None):
        r = (c or self.c).post("/api/session/account", json={}, headers=PAGE)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def poll(self, flow, c=None):
        self.fclock.t += 6          # past the interval: the board asks the token endpoint again
        return (c or self.c).post("/api/session/account/poll", json={"flow": flow}, headers=PAGE)

    def token_asks(self):
        return sum(1 for u, *_ in self.issuer.calls if u.endswith("/oauth2/token"))


class WhereTheCodeIsMade(Base):
    def test_a_server_says_sudo_at_the_server(self):
        self.snapshot()
        d = self.c.get("/api/door").json()
        self.assertEqual(tuple(d["signin"]), door.SIGNIN_KEYS)
        self.assertEqual((d["signin"]["code_command"], d["signin"]["deployment"]), ("sudo bromigos server board code", "server"))
        self.assertEqual(d["signin"]["code_where"], "at the server")
        self.assertEqual((d["signin"]["code"], d["signin"]["phone"], d["signin"]["account"]), (True, False, False))

    def test_a_cluster_says_kubectl_in_its_namespace(self):
        self.path("etc/bromigos/server.toml").write_text('[board]\ndeployment = "cluster"\nnamespace = "board"\n')
        self.snapshot()
        d = self.c.get("/api/door").json()["signin"]
        self.assertEqual(d["code_command"], "kubectl -n board exec deploy/board -- bromigos-board code")
        self.assertEqual(d["deployment"], "cluster")
        # and every answer that sends someone for a code says the same
        words = self.c.get("/api/board").json()["error"]["words"]
        self.assertIn("kubectl -n board exec deploy/board -- bromigos-board code", words)
        self.assertNotIn("sudo", words)
        r = self.c.post("/api/session", json={"code": "ABCD-EFGH"}, headers=PAGE)
        self.assertIn("kubectl -n board exec", r.json()["error"]["words"])

    def test_a_namespace_that_isnt_one_is_left_out(self):
        for bad in ('"Board"', '"board; rm -rf /"', '"-board"', '"' + "a" * 70 + '"', "7"):
            self.path("etc/bromigos/server.toml").write_text(f'[board]\ndeployment = "cluster"\nnamespace = {bad}\n')
            self.assertEqual(paths.code_command(paths.board_settings()), "kubectl exec deploy/board -- bromigos-board code", bad)
        self.path("etc/bromigos/server.toml").write_text('[board]\ndeployment = "moon"\n')
        self.assertEqual(paths.code_command(paths.board_settings()), "sudo bromigos server board code")

    def test_the_members_never_reach_the_door(self):
        self.path("etc/bromigos/server.toml").write_text(TOML)
        self.snapshot()
        r = self.c.get("/api/door")
        self.assertTrue(r.json()["signin"]["account"])
        self.assertNotIn(OWNER, r.text)
        self.assertNotIn(ISSUER, r.text)

    def test_members_are_checked_one_by_one(self):
        got = paths.members_of({"members": [{"sub": OWNER, "role": "owner"}, {"sub": OWNER, "role": "member"}, {"sub": "x y"},
                                            {"sub": MEMBER, "role": "viewer"}, {"sub": MEMBER}, "nope", {"role": "owner"}]})
        self.assertEqual(got, [{"sub": OWNER, "role": "owner"}, {"sub": MEMBER, "role": "member"}])
        self.assertIsNone(paths.role_of({"members": got}, STRANGER))
        self.assertIsNone(paths.role_of({"members": got}, None))


class AccountSignIn(AccountBase):
    def test_approve_signs_the_owner_in_with_their_callsign(self):
        f = self.start()
        self.assertEqual(f["user_code"], "KPGGZFVT")
        self.assertEqual(f["verification_uri"], "https://account.example.test/device")
        self.assertTrue(f["verification_uri_complete"].endswith("user_code=KPGGZFVT"))
        # it asked for the same client as `bromigos login`, and for what acting needs and nothing wider
        url, data, _ = next(c for c in self.issuer.calls if c[0].endswith("/device/auth"))
        self.assertEqual(data, {"client_id": "bromigos-cli", "scope": "openid profile offline_access ghosts:answer"})
        r = self.poll(f["flow"])
        self.assertEqual(r.json()["state"], "pending")
        self.issuer.answer = "ok"
        r = self.poll(f["flow"])
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()
        self.assertEqual((d["state"], d["role"], d["via"]), ("approved", "owner", "account"))
        self.assertEqual(d["account"], {"callsign": "LANTERN", "name": "A person"})
        self.assertIn(auth.COOKIE, r.cookies)
        me = self.c.get("/api/session").json()
        self.assertEqual((me["signed_in"], me["role"], me["account"]["callsign"]), (True, "owner", "LANTERN"))
        self.assertEqual(self.c.get("/api/board").status_code, 200)
        # the account's id and the token stay on the server: never in an answer, never in its file
        self.assertNotIn(OWNER, json.dumps(me))
        for f_ in self.path("var/lib/bromigos-board/sessions").iterdir():
            self.assertNotIn("at-xyz", f_.read_text())
        # the flow is used up
        self.assertEqual(self.poll(f["flow"]).status_code, 404)

    def test_the_token_endpoint_is_asked_once_per_interval_whatever_the_page_does(self):
        f = self.start()
        for _ in range(5):
            self.c.post("/api/session/account/poll", json={"flow": f["flow"]}, headers=PAGE)
        self.assertEqual(self.token_asks(), 0)
        self.issuer.answer = "slow_down"
        self.poll(f["flow"])
        self.assertEqual(self.token_asks(), 1)
        self.fclock.t += 6           # slow_down added five seconds: not yet
        r = self.c.post("/api/session/account/poll", json={"flow": f["flow"]}, headers=PAGE)
        self.assertEqual((r.json()["state"], self.token_asks()), ("pending", 1))

    def test_deny(self):
        f = self.start()
        self.issuer.answer = "access_denied"
        r = self.poll(f["flow"])
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (403, "denied"))
        self.assertNotIn(auth.COOKIE, r.cookies)
        self.assertFalse(self.c.get("/api/session").json()["signed_in"])

    def test_an_account_the_lab_isnt_shared_with(self):
        f = self.start()
        self.issuer.answer, self.issuer.who = "ok", STRANGER
        r = self.poll(f["flow"])
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (403, "not-shared"))
        self.assertTrue(r.json()["error"]["words"].startswith("This lab isn't shared with this account (WANDERER)"))
        self.assertNotIn(auth.COOKIE, r.cookies)
        self.assertEqual(auth.sessions(), [])

    def test_a_code_that_runs_out(self):
        f = self.start()
        self.issuer.answer = "expired_token"
        r = self.poll(f["flow"])
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (410, "expired"))
        # and one the board itself has forgotten, its ten minutes over
        f = self.start()
        self.fclock.t += 601
        self.assertEqual(self.poll(f["flow"]).json()["error"]["code"], "no-flow")
        self.assertEqual(self.c.post("/api/session/account/poll", json={"flow": "made-up"}, headers=PAGE).status_code, 404)

    def test_cancel(self):
        f = self.start()
        self.assertEqual(self.c.request("DELETE", "/api/session/account", json={"flow": f["flow"]}, headers=PAGE).status_code, 200)
        self.assertEqual(self.poll(f["flow"]).status_code, 404)

    def test_the_account_system_down_and_the_code_still_works(self):
        """Offline: starting fails in plain words, a flow already started keeps waiting, and the
        one-time code signs the browser in as ever."""
        f = self.start()
        self.issuer.down = True
        r = self.poll(f["flow"])
        self.assertEqual(r.json()["state"], "pending")
        self.assertIn("isn't answering", r.json()["words"])
        r = self.c.post("/api/session/account", json={}, headers=PAGE)
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (502, "unreachable"))
        self.assertIn("one-time code", r.json()["error"]["words"])
        self.assertTrue(self.c.get("/api/door").json()["signin"]["code"])
        r = self.sign_in()
        self.assertEqual((r.json()["role"], r.json()["via"]), ("owner", "code"))

    def test_off_or_without_members_it_doesnt_start(self):
        for toml in ('[board]\naccount = false\nmembers = [{ sub = "uid-owner-0001", role = "owner" }]\n', "[board]\n"):
            self.settings(toml)
            self.assertFalse(self.c.get("/api/door").json()["signin"]["account"])
            r = self.c.post("/api/session/account", json={}, headers=PAGE)
            self.assertEqual((r.status_code, r.json()["error"]["code"]), (404, "account-off"))
        self.assertFalse(any(u.endswith("/device/auth") for u, *_ in self.issuer.calls))

    def test_another_site_cant_start_or_finish_one(self):
        self.assertEqual(self.c.post("/api/session/account", json={}).status_code, 403)
        f = self.start()
        self.issuer.answer = "ok"
        self.fclock.t += 6
        self.assertEqual(self.c.post("/api/session/account/poll", json={"flow": f["flow"]}).status_code, 403)

    def test_a_device_can_start_only_a_few_a_minute(self):
        for _ in range(5):
            self.start()
        r = self.c.post("/api/session/account", json={}, headers=PAGE)
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (429, "too-many"))
        self.fclock.t += 61
        self.start()

    def test_the_id_token_stands_in_when_userinfo_doesnt_answer(self):
        def claims(**c):
            return "e30." + base64.urlsafe_b64encode(json.dumps(c).encode()).decode().rstrip("=") + ".sig"
        eps = {"userinfo_endpoint": ISSUER + "/userinfo"}
        none = lambda *a, **k: (500, {})      # noqa: E731
        good = claims(iss=ISSUER + "/", aud="bromigos-cli", exp=2e9, sub=MEMBER, preferred_username="SPARROW")
        self.assertEqual(account.who({"id_token": good}, eps, ISSUER, "bromigos-cli", none, now_s=1e9)["sub"], MEMBER)
        for bad in (claims(iss="https://evil.test/", aud="bromigos-cli", exp=2e9, sub=MEMBER),
                    claims(iss=ISSUER, aud="another-client", exp=2e9, sub=MEMBER),
                    claims(iss=ISSUER, aud="bromigos-cli", exp=1, sub=MEMBER), "not-a-token"):
            self.assertIsNone(account.who({"id_token": bad}, eps, ISSUER, "bromigos-cli", none, now_s=1e9), bad)


class Members(AccountBase):
    def sign_in_as(self, sub, c=None):
        self.issuer.answer, self.issuer.who = "ok", sub
        f = self.start(c)
        r = self.poll(f["flow"], c)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_a_member_reads_but_doesnt_act(self):
        d = self.sign_in_as(MEMBER)
        self.assertEqual((d["role"], d["account"]["callsign"]), ("member", "SPARROW"))
        self.assertEqual(self.c.get("/api/board").status_code, 200)
        r = self.c.post("/api/actions", json={"verb": "restart", "app": "photos"}, headers=PAGE)
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (403, "owner-only"))
        r = self.c.post("/api/activity/some-job/cancel", json={}, headers=PAGE)
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (403, "owner-only"))

    def test_a_member_sees_and_ends_only_their_own_browsers(self):
        owner = client(self.app, xff=LAN)
        self.sign_in_as(OWNER, owner)
        self.sign_in_as(MEMBER)
        mine = self.c.get("/api/session").json()["browsers"]
        self.assertEqual([b["account"]["callsign"] for b in mine], ["SPARROW"])
        everyone = owner.get("/api/session").json()["browsers"]
        self.assertEqual(sorted(b["account"]["callsign"] for b in everyone), ["LANTERN", "SPARROW"])
        owners = next(b["id"] for b in everyone if b["account"]["callsign"] == "LANTERN")
        self.assertEqual(self.c.delete(f"/api/session/{owners}", headers=PAGE).status_code, 403)
        members = next(b["id"] for b in everyone if b["account"]["callsign"] == "SPARROW")
        self.assertEqual(owner.delete(f"/api/session/{members}", headers=PAGE).status_code, 200)
        self.assertFalse(self.c.get("/api/session").json()["signed_in"])

    def test_taken_off_the_list_means_signed_out(self):
        self.sign_in_as(MEMBER)
        self.assertEqual(self.c.get("/api/board").status_code, 200)
        self.settings(TOML.replace(f', {{ sub = "{MEMBER}", role = "member" }}', ""))
        self.assertEqual(self.c.get("/api/board").status_code, 401)
        self.assertEqual(auth.sessions(), [])

    def test_a_new_role_counts_at_once(self):
        self.sign_in_as(MEMBER)
        self.settings(TOML.replace(f'sub = "{MEMBER}", role = "member"', f'sub = "{MEMBER}", role = "owner"'))
        self.assertEqual(self.c.get("/api/session").json()["role"], "owner")

    def test_an_account_session_rolls_30_days_from_its_last_use(self):
        """Rolling on a shared screen: in use, it stays signed in; left alone 30 days, it ends.
        A code's session keeps its fixed 30 days from sign-in."""
        self.sign_in_as(MEMBER)
        cookie = self.c.cookies.get(auth.COOKIE)
        rec = auth.sessions()[0]
        start = rec["created_at"]
        self.assertEqual(rec["expires_at"] - start, auth.SESSION_MS)
        day = 24 * 3600_000
        used = start + 25 * day                       # used on day 25: now good until day 55
        self.assertIsNotNone(auth.session_for(cookie, now=used))
        self.assertIsNotNone(auth.session_for(cookie, now=start + 40 * day))
        self.assertEqual(auth.sessions(now=start + 40 * day)[0]["expires_at"], start + 70 * day)
        self.assertIsNone(auth.session_for(cookie, now=start + 71 * day))      # 31 days without use
        self.assertEqual(auth.sessions(now=start + 71 * day), [])
        # a code's session: 30 days from sign-in, used or not
        value, code_rec = auth.new_session("A browser", now=start)
        self.assertIsNotNone(auth.session_for(value, now=start + 25 * day))
        self.assertIsNone(auth.session_for(value, now=start + 31 * day))

    def test_signing_out(self):
        self.sign_in_as(OWNER)
        self.assertEqual(self.c.delete("/api/session", headers=PAGE).status_code, 200)
        self.assertFalse(self.c.get("/api/session").json()["signed_in"])
