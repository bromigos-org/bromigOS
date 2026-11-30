"""migrations/20261130120000-gtklock-world-overlay.sh: the world's lock overlay box is added to
a gtklock layout bromigOS made, once, and a layout changed by hand is kept as it is.

Runs on a temporary XDG_CONFIG_HOME and XDG_STATE_HOME; nothing reads or changes this machine's.

    python3 -m unittest desktop/tests/test_lock_overlay_migration.py
"""
import os
import subprocess
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MIGRATION = os.path.join(REPO, "migrations", "20261130120000-gtklock-world-overlay.sh")
LAYOUT_IN = os.path.join(REPO, "desktop", "gtklock", "layout.ui.in")


def old_layout(conf, state):
    """The layout as bromigOS made it before the overlay: today's, without the overlay's child."""
    with open(LAYOUT_IN) as f:
        s = f.read()
    i = s.index('        <child type="overlay">\n          <!-- empty, so it draws nothing')
    j = s.index("        </child>", i) + len("        </child>\n")
    s = s[:i] + s[j:]
    assert 'id="emblem-over"' not in s
    return s.replace("@CONFIG@", conf).replace("@STATE@", state)


class Migration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conf = os.path.join(self.tmp.name, "config")
        self.state = os.path.join(self.tmp.name, "state")
        os.makedirs(os.path.join(self.conf, "gtklock"))
        self.layout = os.path.join(self.conf, "gtklock", "layout.ui")

    def tearDown(self):
        self.tmp.cleanup()

    def run_it(self):
        env = dict(os.environ, XDG_CONFIG_HOME=self.conf, XDG_STATE_HOME=self.state, HOME=self.tmp.name)
        r = subprocess.run(["bash", MIGRATION], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_adds_the_box_once_to_a_layout_bromigos_made(self):
        with open(self.layout, "w") as f:
            f.write(old_layout(self.conf, self.state))
        self.assertIn("overlay added", self.run_it())
        with open(self.layout) as f:
            once = f.read()
        self.assertEqual(once.count('id="emblem-over"'), 1)
        # what it adds is what a new layout has
        with open(LAYOUT_IN) as f:
            fresh = f.read().replace("@CONFIG@", self.conf).replace("@STATE@", self.state)
        self.assertEqual(once.replace(" ", "").count("emblem-over"), fresh.replace(" ", "").count("emblem-over"))
        self.assertIn("already", self.run_it())
        with open(self.layout) as f:
            self.assertEqual(f.read(), once)

    def test_keeps_a_layout_changed_by_hand(self):
        mine = "<interface><!-- mine --></interface>\n"
        with open(self.layout, "w") as f:
            f.write(mine)
        self.assertIn("kept as it is", self.run_it())
        with open(self.layout) as f:
            self.assertEqual(f.read(), mine)

    def test_no_layout_yet_is_nothing_to_do(self):
        os.rmdir(os.path.dirname(self.layout))
        self.assertIn("no gtklock layout yet", self.run_it())


if __name__ == "__main__":
    unittest.main()
