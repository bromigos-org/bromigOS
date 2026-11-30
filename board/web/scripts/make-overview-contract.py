#!/usr/bin/env python3
"""Writes tests/contract/overview.json: GET /api/overview as the service answers it, made by the
service's own code (bromigos_homelab.overview's read and merge, as bromigos_labjobs.
overview_document puts them together) from the repository's placeholder data: the session
store's four service-port answers for two example companies (homelab/tests/fixtures/shift/
overview.json). make-fixtures.mjs builds the page's Command Center fixtures from it;
board/tests/test_overview.py checks it is what the code makes today.

  python3 board/web/scripts/make-overview-contract.py [--check]
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
OUT = REPO / "board/web/tests/contract/overview.json"
NOW = datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc)
for p in (REPO / "lib", REPO / "homelab" / "lib"):
    sys.path.insert(0, str(p))


def build():
    os.environ["TZ"] = "UTC"
    import time
    time.tzset()
    import bromigos_labjobs as L
    from bromigos_homelab import overview as O
    got = O.read(O.FixtureSource(str(REPO / "homelab/tests/fixtures/shift/overview.json")), ["example-co", "example-labs"], NOW)
    ms = int(NOW.timestamp() * 1000)
    health = [{"company": c, "state": "ok", "ever_read": True, "last_ok_at": ms, "checked_at": ms, "words": ""} for c in ("example-co", "example-labs")]
    merged = O.merge([{"got": got}])
    # as overview_document adds them: example-co's [[shift]] names a projects view, example-labs' doesn't
    views = {"example-co": "https://tracker.example.com/example-co/projects/views/projects"}
    merged["projects"] = [dict(p, url=views.get(p["company"], "")) for p in merged["projects"]]
    return dict(merged, schema=L.SCHEMA, configured=True, available=True, read_at=ms, errors={}, following=True, health=health)


def main():
    text = json.dumps(build(), indent=1, ensure_ascii=False) + "\n"
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text() != text:
            print(f"{OUT.relative_to(REPO)} is stale: run board/web/scripts/make-overview-contract.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
