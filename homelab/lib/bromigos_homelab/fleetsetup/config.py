"""The nonsecret request shared by the installer, desktop and command line."""

import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Final

DEFAULT_CONFIG: Final = Path("/etc/bromigos/fleet.json")
# The broker's own rule for its relay address (ghost-shift broker/relay.py, parse_events_config):
# https://<host>, nothing after it. Anything else the broker refuses at start.
RELAY_ADDRESS: Final = re.compile(r"https://[a-z0-9.-]{1,200}")
REQUIRED: Final = {"schema", "company_manifest", "runtime_bundle", "kubeconfig", "context"}


@dataclass(slots=True)
class SetupError(Exception):
    """A setup failure safe to display without subprocess output or credentials."""

    message: str

    def __str__(self) -> str:
        return self.message


@dataclass(frozen=True, slots=True)
class SetupConfig:
    company_manifest: Path
    runtime_bundle: Path
    kubeconfig: Path = Path("/etc/rancher/k3s/k3s.yaml")
    context: str = "default"
    events_relay: str = ""


def relay_address(value: str) -> str:
    """The events relay's address as the broker takes it; a trailing slash and capitals are forgiven."""
    if not isinstance(value, str):
        raise SetupError("events_relay must be the relay's https://<host> address.")
    address = value.strip().rstrip("/").lower()
    if not RELAY_ADDRESS.fullmatch(address):
        raise SetupError("Use the relay's address as https://<host>, with no path, port or query after it.")
    return address


def identity(config: SetupConfig) -> dict[str, str]:
    """The request's fields for a fingerprint; no relay leaves fingerprints as they were before relays."""
    return {key: str(value) for key, value in asdict(config).items() if key != "events_relay" or value}


def load(path: Path) -> SetupConfig:
    """Read a strict request; paths are relative to its file, never the current directory."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise SetupError("Cannot read fleet setup JSON.") from error
    if not isinstance(data, dict) or not REQUIRED <= set(data) or set(data) - REQUIRED - {"events_relay"}:
        raise SetupError("Fleet setup needs schema, company_manifest, runtime_bundle, kubeconfig and context, and optionally events_relay, only.")
    if type(data["schema"]) is not int or data["schema"] != 1:
        raise SetupError("Fleet setup schema must be 1.")
    for key in ("company_manifest", "runtime_bundle", "kubeconfig", "context"):
        value = data[key]
        if not isinstance(value, str) or not value.strip() or "\x00" in value:
            raise SetupError(f"{key} must name a file or directory.")
    return SetupConfig(
        (path.parent / data["company_manifest"]).resolve(),
        (path.parent / data["runtime_bundle"]).resolve(),
        (path.parent / data["kubeconfig"]).resolve(), data["context"],
        relay_address(data["events_relay"]) if "events_relay" in data else "",
    )


def save(path: Path, config: SetupConfig) -> None:
    """Create a private request without overwriting an existing setup."""
    document = {"schema": 1, "company_manifest": str(config.company_manifest.resolve()),
                "runtime_bundle": str(config.runtime_bundle.resolve()),
                "kubeconfig": str(config.kubeconfig.resolve()), "context": config.context}
    if config.events_relay:
        document["events_relay"] = relay_address(config.events_relay)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8", delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(document, stream, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, path)
    except FileExistsError as error:
        raise SetupError("Fleet setup already exists; choose another output file.") from error
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def set_relay(path: Path, address: str) -> str:
    """Point an existing request at an events relay, keeping its other fields, owner and mode."""
    address = relay_address(address)
    load(path)
    document = json.loads(path.read_text(encoding="utf-8"))
    document["events_relay"] = address
    stat = path.stat()
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8", delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(document, stream, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        temporary.chmod(stat.st_mode & 0o777)
        if os.geteuid() == 0:
            os.chown(temporary, stat.st_uid, stat.st_gid)
        temporary.replace(path)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return address
