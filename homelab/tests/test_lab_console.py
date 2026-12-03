"""The lab console's status cards and models, against recorded answers (labfake.py).

    PYTHONPATH=lib:../lib python -m unittest discover -s tests
"""
import unittest
from unittest import mock
import urllib.parse

import labfake
from bromigos_homelab import console, labmodels, registry, snapshot
from bromigos_homelab.registry import Adapter, register


def card(doc, cid):
    return next((c for c in doc["cards"] if c["id"] == cid), None)


class StatusTest(unittest.TestCase):
    def test_cards_from_what_the_lab_has(self):
        with labfake.Lab():
            doc = console.status()
        ids = [c["id"] for c in doc["cards"]]
        for want in ("nodes", "gpus", "services", "deployments", "workloads", "storage", "alerts", "jobs", "secrets"):
            self.assertIn(want, ids)
        self.assertEqual(ids, [c["id"] for c in sorted(doc["cards"], key=lambda c: (c["order"], c["title"]))])
        for c in doc["cards"]:
            self.assertIn(c["state"], console.CARD_STATES)
            self.assertTrue(c["hint"], f"{c['id']} has no hover hint")
            for it in c["items"]:
                self.assertIn(it["state"], console.ITEM_STATES)

    def test_nodes_merged_and_generic(self):
        with labfake.Lab():
            c = card(console.status(), "nodes")
        names = [i["name"] for i in c["items"]]
        self.assertEqual(len(names), len(set(names)), "one row per host, whichever sources know it")
        self.assertIn("gpu-node", names)
        gpu = next(i for i in c["items"] if i["name"] == "gpu-node")
        self.assertIsNotNone(gpu["cpu_pct"])
        self.assertIn("root disk", gpu["hint"])

    def test_gpus_from_dcgm_and_comfyui(self):
        with labfake.Lab():
            c = card(console.status(), "gpus")
        g = next(i for i in c["items"] if "5090" in i["name"])
        self.assertTrue(g["vram"].endswith("GiB"))
        self.assertIn("comfyui", g["holds"])
        self.assertGreater(g["vram_total"], 30 * 2**30)
        sparks = [i for i in c["items"] if "GB10" in i["name"]]
        self.assertEqual(len(sparks), 3)
        self.assertEqual(sparks[0]["vram"], "unified memory")

    def test_services_and_an_unreachable_one(self):
        with labfake.Lab() as lab:
            c = card(console.status(), "services")
        by = {i["name"]: i for i in c["items"]}
        self.assertEqual(by["comfyui"]["kind"], "ComfyUI")
        self.assertEqual(by["voice"]["state"], "ok")
        self.assertIn("TTS on", by["voice"]["detail"])
        self.assertEqual(by["ollama"]["state"], "crit")            # down: a red row, never a crash
        self.assertIn("unreachable", by["ollama"]["detail"])
        self.assertIn("ollama", lab.down)

    def test_whole_source_down_is_unreachable_not_a_crash(self):
        with labfake.Lab() as lab:
            lab.down |= {"prometheus", "k3s", "comfyui", "voice", "litellm", "vault"}
            doc = console.status()
        self.assertTrue(doc["cards"])
        al = card(doc, "alerts")
        self.assertEqual(al["state"], "unreachable")
        self.assertIn("prometheus", al["errors"])

    def test_argo_problems_first(self):
        with labfake.Lab():
            c = card(console.status(), "deployments")
        states = [i["state"] for i in c["items"]]
        self.assertEqual(states, sorted(states, key=lambda s: {"crit": 0, "warn": 1, "unknown": 2, "ok": 3}[s]))
        self.assertIn("synced and healthy", c["summary"])

    def test_hide(self):
        with labfake.Lab('[console]\nhide = ["voice*", "homelab-*"]\n'):
            doc = console.status()
        dep = [i["name"] for i in card(doc, "deployments")["items"]]
        self.assertFalse([n for n in dep if n.startswith("homelab-")])
        self.assertNotIn("voice", dep)

    def test_only(self):
        with labfake.Lab():
            doc = console.status(only={"gpus"})
        self.assertEqual([c["id"] for c in doc["cards"]], ["gpus"])

    def test_nothing_configured(self):
        with labfake.Lab() as lab:
            import os
            with open(os.environ["BROMIGOS_HOMELAB_CONFIG"], "w") as f:
                f.write("")
            from bromigos_homelab import config
            config._cache.update(sig=None)
            doc = console.status()
            self.assertIsNotNone(lab)
        self.assertFalse(doc["configured"])
        self.assertEqual(doc["cards"], [])


class GPUExporterGenerationsTest(unittest.TestCase):
    """DCGM Exporter 4.9.0 renamed its metrics and reports utilisation as a ratio and memory in
    bytes (labfake's dcgm_4_9). The readings are the same from the old exporter, the new one,
    and a lab that runs both."""
    UTIL = "/api/v1/query?query=DCGM_FI_DEV_GPU_UTIL"

    def gpus(self, change=None):
        with labfake.Lab() as lab:
            for r in lab.http["prometheus"][self.UTIL]["data"]["result"]:
                if r["metric"]["hostname"] == "gpu-node":
                    r["value"][1] = "37"                                # the recording is of an idle lab
            if change:
                change(lab)
            got = labmodels.gpus()
            c = card(console.status(), "gpus")
        return [{k: round(v, 6) if isinstance(v, float) else v for k, v in g.items()} for g in got], c

    def test_old_exporter(self):
        gpus, c = self.gpus()
        g = next(x for x in gpus if x["host"] == "gpu-node")
        self.assertEqual((g["util_pct"], g["temp_c"], g["power_w"]), (37.0, 49.0, 76.82))
        self.assertEqual((g["vram_used"], g["vram_total"]), (14317 * 2**20, (14317 + 17784) * 2**20))
        self.assertIn("37% busy, 49 °C, 77 W", next(i for i in c["items"] if i["host"] == "gpu-node")["hint"])

    def test_new_exporter(self):
        old, new = self.gpus(), self.gpus(lambda lab: lab.dcgm_4_9())
        self.assertEqual(new[0], old[0])
        self.assertEqual(new[1]["items"], old[1]["items"])
        self.assertEqual(len(new[0]), 4)

    def test_a_lab_with_both(self):
        old = self.gpus()
        mixed = self.gpus(lambda lab: lab.dcgm_4_9(hosts={"gpu-node"}))       # the Sparks stay on the old exporter
        self.assertEqual(mixed[0], old[0])

        def both(lab):                                                        # every GPU reported twice: the new
            lab.dcgm_4_9(keep_old=True)                                       # exporter's readings, each GPU once
            for name in labfake.DCGM_4_9:
                for r in lab.http["prometheus"]["/api/v1/query?query=" + name]["data"]["result"]:
                    r["value"][1] = "1"
        twice = self.gpus(both)
        self.assertEqual(twice[0], old[0])
        self.assertEqual(twice[1]["items"], old[1]["items"])

    def test_snapshot_asks_for_both_generations(self):
        answers = {"count((DCGM_FI_DEV_GPU_UTIL_RATIO * 100 or DCGM_FI_DEV_GPU_UTIL))": "4",
                   "avg((DCGM_FI_DEV_GPU_UTIL_RATIO * 100 or DCGM_FI_DEV_GPU_UTIL))": "37",
                   "sum((DCGM_FI_DEV_FB_USED_BYTES / 1048576 or DCGM_FI_DEV_FB_USED))": "14317",
                   "sum((DCGM_FI_DEV_FB_FREE_BYTES / 1048576 or DCGM_FI_DEV_FB_FREE))": "17784",
                   "max((DCGM_FI_DEV_GPU_TEMP_CELSIUS or DCGM_FI_DEV_GPU_TEMP))": "49",
                   "sum((DCGM_FI_DEV_BOARD_POWER_WATTS or DCGM_FI_DEV_POWER_USAGE))": "111.1"}
        with labfake.Lab() as lab:
            for q, v in answers.items():
                lab.http["prometheus"]["/api/v1/query?" + urllib.parse.urlencode({"query": q})] = {
                    "status": "success", "data": {"resultType": "vector", "result": [{"metric": {}, "value": [0, v]}]}}
            gpu = snapshot()["gpu"]                                           # assembled from the capabilities
        self.assertEqual(gpu, {"count": 4, "utilNow": 37.0, "utilSeries": [], "vramUsed": 14317 * 2**20,
                               "vramTotal": (14317 + 17784) * 2**20, "tempC": 49.0, "powerW": 111.1})


class GenericCardTest(unittest.TestCase):
    def test_item_state(self):
        s = console.item_state
        self.assertEqual(s({"state": "failed"}), "crit")
        self.assertEqual(s({"up": False}), "crit")
        self.assertEqual(s({"sync": "out_of_sync", "health": "healthy"}), "warn")
        self.assertEqual(s({"health": "degraded", "sync": "synced"}), "crit")
        self.assertEqual(s({"state": "ok"}), "ok")
        self.assertEqual(s({"name": "x"}), "unknown")

    def test_a_new_capability_gets_a_card_and_an_adapter_its_own_cards(self):
        caps_before = registry.CAPABILITIES
        registry.CAPABILITIES = caps_before + ("kettles",)

        @register
        class Kettles(Adapter):
            type = "kettle-test"
            provides = ("kettles",)
            local = True

            def kettles(self):
                return [{"name": "office", "state": "crit", "temp_c": 99}, {"name": "lab", "up": True}]

            def cards(self):
                return [{"title": "Tea", "items": [{"name": "earl grey", "state": "ok"}], "summary": "brewing"}]

        try:
            with labfake.Lab('[[source]]\nname = "kettles"\ntype = "kettle-test"\n'):
                doc = console.status()
        finally:
            registry.CAPABILITIES = caps_before
            registry.ADAPTERS.pop("kettle-test", None)
            console.SPECS.pop("kettles", None)
        k = card(doc, "kettles")
        self.assertIsNotNone(k, "a capability nobody shaped still gets a card")
        self.assertEqual(k["state"], "crit")
        self.assertEqual({i["name"]: i["state"] for i in k["items"]}, {"office": "crit", "lab": "ok"})
        tea = next(c for c in doc["cards"] if c["title"] == "Tea")
        self.assertEqual(tea["state"], "ok")
        self.assertEqual(tea["sources"], ["kettles"])

    def test_register_card_first_wins(self):
        a = console.register_card("zz-test", title="One", build=lambda r: {"items": []}, needs=())
        b = console.register_card("zz-test", title="Two", build=lambda r: {"items": []}, needs=())
        self.assertIs(a, b)
        self.assertEqual(console.SPECS["zz-test"]["title"], "One")
        console.SPECS.pop("zz-test")


class ModelsTest(unittest.TestCase):
    def test_inventory(self):
        with labfake.Lab():
            inv = labmodels.inventory()
        kinds = {s["source"]: s for s in inv["servers"]}
        comfy = kinds["comfyui"]
        files = [m["name"] for m in comfy["models"] if m.get("folder")]
        self.assertTrue(any("qwen_image" in f for f in files))
        self.assertTrue(any(f.endswith(".gguf") for f in files))
        voice = kinds["voice"]
        self.assertTrue(all(m["loaded"] for m in voice["models"]))
        self.assertTrue(all(m["can"] == [] for m in voice["models"]), "the voice models are never unloadable here")
        self.assertIn("ollama", inv["errors"])

    def test_unload_rules(self):
        with labfake.Lab() as lab:
            with self.assertRaises(labmodels.Refused) as e:
                labmodels.unload("voice")
            self.assertIn("never", str(e.exception))
            msg = labmodels.unload("comfyui")
            self.assertIn("/free", msg)
            self.assertIn(("comfyui", "/free", {"unload_models": True, "free_memory": True}), lab.posts)
            with self.assertRaises(labmodels.Refused):
                labmodels.load("comfyui")
            with self.assertRaises(labmodels.Refused):
                labmodels.unload("no-such-model")
        self.assertFalse([p for p in lab.posts if p[0] == "voice"], "nothing is ever sent to the voice service")


LLAMA = """
[[source]]
name = "llama"
type = "llamacpp"
endpoint = "http://desk.lab.example:8080"
"""
# llama-server's router list (tools/server/README.md, "Using multiple models"): each with its status.
LLAMA_MODELS = {"data": [
    {"id": "ggml-org/gemma-3-4b-it-GGUF:Q4_K_M", "object": "model", "status": {"value": "loaded", "args": ["llama-server", "-ctx", "4096"]}},
    {"id": "qwen3-8b-q4_k_m", "object": "model", "status": {"value": "unloaded"}},
    {"id": "big-one", "object": "model", "status": {"value": "unloaded", "failed": True, "exit_code": 1}},
    {"id": "half-there", "object": "model", "status": {"value": "downloading"}},
]}


class LlamaCppTest(unittest.TestCase):
    """bromigos lab models with llama.cpp's llama-server in router mode (BROMI-339)."""

    def lab(self):
        lab = labfake.Lab(extra_toml=LLAMA)
        lab.http["llama"] = {"/models": LLAMA_MODELS}
        return lab

    def test_its_models_and_what_each_can_do(self):
        with self.lab():
            inv = labmodels.inventory()
        llama = next(s for s in inv["servers"] if s["source"] == "llama")
        self.assertEqual((llama["kind"], llama["up"], llama["detail"]), ("llama.cpp", True, "1 loaded of 4"))
        rows = {m["name"]: m for m in llama["models"]}
        self.assertEqual(rows["ggml-org/gemma-3-4b-it-GGUF:Q4_K_M"]["can"], ["unload"])
        self.assertIs(rows["ggml-org/gemma-3-4b-it-GGUF:Q4_K_M"]["loaded"], True)
        self.assertEqual(rows["qwen3-8b-q4_k_m"]["can"], ["load"])
        self.assertEqual(rows["big-one"]["note"], "its last load failed")
        self.assertEqual((rows["half-there"]["installed"], rows["half-there"]["can"]), (False, []))

    def test_load_and_unload_go_through_its_own_routes(self):
        with self.lab() as lab:
            msg = labmodels.load("qwen3-8b-q4_k_m")
            self.assertIn("loaded on llama", msg)
            labmodels.unload("ggml-org/gemma-3-4b-it-GGUF:Q4_K_M")
            with self.assertRaises(labmodels.Refused):
                labmodels.load("not-on-it")
        self.assertEqual([p for p in lab.posts if p[0] == "llama"],
                         [("llama", "/models/load", {"model": "qwen3-8b-q4_k_m"}),
                          ("llama", "/models/unload", {"model": "ggml-org/gemma-3-4b-it-GGUF:Q4_K_M"})])

    def test_a_refusal_says_llama_servers_own_words(self):
        import io
        import urllib.error
        err = urllib.error.HTTPError("http://desk.lab.example:8080/models/load", 400, "Bad Request", {},
                                     io.BytesIO(b'{"error": {"message": "model is already loaded"}}'))
        with self.lab(), mock.patch("bromigos_homelab.adapters.models.LlamaCpp.load", side_effect=err):
            with self.assertRaises(labmodels.Refused) as e:
                labmodels.load("qwen3-8b-q4_k_m")
        self.assertIn("model is already loaded", str(e.exception))

    def test_probe_tells_a_router_from_a_one_model_server(self):
        from bromigos_homelab.adapters.models import LlamaCpp
        a = LlamaCpp({"name": "x", "endpoint": "http://x:8080"})
        with mock.patch.object(LlamaCpp, "get_json", return_value=LLAMA_MODELS):
            self.assertTrue(a.probe())
        with mock.patch.object(LlamaCpp, "get_json", return_value={"data": [{"id": "only", "object": "model"}]}):
            self.assertFalse(a.probe(), "-m one model: /v1/models-like, no status: the openai type")


if __name__ == "__main__":
    unittest.main()
