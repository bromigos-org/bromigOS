#!/usr/bin/env python3
"""Writes tests/contract/shift.json: GET /api/shift as the service answers it, made by the
service's own code (bromigos_labjobs.shift_company over bromigos_homelab.shift.room) from the
repository's placeholder data: the example-co session store fixture and the recorded fleet
mirror (its business renamed example-co, so the two meet). make-fixtures.mjs builds the page's
fixtures from it; board/tests/test_shift.py checks it is what the code makes today.

  python3 board/web/scripts/make-shift-contract.py [--check]
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
OUT = REPO / "board/web/tests/contract/shift.json"
NOW = datetime(2026, 11, 28, 11, 52, tzinfo=timezone.utc)
for p in (REPO / "lib", REPO / "homelab" / "lib"):
    sys.path.insert(0, str(p))


def build():
    os.environ["TZ"] = "UTC"
    import time
    time.tzset()
    import bromigos_labjobs as L
    from bromigos_homelab import fleet as F
    from bromigos_homelab import shift as S
    src = S.FixtureSource(str(REPO / "homelab/tests/fixtures/shift/example-co.json"), now=NOW)
    mirror = json.loads((REPO / "homelab/tests/fixtures/fleet-mirror.json").read_text())
    view = F.view(mirror["feeds"][0]["feed"], NOW)
    ms = int(NOW.timestamp() * 1000)
    company = L.shift_company(S, S.room(src, "example-co", now=NOW), view, source="example-co", state="ok", words="",
                              read_at=ms)
    return {"schema": L.SCHEMA, "configured": True, "companies": [company], "errors": {}, "following": True}


def main():
    text = json.dumps(build(), indent=1, ensure_ascii=False) + "\n"
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text() != text:
            print(f"{OUT.relative_to(REPO)} is stale: run board/web/scripts/make-shift-contract.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
