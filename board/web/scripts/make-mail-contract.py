#!/usr/bin/env python3
"""Writes tests/contract/overview-mail.json: GET /api/overview's `mail`, as the lab's owner gets it,
made by the service's own code (bromigos_homelab.overview's read, clean_mail and merge) from the
repository's placeholder store (homelab/tests/fixtures/shift/overview.json with its mail.json).
tests/mail.spec.ts puts it on the Command Center's fixture to draw the Mail tab.

  python3 board/web/scripts/make-mail-contract.py [--check]

--check exits 1 when the file isn't what the code makes today."""
import json
import os
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO / "homelab" / "lib"), str(REPO / "lib")]
OUT = REPO / "board/web/tests/contract/overview-mail.json"
FIX = REPO / "homelab/tests/fixtures/shift"


def build():
    from bromigos_homelab import overview as O
    store = json.loads((FIX / "overview.json").read_text())
    store["mail"] = json.loads((FIX / "mail.json").read_text())
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "store.json")
        Path(path).write_text(json.dumps(store))
        got = O.read(O.FixtureSource(path), ["example-co", "example-labs"])
    return O.merge([{"got": got}])["mail"]


def main():
    text = json.dumps(build(), indent=1, ensure_ascii=False) + "\n"
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text() != text:
            print(f"{OUT.relative_to(REPO)} is stale: run board/web/scripts/make-mail-contract.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
