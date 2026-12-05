"""bromigos server on Jetson. Python 3.6 is the vendor runtime on JetPack 4."""
import argparse
import json
import os
import sys
from typing import List

from host import detect, require_supported, UnsupportedHost
import workload


def main(args: List[str]) -> int:
    parser = argparse.ArgumentParser(prog="bromigos server",
                                     description="bromigOS Server: Jetson TX2 profile (experimental)")
    subs = parser.add_subparsers(dest="action")
    for name in ("status", "doctor"):
        sub = subs.add_parser(name)
        sub.add_argument("--json", action="store_true")
    sub = subs.add_parser("workload", help="manage the configured GPU container")
    sub.add_argument("operation", choices=("start", "stop", "logs", "run", "halt"))
    options = parser.parse_args(args or ["status"])
    try:
        if options.action == "workload":
            if os.geteuid() != 0:
                raise workload.WorkloadError("Run workload commands with sudo.")
            if options.operation in ("start", "run"):
                require_supported(detect())
            actions = {"start": workload.start, "stop": workload.stop,
                       "logs": workload.logs, "run": workload.run, "halt": workload.halt}
            return actions[options.operation]() or 0
        host = detect()
        require_supported(host)
        problem = ""
        try:
            ready = workload.runtime_ready()
            if not ready:
                problem = "NVIDIA container runtime is not registered with Docker."
        except workload.WorkloadError as error:
            ready, problem = False, str(error)
        report = {"schema": 1, "edition": "server", "profile": "jetson-tx2",
                  "experimental": True, "architecture": host.architecture, "l4t": host.l4t,
                  "container_runtime_ready": ready, "gpu_execution_verified": False,
                  "workload": workload.state(), "problem": problem}
        if options.json:
            print(json.dumps(report, sort_keys=True))
        else:
            print("bromigOS Server - Jetson TX2 (experimental)")
            print("L4T: {}; workload: {}".format(host.l4t, report["workload"]))
            print(problem or "NVIDIA runtime registered; GPU execution still needs a workload test.")
        return 1 if options.action == "doctor" and not ready else 0
    except (UnsupportedHost, workload.WorkloadError, OSError, json.JSONDecodeError) as error:
        print("bromigos server: {}".format(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
