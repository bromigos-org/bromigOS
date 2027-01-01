"""Parse a locally prepared, digest-checked declarative Helm release."""
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from .config import SetupError

NAME: Final = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
SHA: Final = re.compile(r"[a-f0-9]{64}")


@dataclass(frozen=True, slots=True)
class Resource:
    name: str
    namespace: str


@dataclass(frozen=True, slots=True)
class Workload:
    resource: Resource
    kind: str
    role: str


@dataclass(frozen=True, slots=True)
class Chart:
    resource: Resource
    path: Path
    values: Path


@dataclass(frozen=True, slots=True)
class Secret:
    resource: Resource
    keys: dict[str, str]


@dataclass(frozen=True, slots=True)
class GeneratedSecret:
    name: str
    kind: str


@dataclass(frozen=True, slots=True)
class Release:
    root: Path
    source_commit: str
    images: tuple[str, ...]
    charts: tuple[Chart, ...]
    secrets: tuple[Secret, ...]
    generated_secrets: tuple[GeneratedSecret, ...]
    workloads: tuple[Workload, ...]
    persistent_claims: tuple[Resource, ...]
    runner_namespace: str
    control_repo: str
    workflows: tuple[str, ...]


def resource(row: dict) -> Resource:
    for key in ("name", "namespace"):
        if not isinstance(row.get(key), str) or not NAME.fullmatch(row[key]):
            raise SetupError(f"Release resource has an invalid {key}.")
    return Resource(row["name"], row["namespace"])


def contained(root: Path, relative: str) -> Path:
    if not isinstance(relative, str) or Path(relative).is_absolute() or ".." in Path(relative).parts:
        raise SetupError("Release paths must stay inside the bundle.")
    path = root / relative
    if not path.resolve().is_relative_to(root.resolve()):
        raise SetupError("Release path escapes the bundle.")
    return path


def load(root: Path) -> Release:
    try:
        data = json.loads((root / "release.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise SetupError("Runtime bundle is missing a readable release.json.") from error
    expected = {"schema", "source_commit", "files", "images", "charts", "secrets", "workloads",
                "persistent_claims", "runner_namespace", "control_repo", "workflows", "generated_secrets"}
    if not isinstance(data, dict) or set(data) != expected or type(data["schema"]) is not int or data["schema"] != 1:
        raise SetupError("Runtime release has an unsupported schema or fields.")
    if not isinstance(data["source_commit"], str) or not re.fullmatch(r"[a-f0-9]{40}", data["source_commit"]):
        raise SetupError("Runtime release must pin its source commit.")
    files = data["files"]
    if not isinstance(files, dict) or not files:
        raise SetupError("Runtime release must list SHA256 checksums for every payload file.")
    actual = set()
    for path in root.rglob("*"):
        if path.is_symlink():
            raise SetupError("Runtime bundle must not contain symlinks.")
        if path.is_file() and path != root / "release.json":
            actual.add(path.relative_to(root).as_posix())
    if actual != set(files):
        raise SetupError("Runtime payload differs from the release file inventory.")
    for relative, digest in files.items():
        if not isinstance(digest, str) or not SHA.fullmatch(digest):
            raise SetupError("Runtime file checksum must be SHA256.")
        if hashlib.sha256(contained(root, relative).read_bytes()).hexdigest() != digest:
            raise SetupError(f"Runtime checksum mismatch: {relative}.")
    for key in ("images", "charts", "workloads", "persistent_claims", "workflows"):
        if not isinstance(data[key], list) or not data[key]:
            raise SetupError(f"Runtime release needs nonempty {key}.")
    if not isinstance(data["secrets"], list):
        raise SetupError("Runtime secrets must be a list of references.")
    for image in data["images"]:
        if not isinstance(image, str) or not re.fullmatch(r"[^\s@]+@sha256:[a-f0-9]{64}", image):
            raise SetupError("Every runtime image must be pinned by SHA256 digest.")
    charts = []
    for row in data["charts"]:
        if not isinstance(row, dict) or set(row) != {"name", "namespace", "path", "values"}:
            raise SetupError("Invalid release chart entry.")
        chart, values = contained(root, row["path"]), contained(root, row["values"])
        if not ((chart / "Chart.yaml").is_file() or (chart.is_file() and chart.suffix == ".tgz")) or not values.is_file():
            raise SetupError("Release chart or values file is missing.")
        charts.append(Chart(resource(row), chart, values))
    secrets = []
    for row in data["secrets"]:
        if not isinstance(row, dict) or set(row) != {"name", "namespace", "keys"} or not isinstance(row["keys"], dict):
            raise SetupError("Invalid release secret entry.")
        for key, ref in row["keys"].items():
            if not re.fullmatch(r"[A-Za-z0-9._-]+", key) or not isinstance(ref, str) or not re.fullmatch(r"(?:store|local|vault|sops|bitwarden):\S+", ref):
                raise SetupError("Runtime secrets must be secretstore references, never inline values.")
        secrets.append(Secret(resource(row), row["keys"]))
    generated = []
    if not isinstance(data["generated_secrets"], list):
        raise SetupError("generated_secrets must list local secretstore names and kinds.")
    for row in data["generated_secrets"]:
        if not isinstance(row, dict) or set(row) != {"name", "kind"}:
            raise SetupError("Invalid generated secret entry.")
        if not isinstance(row["name"], str) or not re.fullmatch(r"fleet/[a-z0-9][a-z0-9_-]*", row["name"]):
            raise SetupError("Generated secrets must use fleet/ names in the existing secret store.")
        if row["kind"] not in ("password", "apikey", "hex", "base64", "token"):
            raise SetupError("Unsupported generated secret kind.")
        generated.append(GeneratedSecret(row["name"], row["kind"]))
    workloads = []
    for row in data["workloads"]:
        if not isinstance(row, dict) or set(row) != {"name", "namespace", "kind", "role"} or row["kind"] not in ("deployment", "statefulset") or not isinstance(row["role"], str):
            raise SetupError("Runtime workloads must name deployments or statefulsets.")
        workloads.append(Workload(resource(row), row["kind"], row["role"]))
    roles = {w.role for w in workloads}
    if roles - {"lead"} != {"postgres", "session-store", "broker", "gateway", "worker-controller"}:
        raise SetupError("Runtime must cover postgres, session-store, broker, gateway and worker-controller roles, and at most a lead besides.")
    claims = []
    for row in data["persistent_claims"]:
        if not isinstance(row, dict) or set(row) != {"name", "namespace"}:
            raise SetupError("Invalid persistent claim entry.")
        claims.append(resource(row))
    if not isinstance(data["runner_namespace"], str) or not NAME.fullmatch(data["runner_namespace"]):
        raise SetupError("Invalid runner namespace.")
    if not isinstance(data["control_repo"], str) or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", data["control_repo"]):
        raise SetupError("Runtime must name the company's GitHub control repository.")
    if any(not isinstance(w, str) or not re.fullmatch(r"[A-Za-z0-9_-]+\.ya?ml", w) for w in data["workflows"]):
        raise SetupError("Runtime workflow names must name YAML files.")
    return Release(root, data["source_commit"], tuple(data["images"]), tuple(charts), tuple(secrets), tuple(generated),
                   tuple(workloads), tuple(claims), data["runner_namespace"], data["control_repo"], tuple(data["workflows"]))
