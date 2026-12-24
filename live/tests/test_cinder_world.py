"""Cinder's live world (themes/cinder/live/world.toml; docs/worlds.md, "Cinder"), without a GPU.

    cd live && python -m unittest tests.test_cinder_world

Levels: a signal actor's `levels` steps a reading from 0 to 1 (live/live/actors.py,
`_sync_signal`). Cinder: the world's file names only files that are there, and binds each
element of Cinder's design to a real reading or event (docs/theming.md, "Signals and events").
"""
import os
import sys
import tomllib
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from live import actors as A  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
THEME = os.path.join(REPO, "themes", "cinder")
WORLD = os.path.join(THEME, "live", "world.toml")
# the readings and events the live layer has (live/live/world.py, `_signals`; docs/theming.md)
SIGNALS = {"cpu", "gpu", "mem", "net", "net_rx", "net_tx", "health", "lab_green", "storm", "lab", "fills",
           "ingress", "user", "activity", "vector", "agents", "agents_working", "models", "hour", "daylight",
           "moon_phase", "tide"}
EVENTS = {"notify", "critical", "fill", "fill_win", "fill_loss", "fill_open", "lab_alert", "login"}
VECTOR = {"off", "idle", "thinking", "speaking", "listening", "error"}


def _signal_actor(states, levels=None, signal="cpu"):
    t = {"id": "x", "kind": "signal", "signal": signal, "sprite": "s", "states": states}
    if levels is not None:
        t["levels"] = levels
    d = A.Def(t, {"s": A.Sprite([(0.0, 0.0, 1.0, 1.0, 1.0)])}, None)
    return d, A.Actors([d])


class Levels(unittest.TestCase):
    def state(self, acts, d, signal, v):
        acts._sync_signal(d, 0.0, {signal: v})
        return acts.insts[(d.id, "one")].state

    def test_a_reading_steps_through_its_levels(self):
        d, acts = _signal_actor({"0": {}, "1": {}, "2": {}, "3": {}}, levels=[0.25, 0.5, 0.8])
        for v, want in ((0.0, "0"), (0.1, "0"), (0.25, "1"), (0.3, "1"), (0.5, "2"), (0.79, "2"),
                        (0.8, "3"), (1.0, "3")):
            self.assertEqual(self.state(acts, d, "cpu", v), want, f"cpu {v}")

    def test_without_levels_a_reading_is_its_whole_number(self):
        d, acts = _signal_actor({"0": {}, "1": {}, "2": {}}, signal="health")
        self.assertEqual(self.state(acts, d, "health", 0), "0")
        self.assertEqual(self.state(acts, d, "health", 2), "2")
        d, acts = _signal_actor({"0": {}, "1": {}})
        self.assertEqual(self.state(acts, d, "cpu", 0.3), "0")     # unchanged for worlds without levels

    def test_a_name_or_a_switch_ignores_levels(self):
        d, acts = _signal_actor({k: {} for k in VECTOR}, levels=[0.5], signal="vector")
        self.assertEqual(self.state(acts, d, "vector", "speaking"), "speaking")
        d, acts = _signal_actor({"0": {}, "1": {}}, levels=[0.5], signal="lab_green")
        self.assertEqual(self.state(acts, d, "lab_green", True), "1")


class Cinder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(WORLD, "rb") as f:
            cls.w = tomllib.load(f)
        cls.actors = {a["id"]: a for a in cls.w["actors"]}

    def kinds(self, kind):
        return [a for a in self.w["actors"] if a["kind"] == kind]

    def test_it_is_a_dry_world_of_cinders_layers(self):
        self.assertEqual(self.w["format"], 1)
        self.assertEqual(self.w["name"], "Cinder")
        self.assertNotIn("water", self.w)
        self.assertEqual([L["id"] for L in self.w["layers"]], ["sky", "glow", "foundry", "lava", "crane"])
        self.assertEqual(sum(1 for L in self.w["layers"] if L.get("sky")), 1)

    def test_every_file_it_names_is_there(self):
        rels = [L["file"] for L in self.w["layers"]] + [s["file"] for s in self.w["sounds"]["ambient"]]
        for a in self.w["actors"]:
            rels += [a[k] for k in ("sprite", "front_sprite") if a.get(k)]
            rels += [st["sprite"] for st in (a.get("states") or {}).values() if st.get("sprite")]
            rels += [ev["sprite"] for ev in (a.get("events") or {}).values() if ev.get("sprite")]
            rels += [v["sprite"] for v in a.get("on", []) if v.get("sprite")]
        self.assertGreater(len(rels), 20)
        for rel in rels:
            self.assertTrue(os.path.isfile(os.path.join(THEME, rel)), rel)

    def test_every_moving_thing_is_a_real_reading_or_event(self):
        for a in self.w["actors"]:
            if a["kind"] == "signal":
                self.assertIn(a["signal"], SIGNALS, a["id"])
            if a.get("requires"):
                self.assertIn(a["requires"], SIGNALS, a["id"])
            for v in a.get("on", []):
                self.assertIn(v["event"], EVENTS, a["id"])
        for e in self.w.get("effects", []):
            if e.get("signal"):
                self.assertIn(e["signal"], SIGNALS, e["type"])

    def test_a_stepped_reading_has_a_state_for_every_step(self):
        stepped = [a for a in self.kinds("signal") if a.get("levels")]
        self.assertTrue(stepped)
        for a in stepped:
            self.assertEqual(a["levels"], sorted(a["levels"]), a["id"])
            self.assertTrue(all(0 < lv <= 1 for lv in a["levels"]), a["id"])
            self.assertEqual(set(a["states"]), {str(i) for i in range(len(a["levels"]) + 1)}, a["id"])

    def test_the_keeper_follows_you(self):
        keeper, = self.kinds("keeper")
        self.assertEqual(keeper["id"], "brask")
        self.assertEqual(set(keeper["states"]), {"working", "dozing", "asleep"})
        for st in keeper["states"].values():
            self.assertEqual(st["rect"], [1900, 380, 200, 200])           # the cab's window (art.toml keeper-crop)

    def test_the_golems_are_the_agents(self):
        golems, = self.kinds("agents")
        self.assertEqual(set(golems["states"]), {"working", "needs_you", "finished", "gone"})
        self.assertTrue(golems["states"]["needs_you"]["turn"] and golems["states"]["needs_you"]["signal"])
        self.assertEqual(golems["states"]["finished"]["sprite"], "live/actors/golem-mast.webp")

    def test_the_network_pours_more_crucibles(self):
        pours = [a for a in self.kinds("signal") if a["signal"] == "net"]
        self.assertEqual(len(pours), 3)
        firsts = sorted(a["levels"][0] for a in pours)
        self.assertEqual(len(set(firsts)), 3)                               # one more crucible at each step
        for a in pours:
            self.assertTrue(a["states"]["0"]["hidden"])
            self.assertFalse(a["states"]["1"].get("hidden", False))

    def test_the_cpu_is_the_furnace(self):
        furnaces = [a for a in self.kinds("signal") if a["signal"] == "cpu"]
        self.assertTrue(furnaces)
        for a in furnaces:
            bright = [a["states"][str(i)]["bright"] for i in range(len(a["levels"]) + 1)]
            self.assertEqual(bright, sorted(bright), a["id"])              # a low glow, up to a shower of sparks

    def test_the_lab_is_the_smoking_ground(self):
        smoke = self.actors["smoke"]
        self.assertEqual((smoke["signal"], smoke["requires"]), ("health", "lab"))
        self.assertEqual(set(smoke["states"]), {"0", "1", "2"})
        bright = [smoke["states"][k]["bright"] for k in ("0", "1", "2")]
        self.assertEqual(bright, sorted(bright))                           # thin, thicker, thick

    def test_vector_is_the_relay(self):
        relay = self.actors["relay"]
        self.assertEqual(relay["signal"], "vector")
        self.assertEqual(set(relay["states"]), VECTOR)
        self.assertTrue(relay["states"]["off"]["hidden"])
        self.assertEqual(max(relay["states"], key=lambda k: relay["states"][k].get("bright", 0)), "speaking")

    def test_the_widgets_keep_off_what_moves(self):
        # themes/cinder/widgets/layout.toml's [[clear]] rects are fractions of the 2560x1440
        # plate; Brask, the relay, the furnaces and the pours must stand inside one, or a
        # widget may be placed over them (widgets/layouts.py)
        with open(os.path.join(THEME, "widgets", "layout.toml"), "rb") as f:
            clear = tomllib.load(f)["clear"]

        def inside(x, y):
            return any(r[0] <= x / 2560 <= r[0] + r[2] and r[1] <= y / 1440 <= r[1] + r[3]
                       for r in (c["rect"] for c in clear))
        for aid in ("brask", "relay", "furnace", "furnace-mid", "pour-hall", "pour-mid", "pour-far"):
            x, y = self.actors[aid]["at"]
            self.assertTrue(inside(x, y), f"{aid} at {x},{y} is under no clear rect")
        bx, by, bw, bh = self.actors["brask"]["states"]["working"]["rect"]
        self.assertTrue(inside(bx, by) and inside(bx + bw, by + bh))      # his whole window

    def test_notifications_fills_and_activity(self):
        events = {v["event"] for a in self.kinds("event") for v in a["on"]}
        self.assertTrue({"notify", "critical", "fill_win", "fill_loss"} <= events)
        crows = self.kinds("crowd")
        self.assertTrue(crows)
        for a in crows:
            self.assertEqual(set(a["states"]), {"working", "dozing", "asleep"})
            self.assertEqual(a["states"]["working"]["motion"], "circle")      # wheeling over the stacks
            self.assertEqual(a["states"]["dozing"]["sprite"], "live/actors/crow-roost.webp")

    def test_its_sounds(self):
        names = {os.path.basename(s["file"]) for s in self.w["sounds"]["ambient"]}
        self.assertEqual(names, {"furnace.wav", "hammer.wav", "chain.wav", "crow.wav"})
        for s in self.w["sounds"]["ambient"]:
            self.assertLess(os.path.getsize(os.path.join(THEME, s["file"])), 256 * 1024, s["file"])


if __name__ == "__main__":
    unittest.main()
