"""The fleet's events relay: where its broker collects events from, and whether it answers there.

A self-hosted relay speaks the relay protocol of the public runtime (ghost-shift docs/events.md,
"The relay"): the broker pulls `GET <relay>/pull/<company>?after=<seq>&wait=<s>` with the
company's pull token, and the relay refuses a missing or wrong token with 401 or 403
(ghost-shift broker/relay.py, `RelayFollower`, which reads 401 and 403 as "the token is
refused"). Status asks the same route with no token: a relay that refuses it, or answers it with
the pull's own shape, is there and answering; anything else is not.
"""
import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Literal

from .config import relay_address

PROBE_SECONDS = 10


def events_config(address: str) -> dict:
    """The broker's events.json for a relay with no sources yet: the relay's address only."""
    return {"relay": relay_address(address), "businesses": {}}


def probe(address: str, company: str,
          opener: Callable[..., object] = urllib.request.urlopen) -> Literal["connected", "unreachable"]:
    """Ask the relay's pull route for `company` without a token; never sends a key or token."""
    url = f"{relay_address(address)}/pull/{urllib.parse.quote(company, safe='')}?" + urllib.parse.urlencode({"after": 0, "wait": 0})
    request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "bromigos-fleet"})
    try:
        with opener(request, timeout=PROBE_SECONDS) as response:
            body = json.loads(response.read(65536) or b"null")
        answered = isinstance(body, dict) and isinstance(body.get("events"), list) and type(body.get("cursor")) is int
        return "connected" if answered else "unreachable"
    except urllib.error.HTTPError as error:
        return "connected" if error.code in (401, 403) else "unreachable"
    except (urllib.error.URLError, OSError, ValueError):
        return "unreachable"
