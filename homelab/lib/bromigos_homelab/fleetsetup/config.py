"""The nonsecret request shared by the installer, desktop and command line."""

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Final

DEFAULT_CONFIG: Final = Path("/etc/bromigos/fleet.json")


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


def load(path: Path) -> SetupConfig:
    """Read a strict request; paths are relative to its file, never the current directory."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise SetupError("Cannot read fleet setup JSON.") from error
    if not isinstance(data, dict) or set(data) != {"schema", "company_manifest", "runtime_bundle", "kubeconfig", "context"}:
        raise SetupError("Fleet setup needs schema, company_manifest, runtime_bundle, kubeconfig and context only.")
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
    )


def save(path: Path, config: SetupConfig) -> None:
    """Create a private request without overwriting an existing setup."""
    document = {"schema": 1, "company_manifest": str(config.company_manifest.resolve()),
                "runtime_bundle": str(config.runtime_bundle.resolve()),
                "kubeconfig": str(config.kubeconfig.resolve()), "context": config.context}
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
