"""Status on a clean profile, where fleet setup supplies no person API reader."""

import contextlib
import io
import os
import tempfile
import unittest
from unittest import mock

from test_ghosts import CLI, G


class StatusWithoutReader(unittest.TestCase):
    def test_clean_profile_explains_missing_reader(self):
        stdout, stderr = io.StringIO(), io.StringIO()
        with tempfile.TemporaryDirectory() as profile:
            with (mock.patch.dict(os.environ, {"HOME": profile, "XDG_CONFIG_HOME": profile}, clear=True),
                  mock.patch.object(CLI, "store_for") as store_for,
                  contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr)):
                code = CLI.main(["status", "--company", "example-co", "--json"])

        store_for.assert_not_called()
        self.assertEqual(code, G.BAD)
        self.assertEqual(stdout.getvalue(), "")
        self.assertIn("no supported session reader is available", stderr.getvalue())
        self.assertIn("person API is disabled by default", stderr.getvalue())
