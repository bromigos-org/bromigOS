"""A world's TV (live/live/worldtv.py; docs/theming.md, "A world's TV"): no GPU, no desktop.

    cd live && python -m unittest tests.test_world_tv

- the glass's homography takes the unit square to its four corners, in perspective too;
- a bad [tv] table is refused with what's wrong;
- in a world, Den TV has one screen (the big monitor's): the den's two small screens play
  nothing there, and keep their tuning for the den; the set at rest has the world's name;
- the shipped worlds' TVs: the set's art and the keeper's stills are there, the glass sits
  inside the set, and the world's panels keep off it.

The pictures themselves are checked by hand, on a GPU: live/tests/offscreen_world_tv.py.
"""
import os
import sys
import tempfile
import tomllib
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import tmpgone  # noqa: E402
if "bromigos_tv" not in sys.modules:           # never the user's own state (as test_tv_screens)
    _SANDBOX = tempfile.mkdtemp(prefix="bromigos-worldtv-env-")
    tmpgone.at_exit(_SANDBOX)
    for _k, _sub in (("XDG_CACHE_HOME", "cache"), ("XDG_STATE_HOME", "state"), ("XDG_CONFIG_HOME", "config")):
        os.environ[_k] = os.path.join(_SANDBOX, _sub)
    os.environ.setdefault("BROMIGOS_HOMELAB_CONFIG", os.path.join(_SANDBOX, "none.toml"))
for p in (os.path.join(REPO, "lib"), os.path.join(REPO, "homelab", "lib"), os.path.dirname(HERE), HERE):
    if p not in sys.path:
        sys.path.insert(0, p)

try:
    import numpy as np
    from live import worldtv
    from live import tv as livetv
except ImportError as e:                       # no PyOpenGL: the live layer's own tests skip too
    worldtv = None
    _WHY = str(e)

WORLDS = ("mire", "tidewell", "rime")


@unittest.skipIf(worldtv is None, "needs the live layer's modules")
class Glass(unittest.TestCase):
    def map(self, h, u, v):
        x, y, z = h @ np.array([u, v, 1.0])
        return x / z, y / z

    def test_the_corners_land_where_they_are_told(self):
        for corners in ([(10, 20), (110, 20), (110, 95), (10, 95)],                 # a rectangle
                        [(1782, 732.5), (1849, 734), (1847, 786), (1780, 784)],     # a set a little askew
                        [(0, 0), (100, 12), (96, 80), (4, 70)]):                    # in perspective
            h = worldtv.homography(corners)
            for (u, v), want in zip(((0, 0), (1, 0), (1, 1), (0, 1)), corners):
                got = self.map(h, u, v)
                self.assertAlmostEqual(got[0], want[0], places=6)
                self.assertAlmostEqual(got[1], want[1], places=6)
            inv = np.linalg.inv(h)                                                  # the shader's direction
            u, v = self.map(inv, *self.map(h, 0.3, 0.7))
            self.assertAlmostEqual(u, 0.3, places=6)
            self.assertAlmostEqual(v, 0.7, places=6)

    def test_a_bad_table_says_what_is_wrong(self):
        ok = {"glass": [[0, 0], [10, 0], [10, 8], [0, 8]]}
        self.assertEqual(worldtv.check(ok), [])
        for bad, want in (({"glass": [[0, 0], [10, 0], [10, 8]]}, "four"),
                          (dict(ok, kind="plasma"), "kind"),
                          (dict(ok, host="vector"), "host"),
                          (dict(ok, set="live/actors/tv.webp"), "rect")):
            self.assertTrue(any(want in m for m in worldtv.check(bad)), (bad, worldtv.check(bad)))


@unittest.skipIf(worldtv is None, "needs the live layer's modules")
class OneScreen(unittest.TestCase):
    def setUp(self):
        import bromigos_tv as TVL
        self.TVL = TVL
        cfg = {"tv": {"channel": [{"name": "Test Card", "files": [os.path.join(HERE, "nothing.mp4")],
                                   "screens": "any"}]}}
        self.cfg = cfg
        self.tv = livetv.TV(cfg, log=lambda *a: None)
        self.tv.screens["wave"]["channel"] = "test-card"              # tuned in the den
        self.addCleanup(self.tv.close)

    def test_the_den_has_three_screens(self):
        for s in self.TVL.SCREENS:              # (another test's channels may be in the shared state too)
            self.assertIn("Test Card", [c["name"] for c in self.tv.lineup(s)], s)

    def test_a_world_has_one(self):
        tv = livetv.TV(self.cfg, log=lambda *a: None, present={worldtv.SCREEN},
                       own={worldtv.SCREEN: ("OFF", "the porch set, switched off")})
        self.addCleanup(tv.close)
        tv.screens["wave"]["channel"] = "test-card"                   # tuned in the den
        names = [c["name"] for c in tv.lineup("big")]
        self.assertEqual(names[0], "OFF")
        self.assertIn("Test Card", names)
        for s in ("wave", "emblem"):
            self.assertEqual([c["key"] for c in tv.lineup(s)], ["own"], s)
            self.assertFalse(tv.showing(s))
        self.assertEqual(tv.interactive(), ["big"])
        self.assertEqual(tv.screens["wave"]["channel"], "test-card", "the den's tuning is kept for the den")
        tv.tune_to("big", names.index("Test Card") + 1)
        self.assertEqual([s for s, _ch in tv.media_screens()], ["big"])


@unittest.skipIf(worldtv is None, "needs the live layer's modules")
class DryAndSnowy(unittest.TestCase):
    """Rime's live-layer pieces: the rain falls as snow, and the aurora layer glows with a signal."""

    def test_snow_is_the_rain_effect_in_another_style(self):
        from live.world import Effects
        self.assertIn("FX_SNOW", Effects(None, [{"type": "rain", "style": "snow"}]).defines())
        self.assertNotIn("FX_SNOW", Effects(None, [{"type": "rain"}]).defines())

    def test_sand_is_the_rain_effect_in_another_style(self):
        from live.world import Effects
        d = Effects(None, [{"type": "rain", "style": "sand"}]).defines()
        self.assertIn("FX_SAND", d)
        self.assertNotIn("FX_SNOW", d)

    def test_rime_is_dry_and_its_aurora_glows_with_the_network(self):
        with open(os.path.join(REPO, "themes", "rime", "live", "world.toml"), "rb") as f:
            spec = tomllib.load(f)
        self.assertNotIn("water", spec)
        self.assertFalse(any(L.get("water") for L in spec["layers"]))
        aurora = next(L for L in spec["layers"] if L["id"] == "aurora")
        self.assertEqual(aurora["glow"]["signal"], "net")
        for L in spec["layers"]:
            self.assertTrue(os.path.isfile(os.path.join(REPO, "themes", "rime", L["file"])), L["file"])


class ShippedWorlds(unittest.TestCase):
    def spec(self, w):
        with open(os.path.join(REPO, "themes", w, "live", "world.toml"), "rb") as f:
            return tomllib.load(f)

    def test_their_tvs_are_whole(self):
        for w in WORLDS:
            with self.subTest(world=w):
                t = self.spec(w).get("tv")
                self.assertIsNotNone(t, f"{w} has a TV")
                if worldtv is not None:
                    self.assertEqual(worldtv.check(t), [])
                root = os.path.join(REPO, "themes", w)
                if t.get("set"):                   # a set of its own (Mire, Tidewell); Rime's is in the plate
                    self.assertTrue(os.path.isfile(os.path.join(root, t["set"])), t["set"])
                    x, y, rw, rh = t["rect"]
                    for gx, gy in t["glass"]:
                        self.assertTrue(x <= gx <= x + rw and y <= gy <= y + rh, f"{w}: the glass is outside its set")
                if t.get("host") == "keeper":
                    self.assertTrue(t.get("host_name"))
                    for state in ("next", "empty", "asleep", "error", "loading"):
                        self.assertTrue(os.path.isfile(os.path.join(root, t["host_art"][state])), state)

    def test_their_panels_keep_off_the_set(self):
        for w in WORLDS:
            with self.subTest(world=w):
                with open(os.path.join(REPO, "themes", w, "widgets", "layout.toml"), "rb") as f:
                    clear = tomllib.load(f).get("clear", [])
                t = self.spec(w)["tv"]
                xs, ys = [p[0] / 2560 for p in t["glass"]], [p[1] / 1440 for p in t["glass"]]
                inside = [c for c in clear
                          if c["rect"][0] <= min(xs) and max(xs) <= c["rect"][0] + c["rect"][2]
                          and c["rect"][1] <= min(ys) and max(ys) <= c["rect"][1] + c["rect"][3]]
                self.assertTrue(inside, f"{w}: no keep-clear area covers the TV")


if __name__ == "__main__":
    unittest.main()
