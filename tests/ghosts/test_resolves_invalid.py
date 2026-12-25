"""A name under `invalid` never resolves (RFC 6761, section 6.4), so `resolves` answers no without asking a
name server: where one is silent, the lookup would otherwise hang about 20 s (the Loopback test's 5 s browser
then gave up, and the sign-in waited its full 10 minutes)."""
import socket
import unittest
from unittest import mock

import bromigos_ghosts as G


class InvalidNames(unittest.TestCase):
    def test_an_invalid_name_is_no_without_a_lookup(self):
        with mock.patch.object(socket, "getaddrinfo", side_effect=AssertionError("asked")) as ask:
            for host in ("lab-callback.invalid", "LAB.INVALID.", "invalid"):
                self.assertFalse(G.resolves(host), host)
        ask.assert_not_called()

    def test_other_names_are_still_looked_up(self):
        with mock.patch.object(socket, "getaddrinfo", return_value=[]) as ask:
            self.assertTrue(G.resolves("lab.invalid.example"))
            self.assertTrue(G.resolves("invalidator.example"))
        self.assertEqual(ask.call_count, 2)
        with mock.patch.object(socket, "getaddrinfo", side_effect=socket.gaierror(-2, "no")):
            self.assertFalse(G.resolves("nothing.example"))


if __name__ == "__main__":
    unittest.main()
