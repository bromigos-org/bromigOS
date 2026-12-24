"""Root probes the cluster; users independently check their own GitHub access."""
import hashlib
import json
import os
import tempfile
import time
from dataclasses import asdict
from pathlib import Path

from bromigos_homelab.business import manifest

from . import providers
from .config import DEFAULT_CONFIG, SetupConfig, SetupError, identity
from .operations import kubectl, run
from .release import load
from .relay import probe as relay_probe
from .result import Relay, Result, Service

CACHE = Path("/var/lib/bromigos/fleet/health")


def fingerprint(config: SetupConfig) -> str:
    data = json.dumps(identity(config), sort_keys=True).encode()
    return hashlib.sha256(data + (config.runtime_bundle / "release.json").read_bytes() + config.company_manifest.read_bytes()).hexdigest()


def refresh_cluster(config: SetupConfig) -> Result:
    if os.geteuid() != 0:
        return Result(False, "blocked", ("Refreshing cluster health needs administrator privileges.",))
    release = load(config.runtime_bundle)
    services: list[Service] = []
    blockers: list[str] = []
    for workload in release.workloads:
        resource = workload.resource
        try:
            doc = json.loads(kubectl(config, ["get", workload.kind, resource.name, "-n", resource.namespace, "-o", "json"]))
            desired = doc.get("spec", {}).get("replicas", 1)
            health = doc.get("status", {})
            ready = desired > 0 and health.get("readyReplicas", 0) >= desired and health.get("observedGeneration", 0) >= doc["metadata"].get("generation", 1)
        except (SetupError, ValueError, KeyError):
            ready = False
        services.append(Service(resource.name, "ready" if ready else "unavailable"))
        if not ready:
            blockers.append(f"Workload {resource.namespace}/{resource.name} is not ready.")
    for claim in release.persistent_claims:
        try:
            doc = json.loads(kubectl(config, ["get", "pvc", claim.name, "-n", claim.namespace, "-o", "json"]))
            ready = doc.get("status", {}).get("phase") == "Bound"
        except (SetupError, ValueError):
            ready = False
        services.append(Service(claim.name, "bound" if ready else "unavailable"))
        if not ready:
            blockers.append(f"Persistent storage {claim.namespace}/{claim.name} is not bound.")
    from .bootstrap import runtime_ready
    try:
        runtime_ready(config)
        services.append(Service("kata-isolation", "ready"))
    except SetupError as error:
        blockers.append(str(error))
        services.append(Service("kata-isolation", "unavailable"))
    from .workerhealth import registered as worker_registered
    registered = worker_registered(config, release.runner_namespace)
    services.append(Service("workers", "registered" if registered else "unavailable"))
    if not registered:
        blockers.append("The company's three ARC scale sets need registered, ready listeners using the isolated runner runtime.")
    result = Result(not blockers, "degraded" if blockers else "configured", tuple(blockers), tuple(services))
    CACHE.mkdir(mode=0o755, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=CACHE, delete=False) as stream:
        path = Path(stream.name)
        json.dump({"checked_at": time.time(), "fingerprint": fingerprint(config),
                   "kubeconfig_sha256": hashlib.sha256(config.kubeconfig.read_bytes()).hexdigest(),
                   "kubeconfig_stat": _kubeconfig_stat(config), "result": asdict(result)}, stream)
    path.chmod(0o644)
    path.replace(CACHE / (fingerprint(config) + ".json"))
    return result


def status(config: SetupConfig) -> Result:
    release = load(config.runtime_bundle)
    services: list[Service] = []
    blockers: list[str] = []
    try:
        digest = fingerprint(config)
        path = CACHE / (digest + ".json")
        if path.is_symlink():
            raise SetupError("Cluster health cache must not be a symbolic link.")
        stat = path.stat()
        cached = json.loads(path.read_text())
        if stat.st_uid != 0 or stat.st_mode & 0o022 or cached["fingerprint"] != digest or not 0 <= time.time() - cached["checked_at"] <= 60:
            raise SetupError("Cluster health cache is expired or untrusted.")
        if not isinstance(cached["result"]["blockers"], list) or not all(isinstance(item, str) for item in cached["result"]["blockers"]):
            raise SetupError("Invalid cluster health cache.")
        if not isinstance(cached["result"]["services"], list):
            raise SetupError("Invalid cluster health cache.")
        if any(set(row) != {"name", "state"} or not all(isinstance(value, str) for value in row.values()) for row in cached["result"]["services"]):
            raise SetupError("Invalid cluster health cache.")
        if cached["kubeconfig_stat"] != list(_kubeconfig_stat(config)):
            raise SetupError("Cluster configuration changed; refresh its health.")
        if os.access(config.kubeconfig, os.R_OK) and cached["kubeconfig_sha256"] != hashlib.sha256(config.kubeconfig.read_bytes()).hexdigest():
            raise SetupError("Cluster credentials changed; refresh their health.")
        blockers.extend(cached["result"]["blockers"])
        services.extend(Service(**row) for row in cached["result"]["services"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError, SetupError):
        blockers.append("Cluster health is unknown. Refresh it with administrator privileges: bromigos fleet status --refresh-cluster.")
    for workflow in release.workflows:
        try:
            doc = json.loads(run(["gh", "api", f"repos/{release.control_repo}/actions/workflows/{workflow}"]))
            enabled = doc.get("state") == "active"
        except (SetupError, ValueError):
            enabled = False
        services.append(Service(workflow, "active" if enabled else "unavailable"))
        if not enabled:
            blockers.append(f"Workflow {workflow} is unavailable or disabled; sign in with your GitHub account and install the pinned engine.")
    provider_health = providers.status(config)
    blockers.extend(provider_health.blockers)
    services.extend(provider_health.services)
    from .scheduler import inspect
    from .snapshot import fingerprint as plan_fingerprint
    scheduler = inspect(config)
    blockers.extend(scheduler.blockers)
    can_activate = not blockers and not (scheduler.enabled and scheduler.witnessed)
    ready = not blockers and scheduler.enabled and scheduler.witnessed
    if not ready:
        blockers.append("Explicit scheduler activation and a successful company heartbeat on an isolated worker are required.")
    services.append(Service("scheduler", "ready" if ready else "pending"))
    company_id = manifest.load(config.company_manifest)["id"]
    relay = None
    if config.events_relay:
        # Optional: the fleet still moves on its heartbeat without it, so it is shown, not a blocker.
        relay = Relay(config.events_relay, relay_probe(config.events_relay, company_id))
        services.append(Service("events-relay", relay.state))
    installed = DEFAULT_CONFIG.parent / "fleets" / (company_id + ".json")
    return Result(ready, "ready" if ready else "degraded", tuple(blockers), tuple(services),
                  fingerprint=plan_fingerprint(config), control_repo=scheduler.repository, can_activate=can_activate,
                  installed_config=str(installed) if installed.is_file() else "", relay=relay)


def _kubeconfig_stat(config: SetupConfig) -> tuple[int, int, int, int, int]:
    stat = config.kubeconfig.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns
