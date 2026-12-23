"""The desktop tour is drawn offscreen (tools/screenshots/render.py, `offscreen` and
Ctx.desktop; the tour is tools/screenshots/manual-pictures.py, `desktop-tour`).

The tour's picture is the nested desktop's: a headless kwin (kwin_wayland --virtual) hosting
a Hyprland, every process of it on a Wayland socket in the nested desktop's own runtime
folder, and grim's picture taken there. Before the picture, the screenshot tool checks that
this holds, and refuses the picture when it doesn't. A kwin without --virtual opens a
window on your screen, and a grim with your WAYLAND_DISPLAY captures your screen.

No compositor is needed. The processes are real: small scripts named like the programs
Nested.start runs (desktop/lib/bromigos_previews.py:1046-1086), started with the arguments
and environments it gives them. The environments are made by the real Box.env, with the
caller's own session (DISPLAY, WAYLAND_DISPLAY) set around it, and the check reads them back
from /proc as the kernel keeps them.
"""
import importlib.util
import os
import signal
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SHOTS_DIR = os.path.join(ROOT, "tools", "screenshots")
sys.path.insert(0, SHOTS_DIR)
import render as R  # noqa: E402

PV = R.PV
_spec = importlib.util.spec_from_file_location("manual_pictures", os.path.join(SHOTS_DIR, "manual-pictures.py"))
MP = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(MP)
TOUR = next(s for s in R.SHOTS if s["id"] == "desktop-tour")


class Desktop(PV.Nested):
    """A real Nested (its own runtime folder, its close()), with the processes Nested.start
    would have started, and hyprctl's calls recorded instead of run."""

    def __init__(self, work):
        super().__init__(None, os.path.join(work, "render.log"))
        self.bin = os.path.join(work, "bin")
        os.makedirs(self.bin, exist_ok=True)
        self.asked = []

    def ctl(self, *args):
        self.asked.append(args)
        return ""

    def run(self, argv, env, body="/bin/sleep 60"):
        """argv[0] as a script of that name that stays up, started as Nested._start does.
        `body` is the script's one line (by default the shell stays: one exec, one environment)."""
        path = os.path.join(self.bin, argv[0])
        if not os.path.exists(path):
            with open(path, "w") as f:
                f.write(f"#!/bin/sh\n{body}\n")
            os.chmod(path, 0o755)
        p = subprocess.Popen([path] + argv[1:], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
        self.procs.append(p)
        # the kernel shows the new environment once exec has set it up; Nested's hook runs
        # seconds after its processes start, this one at once
        want = {k.encode() for k in env}
        for _ in range(500):
            with open(f"/proc/{p.pid}/environ", "rb") as f:
                if {e.split(b"=", 1)[0] for e in f.read().split(b"\0") if e} >= want:
                    break
            time.sleep(0.01)
        return p

    def base(self, box_dir):
        """Nested.start's `base`: the box's environment, the nested runtime folder."""
        box = types.SimpleNamespace(dir=box_dir, home=os.path.join(box_dir, "home"))
        return PV.Box.env(box, XDG_RUNTIME_DIR=self.rt, DBUS_SESSION_BUS_ADDRESS=f"unix:path={self.rt}/bus",
                          PATH=f"{self.bin}:/usr/bin:/bin", **PV.NO_SEAT)

    def as_started(self, box_dir, kwin=("--virtual",), hypr_env=None, kitty_env=None, env=None):
        base = self.base(box_dir)
        self.run(["kwin_wayland", *kwin, "--width", "1920", "--height", "1080", "--socket", "kw", "--no-lockscreen",
                  "--no-global-shortcuts"], base)
        self.run(["Hyprland", "-c", "hyprland.lua"],
                 hypr_env or dict(base, WAYLAND_DISPLAY="kw", HYPRLAND_NO_SD_VARS="1", HYPRLAND_NO_SD_NOTIFY="1"))
        self.env = env or dict(base, WAYLAND_DISPLAY="wayland-1", HYPRLAND_INSTANCE_SIGNATURE="sig",
                               GDK_BACKEND="wayland")
        self.run(["swaybg", "-o", "WAYLAND-1", "-m", "fill", "-i", "background.png"], self.env)
        self.run(["kitty", "--class", "bromigos-preview", "--title", "~/projects/drift-atlas", "banner.sh"],
                 kitty_env or self.env)
        return self


class Case(unittest.TestCase):
    def setUp(self):
        self.work = self.enterContext(tempfile.TemporaryDirectory())
        self.box = os.path.join(self.work, "box")
        os.makedirs(self.box)
        # the session of whoever runs the tool: its X server and Wayland socket
        self.mine = os.path.join(self.work, "my-runtime")
        os.makedirs(self.mine)
        self.enterContext(mock.patch.dict(os.environ, {"DISPLAY": ":0", "WAYLAND_DISPLAY": "wayland-0",
                                                       "XDG_RUNTIME_DIR": self.mine}))
        self.n = Desktop(self.work)
        self.addCleanup(self.n.close)

    def started(self, **kw):
        return self.n.as_started(self.box, **kw)

    def mine_env(self, base=None):
        """An environment on the caller's own screen."""
        return dict(base or self.n.base(self.box), WAYLAND_DISPLAY="wayland-0", XDG_RUNTIME_DIR=self.mine)


class Offscreen(Case):
    def test_the_nested_desktop_as_started_is_offscreen(self):
        self.assertEqual(R.offscreen(self.started()), [])

    def test_a_wrapper_that_moves_its_socket_is_refused(self):
        # started on the nested desktop's socket, then a wrapper (like the bar's `exec waybar`
        # stub) points itself at my screen and execs: the check sees what it runs with now
        n = self.started()
        p = n.run(["bromigos-bar"], n.env,
                  body=f"WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR={self.mine} exec /bin/sleep 60")
        for _ in range(500):                                  # until the kernel shows the exec's environment
            with open(f"/proc/{p.pid}/environ", "rb") as f:
                if b"WAYLAND_DISPLAY=wayland-0\0" in f.read():
                    break
            time.sleep(0.01)
        wrong = R.offscreen(n)
        self.assertEqual(len(wrong), 1, wrong)
        self.assertRegex(wrong[0], r"^bromigos-bar \(pid \d+\): its Wayland socket .*my-runtime/wayland-0 is outside")

    def test_a_process_with_my_whole_environment_is_refused(self):
        # what subprocess gives a child when a hook leaves env= out: my DISPLAY and my socket
        n = self.started()
        n.run(["rofi"], dict(os.environ))
        wrong = R.offscreen(n)
        self.assertEqual(len(wrong), 1, wrong)
        self.assertRegex(wrong[0], r"^rofi \(pid \d+\): DISPLAY=:0 \(an X server\)$")
        os.environ.pop("DISPLAY")                             # only Wayland: still my screen
        n.run(["fuzzel"], dict(os.environ))
        self.assertTrue(any(w.startswith("fuzzel ") and "my-runtime/wayland-0 is outside" in w
                            for w in R.offscreen(n)), R.offscreen(n))

    def test_kwin_without_virtual_is_refused(self):
        wrong = R.offscreen(self.started(kwin=()))           # kwin's own choice: a window on my screen
        self.assertEqual(len(wrong), 1, wrong)
        self.assertIn("kwin_wayland runs without --virtual", wrong[0])

    def test_no_kwin_is_refused(self):
        n = self.started()
        kwin = n.procs[0]
        os.killpg(kwin.pid, signal.SIGKILL)                  # the script and its sleep
        kwin.wait()
        self.assertEqual(R.offscreen(n), ["no kwin_wayland is running to host the nested desktop"])

    def test_hyprland_on_my_screen_is_refused(self):
        wrong = R.offscreen(self.started(hypr_env=self.mine_env()))
        self.assertEqual(len(wrong), 1, wrong)
        self.assertRegex(wrong[0], r"^Hyprland \(pid \d+\): its Wayland socket .*my-runtime/wayland-0 is outside")

    def test_a_window_on_my_screen_is_refused(self):
        wrong = R.offscreen(self.started(kitty_env=self.mine_env()))
        self.assertEqual(len(wrong), 1, wrong)
        self.assertTrue(wrong[0].startswith("kitty "), wrong)

    def test_an_absolute_socket_elsewhere_is_refused(self):
        env = dict(self.n.base(self.box), WAYLAND_DISPLAY=os.path.join(self.mine, "wayland-0"))
        wrong = R.offscreen(self.started(kitty_env=env))
        self.assertEqual(len(wrong), 1, wrong)
        self.assertIn("is outside the nested desktop's", wrong[0])

    def test_an_x_display_is_refused(self):
        env = dict(self.n.base(self.box), WAYLAND_DISPLAY="kw", DISPLAY=":0")
        wrong = R.offscreen(self.started(hypr_env=env))
        self.assertEqual(len(wrong), 1, wrong)
        self.assertIn("DISPLAY=:0 (an X server)", wrong[0])

    def test_a_handed_connection_is_refused(self):
        env = dict(self.n.base(self.box), WAYLAND_SOCKET="3")
        wrong = R.offscreen(self.started(kitty_env=env))
        self.assertEqual(len(wrong), 1, wrong)
        self.assertIn("WAYLAND_SOCKET", wrong[0])

    def test_grim_on_my_screen_is_refused(self):
        n = self.started()
        n.env = self.mine_env(n.env)                          # hyprctl and grim would read my screen
        wrong = R.offscreen(n)
        self.assertEqual(len(wrong), 1, wrong)
        self.assertTrue(wrong[0].startswith("hyprctl and grim: its Wayland socket"), wrong)

    def test_a_process_that_ended_draws_nothing(self):
        n = self.started()
        p = n.run(["swaybg"], self.mine_env())
        os.killpg(p.pid, signal.SIGKILL)
        p.wait()
        self.assertEqual(R.offscreen(n), [])


class DesktopTour(Case):
    """The desktop tour through Ctx.desktop, with PV.render standing in for the nested
    desktop: like the real render (desktop/lib/bromigos_previews.py), it refuses a scene
    without one theme and an output file (render, :1543), runs the hook once the desktop is
    up and before the picture (Nested.shoot, :1147), and when the nested desktop fails, the
    picture is the composed one with a note (render_one, :1451)."""

    def render_with(self, n):
        calls = []

        def render(names, force=False, dirs=None, out=None, progress=None, wait=True, size=None, scene=None,
                   hook=None):
            if (size or scene or hook) and (not out or len(names) != 1):
                raise ValueError("a size or a scene needs one theme and an output file")
            calls.append({"names": names, "scene": scene, "out": out})
            try:
                hook(n)
            except Exception as e:
                return [{"name": names[0], "desktop": "composed",
                         "notes": [f"the nested desktop: {e}; composed instead"]}]
            return [{"name": names[0], "desktop": "nested", "notes": []}]
        self.enterContext(mock.patch.object(PV, "render", render))
        ctx = R.Ctx(os.path.join(self.work, "out"), types.SimpleNamespace(previews=None))
        self.addCleanup(ctx.close)
        return ctx, calls

    def test_the_tour_on_a_desktop_with_a_screen_is_refused(self):
        ctx, calls = self.render_with(self.started(kwin=()))
        m = os.path.join(ctx.masters, "desktop-tour.png")
        with self.assertRaisesRegex(RuntimeError, r"not the nested desktop .*not offscreen: "
                                                  r"kwin_wayland runs without --virtual"):
            TOUR["fn"](ctx, m)
        self.assertEqual(calls[0]["names"], ["wick"])
        self.assertEqual(calls[0]["scene"], R.scene("hero"))
        self.assertEqual(self.n.asked, [])                    # the tour's own hook never ran
        self.assertFalse(os.path.exists(m))

    def test_the_tour_with_grim_on_my_screen_is_refused(self):
        n = self.started()
        n.env = self.mine_env(n.env)
        ctx, _ = self.render_with(n)
        with self.assertRaisesRegex(RuntimeError, "not offscreen: hyprctl and grim"):
            TOUR["fn"](ctx, os.path.join(ctx.masters, "desktop-tour.png"))
        self.assertEqual(self.n.asked, [])

    def test_an_offscreen_desktop_gets_the_pictures_hook(self):
        ctx, calls = self.render_with(self.started())
        seen = []
        r = ctx.desktop("wick", R.scene("hero"), os.path.join(self.work, "tour.png"), hook=seen.append)
        self.assertEqual(r["desktop"], "nested")
        self.assertEqual(seen, [self.n])


if __name__ == "__main__":
    unittest.main()
