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


# The store's card and purpose line (agents #280, docs/sessions.md "Cards" and "Purpose") on the
# Command Center's items, as its card_for_request and card_for_session build them: placeholder
# words, added here and not to the shared fixture, which other suites count.
CARDS = {
    "Q-41": {"what": "The trailer's music", "why_you": "The demo goes out Friday, and the trailer has no music yet.",
             "checked": "The in-house score fits the trailer's length.", "pick_why": "It's ready now and costs nothing."},
    "Q-7": {"what": "Add the job Stale Linear tickets?", "why_you": "A scheduled job changes only with your yes.",
            "checked": "It reads the tracker only and files nothing.", "pick_why": "Stale tickets pile up between plannings."},
}
STUCK_CARD = {"what": "Stopped after its fix rounds: two checks still fail.",
              "why_you": "Whether to spend more tries on it, hand it over or drop it is your call.",
              "checked": "Builder · Max tried 2 times; the checks failed 4 times.",
              "pick": {"choice": "handoff", "label": "Hand to the coordinator",
                       "why": "It used up its fix rounds; the coordinator can see why the checks fail."},
              "choices": [{"id": "retry_narrow", "label": "Try again, narrower", "does": "One more try with a narrower brief.", "kind": "retry_narrow"},
                          {"id": "handoff", "label": "Hand to the coordinator", "does": "The coordinator decides how to finish it.", "kind": "handoff"},
                          {"id": "drop", "label": "Drop it", "does": "Closes the ticket and its branch.", "kind": "drop"}]}
PURPOSE = {"GS-199": ("Sprites stay still on resize.", "Stopped: two checks fail.", 50, "model")}


def with_cards(store):
    """The shared fixture with the store's cards and purpose lines added."""
    cmd = store["command"]
    for n in cmd["needs_you"]:
        if n.get("short_id") in PURPOSE:
            goal, state, stage, by = PURPOSE[n["short_id"]]
            n["purpose"] = {"goal": goal, "state": state, "stage": stage, "by": by, "updated_at": "2026-11-30T17:00:00Z"}
        q = n.get("request") or {}
        if q.get("short_id") in CARDS:
            c = CARDS[q["short_id"]]
            chosen = next(o for o in q["options"] if o["id"] == q["recommendation"])
            n["card"] = q["card"] = {"what": c["what"], "why_you": c["why_you"], "checked": c["checked"],
                                     "pick": {"choice": chosen["id"], "label": chosen["label"], "why": c["pick_why"]},
                                     "choices": [{"id": o["id"], "label": o["label"], "does": o.get("effect"), "kind": o.get("kind")}
                                                 for o in q["options"]]}
        if n.get("kind") == "stuck":
            n["card"] = STUCK_CARD
    return store


def build():
    os.environ["TZ"] = "UTC"
    import time
    time.tzset()
    import tempfile
    import bromigos_labjobs as L
    from bromigos_homelab import overview as O
    store = with_cards(json.loads((REPO / "homelab/tests/fixtures/shift/overview.json").read_text()))
    tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(store, tmp)
    tmp.close()
    got = O.read(O.FixtureSource(tmp.name), ["example-co", "example-labs"], NOW)
    os.unlink(tmp.name)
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
