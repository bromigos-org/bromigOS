import subprocess
import urllib.parse

import yaml

from .config import SetupConfig, SetupError


def run(argv: list[str], data: str | None = None, timeout: int = 60) -> str:
    try:
        result = subprocess.run(argv, input=data, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise SetupError(f"{argv[0]} could not complete; inspect the local service logs.") from error
    if result.returncode:
        raise SetupError(f"{argv[0]} failed; inspect the local service logs (credentials are omitted here).")
    return result.stdout


def validate_cluster(config: SetupConfig) -> None:
    try:
        stat = config.kubeconfig.stat()
        if config.kubeconfig.is_symlink() or stat.st_uid != 0 or stat.st_mode & 0o022:
            raise SetupError("Kubeconfig must be a root-owned file not writable by other users.")
        data = yaml.safe_load(config.kubeconfig.read_text())
        for user in data.get("users", []):
            if "exec" in user.get("user", {}) or "auth-provider" in user.get("user", {}):
                raise SetupError("Fleet setup refuses executable kubeconfig authentication plugins.")
        contexts = {row["name"]: row["context"] for row in data.get("contexts", [])}
        clusters = {row["name"]: row["cluster"] for row in data.get("clusters", [])}
        server = clusters[contexts[config.context]["cluster"]]["server"]
        if urllib.parse.urlparse(server).hostname not in ("127.0.0.1", "localhost", "::1"):
            raise SetupError("Single-machine fleet setup requires a local K3s endpoint.")
    except (OSError, ValueError, KeyError, yaml.YAMLError) as error:
        raise SetupError("Cannot validate the selected local cluster configuration.") from error


def kubectl(config: SetupConfig, args: list[str], data: str | None = None) -> str:
    validate_cluster(config)
    return run(["k3s", "kubectl", "--kubeconfig", str(config.kubeconfig), "--context", config.context, *args], data)


def helm(config: SetupConfig, args: list[str]) -> str:
    validate_cluster(config)
    return run(["helm", "--kubeconfig", str(config.kubeconfig), "--kube-context", config.context, *args], timeout=660)
