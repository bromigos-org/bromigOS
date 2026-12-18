"""Cinder's live layer (themes/cinder/live/world.toml; docs/worlds.md, "Cinder"): no GPU.

    cd live && python -m unittest tests.test_cinder_world

- a `signal` actor with `levels` turns a reading from 0 to 1 (the CPU, the network) into
  states "0", "1", ...: one more for each threshold the reading has reached; without
  `levels` a state is still the reading's whole number (lab health 0/1/2);
- Cinder's world names only files that are there, and binds every element of its design
  to the signal the design gives it: Brask to you, the forge-golems to the agents, the
  pours to the network, the ember bursts to notifications, the furnace to the CPU, the
  lava rivers and the smoking ground to the lab's health, the ingots to fills, the relay's
  lamp to VECTOR, the cinder-crows and the sounds to your activity;
- every state a signal can take has a table, so nothing is left in a state no one drew.

The pictures themselves are checked on a GPU: live/tests/offscreen_cinder.py.
"""
import os
import sys
import tomllib
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
for p in (os.path.join(REPO, "lib"), os.path.dirname(HERE)):
    if p not in sys.path:
        sys.path.insert(0, p)

from live import actors as A  # noqa: E402

THEME = os.path.join(REPO, "themes", "cinder")
WORLD = os.path.join(THEME, "live", "world.toml")
PLATE = (2560, 1440)
VECTOR = ("off", "idle", "thinking", "speaking", "listening", "error")


def world():
    with open(WORLD, "rb") as f:
        return tomllib.load(f)


def actor(w, ident):
    found = [a for a in w.get("actors", []) if a.get("id") == ident]
    if not found:
        raise AssertionError(f"Cinder has no actor {ident!r}")
    return found[0]


class Levels(unittest.TestCase):
    """`levels` on a signal actor: the furnace's glow follows the CPU in steps."""

    def state(self, t, sig):
        d = A.Def(dict(t, id="x", sprite="s"), {"s": A.Sprite([(0, 0, 1, 1, 1.0)])}, None)
        acts = A.Actors([d])
        acts._sync_signal(d, 0.0, sig)
        return acts.insts[("x", "one")].state

    def test_a_reading_steps_through_its_levels(self):
        t = {"kind": "signal", "signal": "cpu", "levels": [0.3, 0.6, 0.85]}
        for v, want in ((0.0, "0"), (0.29, "0"), (0.3, "1"), (0.5, "1"), (0.7, "2"), (0.85, "3"), (1.0, "3")):
            self.assertEqual(self.state(t, {"cpu": v}), want, f"cpu {v}")

    def test_without_levels_a_state_is_still_the_whole_number(self):
        t = {"kind": "signal", "signal": "health"}
        for v in (0, 1, 2):
            self.assertEqual(self.state(t, {"health": v}), str(v))
        self.assertEqual(self.state({"kind": "signal", "signal": "cpu"}, {"cpu": 0.7}), "0")
        self.assertEqual(self.state({"kind": "signal", "signal": "vector"}, {"vector": "speaking"}), "speaking")


class Cinder(unittest.TestCase):
    def setUp(self):
        self.w = world()

    def path(self, rel):
        return os.path.join(THEME, rel)

    def test_it_is_a_world(self):
        w = self.w
        self.assertEqual(w.get("format"), 1)
        self.assertEqual(w.get("name"), "Cinder")
        self.assertNotIn("water", w, "Cinder is a dry world: its river is lava, not water")
        self.assertNotIn("tv", w, "docs/worlds.md: Cinder gets no [tv]")

    def test_every_file_it_names_is_there(self):
        w = self.w
        rels = [L["file"] for L in w["layers"]]
        for a in w["actors"]:
            rels += [a[k] for k in ("sprite", "front_sprite") if a.get(k)]
            rels += [s["sprite"] for s in (a.get("states") or {}).values() if s.get("sprite")]
            rels += [v["sprite"] for v in a.get("on", []) if v.get("sprite")]
            rels += [e["sprite"] for e in (a.get("events") or {}).values() if e.get("sprite")]
        rels += [s["file"] for s in w["sounds"]["ambient"]]
        rels += list(w.get("loops", {}))
        for rel in rels:
            self.assertTrue(os.path.isfile(self.path(rel)), rel)
        # the sky layer is the plate's first, and every layer is the plate's size
        self.assertTrue(w["layers"][0].get("sky"))
        from PIL import Image
        for L in w["layers"]:
            with Image.open(self.path(L["file"])) as im:
                self.assertEqual(im.size, PLATE, L["file"])

    def test_everything_sits_on_the_plate(self):
        def on(x, y, what):
            self.assertTrue(0 <= x <= PLATE[0] and 0 <= y <= PLATE[1], f"{what} at ({x}, {y})")
        for a in self.w["actors"]:
            if "at" in a:
                on(*a["at"], a["id"])
            for z in a.get("zones", []):
                on(z[0], z[1], a["id"])
                on(z[2], z[3], a["id"])
            for s in a.get("spots", []):
                on(s[0], s[1], a["id"])
            for v in a.get("on", []):
                for z in v.get("from", []):
                    on(z[0], z[1], a["id"])
                    on(z[2], z[3], a["id"])

    def test_brask_follows_you(self):
        k = actor(self.w, "brask")
        self.assertEqual(k["kind"], "keeper")
        st = k["states"]
        self.assertEqual(set(st), {"working", "dozing", "asleep"})
        loops = {st[s].get("sprite", k["sprite"]) for s in st}
        self.assertEqual(loops, {f"live/loops/brask-{s}.mp4" for s in st}, "a loop of his own for each state")
        for s in st.values():                     # each a patch of the cab's window, where his stills were cut
            self.assertEqual(s["rect"], [1900, 380, 200, 200])
        self.assertGreater(st["working"]["lamp"], st["dozing"]["lamp"])
        self.assertGreater(st["dozing"]["lamp"], st["asleep"]["lamp"])
        self.assertEqual(k["events"]["notify"]["sprite"], "live/actors/brask-event.webp")

    def test_the_golems_are_the_agents(self):
        g = actor(self.w, "golems")
        self.assertEqual(g["kind"], "agents")
        self.assertEqual(g["sprite"], "live/actors/golem.webp")
        self.assertEqual(g["front_sprite"], "live/actors/golem-front.webp")
        st = g["states"]
        self.assertEqual(set(st), {"working", "needs_you", "finished", "gone"})
        self.assertEqual(st["working"]["motion"], "wander")
        self.assertTrue(st["needs_you"].get("turn") and st["needs_you"].get("signal"),
                        "one that needs you turns to the cab and raises its glowing arm")
        self.assertEqual(st["finished"]["sprite"], "live/actors/golem-mast.webp", "a finished one carries a mast")
        self.assertGreater(len(g["zones"]), 1)

    def test_more_traffic_more_pours(self):
        pours = [a for a in self.w["actors"] if a["sprite"] == "live/loops/pour.mp4"]
        self.assertGreaterEqual(len(pours), 3)
        firsts = []
        for p in pours:
            self.assertEqual((p["kind"], p["signal"], p.get("blend")), ("signal", "net", "add"))
            self.assertEqual(len(p["levels"]), 1)
            self.assertTrue(p["states"]["0"].get("hidden"), f"{p['id']}: no pour on a quiet network")
            self.assertFalse(p["states"]["1"].get("hidden"))
            firsts.append(p["levels"][0])
        self.assertEqual(len(set(firsts)), len(firsts), "each crucible starts pouring at its own level")

    def test_the_furnace_is_the_cpu(self):
        f = [a for a in self.w["actors"] if a["sprite"] == "live/loops/furnace.mp4"]
        self.assertTrue(f)
        for a in f:
            self.assertEqual((a["kind"], a["signal"]), ("signal", "cpu"))
            lv = a["levels"]
            self.assertEqual(lv, sorted(lv))
            st = [a["states"][str(i)] for i in range(len(lv) + 1)]
            bright = [s.get("bright", 1.0) for s in st]
            self.assertEqual(bright, sorted(bright), "a low glow, up to a shower of sparks")
            self.assertLess(bright[0], bright[-1])

    def test_the_lava_is_the_labs_health(self):
        lava = [L for L in self.w["layers"] if L.get("id") == "lava"][0]
        gw = lava["glow"]
        self.assertEqual(gw["signal"], "health")
        self.assertTrue(gw.get("cover"), "the foundry layer has the river painted in: only the lava's light may dim")
        at = [gw["min"] + (gw["max"] - gw["min"]) * h for h in (0, 1, 2)]
        self.assertTrue(at[0] > at[1] > at[2], "bright when all is up, crusted when degraded, dark when down")
        self.assertLessEqual(at[2], 0.35)

    def test_notifications_burst_into_embers(self):
        e = actor(self.w, "embers")
        self.assertEqual(e["kind"], "event")
        self.assertEqual(e["sprite"], "live/loops/embers.mp4")
        self.assertEqual({v["event"] for v in e["on"]}, {"notify", "critical"})

    def test_fills_stamp_or_scrap_an_ingot(self):
        got = {}
        for a in self.w["actors"]:
            for v in a.get("on", []):
                if v["event"].startswith("fill_"):
                    got[v["event"]] = v.get("sprite", a["sprite"])
        self.assertEqual(got.get("fill_win"), "live/actors/ingot-win.webp")
        self.assertEqual(got.get("fill_loss"), "live/actors/ingot-loss.webp")

    def test_the_relay_lamp_is_vector(self):
        r = actor(self.w, "relay")
        self.assertEqual((r["kind"], r["signal"], r["sprite"]), ("signal", "vector", "live/actors/relay-lamp.webp"))
        st = r["states"]
        self.assertEqual(set(st), set(VECTOR))
        self.assertTrue(st["off"].get("hidden"))
        lit = st["speaking"].get("bright", 1.0)
        for s in ("idle", "thinking", "listening"):
            self.assertTrue(st[s].get("hidden") or st[s].get("bright", 1.0) < lit, f"the lamp is brightest when he speaks ({s})")

    def test_the_crows_follow_you(self):
        crows = [a for a in self.w["actors"] if a["sprite"] == "live/actors/crow.webp"]
        self.assertTrue(crows)
        for c in crows:
            self.assertEqual(c["kind"], "crowd")
            st = c["states"]
            self.assertEqual(st["working"]["motion"], "circle", "they wheel over the stacks while you work")
            for s in ("dozing", "asleep"):
                self.assertEqual(st[s].get("sprite"), "live/actors/crow-roost.webp", f"they roost when you're {s}")

    def test_the_foundry_sounds(self):
        files = [s["file"] for s in self.w["sounds"]["ambient"]]
        names = {os.path.splitext(os.path.basename(f))[0] for f in files}
        self.assertEqual(names, {"furnace", "hammer", "chain", "crow"}, "docs/worlds.md: furnace roar, hammers, chain and cable, crows")


if __name__ == "__main__":
    unittest.main()
