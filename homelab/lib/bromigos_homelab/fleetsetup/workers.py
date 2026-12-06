"""Compile company-owned ARC runners with mandatory virtual-machine isolation."""
from pathlib import Path
from typing import Final

from bromigos_homelab.business import manifest

from .config import SetupError

CONTROLLER_IMAGE: Final = "ghcr.io/actions/gha-runner-scale-set-controller:0.14.2@sha256:1b4c7f62e971ab259a4b8798e48e2adaad4af747f45990f474ea5feefa03531d"
RUNNER_IMAGE: Final = "ghcr.io/actions/actions-runner:2.338.2@sha256:6d0b2d80d80f143f77dcb676e50920100bbb547e39e883454d57f45ab8c31300"
RUNTIME_CLASS: Final = "kata-qemu-runtime-rs"


def values(company_path: Path) -> dict:
    """Require an own runner App; never substitute a shared lab or host runner."""
    company = manifest.load(company_path)
    name = company["id"]
    lab = company.get("lab", {})
    app = company["github"].get("runner_app", {})
    if not lab.get("broker") or not lab.get("timer") or "lane" not in lab:
        raise SetupError("Fleet workers require a local lab lane, timer and broker.")
    if app.get("shared_lab_app") or not app.get("app_id") or not app.get("installation_id"):
        raise SetupError("Fleet workers require your own verified runner App identity.")
    if app.get("secret") != f"local:fleet/{name}-runner-app":
        raise SetupError("Import your own runner App into local:fleet/<company-id>-runner-app.")
    if len(name + "-agents-shell") > 45:
        raise SetupError("Company ID is too long for the GitHub runner scale-set names (maximum 32 characters).")
    namespace = f"fleet-{name}-workers"
    controller = {
        "fullnameOverride": "fleet-arc-controller",
        "image": {"repository": CONTROLLER_IMAGE.partition(":")[0],
                  "tag": CONTROLLER_IMAGE.partition(":")[2]},
        "serviceAccount": {"create": True, "name": "fleet-arc-controller"},
        "flags": {"watchSingleNamespace": namespace, "logLevel": "info", "logFormat": "json",
                  "healthProbeBindAddress": ":8081", "updateStrategy": "eventual"},
        "securityContext": {"runAsNonRoot": True, "runAsUser": 1000,
                            "allowPrivilegeEscalation": False, "capabilities": {"drop": ["ALL"]}},
        "resources": {"requests": {"cpu": "100m", "memory": "128Mi"},
                      "limits": {"memory": "512Mi"}},
    }
    result = {"controller": controller}
    for alias, suffix in (("agents", ""), ("timer", "-timer"), ("shell", "-shell")):
        result[alias] = {
            "githubConfigUrl": f"https://github.com/{company['github']['org']}",
            "githubConfigSecret": "fleet-runner-app",
            "runnerScaleSetName": f"{name}-agents{suffix}",
            "minRunners": 0,
            "maxRunners": lab["lane"]["runners"] if alias == "agents" else 1,
            "controllerServiceAccount": {"namespace": namespace, "name": "fleet-arc-controller"},
            "template": {"spec": {
                "runtimeClassName": RUNTIME_CLASS, "automountServiceAccountToken": False,
                "securityContext": {"runAsUser": 1001, "runAsGroup": 1001, "fsGroup": 1001},
                "containers": [{"name": "runner", "image": RUNNER_IMAGE,
                    "command": ["/home/runner/run.sh"],
                    "securityContext": {"privileged": False},
                    "resources": {"requests": {"cpu": "500m", "memory": "1Gi"},
                                  "limits": {"memory": lab["lane"]["memory_per_runner"]}},
                    "volumeMounts": [{"name": "work", "mountPath": "/home/runner/_work"}]}],
                "volumes": [{"name": "work", "emptyDir": {}}],
            }},
        }
    return result
