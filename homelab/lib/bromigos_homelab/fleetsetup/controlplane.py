"""Compile the persistent control plane; worker and gateway releases remain separate."""
import json
import re
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import urlparse

from bromigos_homelab.business import manifest

from .config import SetupError


@dataclass(frozen=True, slots=True)
class Identity:
    issuer: str
    jwks_url: str
    owner_sub: str

    def __post_init__(self) -> None:
        if not all(isinstance(value, str) for value in (self.issuer, self.jwks_url, self.owner_sub)):
            raise SetupError("Identity fields must be text.")
        for value in (self.issuer, self.jwks_url):
            parsed = urlparse(value)
            if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
                raise SetupError("Use your identity provider's HTTPS issuer and JWKS URLs.")
        if not re.fullmatch(r"[A-Za-z0-9_.:@/-]{1,200}", self.owner_sub):
            raise SetupError("Use the subject from your own authenticated identity provider.")


@dataclass(frozen=True, slots=True)
class Images:
    postgres: str
    sessions: str
    broker: str

    def __post_init__(self) -> None:
        for value in (self.postgres, self.sessions, self.broker):
            if not isinstance(value, str) or not re.fullmatch(r"[^\s@]+@sha256:[a-f0-9]{64}", value):
                raise SetupError("Control-plane images must use SHA256 digests.")


def settings(company_path: Path, identity: Identity | None = None) -> dict:
    company = manifest.load(company_path)
    name = company["id"]
    github = company["github"]
    session_config = {
        "issuer": identity.issuer if identity else "https://localhost/disabled-person-api",
        "jwks_url": identity.jwks_url if identity else "https://localhost/disabled-person-api/jwks",
        "tenants": {name: {"name": company["name"], "members": [{"sub": identity.owner_sub, "role": "owner"}] if identity else []}},
        "writers": {
            "broker": {"profile": "relay", "token_file": "/runtime-secrets/writer_broker", "tenants": [name]},
            "broker-ghosts": {"profile": "ghost", "token_file": "/runtime-secrets/writer_broker_ghosts", "tenants": [name]},
        },
    }
    broker_config = {
        "audience": f"http://fleet-broker.fleet-{name}.svc.cluster.local:8080",
        "businesses": {name: {
            "repository_owner_id": github["org_id"], "repository_id": github["control_repo"]["id"],
            "repository": github["org"] + "/" + github["control_repo"]["name"],
            "default_branch": github["control_repo"]["default_branch"],
            "workflows": {".github/workflows/work.yml": ["author", "author-gpt", "author-local", "second-review", "review-gate"],
                          ".github/workflows/review.yml": ["review", "review-gate"], ".github/workflows/schedule.yml": ["schedule", "schedule-local"]},
        }},
        "sessions": {"url": f"http://fleet-broker.fleet-{name}.svc.cluster.local:8084",
                     "ghost_token_file": "/runtime-secrets/writer_broker_ghosts", "grant_seconds": 21600,
                     "purposes": {name: ["author", "author-gpt", "author-local", "review", "schedule", "schedule-local", "second-review", "review-gate"]}},
    }
    return {"companyId": name, "sessionsConfig": session_config, "brokerConfig": broker_config}


@dataclass(frozen=True, slots=True)
class ControlPlane:
    company_path: Path
    identity: Identity | None
    images: Images


def compile_chart(request: ControlPlane, destination: Path) -> Path:
    source = Path(__file__).resolve().parents[3] / "share" / "fleet-runtime" / "charts" / "control-plane"
    if not source.is_dir():
        source = Path("/usr/share/bromigos/homelab/fleet-runtime/charts/control-plane")
    if destination.exists():
        raise SetupError("Control-plane output already exists; choose a new directory.")
    values = settings(request.company_path, request.identity)
    values["images"] = asdict(request.images)
    values["workerNamespace"] = "fleet-" + values["companyId"] + "-workers"
    shutil.copytree(source, destination / "charts" / "control-plane")
    (destination / "control-plane.json").write_text(json.dumps(values, indent=2) + "\n")
    return destination / "control-plane.json"
