"""`bromigos connect stripe`: a company's Stripe test key, checked with Stripe, into the lab.

Testing payments needs a key of a Stripe sandbox (test mode). A founder hands one to the lab once:

  * the key is asked without being shown (or read from a pipe), never an option;
  * a live key (`sk_live_`, `rk_live_`), a publishable key (`pk_`) or anything else that isn't a
    Stripe secret test key is refused here, before anything is sent anywhere;
  * a test key is proved with Stripe: one read of the account's balance (GET /v1/balance), which
    must answer 200 with a balance in test mode (`"livemode": false`). A key Stripe refuses, or an
    answer that isn't that, is not stored;
  * only then it goes to the lab's connections receiver (POST /v1/connect/tools/store, as the
    connection `stripe_test`), which writes it into the lab's secret store where the broker reads it.

Stripe's documentation, read 2026-12-27:
  https://docs.stripe.com/api/authentication (Bearer auth; sandbox keys start sk_test_, live ones
  sk_live_ and rk_live_), https://docs.stripe.com/keys (sk_ full access, rk_ restricted, pk_
  publishable), https://docs.stripe.com/api/balance/balance_retrieve (GET /v1/balance, the balance
  object with `livemode`), https://docs.stripe.com/api/errors (401 no valid key, 403 a key without
  the permission, 429, 5xx).

Standard library only.
"""
from __future__ import annotations

import http.client
import json
import re
import urllib.error
import urllib.request

API = "https://api.stripe.com"
CONNECTION = "stripe_test"
# A Stripe secret test key: full access (sk_) or restricted (rk_). Stripe's keys are letters and
# digits after the prefix; the length is Stripe's to change, so only a sane range is held.
TEST_KEY = re.compile(r"(sk|rk)_test_[A-Za-z0-9]{10,247}")
LIVE_KEY = re.compile(r"(sk|rk)_live_")
PUBLISHABLE = re.compile(r"pk_(test|live)_")


def refusal(key: str) -> str:
    """Why this value is refused before anything is sent, or '' for a Stripe secret test key."""
    if LIVE_KEY.match(key):
        return ("that is a live key: it can move real money. Only a test key (from a Stripe sandbox, starting sk_test_ or rk_test_) "
                "is taken here. Nothing was sent or stored")
    if PUBLISHABLE.match(key):
        return ("that is a publishable key (pk_): the secret test key is needed, starting sk_test_ or rk_test_. "
                "Nothing was sent or stored")
    if not TEST_KEY.fullmatch(key):
        return "that isn't a Stripe secret test key (it starts sk_test_ or rk_test_). Nothing was sent or stored"
    return ""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Follow no redirect: urllib's own handler sends the request again, Authorization header
    included, to wherever the Location points. Stripe documents no redirect for GET /v1/balance,
    so one is answered as a refusal (an HTTPError with the 3xx status), and the key goes nowhere else."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def accepts(key: str, base: str | None = None, timeout: float = 20.0) -> tuple[bool, str]:
    """(True, '') when Stripe takes the key for a test-mode balance read, else (False, why). The
    words never carry the key, nor Stripe's own message (which repeats part of it)."""
    if refusal(key):
        return False, "not a Stripe secret test key"
    req = urllib.request.Request((base or API).rstrip("/") + "/v1/balance", method="GET",
                                 headers={"Authorization": "Bearer " + key, "Accept": "application/json"})
    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            status, raw = resp.status, resp.read(65536)
    except urllib.error.HTTPError as e:
        status, raw = e.code, b""
        try:
            raw = e.read(65536)
        except (OSError, http.client.HTTPException):
            pass                    # the status alone decides: any HTTPError is a refusal, never stored
        return False, _refused(status, raw)
    except http.client.HTTPException as e:
        return False, f"Stripe's answer was cut off or broken ({type(e).__name__}), so the key wasn't checked"
    except (urllib.error.URLError, OSError) as e:
        reason = getattr(e, "reason", None) or e
        return False, f"Stripe couldn't be reached ({str(reason)[:80]}), so the key wasn't checked"
    try:
        doc = json.loads(raw.decode("utf-8"))
    except ValueError:
        doc = None
    if status != 200 or not isinstance(doc, dict) or doc.get("object") != "balance":
        return False, f"Stripe's answer wasn't a balance (HTTP {status}), so the key wasn't proved"
    if doc.get("livemode") is not False:
        return False, "Stripe says this key is not in test mode"
    return True, ""


def _refused(status: int, raw: bytes) -> str:
    kind = ""
    try:
        err = json.loads(raw.decode("utf-8")).get("error")
        if isinstance(err, dict) and isinstance(err.get("type"), str):
            kind = re.sub(r"[^a-z_]", "", err["type"])[:40]
    except (ValueError, AttributeError):
        pass
    if status == 401:
        return "Stripe doesn't accept this key (401: no valid key; it may be mistyped, rolled or expired)"
    if status == 403:
        return ("Stripe knows this key but it may not read the account's balance (403). Give the restricted key "
                "Balance: Read, or use the sandbox's secret key")
    if status == 429:
        return "Stripe asked to slow down (429), so the key wasn't checked; try again in a minute"
    return f"Stripe answered HTTP {status}" + (f" ({kind})" if kind else "") + ", so the key wasn't proved"
