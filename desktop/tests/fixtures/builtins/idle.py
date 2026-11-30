"""bromigos idle (stand-in): the real CLI's answer, on a made-up laptop whose hypridle is running.

A render's throwaway session has no hypridle, so the real `bromigos idle status` says it isn't
running and Settings shows a warning no user of the made-up laptop would see. Everything else
(the policy, the presets, stay awake) is the real CLI's.
"""
import json
import os
import subprocess


def run(args, js, F):
    real = os.environ.get("BROMIGOS_REAL")
    if not real or not os.access(real, os.X_OK):
        raise SystemExit("bromigos stand-in: idle needs $BROMIGOS_REAL")
    argv = [real, "idle", *args] + (["--json"] if js else [])
    r = subprocess.run(argv, capture_output=True, text=True)
    if not js or args[:1] != ["status"] or r.returncode:
        print(r.stdout, end="")
        return r.returncode
    doc = json.loads(r.stdout)
    hd = doc.setdefault("hypridle", {})
    hd["running"] = True
    for key in ("warnings", "problems"):
        if isinstance(doc.get(key), list):
            doc[key] = [w for w in doc[key] if "hypridle isn't running" not in json.dumps(w)]
    print(json.dumps(doc))
    return 0
