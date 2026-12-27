import json
import subprocess
from dataclasses import dataclass
from typing import Final

from ..business import manifest
from .config import SetupConfig, SetupError
from .operations import kubectl, validate_cluster

IMAGE_DIGEST: Final = "sha256:20857d7d41a66ab79afb947ed21992b9cc533d99ac58622ee5ea1c40009849df"
TOKEN_DIR: Final = "/var/lib/litellm/chatgpt"
# GitHub Copilot's sign-in, where LiteLLM keeps it by default under the gateway's HOME
# (/var/lib/litellm in charts/gateway): litellm/llms/github_copilot/authenticator.py,
# `Authenticator.__init__` (GITHUB_COPILOT_TOKEN_DIR, default ~/.config/litellm/github_copilot).
COPILOT_TOKEN_DIR: Final = "/var/lib/litellm/.config/litellm/github_copilot"
ACCOUNTS: Final = "/var/lib/litellm"


@dataclass(frozen=True, slots=True)
class GatewayPod:
    name: str
    namespace: str
    container: str


@dataclass(frozen=True, slots=True)
class PodCommand:
    source: str
    data: str | None = None
    interactive: bool = False
    token_dir: str = TOKEN_DIR


def gateway_pod(config: SetupConfig, token_dir: str = TOKEN_DIR) -> GatewayPod:
    company = manifest.load(config.company_manifest)
    namespace = "fleet-" + company["id"]
    try:
        deployment = json.loads(kubectl(config, ["get", "deployment", "fleet-gateway", "-n", namespace, "-o", "json"]))
        if deployment["spec"]["replicas"] != 1:
            raise SetupError("ChatGPT onboarding requires one gateway replica per account.")
        uid = deployment["metadata"]["uid"]
        labels = deployment["spec"]["selector"]["matchLabels"]
        selector = ",".join(f"{key}={value}" for key, value in sorted(labels.items()))
        pods = json.loads(kubectl(config, ["get", "pods", "-n", namespace, "-l", selector, "-o", "json"]))["items"]
        running = [pod for pod in pods if pod.get("status", {}).get("phase") == "Running" and not pod["metadata"].get("deletionTimestamp")]
        if len(running) != 1:
            raise SetupError("Wait for exactly one running gateway pod before signing in or probing.")
        pod = running[0]
        owner = next(row for row in pod["metadata"]["ownerReferences"] if row.get("controller") and row["kind"] == "ReplicaSet")
        replica = json.loads(kubectl(config, ["get", "replicaset", owner["name"], "-n", namespace, "-o", "json"]))
        if replica["metadata"]["uid"] != owner["uid"] or not any(
                row.get("controller") and row["kind"] == "Deployment" and row["uid"] == uid
                for row in replica["metadata"]["ownerReferences"]):
            raise SetupError("Gateway pod ownership does not match the selected deployment.")
        containers = [row for row in pod["spec"]["containers"] if row["image"].endswith("@" + IMAGE_DIGEST)]
        if len(containers) != 1:
            raise SetupError("The gateway must run the supported pinned LiteLLM image before account access.")
        container = containers[0]
        env = {row["name"]: row.get("value") for row in container.get("env", [])}
        volumes = {row["name"]: row for row in pod["spec"].get("volumes", [])}
        mounts = container.get("volumeMounts", [])
        covering = [row for row in mounts if token_dir == row["mountPath"]
                    or token_dir.startswith(row["mountPath"].rstrip("/") + "/")]
        mounted = (len(covering) == 1 and covering[0]["mountPath"] in (token_dir, ACCOUNTS)
                   and not covering[0].get("readOnly") and not covering[0].get("subPath") and not covering[0].get("subPathExpr")
                   and volumes[covering[0]["name"]].get("persistentVolumeClaim", {}).get("claimName") == "fleet-gateway-accounts"
                   and not any(row["mountPath"].startswith(token_dir + "/") for row in mounts))
        if env.get("CHATGPT_TOKEN_DIR") != TOKEN_DIR or not mounted:
            raise SetupError("Gateway account storage must use its dedicated persistent token volume.")
        return GatewayPod(pod["metadata"]["name"], namespace, container["name"])
    except (ValueError, KeyError, TypeError, StopIteration) as error:
        raise SetupError("Cannot verify the gateway pod, image and account storage.") from error


def execute(config: SetupConfig, command: PodCommand) -> str:
    target = gateway_pod(config, command.token_dir)
    validate_cluster(config)
    argv = ["/usr/bin/k3s", "kubectl", "--kubeconfig", str(config.kubeconfig), "--context", config.context,
            "exec", "-n", target.namespace, target.name, "-c", target.container, "-i"]
    if command.interactive:
        argv.append("-t")
    argv += ["--", "python", "-c", command.source]
    try:
        result = subprocess.run(argv, input=command.data, text=True, capture_output=not command.interactive, timeout=960, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise SetupError("Gateway account operation did not finish; retry from your terminal.") from error
    if result.returncode:
        raise SetupError("Gateway account operation failed; credentials and service output are omitted.")
    return result.stdout or ""
