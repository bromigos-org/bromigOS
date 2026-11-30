"""Sample readings for pictures and clips: a made-up machine instead of the one drawing.

The offscreen renderer (tools/offscreen.py with OFF_DEMO=1) and the theme previews' child
(desktop/lib/bromigos_previews.py) call install() before the live layer reads anything. After
it, the den's screens, the decks and the worlds show a made-up machine ("AMD Ryzen 9 7900",
an RTX 4070, a 990 PRO and a 4 TB disk, readings that drift gently), optionally a made-up lab
(the widgets' demo_lab.py), no agents of the user's, no VECTOR feed and no sound. Nothing is
read from the machine the picture is drawn on.
"""
import math
import threading
import time


def snapshot(t, lab=None):
    """The readings at t seconds: the same numbers the widgets' demo shows (37% of 64 GB,
    58 °C, 2.3 MB/s). VRAM is in MiB, as the live layer reads it from nvidia-smi."""
    cores = [max(2.0, min(96.0, 22 + 18 * math.sin(t * 0.7 + i * 0.9) + 10 * math.sin(t * 2.3 + i)))
             for i in range(24)]
    return {"cpu": sum(cores) / len(cores), "cores": cores, "cpu_temp": 58.0, "cpu_freq": 4710.0,
            "mem": 37.0, "mem_used": 23.6 * 2 ** 30, "mem_total": 64 * 2 ** 30, "swap": 0.0,
            "gpu": 23.0, "vram": 26.0, "vram_used": 3.1 * 1024, "vram_total": 12 * 1024,
            "gpu_temp": 51.0, "gpu_power": 74.0, "gpu_fan": 32.0, "gpu_clock": 1830.0,
            "rx": 2.3e6 * (0.8 + 0.2 * math.sin(t * 0.5)), "tx": 3.5e5,
            "rx_hist": [2.0e6 + 1.5e6 * math.sin(i * 0.4) ** 2 for i in range(48)],
            "tx_hist": [2.5e5 + 1.8e5 * math.sin(i * 0.5 + 1) ** 2 for i in range(48)],
            "disks": {"nvme0n1": {"read": 1.2e6, "write": 3.4e5}}, "nvme_temps": {"nvme0n1": 41.0},
            "mounts": [{"mount": "/", "used": 702e9, "total": 1863e9, "pct": 37.7, "fs": "btrfs",
                        "dev": "nvme0n1p2"},
                       {"mount": "/data", "used": 2.61e12, "total": 3.73e12, "pct": 70.0, "fs": "ext4",
                        "dev": "sda1"}],
            "cluster": dict(lab, generatedAt=time.time() - 4) if lab else None, "cluster_ok": bool(lab),
            "cluster_at": time.time() if lab else 0, "fills_total": None, "board_temp": 38.0,
            "chipset_temp": 51.0}


STATIC = {"cpu_model": "AMD Ryzen 9 7900", "threads": 24, "cores_phys": 12,
          "kernel": "6.16.8-arch1-1", "arch": "x86_64", "sys": "Linux",
          "gpu_name": "NVIDIA GeForce RTX 4070",
          "drives": [{"name": "nvme0n1", "model": "Samsung SSD 990 PRO 2TB", "size": 2000398934016, "nvme": True},
                     {"name": "sda", "model": "WDC WD40EFRX", "size": 4000787030016, "nvme": False}]}


def install(lab=None):
    """Replace the live layer's readers with the made-up machine (and lab, when given)."""
    import live.data as LD

    class DemoData:
        def __init__(self, cfg, on_event):
            self.cfg, self.on_event = cfg, on_event
            self.lock = threading.Lock()
            self.paused = False
            self.stop = threading.Event()
            self.t0 = time.monotonic()
            self.static = dict(STATIC)
            self.minute = {"cpu": [], "rx": [], "tx": []}
            self.s = snapshot(0.0, lab)

        def snapshot(self):
            return snapshot(time.monotonic() - self.t0, lab)

        def take_minute(self):
            return {"cpu": 24.0, "rx": 2.4e6, "tx": 3.0e5}

        def start(self):
            pass

        def _set(self, **kw):
            self.s.update(kw)

    LD.Data = DemoData
    try:                                        # the world's own feeds (agents, models, VECTOR): off
        import live.worldfeed as WF
        WF.Feed.start = lambda self: None
    except Exception:
        pass
    try:
        import live.activity as AC

        class _Working:
            def state(self):
                return "working"

            def level(self):
                return 1.0

            def cursor(self):
                return (0.0, 0.0)

            def __getattr__(self, k):
                return lambda *a, **kw: None
        AC.get = lambda: _Working()
        import live.world as LW
        LW.activity = AC.get
    except Exception:
        pass
    try:
        import live.sound as SND
        for n in dir(SND):
            if callable(getattr(SND, n)) and n.startswith("play"):
                setattr(SND, n, lambda *a, **kw: None)
    except Exception:
        pass
    return DemoData
