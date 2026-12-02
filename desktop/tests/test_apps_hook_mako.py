"""The `apps` theme-set hook installs mako's rendered colours as ~/.config/mako/config (under
XDG_CONFIG_HOME): only where mako is installed and the user has no mako config, which mako
looks for at ~/.mako/config first. A mako of this user's that's already running gets the
call `makoctl reload` makes, through busctl with D-Bus activation off, so a mako that isn't
on this session's bus (another session's, or one that just exited) is never started. The
hook never runs mako, and calls nothing on the bus without a running mako.

The hook runs in a throwaway home with a PATH of only what it needs: a few coreutils and
the stand-ins in fixtures/mako/ (mako, busctl, pgrep), which write down every call and
refuse what the real programs refuse. Nothing of the machine's own is on that PATH, so no
tmux, browser or notifier of the person running the tests is reached."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOOK = HERE.parent / "hooks" / "theme-set.d" / "apps"
FIXTURE = HERE / "fixtures" / "mako"
TOOLS = ("bash", "sh", "mkdir", "ln", "tr", "readlink", "id")
RENDERED = "background-color=#0b100b\ntext-color=#c4f5bb\n"
RELOAD = ("busctl --user --auto-start=no call org.freedesktop.Notifications "
          "/fr/emersion/Mako fr.emersion.Mako Reload")


class AppsHookMako(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        # a theme folder with only the rendered mako config in it
        self.theme = self.tmp / "state" / "bromigos" / "theme" / "current"
        self.theme.mkdir(parents=True)
        (self.theme / "mako.ini").write_text(RENDERED)
        self.cfg = self.tmp / "config"
        self.target = self.cfg / "mako" / "config"
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        for tool in TOOLS:
            (self.bin / tool).symlink_to(shutil.which(tool))
        (self.bin / "pgrep").symlink_to(FIXTURE / "pgrep")
        self.log = self.tmp / "calls.log"
        self.running = self.tmp / "running"
        self.bus = self.tmp / "bus"
        self.env = {"HOME": str(self.tmp / "home"), "XDG_CONFIG_HOME": str(self.cfg),
                    "BROMIGOS_THEME_DIR": str(self.theme), "PATH": str(self.bin),
                    "MAKO_FIXTURE_LOG": str(self.log),
                    "MAKO_FIXTURE_RUNNING": str(self.running),
                    "MAKO_FIXTURE_BUS": str(self.bus)}
        (self.tmp / "home").mkdir()

    def install_mako(self, busctl=True):
        (self.bin / "mako").symlink_to(FIXTURE / "mako")
        if busctl:
            (self.bin / "busctl").symlink_to(FIXTURE / "busctl")

    def start_mako(self, uid=None, on_this_bus=True):
        """A mako process; on_this_bus: it owns the notification name on this session's
        bus (a mako of this user's on another session's bus doesn't)."""
        with self.running.open("a") as f:
            f.write(f"{os.getuid() if uid is None else uid} mako\n")
        if on_this_bus and uid is None:
            with self.bus.open("a") as f:
                f.write("org.freedesktop.Notifications\n")

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def run_tool(self, *argv):
        return subprocess.run([str(self.bin / argv[0]), *argv[1:]], env=self.env,
                              capture_output=True, text=True)

    def hook(self):
        r = subprocess.run([str(HOOK), "mire"], env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse([c for c in self.calls() if c.startswith("mako ")], "the hook ran mako")
        return r

    # the stand-ins refuse what the real programs refuse

    def test_the_path_has_nothing_of_the_machines_own(self):
        self.install_mako()
        names = sorted(p.name for p in self.bin.iterdir())
        self.assertEqual(names, sorted(TOOLS + ("pgrep", "mako", "busctl")))
        self.assertNotIn("tmux", names)

    def test_the_mako_sentinel_records_a_run_and_fails(self):
        self.install_mako()
        r = self.run_tool("mako", "--config", "x")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.calls(), ["mako --config x"])

    def test_busctl_refuses_an_unknown_verb_and_too_few_arguments(self):
        self.install_mako()
        self.start_mako()
        r = self.run_tool("busctl", "calls", "x")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Unknown command verb 'calls'", r.stderr)
        r = self.run_tool("busctl", "--user", "--auto-start=no", "call",
                          "org.freedesktop.Notifications")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Too few arguments.", r.stderr)

    def test_busctl_refuses_another_call_or_the_system_bus(self):
        self.install_mako()
        self.start_mako()
        reload = RELOAD.split()[1:]
        self.assertEqual(self.run_tool(*RELOAD.split()).returncode, 0)
        no_user = [a for a in reload if a != "--user"]
        self.assertEqual(self.run_tool("busctl", *no_user).returncode, 1)
        self.assertEqual(self.run_tool("busctl", *reload[:-1], "Reloads").returncode, 1)

    def test_busctl_reload_without_mako_on_this_bus(self):
        self.install_mako()
        self.start_mako(on_this_bus=False)
        r = self.run_tool(*RELOAD.split())
        self.assertEqual(r.returncode, 1)
        self.assertIn('Name "org.freedesktop.Notifications" does not exist', r.stderr)
        self.assertEqual(self.calls(), [RELOAD])

    def test_busctl_with_activation_on_starts_mako(self):
        # what the real bus does with mako's D-Bus service file, and what makoctl would do
        self.install_mako()
        argv = [a for a in RELOAD.split() if a != "--auto-start=no"]
        self.assertEqual(self.run_tool(*argv).returncode, 1)
        self.assertEqual(self.calls(), [" ".join(argv), "mako "])

    def test_pgrep_refuses_a_form_the_hook_doesnt_use(self):
        self.start_mako()
        self.assertEqual(self.run_tool("pgrep", "mako").returncode, 2)
        self.assertEqual(self.run_tool("pgrep", "-u", "someone", "-x", "mako").returncode, 2)
        self.assertEqual(self.run_tool("pgrep", "-x", "mako").returncode, 0)
        self.assertEqual(self.run_tool("pgrep", "-x", "dunst").returncode, 1)

    # the hook

    def test_links_the_rendered_config(self):
        self.install_mako()
        self.hook()
        self.assertTrue(self.target.is_symlink())
        self.assertEqual(os.readlink(self.target), str(self.theme / "mako.ini"))
        self.assertEqual(self.target.read_text(), RENDERED)

    def test_no_bus_call_without_a_running_mako(self):
        self.install_mako()
        self.hook()
        self.assertEqual(self.calls(), [f"pgrep -u {os.getuid()} -x mako"])

    def test_a_running_mako_reloads(self):
        self.install_mako()
        self.start_mako()
        self.hook()
        self.assertEqual(self.calls(), [f"pgrep -u {os.getuid()} -x mako", RELOAD])

    def test_a_mako_of_this_users_not_on_this_bus_isnt_started(self):
        # pgrep sees this user's mako (another session's, or one exiting), but nothing owns
        # the name on this bus: the reload is refused instead of starting a mako
        self.install_mako()
        self.start_mako(on_this_bus=False)
        self.hook()
        self.assertEqual(self.calls(), [f"pgrep -u {os.getuid()} -x mako", RELOAD])

    def test_another_users_mako_isnt_reloaded(self):
        self.install_mako()
        self.start_mako(uid=os.getuid() + 1)
        self.hook()
        self.assertNotIn(RELOAD, self.calls())

    def test_a_second_switch_keeps_the_link(self):
        self.install_mako()
        self.hook()
        self.hook()
        self.assertEqual(os.readlink(self.target), str(self.theme / "mako.ini"))

    def test_a_config_of_the_users_own_stays_and_still_reloads(self):
        self.install_mako()
        self.start_mako()
        self.target.parent.mkdir(parents=True)
        self.target.write_text("background-color=#ff0000\n")
        self.hook()
        self.assertFalse(self.target.is_symlink())
        self.assertEqual(self.target.read_text(), "background-color=#ff0000\n")
        self.assertIn(RELOAD, self.calls())

    def test_a_link_of_the_users_own_stays_even_broken(self):
        self.install_mako()
        self.target.parent.mkdir(parents=True)
        self.target.symlink_to(self.tmp / "elsewhere")
        self.hook()
        self.assertEqual(os.readlink(self.target), str(self.tmp / "elsewhere"))

    def test_nothing_where_mako_reads_dot_mako_config(self):
        # mako reads ~/.mako/config before XDG_CONFIG_HOME/mako/config
        self.install_mako()
        own = self.tmp / "home" / ".mako" / "config"
        own.parent.mkdir(parents=True)
        own.write_text("background-color=#ff0000\n")
        self.hook()
        self.assertFalse(os.path.lexists(self.target))
        self.assertEqual(own.read_text(), "background-color=#ff0000\n")

    def test_without_xdg_config_home_the_link_is_under_dot_config(self):
        self.install_mako()
        del self.env["XDG_CONFIG_HOME"]
        self.hook()
        target = self.tmp / "home" / ".config" / "mako" / "config"
        self.assertEqual(os.readlink(target), str(self.theme / "mako.ini"))

    def test_nothing_without_mako(self):
        self.start_mako()
        self.hook()
        self.assertFalse((self.cfg / "mako").exists())
        self.assertEqual(self.calls(), [])

    def test_mako_without_busctl_links_and_asks_nothing(self):
        self.install_mako(busctl=False)
        self.start_mako()
        self.hook()
        self.assertTrue(self.target.is_symlink())
        self.assertEqual(self.calls(), [])

    def test_nothing_from_a_theme_without_mako_ini(self):
        self.install_mako()
        self.start_mako()
        (self.theme / "mako.ini").unlink()
        self.hook()
        self.assertFalse(os.path.lexists(self.target))
        self.assertEqual(self.calls(), [])


if __name__ == "__main__":
    unittest.main()
