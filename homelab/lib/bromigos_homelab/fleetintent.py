"""Defer fleet credentials and provisioning until the installed system is running."""
from typing import Protocol


class Host(Protocol):
    def write(self, rel: str, text: str, mode: int = 0o644) -> bool: ...
    def emit(self, text: str) -> None: ...


def install(host: Host, _item: dict) -> None:
    """Record setup intent only; never claim that a worker runtime was started."""
    host.write("var/lib/bromigos/fleet/setup-pending", "Fleet setup requested during installation.\n")
    host.emit("::note fleet-setup Setup requested. On the desktop, Fleet setup opens after login. "
              "On a server, use bromigos fleet init, plan and apply. No fleet has started.")
