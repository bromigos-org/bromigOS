"""BROMIGOS_TOKEN is used alone: with it set, the command line never reads or writes the
keyring, and a token the store refuses stops there (issue #347).

The keyring holds someone else's sign-in, with an access token the stand-in store accepts.
Before the fix, a 401 to BROMIGOS_TOKEN "refreshed" from the keyring and the command went on as
that other person.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_env_token.py
"""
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


class EnvTokenAlone(Base):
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

    def sent_tokens(self):
        return [h.get("authorization", "").removeprefix("Bearer ") for _path, h in self.store.requests]

    def test_a_refused_env_token_stops_and_never_reaches_the_keyring(self):
        os.environ["BROMIGOS_TOKEN"] = "bmg_pat_" + "r" * 24        # the store doesn't know this one
        code, out, err = self.run_cli("list")
        self.assertEqual(code, G.DENIED, out + err)
        self.assertIn("BROMIGOS_TOKEN", err)
        self.assertIn("refused", err)
        self.assertNotIn("someone-else", out + err)
        self.assertNotIn("GS-12", out)                               # no sessions shown as the other person
        self.assertEqual(self.ring.calls, [])

    def test_the_store_only_ever_sees_the_env_token(self):
        os.environ["BROMIGOS_TOKEN"] = token = "bmg_pat_" + "r" * 24
        self.run_cli("list")
        self.assertTrue(self.store.requests)
        self.assertEqual(set(self.sent_tokens()), {token})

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
        """The stored sign-in is the person's own when nothing stands in for it."""
        os.environ.pop("BROMIGOS_TOKEN")
        self.ring.items[(SERVICE, A.DEFAULT)] = self.ring.items[(SERVICE, A.DEFAULT)].replace(
            OTHER, "own-old-token")
        self.store.accept.add("own-old-token")
        code, out, _err = self.run_cli("list")
        self.assertEqual(code, 0)
        self.assertIn("GS-12", out)
        self.assertIn(("get", SERVICE, A.DEFAULT), self.ring.calls)
