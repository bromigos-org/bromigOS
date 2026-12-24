from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, slots=True)
class Service:
    name: str
    state: str


@dataclass(frozen=True, slots=True)
class Relay:
    """The events relay the request names, and whether it answered there."""
    url: str
    state: Literal["connected", "unreachable"]


@dataclass(frozen=True, slots=True)
class Result:
    ok: bool
    state: Literal["blocked", "planned", "ready", "degraded", "not-configured", "configured", "starting"]
    blockers: tuple[str, ...] = ()
    services: tuple[Service, ...] = ()
    schema: int = 1
    fingerprint: str = ""
    actions: tuple[str, ...] = ()
    installed_config: str = ""
    control_repo: str = ""
    can_activate: bool = False
    bundle_path: str = ""
    versions: tuple[str, ...] = ()
    relay: Relay | None = None
