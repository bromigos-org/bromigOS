"""JetPack platform checks, shared by the Server command and Debian pre-install check.

This profile runs on JetPack's Python 3.6; keep it standard-library only.
"""
import platform
import re
from pathlib import Path
from typing import NamedTuple, Tuple


class Host(NamedTuple):
    architecture: str
    distribution: str
    version: str
    compatible: Tuple[str, ...]
    l4t: str


class UnsupportedHost(RuntimeError):
    """The detected board or vendor software is outside this profile."""


def read(path: Path) -> str:
    try:
        return path.read_text().strip().strip("\0")
    except FileNotFoundError:
        return ""


def detect(root: Path = Path("/")) -> Host:
    release = dict(line.split("=", 1) for line in read(root / "etc/os-release").splitlines()
                   if "=" in line)
    compatible = read(root / "proc/device-tree/compatible")
    if not compatible:
        compatible = read(root / "sys/firmware/devicetree/base/compatible")
    l4t = re.search(r"^# R(\d+) \(release\), REVISION: ([0-9.]+),",
                    read(root / "etc/nv_tegra_release"))
    return Host(platform.machine(), release.get("ID", "").strip('"'),
                release.get("VERSION_ID", "").strip('"'), tuple(compatible.split("\0")),
                ".".join(l4t.groups()) if l4t else "")


def require_supported(host: Host) -> None:
    if (host.architecture != "aarch64" or "nvidia,tegra186" not in host.compatible
            or host.distribution != "ubuntu" or host.version != "18.04"
            or host.l4t != "32.7.6"):
        raise UnsupportedHost("This bromigOS Server profile needs Jetson TX2 (Tegra186), "
                              "ARM64 and JetPack 4.6.6 / L4T 32.7.6 on Ubuntu 18.04. "
                              "It does not flash or upgrade JetPack.")
