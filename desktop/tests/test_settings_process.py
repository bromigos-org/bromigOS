import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "settings"))

from bromigos_settings.context import Context
from gi.repository import GLib


class ProcessFailure(unittest.TestCase):
    def test_missing_executable_completes_callback_with_launch_error(self):
        loop = GLib.MainLoop()
        received = []

        def finished(ok, stdout, error):
            received.append((ok, stdout, error))
            loop.quit()

        timeout = GLib.timeout_add(1000, lambda: (loop.quit(), False)[1])
        Context(None).run(['/nonexistent/fleet-command'], finished)
        loop.run()
        if received:
            GLib.source_remove(timeout)
        self.assertEqual(len(received), 1)
        self.assertEqual(received[0][:2], (False, ''))
        self.assertIn('/nonexistent/fleet-command', received[0][2])


if __name__ == '__main__':
    unittest.main()
