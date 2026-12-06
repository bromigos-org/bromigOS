"""Bind an administrator's reviewed plan to a root-owned immutable input copy."""
import hashlib
import json
import shutil
import tempfile
from dataclasses import asdict
from pathlib import Path

from .config import SetupConfig, SetupError
from .release import load

STATE = Path("/var/lib/bromigos/fleet/releases")


def fingerprint(config: SetupConfig) -> str:
    load(config.runtime_bundle)
    digest = hashlib.sha256(json.dumps({k: str(v) for k, v in asdict(config).items()}, sort_keys=True).encode())
    digest.update(config.company_manifest.read_bytes())
    for path in sorted(config.runtime_bundle.rglob("*")):
        if path.is_file():
            digest.update(path.relative_to(config.runtime_bundle).as_posix().encode())
            digest.update(b"executable" if path.stat().st_mode & 0o111 else b"regular")
            digest.update(path.read_bytes())
    stat = config.kubeconfig.stat()
    digest.update(str((stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns)).encode())
    return digest.hexdigest()


def stage(config: SetupConfig, expected: str) -> SetupConfig:
    if fingerprint(config) != expected:
        raise SetupError("Setup inputs changed after review; run plan again.")
    STATE.mkdir(parents=True, exist_ok=True, mode=0o755)
    temporary = Path(tempfile.mkdtemp(prefix="pending-", dir=STATE))
    try:
        shutil.copytree(config.runtime_bundle, temporary / "runtime", symlinks=True)
        shutil.copyfile(config.company_manifest, temporary / "company.yaml")
        copied = SetupConfig(temporary / "company.yaml", temporary / "runtime", config.kubeconfig, config.context)
        load(copied.runtime_bundle)
        if fingerprint(config) != expected:
            raise SetupError("Setup inputs changed while staging; run plan again.")
        for source in config.runtime_bundle.rglob("*"):
            if source.is_file() and (source.read_bytes() != (copied.runtime_bundle / source.relative_to(config.runtime_bundle)).read_bytes()
                    or bool(source.stat().st_mode & 0o111) != bool((copied.runtime_bundle / source.relative_to(config.runtime_bundle)).stat().st_mode & 0o111)):
                raise SetupError("Runtime payload changed while staging.")
        if copied.company_manifest.read_bytes() != config.company_manifest.read_bytes():
            raise SetupError("Company manifest changed while staging.")
        for path in temporary.rglob("*"):
            path.chmod(0o755 if path.is_dir() or path.stat().st_mode & 0o111 else 0o644)
        temporary.chmod(0o755)
        destination = STATE / expected
        if destination.exists():
            for path in temporary.rglob("*"):
                other = destination / path.relative_to(temporary)
                if path.is_file() and (not other.is_file() or path.read_bytes() != other.read_bytes()
                        or bool(path.stat().st_mode & 0o111) != bool(other.stat().st_mode & 0o111)):
                    raise SetupError("Existing release snapshot differs; inspect it before retrying setup.")
        else:
            temporary.rename(destination)
        return SetupConfig(destination / "company.yaml", destination / "runtime", config.kubeconfig, config.context)
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)
