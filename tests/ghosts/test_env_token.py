"""BROMIGOS_TOKEN is used alone: with it set, the commands that use the sign-in (the session
store's client, refresh(), whoami) never read or write the keyring, and a token the store
refuses stops there (issue #347). `bromigos login` and `bromigos logout`, whose job is the
stored sign-in, still store and forget it: the last class pins that boundary.

The keyring holds someone else's sign-in, with an access token the stand-in store accepts.
Before the fix, a 401 to BROMIGOS_TOKEN "refreshed" from the keyring and the command went on as
that other person.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_env_token.py
"""
import contextlib
import io
import json
import os
import time
from unittest import mock

from test_ghosts import Base, G  # noqa: F401

import bromigos_account as A  # noqa: E402

SERVICE = "bromigos-account:bromigos"        # A._service("bromigos"): where `bromigos login` keeps it
OTHER = "other-person-token"


class SpyKeyring(A.MemoryKeyring):
    """The login keyring with every call written down. It has the real one's three calls and
    answers (lib/bromigos_account.py, _SecretService: get returns the stored text or None, set
    stores, delete forgets), so code that reaches the keyring here would reach it for real."""

    def __init__(self):
        super().__init__()
        self.calls = []

    def get(self, service, account):
        self.calls.append(("get", service, account))
        return super().get(service, account)

    def set(self, service, account, label, value):
        self.calls.append(("set", service, account))
        super().set(service, account, label, value)

    def delete(self, service, account):
        self.calls.append(("delete", service, account))
        super().delete(service, account)


class OtherPersonSignedIn(Base):
    """Someone else is signed in on this computer: their sign-in is in the keyring."""

    def setUp(self):
        super().setUp()
        self.ring = SpyKeyring()
        # someone else signed in on this computer: a sign-in that hasn't expired
        self.ring.items[(SERVICE, A.DEFAULT)] = json.dumps({
            "access_token": OTHER, "refresh_token": "other-person-refresh", "expires_at": time.time() + 3600,
            "client_id": "bromigos-cli", "base": "https://account.bromigos.org", "got": time.time(),
            "who": "someone-else", "how": "device"})
        self.store.accept.add(OTHER)                 # the store would take the other person's token
        A._cache.clear()
        p = mock.patch.object(A, "KEYRING", self.ring)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(A._cache.clear)

    def sent(self):
        """Every request the store got, in order: (path, bearer token)."""
        return [(path.split("?")[0], h.get("authorization", "").removeprefix("Bearer "))
                for path, h in self.store.requests]

    def sent_tokens(self):
        return [tok for _path, tok in self.sent()]


class EnvTokenAlone(OtherPersonSignedIn):
    def test_a_refused_env_token_stops_and_never_reaches_the_keyring(self):
        os.environ["BROMIGOS_TOKEN"] = "bmg_pat_" + "r" * 24        # the store doesn't know this one
        code, out, err = self.run_cli("list")
        self.assertEqual(code, G.DENIED, out + err)
        self.assertIn("BROMIGOS_TOKEN", err)
        self.assertIn("refused", err)
        self.assertNotIn("someone-else", out + err)
        self.assertNotIn("GS-12", out)                               # no sessions shown as the other person
        self.assertEqual(self.ring.calls, [])

    def test_the_store_only_ever_sees_the_env_token_once(self):
        """One request with the refused token, then nothing: no retry with it, nor with any other."""
        os.environ["BROMIGOS_TOKEN"] = token = "bmg_pat_" + "r" * 24
        self.run_cli("list")
        self.assertEqual(self.sent(), [("/v1/me", token)])

    def test_an_accepted_env_token_never_reaches_the_keyring(self):
        code, out, err = self.run_cli("list")                       # Base sets BROMIGOS_TOKEN=fake.TOKEN
        self.assertEqual((code, err), (0, ""))
        self.assertIn("GS-12", out)
        self.assertEqual(self.ring.calls, [])

    def test_refresh_with_the_env_token_set_reads_nothing(self):
        os.environ["BROMIGOS_TOKEN"] = "bmg_pat_" + "r" * 24
        self.assertIsNone(A.refresh("bromigos", used=os.environ["BROMIGOS_TOKEN"]))
        self.assertIsNone(A.refresh("bromigos"))
        self.assertEqual(self.ring.calls, [])

    def test_without_the_env_token_a_401_still_refreshes_from_the_keyring(self):
        """The stored sign-in is the person's own when nothing stands in for it. This program
        holds an old copy of it (read less than 30 s ago), which the store refuses; another
        program has since put a newer token in the keyring. The 401 makes the client read the
        keyring once, and ask again once, with the newer token."""
        os.environ.pop("BROMIGOS_TOKEN")
        rec = json.loads(self.ring.items[(SERVICE, A.DEFAULT)])
        self.ring.items[(SERVICE, A.DEFAULT)] = json.dumps({**rec, "access_token": "own-new-token", "who": "me"})
        A._cache[("bromigos", A.DEFAULT)] = (time.monotonic(), {**rec, "access_token": "own-old-token", "who": "me"})
        self.store.accept = {"own-new-token"}       # the old copy gets a 401
        code, out, err = self.run_cli("list")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("GS-12", out)
        self.assertEqual(self.sent(), [("/v1/me", "own-old-token"),          # 401
                                       ("/v1/me", "own-new-token"),          # the one retry
                                       ("/v1/t/example-co/sessions", "own-new-token")])
        self.assertEqual(self.ring.calls, [("get", SERVICE, A.DEFAULT)])

    def test_whoami_with_the_env_token_set_never_reaches_the_keyring(self):
        """`bromigos whoami` honours the variable: it names it, and doesn't look up the stored
        sign-in (someone else's here)."""
        import bromigos_login as L
        os.environ["BROMIGOS_TOKEN"] = "bmg_pat_" + "r" * 24
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = L.main("whoami", [])
        self.assertEqual(code, 0)
        self.assertIn("BROMIGOS_TOKEN", out.getvalue())
        self.assertNotIn("someone-else", out.getvalue())
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(L.main("whoami", ["--json"]), 0)
        self.assertEqual(json.loads(out.getvalue())["via"], "env")
        self.assertEqual(self.ring.calls, [])


class LoginAndLogoutStillLookAfterTheKeyring(OtherPersonSignedIn):
    """The boundary of the guarantee above. `bromigos login` and `bromigos logout` are there to
    store and forget the sign-in kept in the keyring, so they still do while BROMIGOS_TOKEN is
    set (agreed on the work's Q-31), and both say the variable is still the token in use. What
    they store is never used while the variable stays set."""

    def test_login_with_token_stores_in_the_keyring_and_names_the_variable(self):
        import bromigos_login as L
        mine = "bmg_pat_" + "m" * 24
        os.environ["BROMIGOS_TOKEN"] = env = "bmg_pat_" + "e" * 24
        self.store.accept = {env}
        out = io.StringIO()
        # who the pasted token belongs to: the account service's userinfo, here "can't say" ({})
        with mock.patch.object(A, "_userinfo", return_value={}), mock.patch("sys.stdin", io.StringIO(mine + "\n")), \
                contextlib.redirect_stdout(out):
            self.assertEqual(L.main("login", ["--with-token"]), 0)
        self.assertIn(("set", SERVICE, A.DEFAULT), self.ring.calls)
        self.assertIn("BROMIGOS_TOKEN is set", out.getvalue())
        self.assertNotIn(mine, out.getvalue())
        self.ring.calls.clear()
        code, out, err = self.run_cli("list")                       # the store still only sees the variable
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(set(self.sent_tokens()), {env})
        self.assertEqual(self.ring.calls, [])

    def test_logout_forgets_the_keyring_sign_in_and_names_the_variable(self):
        import bromigos_login as L
        os.environ["BROMIGOS_TOKEN"] = "bmg_pat_" + "e" * 24
        out = io.StringIO()
        # revoking the stored refresh token: the account service is out of reach here, which
        # sign_out answers by going on (lib/bromigos_account.py, sign_out)
        with mock.patch.object(A, "http_json", side_effect=OSError("unreachable")), contextlib.redirect_stdout(out):
            self.assertEqual(L.main("logout", []), 0)
        self.assertIn(("delete", SERVICE, A.DEFAULT), self.ring.calls)
        self.assertNotIn((SERVICE, A.DEFAULT), self.ring.items)
        self.assertIn("BROMIGOS_TOKEN is still set", out.getvalue())
