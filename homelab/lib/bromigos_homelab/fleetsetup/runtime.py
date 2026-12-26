"""Fixed Helm and Kubernetes operations for an explicitly trusted local release."""
import base64
import fcntl
import json
import os
import shutil
import signal
from dataclasses import asdict, replace

import yaml

from bromigos_homelab import secretstore
from bromigos_homelab.business import manifest

from .config import DEFAULT_CONFIG, SetupConfig, SetupError, save
from .credentials import resolve
from .health import refresh_cluster, status
from .operations import helm, kubectl, run, validate_cluster
from .release import Release, load
from .result import Result, Service
from .snapshot import fingerprint, stage


def inspect_rendered(text: str, release: Release) -> None:
    images: set[str] = set()
    def walk(value) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                if key in ("containers", "initContainers", "ephemeralContainers") and isinstance(child, list):
                    for container in child:
                        if isinstance(container, dict) and isinstance(container.get("image"), str):
                            images.add(container["image"])
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)
    try:
        for document in yaml.safe_load_all(text):
            walk(document)
    except yaml.YAMLError as error:
        raise SetupError("Helm rendered invalid YAML.") from error
    if not images.issubset(set(release.images)):
        raise SetupError("Helm rendered an image absent from the digest-pinned release inventory.")


def prepare(config: SetupConfig) -> Release:
    company = manifest.load(config.company_manifest)
    release = load(config.runtime_bundle)
    if config.events_relay and not any(chart.resource.name == CONTROL_PLANE for chart in release.charts):
        raise SetupError("The runtime has no control-plane chart to give the events relay to; prepare the runtime again, then plan.")
    repo = company["github"]["org"] + "/" + company["github"]["control_repo"]["name"]
    if repo != release.control_repo:
        raise SetupError("Runtime control repository differs from the company manifest.")
    from .binding import validate
    validate(config, release)
    from .bootstrap import host_ready
    host_ready()
    if not config.kubeconfig.is_file():
        raise SetupError("The selected kubeconfig is missing; set up the local K3s cluster first.")
    for command in ("helm", "k3s", "gh"):
        if shutil.which(command) is None:
            raise SetupError(f"Install {command} before applying the fleet runtime.")
    for chart in release.charts:
        rendered = run(["helm", "template", chart.resource.name, str(chart.path), "--namespace", chart.resource.namespace,
                        "-f", str(chart.values), *relay_values(config, chart)])
        inspect_rendered(rendered, release)
        if relay_values(config, chart):
            inspect_relay(rendered, config.events_relay)
    return release


CONTROL_PLANE = "fleet-control-plane"


def relay_values(config: SetupConfig, chart) -> list[str]:
    """The request's events relay, given to the control plane's chart; nothing when no relay is set."""
    if chart.resource.name != CONTROL_PLANE or not config.events_relay:
        return []
    from .relay import events_config
    return ["--set-json", "eventsConfig=" + json.dumps(events_config(config.events_relay), separators=(",", ":"))]


def inspect_relay(text: str, address: str) -> None:
    """The rendered control plane must hand the broker exactly this relay; an older chart ignores it."""
    try:
        documents = [d for d in yaml.safe_load_all(text) if isinstance(d, dict)]
        config_map = next(d for d in documents if d.get("kind") == "ConfigMap" and d.get("metadata", {}).get("name") == "fleet-service-config")
        relay = json.loads(config_map["data"]["events.json"]).get("relay")
    except (yaml.YAMLError, StopIteration, KeyError, TypeError, ValueError, AttributeError):
        relay = None
    if relay != address:
        raise SetupError("The prepared runtime's control plane does not carry the events relay; prepare the runtime again, then plan.")


def plan(config: SetupConfig, trust: bool) -> Result:
    try:
        release = prepare(config)
        if not trust:
            raise SetupError("The compiled bundle includes local company settings. Review them and explicitly trust this bundle with --trust-local-bundle, including when its source came from the verified public catalog.")
        return Result(True, "planned", services=tuple(Service(w.resource.name, "planned") for w in release.workloads), fingerprint=fingerprint(config), actions=(f"Install reviewed charts on {config.kubeconfig} context {config.context}.", "Install pinned Kata isolation on the single K3s node; its container runtime restarts during bootstrap.", "Resolve secretstore references and create persistent Kubernetes services as administrator.", "Verify provider sign-in and scheduler registration separately before declaring the fleet ready."))
    except (SetupError, manifest.ManifestError) as error:
        return Result(False, "blocked", (str(error),))



TOTAL_APPLY_TIMEOUT = 3600


def _expired(signum, frame) -> None:
    raise SetupError("Fleet apply exceeded its one-hour deadline; inspect installed releases before retrying.")


def apply(config: SetupConfig, trust: bool, expected: str) -> Result:
    if os.geteuid() != 0:
        return Result(False, "blocked", ("Apply needs administrator privileges.",))
    previous = signal.signal(signal.SIGALRM, _expired)
    signal.alarm(TOTAL_APPLY_TIMEOUT)
    try:
        with open("/run/bromigos-fleet.lock", "a", encoding="utf-8") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return Result(False, "blocked", ("Another fleet installation is in progress.",))
            return _apply(config, trust, expected)
    except SetupError as error:
        return Result(False, "degraded", (str(error),))
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


def _apply(config: SetupConfig, trust: bool, expected: str) -> Result:
    if os.geteuid() != 0:
        return Result(False, "blocked", ("Apply needs administrator privileges to install persistent fleet services.",))
    if not expected:
        return Result(False, "blocked", ("Apply requires --expected-plan from the reviewed plan.",))
    checked = plan(config, trust)
    if not checked.ok:
        return checked
    try:
        validate_cluster(config)
        from .bootstrap import cluster_ready, reusable, runtime_ready
        cluster_ready(config)
        config = stage(config, expected)
        release = prepare(config)
        reuse_kata = reusable(config, release.charts[0])
        store = secretstore.open_store()
        for generated in release.generated_secrets:
            store.generate(generated.name, generated.kind)
        secret_documents = []
        for secret in release.secrets:
            data = {key: base64.b64encode(resolve(ref, store).encode()).decode()
                    for key, ref in secret.keys.items()}
            secret_documents.append({"apiVersion": "v1", "kind": "Secret", "metadata": asdict(secret.resource), "data": data})
        for namespace in sorted({chart.resource.namespace for chart in release.charts} | {s.resource.namespace for s in release.secrets}):
            kubectl(config, ["apply", "-f", "-"], json.dumps({"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": namespace}}))
        for document in secret_documents:
            kubectl(config, ["apply", "-f", "-"], json.dumps(document))
        for chart in release.charts:
            if chart.resource.name == "fleet-kata" and reuse_kata:
                continue
            helm(config, ["upgrade", "--install", chart.resource.name, str(chart.path), "--namespace", chart.resource.namespace,
                  "-f", str(chart.values), *relay_values(config, chart), "--wait", "--wait-for-jobs", "--atomic", "--timeout", "10m"])
            if chart.resource.name == "fleet-kata":
                runtime_ready(config)
        company_id = manifest.load(config.company_manifest)["id"]
        installed = DEFAULT_CONFIG.parent / "fleets" / (company_id + ".json")
        installed.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
        pending = installed.with_suffix(".pending.json")
        save(pending, config)
        pending.chmod(0o644)
        pending.replace(installed)
        if not DEFAULT_CONFIG.exists():
            save(DEFAULT_CONFIG, config)
            DEFAULT_CONFIG.chmod(0o644)
        refresh_cluster(config)
        return replace(status(config), installed_config=str(installed))
    except (SetupError, secretstore.SecretError) as error:
        return Result(False, "degraded", (str(error),))
