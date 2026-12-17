"""`bromigos connect stripe`: a company's Stripe test key, checked with Stripe, into the lab.

Testing payments needs a key from Stripe's test mode. A founder hands one to the lab once:

  * the key is asked without being shown (or read from a pipe), never an option;
  * only a test-mode secret or restricted key is taken (`sk_test_`, `rk_test_`). A live key, which
    moves real money, is refused here before anything is sent anywhere: not to Stripe, not to the
    lab. So is a publishable key (`pk_`), which isn't a secret;
  * Stripe is asked whether it knows the key: one `GET /v1/balance`, the key as the Basic auth
    user name. Only a 200 answer in test mode (`"livemode": false`) passes. A key Stripe refuses
    (401), one that may not read the balance (403), or no answer, is not stored. The answer is
    read with a bound: over 64 KiB, cut short of its Content-Length, or not finished within the
    time limit, and it is refused too;
  * then the lab's connections receiver keeps it as the company's `stripe` connection
    (POST /v1/connect/tools/store, as `bromigos connect token` does).

What Stripe does, from its published API reference (read 2026-12-17, API version 2024-06-20 and
later; the endpoints and status codes have not changed across versions):

  * keys and their prefixes: https://docs.stripe.com/keys ("sk_test_", "sk_live_", "rk_test_",
    "rk_live_", "pk_test_", "pk_live_");
  * authentication: https://docs.stripe.com/api/authentication (HTTP Basic auth, the key as the
    user name and no password; a request without a valid key is refused);
  * the call: https://docs.stripe.com/api/balance/balance_retrieve (`GET /v1/balance`, answering
    a `balance` object with `livemode`);
  * status codes: https://docs.stripe.com/api/errors (401 Unauthorized: no valid API key
    provided; 403 Forbidden: the key doesn't have permission for the request; 429 too many
    requests; 5xx Stripe's own error).

The key is never printed: what Stripe says back is reduced to its status, never its message
(which quotes the key's ends). Standard library only.
"""
from __future__ import annotations

import base64
import http.client
import json
import re
import time
import urllib.error
import urllib.request

from bromigos_ghosts import WaitOver, limited

API = "https://api.stripe.com"
CONNECTION = "stripe"
TEST_KEY_RE = re.compile(r"(?:sk|rk)_test_[A-Za-z0-9]{10,247}")
LIVE_PREFIXES = ("sk_live_", "rk_live_")
PUBLISHABLE_PREFIXES = ("pk_test_", "pk_live_")
MAX_ANSWER = 64 * 1024   # a balance is a few hundred bytes; past this it isn't one


class _TooLong(Exception):
    pass


def _read_bounded(answer, deadline: float) -> bytes:
    """The answer's body, at most MAX_ANSWER bytes, read by `deadline` (time.monotonic()).
    Too long: _TooLong. Shorter than its Content-Length: http.client.IncompleteRead. Past the
    deadline: TimeoutError. The caller also sets a wall-clock timer to interrupt blocking I/O."""
    raw = b""
    read = getattr(answer, "read1", answer.read)   # read1: what has come, never waiting to fill n
    while True:
        if time.monotonic() >= deadline:
            raise TimeoutError
        chunk = read(min(8192, MAX_ANSWER + 1 - len(raw)))
        if time.monotonic() >= deadline:
            raise TimeoutError
        if not chunk:
            break
        raw += chunk
        if len(raw) > MAX_ANSWER:
            raise _TooLong
    getheader = getattr(answer, "getheader", None)
    length = getheader("Content-Length") if getheader else None
    if length is not None and (not length.strip().isdigit() or int(length) != len(raw)):
        # read(n) stops quietly when the connection closes early; the promised length says it did.
        raise http.client.IncompleteRead(raw)
    return raw


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse every redirect: urllib would follow one with the Authorization header (the key) to
    whatever address it names. Stripe's API answers /v1/balance itself and never redirects."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _balance_entries(entries):
    # https://docs.stripe.com/api/balance/balance_object (API version 2024-06-20)
    return isinstance(entries, list) and all(
        isinstance(entry, dict)
        and type(entry.get("amount")) is int
        and isinstance(entry.get("currency"), str)
        and re.fullmatch(r"[a-z]{3}", entry["currency"]) is not None
        for entry in entries
    )


def refusal(key: str) -> str:
    """Why `key` isn't taken, before anything is sent; '' for a Stripe test secret or restricted key."""
    if key.startswith(LIVE_PREFIXES):
        return ("that is a live key: it moves real money, and only a test key is taken here (it starts "
                "sk_test_ or rk_test_). Nothing was sent to Stripe or the lab")
    if key.startswith(PUBLISHABLE_PREFIXES):
        return ("that is a publishable key, which isn't a secret; the lab needs the secret test key (it starts "
                "sk_test_, or rk_test_ for a restricted one). Nothing was sent to Stripe or the lab")
    if not TEST_KEY_RE.fullmatch(key):
        return ("that isn't a Stripe test key (it starts sk_test_ or rk_test_; Stripe's dashboard shows it under "
                "Developers, API keys, with Test mode on). Nothing was sent to Stripe or the lab")
    return ""


def accepted(key: str, base: str = API, timeout: float = 20, opener=_OPENER.open) -> tuple:
    """(True, '') when Stripe answers GET /v1/balance with this key, in test mode; otherwise
    (False, why), the why never holding the key or Stripe's message."""
    auth = base64.b64encode((key + ":").encode()).decode()
    req = urllib.request.Request(base.rstrip("/") + "/v1/balance", method="GET",
                                 headers={"Authorization": "Basic " + auth, "User-Agent": "bromigos-connect"})
    auth = None
    deadline = time.monotonic() + timeout
    try:
        with limited(timeout), opener(req, timeout=timeout) as answer:
            status, raw = answer.status, _read_bounded(answer, deadline)
    except _TooLong:
        return False, "Stripe's answer was too long to be a balance: try again in a minute"
    except urllib.error.HTTPError as error:
        status, raw = error.code, b""
        error.close()
    except (urllib.error.URLError, OSError, WaitOver):
        # Fixed words: an error's own text is never printed (it could quote what was sent).
        return False, "Stripe couldn't be reached (no connection, or no answer in time)"
    except (http.client.HTTPException, ValueError):
        # A cut-off or malformed answer (IncompleteRead, BadStatusLine, ...).
        return False, "Stripe's answer was cut off or malformed: try again in a minute"
    if 300 <= status < 400:
        return False, f"Stripe answered {status}, a redirect, which is never followed with the key"
    if status == 401:
        return False, "Stripe doesn't accept this key (401: it was mistyped, rolled or deleted)"
    if status == 403:
        return False, ("Stripe knows this key but it may not read the balance (403): give the restricted key "
                       "Balance: Read, or use the secret test key")
    if status != 200:
        return False, f"Stripe answered {status}, not the balance: try again in a minute"
    try:
        doc = json.loads(raw)
    except (ValueError, RecursionError):
        doc = None
    if (not isinstance(doc, dict) or doc.get("object") != "balance"
            or not all(_balance_entries(doc.get(field)) for field in ("available", "pending"))):
        return False, "Stripe's answer wasn't a balance: try again in a minute"
    if doc.get("livemode") is not False:
        return False, "Stripe says this key is in live mode: only a test key is taken here"
    return True, ""
