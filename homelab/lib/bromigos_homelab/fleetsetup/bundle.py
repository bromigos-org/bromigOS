"""Assemble reviewed local chart sources and company-specific nonsecret values."""
import hashlib
import json
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from bromigos_homelab.business import manifest

from .config import SetupError
from .controlplane import ControlPlane, Identity, Images, compile_chart
from .release import load


@dataclass(frozen=True, slots=True)
class Build:
    company: Path
    settings: Path
    output: Path


def build(request: Build) -> Path:
    if request.output.exists():
        raise SetupError("Bundle output already exists; choose a new directory.")
    request.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="fleet-bundle-", dir=request.output.parent) as temporary:
        candidate = Path(temporary) / "bundle"
        _build(Build(request.company, request.settings, candidate))
        candidate.rename(request.output)
    return request.output / "release.json"


def _build(request: Build) -> Path:
    from .workers import values as worker_values
    company = manifest.load(request.company)
    from .binding import gateway
    gateway(company)
    try:
        data = json.loads(request.settings.read_text())
    except ValueError as error:
        raise SetupError("Bundle settings must be valid JSON.") from error
    if not isinstance(data, dict) or set(data) - {"source_commit", "identity", "images", "gateway", "engine_tree"} or not {"source_commit", "identity", "images", "gateway"} <= set(data):
        raise SetupError("Bundle settings need source_commit, identity, images, gateway and optionally engine_tree.")
    if not isinstance(data["source_commit"], str) or not re.fullmatch(r"[a-f0-9]{40}", data["source_commit"]):
        raise SetupError("Bundle settings must pin the engine source commit.")
    if data["identity"] is not None and (not isinstance(data["identity"], dict) or set(data["identity"]) != {"issuer", "jwks_url", "owner_sub"}):
        raise SetupError("Identity settings need issuer, jwks_url and the authenticated owner_sub.")
    if not isinstance(data["images"], dict) or set(data["images"]) - {"lead"} != {"postgres", "sessions", "broker"}:
        raise SetupError("Image settings need postgres, sessions and broker digest references, and optionally lead.")
    if not isinstance(data["gateway"], dict) or set(data["gateway"]) != {"modelList"}:
        raise SetupError("Gateway settings need an explicit modelList only.")
    identity = Identity(**data["identity"]) if data["identity"] is not None else None
    images = Images(**data["images"])
    lead = bool(images.lead)
    namespace = "fleet-" + company["id"]
    worker_namespace = namespace + "-workers"
    runner = company.get("github", {}).get("runner_app", {}).get("secret", "")
    if not runner:
        raise SetupError("The company needs its own runner App secret reference before compiling a bundle.")
    workers = worker_values(request.company)
    compile_chart(ControlPlane(request.company, identity, images), request.output)
    from .bootstrap import compile_chart as compile_bootstrap
    bootstrap_images = compile_bootstrap(request.output)
    if "engine_tree" in data:
        if not isinstance(data["engine_tree"], str) or not data["engine_tree"]:
            raise SetupError("engine_tree must name the reviewed company-compiled engine directory.")
        engine = (request.settings.parent / data["engine_tree"]).resolve()
        try:
            marker = json.loads((engine / ".engine.json").read_text())
        except (OSError, ValueError) as error:
            raise SetupError("Compiled engine tree must include its .engine.json provenance.") from error
        if not isinstance(marker, dict) or marker.get("commit") != data["source_commit"]:
            raise SetupError("Compiled engine provenance differs from the pinned runtime source.")
        if (engine / ".git").exists() or any(path.is_symlink() for path in engine.rglob("*")):
            raise SetupError("Use a clean compiled engine export without Git metadata or symbolic links.")
        if any(path.name == '__pycache__' or path.suffix in {'.pyc', '.pyo'} for path in engine.rglob('*')):
            raise SetupError('The compiled engine contains generated Python caches; rebuild it with bytecode disabled.')
        shutil.copytree(engine, request.output / "engine")
    installed = Path(__file__).resolve().parents[3] / "share" / "fleet-runtime" / "charts"
    if not installed.is_dir():
        installed = Path("/usr/share/bromigos/homelab/fleet-runtime/charts")
    for chart in ("gateway", "workers"):
        shutil.copytree(installed / chart, request.output / "charts" / chart)
    gateway_values = dict(data["gateway"], workerNamespace=worker_namespace, **({"lead": True} if lead else {}))
    (request.output / "gateway.json").write_text(json.dumps(gateway_values, indent=2) + "\n")
    (request.output / "workers.json").write_text(json.dumps(workers, indent=2) + "\n")
    prefix = "fleet/" + company["id"] + "-"
    generated = [("db-password", "password"), ("gateway-db-password", "password"),
                 ("writer-broker", "token"), ("writer-broker-ghosts", "token"), ("gateway-master", "token")]
    if lead:
        generated += [("lead-broker", "token"), ("writer-lead", "token"), ("lead-intake", "token")]
    runtime_keys = {key.replace("-", "_"): "store:" + prefix + key for key, _ in generated if key != "gateway-master"}
    release = {
        "schema": 1, "source_commit": data["source_commit"], "images": [image for image in data["images"].values() if image] + bootstrap_images,
        "charts": [{"name": "fleet-kata", "namespace": "kube-system", "path": "charts/kata-deploy-4.4.0.tgz", "values": "kata.json"}] + [{"name": "fleet-" + name, "namespace": worker_namespace if name == "workers" else namespace,
                    "path": "charts/" + name, "values": filename} for name, filename in
                   (("control-plane", "control-plane.json"), ("gateway", "gateway.json"), ("workers", "workers.json"))],
        "secrets": [{"name": "fleet-runtime", "namespace": namespace, "keys": runtime_keys},
                    {"name": "fleet-gateway", "namespace": namespace, "keys": {"master_key": "store:" + prefix + "gateway-master"}},
                    {"name": "fleet-runner-app", "namespace": worker_namespace,
                     "keys": {key: runner + "#" + key for key in ("github_app_id", "github_app_installation_id", "github_app_private_key")}}],
        "generated_secrets": [{"name": prefix + name, "kind": kind} for name, kind in generated],
        "workloads": [{"kind": "deployment", "name": name, "namespace": worker_namespace if role == "worker-controller" else namespace, "role": role}
                      for name, role in (("fleet-postgres", "postgres"), ("fleet-sessions", "session-store"), ("fleet-broker", "broker"),
                                         ("fleet-gateway", "gateway"), ("fleet-arc-controller", "worker-controller"))
                                         + ((("fleet-lead", "lead"),) if lead else ())],
        "persistent_claims": [{"name": name, "namespace": namespace} for name in
                              ("fleet-postgres", "fleet-broker", "fleet-gateway-accounts") + (("fleet-lead",) if lead else ())],
        "runner_namespace": worker_namespace, "control_repo": company["github"]["org"] + "/" + company["github"]["control_repo"]["name"],
        "workflows": ["heartbeat.yml", "tick.yml", "work.yml", "review.yml", "schedule.yml"],
    }
    import subprocess

    import yaml
    for chart in release["charts"]:
        output = subprocess.run(["helm", "template", chart["name"], str(request.output / chart["path"]), "--namespace", chart["namespace"],
                                 "-f", str(request.output / chart["values"])], capture_output=True, text=True, timeout=60, check=False)
        if output.returncode:
            raise SetupError("A compiled chart could not render; inspect the selected model and worker settings.")
        for document in yaml.safe_load_all(output.stdout):
            _images(document, release["images"])
    release["images"] = sorted(set(release["images"]))
    release["files"] = {path.relative_to(request.output).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                        for path in request.output.rglob("*") if path.is_file()}
    (request.output / "release.json").write_text(json.dumps(release, indent=2) + "\n")
    load(request.output)
    return request.output / "release.json"


def _images(value, result: list[str]) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if key in ("containers", "initContainers") and isinstance(child, list):
                result.extend(item["image"] for item in child if isinstance(item, dict) and isinstance(item.get("image"), str))
            _images(child, result)
    elif isinstance(value, list):
        for child in value:
            _images(child, result)
