import base64
import hashlib
import hmac
import json
import os
import secrets
from pathlib import Path

from .. import secretstore
from ..business import manifest
from . import gatewayapi, providerpod
from .config import SetupConfig, SetupError
from .operations import kubectl
from .result import Result


def projected_key(config: SetupConfig, role: str) -> str:
    company_id = manifest.load(config.company_manifest)["id"]
    field = {"author": "gateway_key", "review": "review_key"}[role]
    try:
        key = secretstore.open_store().get(f"fleet/{company_id}-gateway-{role}")
        document = json.loads(kubectl(config, ["get", "secret", "fleet-accounts", "-n", "fleet-" + company_id, "-o", "json"]))
        if document["metadata"]["name"] != "fleet-accounts" or document["metadata"]["namespace"] != "fleet-" + company_id:
            raise SetupError("Prepare keys again: the selected company account projection is absent or different.")
        installed = base64.b64decode(document["data"][field], validate=True)
        if not hmac.compare_digest(hashlib.sha256(key.encode()).digest(), hashlib.sha256(installed).digest()):
            raise SetupError("Prepare keys again: the selected company account projection is absent or different.")
    except (secretstore.SecretError, ValueError, KeyError, TypeError) as error:
        raise SetupError("Prepare keys with fleet provider keys before probing; the selected role key is not installed.") from error
    return key


def policies(company: dict) -> dict[str, list[str]]:
    models = company["models"]
    authors = set()
    for family in ("gpt", "local"):
        if family in models["author"]:
            writer = models["work_" + family]
            authors.add(writer["model"])
            authors.update(writer.get("fallback_models", []))
    reviews = set(models["gate"]) | set(models.get("second_models", []))
    if models.get("prefilter"):
        reviews.add(models["prefilter"])
    return {role: sorted(aliases) for role, aliases in (("author", authors), ("review", reviews)) if aliases}


def reconcile(config: SetupConfig) -> Result:
    if os.geteuid() != 0:
        raise SetupError("Gateway key reconciliation requires sudo on this machine.")
    company = manifest.load(config.company_manifest)
    providerpod.gateway_pod(config)
    namespace = "fleet-" + company["id"]
    source = Path(gatewayapi.__file__).read_text()
    projected = {}
    try:
        store = secretstore.open_store()
        for role, models in policies(company).items():
            name = f"fleet/{company['id']}-gateway-{role}"
            if not store.exists(name):
                store.put(name, "sk-" + secrets.token_hex(32), typed=False)
            key = store.get(name)
            alias = f"fleet-{company['id']}-{role}"
            policy = {"key": key, "key_alias": alias, "models": models,
                      "metadata": {"bromigos_company": company["id"], "bromigos_role": role}}
            result = providerpod.execute(config, providerpod.PodCommand(source, data=json.dumps(policy)))
            if json.loads(result) != {"ok": True, "key_alias": alias, "models": models}:
                raise SetupError("Gateway did not confirm this company's restricted virtual key.")
            projected["gateway_key" if role == "author" else "review_key"] = key
    except (secretstore.SecretError, ValueError) as error:
        raise SetupError("Cannot reconcile the company's gateway keys; credentials omitted.") from error
    document = {"apiVersion": "v1", "kind": "Secret", "metadata": {"name": "fleet-accounts", "namespace": namespace},
                "type": "Opaque", "data": {key: base64.b64encode(value.encode()).decode() for key, value in projected.items()}}
    kubectl(config, ["apply", "--server-side", "--field-manager=bromigos-gateway-keys", "-f", "-"], json.dumps(document))
    return Result(True, "configured", actions=("Separate model-restricted author and review credentials are installed. Run explicit provider probes next.",))
