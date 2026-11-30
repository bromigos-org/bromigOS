"""tools/assets/check-lab-only.py: a world made on the cloud fails; Mire and Tidewell are the
only exceptions."""
import importlib.util
import json
import pathlib
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("check_lab_only", HERE / "check-lab-only.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class LabOnly(unittest.TestCase):
    def world(self, root, name, art=None, log=None):
        d = root / "themes" / name
        (d / "live").mkdir(parents=True)
        (d / "live" / "world.toml").write_text("format = 1\n")
        if art is not None:
            (d / "art.toml").write_text(art)
        if log is not None:
            (d / "art.log.jsonl").write_text("".join(json.dumps(r) + "\n" for r in log))
        return d

    def run_on(self, build):
        with tempfile.TemporaryDirectory() as t:
            root = pathlib.Path(t)
            (root / "themes").mkdir()
            build(root)
            return mod.main(root)

    def test_a_lab_world_passes(self):
        art = ('format = 1\nlab_only = true\n[[assets]]\nid = "a"\nkind = "image"\n'
               'model = "homelab:qwen-image-2512"\nprompt = "p"\nout = "a.png"\n'
               '[[assets]]\nid = "b"\nkind = "cutout"\ninput = "@a"\nout = "b.png"\n')
        log = [{"asset": "a", "kind": "image", "status": "succeeded", "backend": "comfyui:homelab", "credits": 0}]
        self.assertEqual(self.run_on(lambda r: self.world(r, "rime", art, log)), 0)

    def test_cloud_models_logs_and_missing_keys_fail(self):
        cases = [
            None,                                                        # no art.toml at all
            "format = 1\n",                                              # lab_only missing
            'format = 1\nlab_only = true\n[[assets]]\nid = "a"\nkind = "image"\nmodel = "gpt-image-2.5-flare"\nprompt = "p"\nout = "a.png"\n',
            'format = 1\nlab_only = true\n[defaults]\nprovider = "nolgia"\n[[assets]]\nid = "a"\nkind = "image"\nmodel = "m"\nprompt = "p"\nout = "a.png"\n',
        ]
        for art in cases:
            with self.subTest(art=art):
                self.assertEqual(self.run_on(lambda r: self.world(r, "rime", art)), 1)
        nolgia = [{"asset": "a", "kind": "image", "status": "succeeded", "credits": 8}]
        self.assertEqual(self.run_on(lambda r: self.world(r, "rime", "format = 1\nlab_only = true\n", nolgia)), 1)

    def test_mire_and_tidewell_were_made_before_the_rule(self):
        art = 'format = 1\n[[assets]]\nid = "a"\nkind = "image"\nmodel = "gpt-image-2.5-flare"\nprompt = "p"\nout = "a.png"\n'
        self.assertEqual(self.run_on(lambda r: (self.world(r, "mire", art), self.world(r, "tidewell", art))), 0)

    def test_the_repository_keeps_the_rule(self):
        self.assertEqual(mod.main(), 0)


if __name__ == "__main__":
    unittest.main()
