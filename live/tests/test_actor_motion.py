"""The worlds' actors keep moving (live/actors.py): motion across successive frames.

    cd live && python -m unittest tests.test_actor_motion

Each test builds its actor definitions here, in the shape of one `[[actors]]` table of a
world's live/world.toml (the shipped worlds, e.g. themes/mire/live/world.toml, carry the
same keys), and hands them to the real `Def`, `Sprite` and `Actors`, as live/world.py
does (`A.Def(a, sprites, self)`, `A.Actors(self.defs)`, `self.actors.update(t, dt, sig)`).
No world file is read, no world is loaded (world=None) and no actor has levels: these
tests hold the motion as it is before Cinder's world and actor levels land.
"""
import builtins
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from live import actors as A  # noqa: E402

FPS = 30.0
DT = 1.0 / FPS


def _sprites():
    # one frame, square: (u0, v0, u1, v1, aspect), as build_atlas makes them
    return {"s": A.Sprite([(0.0, 0.0, 1.0, 1.0, 1.0)])}


def _system(*tables):
    sprites = _sprites()
    return A.Actors([A.Def(t, sprites, None) for t in tables])


def _run(acts, seconds, sig, t0=0.0):
    """Update frame by frame; yield (t, sprites) for each frame."""
    for k in range(int(seconds * FPS)):
        t = t0 + k * DT
        s = sig(t) if callable(sig) else sig
        sprites, _glows, _wakes = acts.update(t, DT, s)
        yield t, [spr for _depth, spr in sprites]


class Motion(unittest.TestCase):
    def test_a_wandering_agent_walks_toward_its_target_and_faces_its_way(self):
        acts = _system({"id": "eel", "kind": "agents", "sprite": "s", "height": 80,
                        "zones": [[400, 900, 1600, 930]],
                        "states": {"working": {"motion": "wander", "speed": 60, "bob": 1.5}}})
        sig = {"agents": [{"key": "a1", "status": "working"}]}
        xs, faces = [], []
        for _t, _s in _run(acts, 20.0, sig):
            inst = acts.insts[("eel", "a1")]
            xs.append(inst.x)
            faces.append(inst.face)
        self.assertGreater(max(xs) - min(xs), 50)                  # it went somewhere
        self.assertTrue(all(400 <= x <= 1600 for x in xs))           # and never left its zone
        for a, b, face in zip(xs, xs[1:], faces[1:]):
            self.assertLessEqual(abs(b - a), 60 * DT + 1e-9)         # no faster than its speed
            if abs(b - a) > 1e-9:
                self.assertEqual(face, 1.0 if b > a else -1.0)       # facing the way it goes

    def test_a_pacing_keeper_walks_its_path_and_back(self):
        acts = _system({"id": "smith", "kind": "keeper", "sprite": "s", "at": [1100, 1000],
                        "states": {"working": {"motion": "pace", "path": [1000, 1200],
                                               "speed": 100, "pause": 1.0}}})
        xs, faces = [], set()
        for _t, sprites in _run(acts, 12.0, {"user": "working"}):
            inst = acts.insts[("smith", "keeper")]
            xs.append(inst.x)
            faces.add(inst.face)
            self.assertEqual(len(sprites), 1)
            self.assertAlmostEqual(sprites[0]["x"], inst.x)          # drawn where it is
        self.assertTrue(all(1000 - 1e-6 <= x <= 1200 + 1e-6 for x in xs))
        self.assertAlmostEqual(min(xs), 1000, delta=1.0)             # to one end
        self.assertAlmostEqual(max(xs), 1200, delta=1.0)             # and to the other
        self.assertEqual(faces, {1.0, -1.0})                         # turning at each

    def test_a_crowd_circles_round_its_centre(self):
        acts = _system({"id": "sparks", "kind": "crowd", "sprite": "s", "height": 30,
                        "spots": [[1280, 700], [1300, 720], [1260, 690]], "around": [1280, 700],
                        "states": {"working": {"motion": "circle", "radius": 120, "rate": 0.25}}})
        seen = {i: [] for i in range(3)}
        for _t, _s in _run(acts, 8.0, {"user": "working"}):
            for i in range(3):
                inst = acts.insts[("sparks", i)]
                seen[i].append((inst.x, inst.y))
        for pts in seen.values():
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            self.assertGreater(max(xs) - min(xs), 100)               # round it, not parked
            self.assertGreater(max(ys) - min(ys), 40)                # in both directions, not a line across
            self.assertTrue(all(abs(x - 1280) <= 120 * 1.2 + 1e-6 for x in xs))
            self.assertGreater(len(set(pts)), len(pts) // 2)         # a new place most frames
            cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
            quarters = {(x > cx, y > cy) for x, y in pts
                        if abs(x - cx) > 0.25 * (max(xs) - cx) and abs(y - cy) > 0.25 * (max(ys) - cy)}
            self.assertEqual(len(quarters), 4)                       # round every side of its centre

    def test_a_bobbing_signal_rises_and_falls(self):
        acts = _system({"id": "buoy", "kind": "signal", "sprite": "s", "signal": "lab", "at": [900, 800],
                        "states": {"1": {"motion": "bob", "amp": 10, "rate": 0.5}}})
        ys = [s[0]["y"] for _t, s in _run(acts, 6.0, {"lab": 1}) if s]
        self.assertAlmostEqual(max(ys) - min(ys), 20, delta=1.0)     # amp up and amp down
        self.assertAlmostEqual((max(ys) + min(ys)) / 2, 800, delta=1.0)
        ups = sum(1 for a, b in zip(ys, ys[1:]) if b > a)
        downs = sum(1 for a, b in zip(ys, ys[1:]) if b < a)
        self.assertGreater(ups, 30)
        self.assertGreater(downs, 30)

    def test_a_crossing_craft_moves_across_at_its_speed(self):
        acts = _system({"id": "barge", "kind": "traffic", "sprite": "s", "signal": "net", "lanes": 1,
                        "span": [0, 1000], "speed": [100, 100], "dir": 1, "base": 1.0, "gain": 0.0,
                        "band": [600, 600]})
        xs = [s[0]["x"] for _t, s in _run(acts, 4.0, {"net": 1.0})]
        self.assertEqual(len(xs), int(4.0 * FPS))                    # carried, so drawn every frame
        steps = [b - a for a, b in zip(xs, xs[1:])]
        forward = [s for s in steps if s > 0]
        self.assertGreater(len(forward), len(steps) - 2)             # left to right (but a wrap at the end)
        for s in forward:
            self.assertAlmostEqual(s, 100 * DT, places=6)

    def test_an_actor_fades_in_then_a_leaving_agent_fades_out_and_goes(self):
        acts = _system({"id": "eel", "kind": "agents", "sprite": "s",
                        "zones": [[400, 900, 1600, 930]],
                        "states": {"working": {"motion": "bob", "amp": 2},
                                   "gone": {"motion": "hold", "fade": 2.0}}})
        here = {"agents": [{"key": "a1", "status": "working"}]}
        alphas, drawn_in = [], []
        for _t, sprites in _run(acts, 5.0, here):
            alphas.append(acts.insts[("eel", "a1")].alpha)
            drawn_in.extend(s["alpha"] for s in sprites)
        self.assertLess(alphas[0], 0.1)                              # it starts nearly unseen
        self.assertGreater(alphas[-1], 0.95)                         # and ends there
        self.assertTrue(all(b > a for a, b in zip(alphas, alphas[1:])))      # more there every frame
        self.assertGreater(sum(1 for a in alphas if 0.1 < a < 0.9), 20)      # over many frames, not at once
        self.assertGreater(sum(1 for a in drawn_in if 0.1 < a < 0.9), 20)    # and drawn so
        out, drawn = [], []
        for _t, sprites in _run(acts, 3.0, {"agents": []}, t0=5.0):
            inst = acts.insts.get(("eel", "a1"))
            out.append(None if inst is None else inst.alpha)
            drawn.append([s["alpha"] for s in sprites])
        fading = [a for a in out if a is not None]
        self.assertGreater(len(fading), 30)                          # it stays a while as it goes
        self.assertTrue(all(b < a for a, b in zip(fading[1:], fading[2:])))  # less there every frame
        self.assertGreater(sum(1 for a in fading if 0.1 < a < 0.9), 30)      # over its fade, not at once
        self.assertGreater(sum(1 for d in drawn for a in d if 0.1 < a < 0.9), 30)   # and drawn so
        self.assertIsNone(out[-1])                                   # then gone from the system
        self.assertEqual(drawn[-1], [])                              # and from the picture

    def test_a_hidden_state_fades_out_and_back_in(self):
        acts = _system({"id": "buoy", "kind": "signal", "sprite": "s", "signal": "lab", "at": [900, 800],
                        "states": {"1": {"motion": "hold"}, "0": {"motion": "hold", "hidden": True}}})
        list(_run(acts, 6.0, {"lab": 1}))
        self.assertGreater(acts.insts[("buoy", "one")].alpha, 0.95)
        out = [acts.insts[("buoy", "one")].alpha for _t, _s in _run(acts, 6.0, {"lab": 0}, t0=6.0)]
        self.assertTrue(all(b < a for a, b in zip(out, out[1:])))           # less there every frame
        self.assertGreater(sum(1 for a in out if 0.1 < a < 0.9), 20)        # over many frames
        self.assertLess(out[-1], 0.01)
        self.assertIn(("buoy", "one"), acts.insts)                          # hidden, not gone
        back = [acts.insts[("buoy", "one")].alpha for _t, _s in _run(acts, 6.0, {"lab": 1}, t0=12.0)]
        self.assertTrue(all(b > a for a, b in zip(back, back[1:])))
        self.assertGreater(sum(1 for a in back if 0.1 < a < 0.9), 20)
        self.assertGreater(back[-1], 0.95)

    def test_a_new_state_changes_the_motion(self):
        acts = _system({"id": "smith", "kind": "keeper", "sprite": "s", "at": [1100, 1000],
                        "states": {"working": {"motion": "pace", "path": [1000, 1200], "speed": 100},
                                   "asleep": {"motion": "hold", "at": [1500, 1000], "amp": 0}}})
        xs = [acts.insts[("smith", "keeper")].x for _t, _s in _run(acts, 4.0, {"user": "working"})]
        self.assertGreater(max(xs) - min(xs), 50)
        asleep = [acts.insts[("smith", "keeper")].x for _t, _s in _run(acts, 2.0, {"user": "asleep"}, t0=4.0)]
        self.assertEqual(acts.insts[("smith", "keeper")].state, "asleep")
        self.assertEqual(set(asleep), {1500})                        # at its own place, still

    def test_the_same_frames_give_the_same_motion(self):
        table = {"id": "eel", "kind": "agents", "sprite": "s", "zones": [[400, 900, 1600, 930]],
                 "states": {"working": {"motion": "wander", "speed": 40}}}
        sig = {"agents": [{"key": "a1", "status": "working"}]}

        def path():
            acts = _system(dict(table))
            return [(s[0]["x"], s[0]["y"]) for _t, s in _run(acts, 6.0, sig) if s]

        self.assertEqual(path(), path())                             # a function of time, not of the clock

    def test_no_world_file_and_no_levels_are_needed(self):
        tables = [{"id": "smith", "kind": "keeper", "sprite": "s",
                   "states": {"working": {"motion": "pace", "path": [1000, 1200], "speed": 100}}},
                  {"id": "eel", "kind": "agents", "sprite": "s", "zones": [[400, 900, 1600, 930]],
                   "states": {"working": {"motion": "wander", "speed": 40}}}]
        self.assertFalse(any("levels" in t for t in tables))
        acts = _system(*tables)
        self.assertTrue(all(d.world is None for d in acts.defs))
        refused = mock.Mock(side_effect=AssertionError("an actor read a file"))
        sig = {"user": "working", "agents": [{"key": "a1", "status": "working"}]}
        with mock.patch.object(builtins, "open", refused):
            frames = list(_run(acts, 3.0, sig))
        refused.assert_not_called()
        self.assertTrue(all(len(s) == 2 for _t, s in frames[int(FPS):]))   # both drawn, every frame


if __name__ == "__main__":
    unittest.main()
