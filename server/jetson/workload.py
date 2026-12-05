"""One supervised GPU workload on the Jetson Server profile, using vendor Docker."""
import json
import os
import re
import subprocess
from pathlib import Path
from typing import List, NamedTuple, Sequence

CONFIG = Path("/etc/bromigos/jetson-workload.json")
DATA = Path("/var/lib/bromigos/jetson/workload")
UNIT = "bromigos-server-workload.service"
CONTAINER = "bromigos-server-workload"
CID = Path("/run/bromigos-server-workload/container.id")
DOCKER = ["/usr/bin/docker", "--host=unix:///var/run/docker.sock"]


class WorkloadError(RuntimeError):
    """A workload could not be validated or started."""


class Workload(NamedTuple):
    image: str
    command: List[str]
    memory_mib: int
    cpus: int


def load(path: Path = CONFIG) -> Workload:
    with path.open() as stream:
        doc = json.load(stream)
    if not isinstance(doc, dict) or set(doc) != {"image", "command", "memory_mib", "cpus"}:
        raise WorkloadError("The workload needs image, command, memory_mib and cpus only.")
    image, command = doc["image"], doc["command"]
    if (not isinstance(image, str) or not re.fullmatch(
            r"[a-z0-9][a-z0-9._:/-]*@sha256:[a-f0-9]{64}", image)):
        raise WorkloadError("Set image to a locally pulled repository@sha256:digest.")
    if (not isinstance(command, list) or not all(isinstance(arg, str) and "\0" not in arg
                                                for arg in command)):
        raise WorkloadError("command must be a JSON array of arguments, without NUL bytes.")
    memory, cpus = doc["memory_mib"], doc["cpus"]
    if type(memory) is not int or not 256 <= memory <= 3072:
        raise WorkloadError("memory_mib must be an integer from 256 to 3072.")
    if type(cpus) is not int or not 1 <= cpus <= 4:
        raise WorkloadError("cpus must be an integer from 1 to 4.")
    return Workload(image, command, memory, cpus)


def output(args: Sequence[str]) -> str:
    try:
        result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                universal_newlines=True, timeout=15, check=True)
    except (OSError, subprocess.TimeoutExpired, subprocess.CalledProcessError) as error:
        # Docker errors may echo image names or application credentials.
        raise WorkloadError("The local Docker command failed or timed out; check Docker "
                            "and the NVIDIA runtime on this host.") from error
    return result.stdout.strip()


def runtime_ready() -> bool:
    try:
        runtimes = json.loads(output(DOCKER + ["info", "--format", "{{json .Runtimes}}"]))
    except json.JSONDecodeError as error:
        raise WorkloadError("Docker returned invalid runtime information.") from error
    return isinstance(runtimes, dict) and isinstance(runtimes.get("nvidia"), dict)


def control(args: Sequence[str]) -> int:
    try:
        return subprocess.run(args, timeout=60).returncode
    except (OSError, subprocess.TimeoutExpired) as error:
        raise WorkloadError("The workload control command failed or timed out.") from error


def validate_image(work: Workload) -> None:
    if not runtime_ready():
        raise WorkloadError("Docker has no NVIDIA runtime; install it through JetPack.")
    details = output(DOCKER + ["image", "inspect", "--format",
                              '{{.Os}}|{{.Architecture}}|{{index .Config.Labels "com.bromigos.jetson.l4t"}}',
                              work.image])
    if details != "linux|arm64|32.7.6":
        raise WorkloadError("Use a local Linux ARM64 image qualified for L4T 32.7.6, "
                            "labelled com.bromigos.jetson.l4t=32.7.6.")


def argv(work: Workload) -> List[str]:
    return DOCKER + ["run", "--rm", "--name", CONTAINER, "--runtime=nvidia",
                     "--pull=never", "--cidfile", str(CID),
                     "--label=com.bromigos.managed=server-jetson",
                     "--env=NVIDIA_VISIBLE_DEVICES=all",
                     "--env=NVIDIA_DRIVER_CAPABILITIES=compute,utility,video",
                     "--init", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                     "--memory={}m".format(work.memory_mib),
                     "--memory-swap={}m".format(work.memory_mib), "--cpus={}".format(work.cpus),
                     "--pids-limit=256", "--log-driver=journald",
                     "--mount", "type=bind,src={},dst=/work".format(DATA),
                     "--workdir=/work", work.image] + work.command


def run() -> None:
    work = load()
    validate_image(work)
    DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
    args = argv(work)
    os.execv(args[0], args)


def halt() -> int:
    if not CID.exists():
        return 0
    cid = CID.read_text().strip()
    if not re.fullmatch(r"[a-f0-9]{64}", cid):
        raise WorkloadError("Invalid workload container receipt.")
    present = output(DOCKER + ["ps", "--all", "--no-trunc", "--filter", "id=" + cid,
                              "--format", "{{.ID}}"])
    if not present:
        return 0
    if present != cid:
        raise WorkloadError("Docker returned a different workload container.")
    owner = output(DOCKER + ["inspect", "--format",
                            '{{index .Config.Labels "com.bromigos.managed"}}', cid])
    if owner != "server-jetson":
        raise WorkloadError("The workload receipt does not identify a bromigOS container.")
    return control(DOCKER + ["stop", "-t", "20", cid])


def start() -> int:
    validate_image(load())
    return control(["/bin/systemctl", "enable", "--now", UNIT])


def stop() -> int:
    return control(["/bin/systemctl", "disable", "--now", UNIT])


def logs() -> int:
    return control(["/bin/journalctl", "-u", UNIT, "--no-pager", "-n", "100"])


def state() -> str:
    try:
        result = subprocess.run(["/bin/systemctl", "is-active", UNIT], stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, universal_newlines=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    return result.stdout.strip() or "unknown"
