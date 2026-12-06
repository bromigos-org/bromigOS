import hashlib
import json
import os
import sys
import urllib.error
import urllib.request
from typing import TypedDict


class KeyErrorResponse(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise KeyErrorResponse("Gateway redirects are refused.")


class KeyPolicy(TypedDict):
    key: str
    key_alias: str
    models: list[str]
    metadata: dict[str, str]


class KeyReceipt(TypedDict):
    ok: bool
    key_alias: str
    models: list[str]


def reconcile(endpoint: str, master: str, policy: KeyPolicy) -> KeyReceipt:
    key = policy["key"]
    models = policy["models"]
    if not isinstance(key, str) or not key.startswith("sk-") or len(key) < 16:
        raise KeyErrorResponse("Invalid stored virtual key.")
    if not isinstance(models, list) or not models or any(not isinstance(model, str) or not model for model in models):
        raise KeyErrorResponse("A virtual key needs an explicit nonempty model allowlist.")
    opener = urllib.request.build_opener(NoRedirect)

    def request(path: str, body: dict | None = None) -> dict | None:
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(endpoint + path, data=data,
                                     headers={"Authorization": "Bearer " + master, "Content-Type": "application/json"})
        try:
            with opener.open(req, timeout=30) as response:
                raw = response.read(1048577)
            if len(raw) > 1048576:
                raise KeyErrorResponse("Gateway key response exceeded the size limit.")
            parsed = json.loads(raw)
            if not isinstance(parsed, dict):
                raise KeyErrorResponse("Gateway key response was malformed.")
            return parsed
        except urllib.error.HTTPError as error:
            if error.code == 404 and body is None:
                return None
            raise KeyErrorResponse("Gateway refused key reconciliation; service output omitted.") from error
        except (OSError, ValueError) as error:
            raise KeyErrorResponse("Gateway key request did not complete.") from error

    digest = hashlib.sha256(key.encode()).hexdigest()
    existing = request("/key/info?key=" + digest)
    if existing is None:
        saved = request("/key/generate", policy)
        if not saved or any(saved.get(field) != policy[field] for field in ("key", "key_alias", "metadata")):
            raise KeyErrorResponse("Gateway did not confirm the requested company credential identity.")
    else:
        saved = existing.get("info", {})
        if (saved.get("key_alias") != policy["key_alias"] or saved.get("metadata") != policy["metadata"]
                or saved.get("status") != "active" or saved.get("blocked")):
            raise KeyErrorResponse("Existing gateway key ownership or state does not match this company role.")
        if sorted(saved.get("models", [])) != sorted(models):
            saved = request("/key/update", {"key": digest, "models": models})
    if not isinstance(saved, dict) or sorted(saved.get("models", [])) != sorted(models):
        raise KeyErrorResponse("Gateway did not confirm the restricted model allowlist.")
    return {"ok": True, "key_alias": policy["key_alias"], "models": sorted(models)}


def main() -> int:
    try:
        policy = json.loads(sys.stdin.read(65536))
        result = reconcile("http://127.0.0.1:4000", os.environ["LITELLM_MASTER_KEY"], policy)
    except (KeyErrorResponse, KeyError, TypeError, ValueError, AttributeError):
        print(json.dumps({"ok": False, "error": "Gateway key reconciliation failed; credentials omitted."}))
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
