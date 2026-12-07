import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Final

from . import manifest, yamltext
from .routing import Value

DRAFT_SCHEMA: Final = "bromigos.business-draft/v1"
MAX_INPUT_BYTES: Final = 1024 * 1024
SECRET_KEYS: Final = frozenset({"api_key", "api-key", "password", "access_token", "refresh_token", "private_key",
                              "private-key", "authorization", "token", "secret"})


def _credential_problems(value: Value, path: tuple[str | int, ...] = ()) -> list[manifest.Problem]:
    found = []
    if isinstance(value, dict):
        for key, child in value.items():
            if key.lower() in SECRET_KEYS and not (isinstance(child, str) and re.fullmatch(r"(?:vault|local|sops|bitwarden|env):\S+", child)):
                found.append(manifest.Problem((*path, key), "use a secret reference; credential values are not company details"))
            found.extend(_credential_problems(child, (*path, key)))
    if isinstance(value, list):
        for index, child in enumerate(value):
            found.extend(_credential_problems(child, (*path, index)))
    return found


def _publish(path: Path, content: str, replace_draft: bool) -> None:
    if path.is_symlink():
        raise OSError(f"refusing symbolic link: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        if replace_draft:
            os.replace(temporary, path)
        else:
            os.link(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def run(args: argparse.Namespace) -> int:
    try:
        text = sys.stdin.read(MAX_INPUT_BYTES + 1)
        if len(text) > MAX_INPUT_BYTES:
            raise manifest.ManifestError([manifest.Problem((), "input exceeds one MiB")])
        doc = json.loads(text)
        if isinstance(doc, dict):
            if doc.get("schema") == DRAFT_SCHEMA:
                doc["schema"] = manifest.SCHEMA_ID
            doc.setdefault("schema", manifest.SCHEMA_ID)
        problems = manifest.check(doc) + _credential_problems(doc)
        invalid = [p for p in problems if not (p.message.startswith("missing")
                   or p.message.startswith("needed when models.author")
                   or p.path == ("people", "start_work") and p.message.startswith("needs at least"))]
        if invalid:
            raise manifest.ManifestError(invalid)
        target = Path(args.file)
        if target.exists() or target.is_symlink():
            raise FileExistsError(f"company manifest already exists: {target}")
        missing = [yamltext.path_text(p.path) for p in problems]
        ready = not problems
        if ready:
            content = yamltext.dump(manifest.with_defaults(doc))
            actions = [f"bromigos business validate {target}", "bromigos settings fleet"]
        else:
            target = Path(str(target) + ".draft.json")
            doc["schema"] = DRAFT_SCHEMA
            content = json.dumps(doc, indent=2) + "\n"
            actions = ["Fill the missing fields with the company's real GitHub organization, repository and App identities.",
                       f"bromigos business init {args.file} --replace-draft --json < {target}"]
        _publish(target, content, args.replace_draft and not ready)
        result = {"ok": True, "ready": ready, "status": "ready" if ready else "draft", "path": str(target),
                  "missing": missing, "next_actions": actions}
        if args.json:
            print(json.dumps(result))
        else:
            print(f"{result['status']}: {target}")
            for action in actions:
                print(action)
        return 0
    except manifest.ManifestError as error:
        result = {"ok": False, "problems": [p.as_dict() for p in error.problems]}
        print(json.dumps(result) if args.json else str(error))
        return 1
    except (OSError, json.JSONDecodeError) as error:
        print(json.dumps({"ok": False, "error": str(error)}) if args.json else str(error))
        return 2


def add_parser(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser("init", help="create a company from JSON on stdin; missing identity fields produce a draft")
    parser.add_argument("file", metavar="FILE")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--replace-draft", action="store_true", help="replace only FILE.draft.json; never an existing manifest")
    parser.set_defaults(func=run)
