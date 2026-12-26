"""The fleet's events relay: where its broker collects events from, and whether it answers there.

A self-hosted relay speaks the relay protocol of the public runtime (ghost-shift docs/events.md,
"The relay"): the broker pulls `GET <relay>/pull/<company>?after=<seq>&wait=<s>` with the
company's pull token, and the relay refuses a missing or wrong token with 401 or 403
(ghost-shift broker/relay.py, `RelayFollower`, which reads 401 and 403 as "the token is
refused"). Status asks the same route with no token: a relay that refuses it, or answers it with
the pull's own shape, is there and answering; anything else is not.
"""
import http.client
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from .config import relay_address, set_relay
from .result import Result

PROBE_SECONDS = 10


def events_config(address: str) -> dict:
    """The broker's events.json for a relay with no sources yet: the relay's address only."""
    return {"relay": relay_address(address), "businesses": {}}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect: the answer must come from the relay's own address, over HTTPS."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def no_redirect_opener(*handlers) -> urllib.request.OpenerDirector:
    """The probe's opener; a redirect comes back as an HTTPError with its 3xx code."""
    return urllib.request.build_opener(NoRedirect, *handlers)


def probe(address: str, company: str, opener: Callable[..., object] | None = None,
          handlers: tuple = ()) -> Literal["connected", "unreachable"]:
    """Ask the relay's pull route for `company` without a token; never sends a key or token."""
    url = f"{relay_address(address)}/pull/{urllib.parse.quote(company, safe='')}?" + urllib.parse.urlencode({"after": 0, "wait": 0})
    request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "bromigos-fleet"})
    opener = opener or no_redirect_opener(*handlers).open
    try:
        with opener(request, timeout=PROBE_SECONDS) as response:
            body = json.loads(response.read(65536) or b"null")
        answered = isinstance(body, dict) and isinstance(body.get("events"), list) and type(body.get("cursor")) is int
        return "connected" if answered else "unreachable"
    except urllib.error.HTTPError as error:
        return "connected" if error.code in (401, 403) else "unreachable"
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError):
        return "unreachable"

def point_relay(request: Path, address: str) -> Result:
    """`fleet setup --relay-url`: the request's event endpoint becomes this relay, reviewed at the next plan."""
    address = relay_address(address)
    if not request.exists():
        return Result(False, "not-configured", (f"No fleet setup request at {request}; run bromigos fleet setup first, or name it with --request.",))
    if not os.access(request, os.W_OK) or not os.access(request.parent, os.W_OK):
        return Result(False, "blocked", (f"Changing {request} needs administrator privileges: sudo bromigos-fleet setup --relay-url {address}.",))
    saved = set_relay(request, address)
    return Result(True, "configured", actions=(
        f"Event endpoint: {saved}.",
        f"Review and apply it: bromigos fleet plan {request} --trust-local-bundle, then apply with its fingerprint.",
        "bromigos fleet status shows whether the relay answers there."))

