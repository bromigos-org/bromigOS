"""Run the real offscreen installer twice in the same place, including failed captures."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent


class RenderPictures(unittest.TestCase):
    def setUp(self):
        self.out = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.script = HERE.parents[2] / "tools/screenshots/install-pictures.sh"
        self.env = dict(os.environ, XDG_CONFIG_HOME=str(self.out))
        self.env.pop("DISPLAY", None)
        self.env.pop("WAYLAND_DISPLAY", None)

    def render(self, prefix):
        args = [HERE / "render-gui.sh", self.out]
        if prefix.startswith("server-"):
            args.extend(["--probe", HERE / "fixtures/probe-server.json"])
        env = dict(self.env, BROMIGOS_INSTALLER_RENDER_ONLY=prefix)
        return subprocess.run(args, env=env, capture_output=True, text=True, timeout=60)

    def test_failure_when_only_a_stale_picture_matches(self):
        old = self.out / "gui-server-retired.png"
        Image.new("RGB", (1280, 800)).save(old)
        result = self.render("server-retired")
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("server-retired", result.stderr)
        self.assertNotIn("rendered ", result.stdout)

    def test_retired_step_cannot_reuse_previous_server_capture(self):
        first = self.render("server-done")
        self.assertEqual(first.returncode, 0, first.stderr)
        stale = (self.out / "gui-server-done.png").rename(self.out / "gui-server-retired.png")
        with Image.open(stale) as image:
            image.load()
            self.assertEqual(image.format, "PNG")
        original = stale.read_bytes()

        retry = self.render("server-retired")
        self.assertNotEqual(retry.returncode, 0, "accepted an old PNG for a missing step")
        self.assertIn("server-retired", retry.stderr)
        self.assertNotIn("rendered ", retry.stdout)
        self.assertEqual(stale.read_bytes(), original)

    def test_failure_when_one_picture_cannot_be_written(self):
        (self.out / "gui-guide-on.png").mkdir()
        result = self.render("guide")
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("gui-guide-on.png", result.stderr)
        self.assertNotIn("rendered gui-guide-on.png", result.stdout)

    def test_fresh_desktop_and_server_pictures_after_a_failed_batch(self):
        old = self.out / "unrelated.png"
        Image.new("RGB", (1, 1)).save(old)
        original = old.read_bytes()
        for step, second in (("guide", "guide-on"), ("server-role", "server-role-multi")):
            with self.subTest(step=step):
                picture = self.out / f"gui-{step}.png"
                picture.symlink_to(old)
                blocked = self.out / f"gui-{second}.png"
                blocked.mkdir()
                failed = self.render(step)
                self.assertEqual(picture.read_bytes(), original, "published part of a failed batch")
                self.assertNotEqual(failed.returncode, 0, failed.stdout)
                blocked.rmdir()
                result = self.render(step)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f"rendered {picture.name}", result.stdout)
                self.assertFalse(picture.is_symlink())
                self.assertEqual(old.read_bytes(), original)
                for path in (picture, blocked):
                    with Image.open(path) as image:
                        image.load()
                        self.assertEqual(image.format, "PNG")
                        self.assertEqual(image.size, (1280, 800))

    def test_fresh_review_ignores_an_inherited_filter_and_old_pictures(self):
        steps = ("guide", "edition", "disk", "server-role", "server-network", "server-done")
        pictures = [self.out / f"gui-{step}.png" for step in steps]
        for path in pictures:
            Image.new("RGB", (1, 1)).save(path)
        env = dict(self.env, BROMIGOS_INSTALLER_RENDER_ONLY="server-retired")
        result = subprocess.run([self.script, self.out, "--review"], env=env, capture_output=True, text=True, timeout=300)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertCountEqual(self.out.glob("*.png"), pictures)
        for path in pictures:
            with Image.open(path) as image:
                image.load()
                self.assertEqual(image.format, "PNG")
                self.assertEqual(image.size, (1280, 800))
        self.assertFalse(list(self.out.glob(".pictures.*")))

    def test_failure_does_not_publish_a_partial_review(self):
        old = self.out / "gui-guide.png"
        Image.new("RGB", (1600, 1000)).save(old)
        original = old.read_bytes()
        (self.out / "gui-edition.png").mkdir()
        result = subprocess.run([self.script, self.out, "--review", "--size", "1600x1000"], env=self.env,
                                capture_output=True, text=True, timeout=90)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("gui-edition.png", result.stderr)
        self.assertNotIn("rendered ", result.stdout)
        self.assertEqual(old.read_bytes(), original)
        self.assertFalse(list(self.out.glob(".pictures.*")))
