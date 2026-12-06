"""Select fields from local structured credentials without putting values in release metadata."""
import json

from bromigos_homelab import secretstore


def resolve(reference: str, store: secretstore.Store) -> str:
    if reference.startswith("store:"):
        return store.get(reference.removeprefix("store:"))
    base, separator, field = reference.partition("#")
    if separator and base.startswith(("local:", "sops:")):
        try:
            document = json.loads(secretstore.resolve_ref({"secret": base}, store=store))
        except ValueError as error:
            raise secretstore.SecretError("The selected structured credential is not JSON.") from error
        if not isinstance(document, dict) or not isinstance(document.get(field), (str, int)) or isinstance(document.get(field), bool):
            raise secretstore.SecretError("The structured credential is missing a required field.")
        return str(document[field])
    return secretstore.resolve_ref({"secret": reference}, store=store)
