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


SID = "ses_" + "s" * 26


# the store names the work's branch among the session's refs (no pull request yet): "The change" links to its compare page
BRANCH_REF = {"provider": "github", "native_kind": "branch", "native_id": "redline/gs-240-lock-colours",
              "display": "example-co/app@redline/gs-240-lock-colours",
              "url": "https://github.com/example-co/app/tree/redline/gs-240-lock-colours"}


def add_stuck(t):
    """The board's room also shows a ticket the reviewer turned down twice (placeholder data, added
    here and not to the shared fixture, which other suites count): three tries, four reviews, the
    last with points fixed and still open, and a follow-up filed. The page's card asks what's next."""
    base = dict(t["sessions"][0])
    ev = lambda seq, typ, at, payload, actor=("ghost", "redline"): {
        "seq": seq, "event_id": f"evt_ssss{seq:06d}", "type": typ, "occurred_at": at, "recorded_at": at,
        "actor": {"kind": actor[0], "id": actor[1]}, "payload": payload,
        "source": {"adapter": "gh-ledger", "key": str(seq), "url": None}, "class": "work"}
    t["sessions"].append(dict(base, session_id=SID, short_id="GS-240", address=f"example-co/{SID}",
                              title="lock screen: `theme` colours follow the active world",
                              snapshot={"lane": "needs_you", "next_actor": "owner", "updated_at": "-20m",
                                        "phrase": "Stuck · The reviewer has turned down 2 attempts at this issue since `agent-ready` "
                                                  "went on; a fix gets one more review, not more."},
                              ghost={"id": "redline", "roster": "public", "assigned_by": "role", "identity_version": "public-2026-11-28"},
                              open_requests=0, last_seq=12, updated_at="-20m", opened_at="-8h",
                              provider_refs=[{"provider": "github", "display": "example-co/app#250",
                                              "url": "https://github.com/example-co/app/issues/250"}, BRANCH_REF],
                              work={"work_id": "wrk_s", "title": "lock screen: `theme` colours follow the active world", "origin": "owner",
                                    # the ticket's own person-facing fields (FIELDS.md §1), as the filer writes them
                                    "what": "When you change worlds, the lock screen keeps the default colours. This makes it use the "
                                            "active world's colours, like the desktop already does.",
                                    "why": "Locking the screen is the one place a world change visibly doesn't apply."}))
    # its own Stop, on its own issue (#250), not the copied session's (#230)
    t["sessions"][-1]["capabilities"] = dict(base["capabilities"], control=dict(
        base["capabilities"]["control"], open="https://github.com/example-co/app/issues/250"))
    review = lambda rnd, verdict, reasons, at: ev(rnd + 100, "review.verdict", at, {"verdict": verdict, "round": rnd, "risk": "medium",
                                                                                     "reviewer": "gate", "reasons": reasons,
                                                                                     "url": f"https://github.com/example-co/agents/actions/runs/95{rnd:02d}"},
                                                  ("reviewer", "gate"))
    t["events"][SID] = [
        ev(1, "session.opened", "-8h", {"title": "lock screen colours"}, ("planner", "planner")),
        ev(2, "state.changed", "-8h", {"phrase": "Queued · no free work slot", "lane": "waiting"}, ("planner", "tick")),
        ev(3, "attempt.started", "-7h", {"number": 1}),
        dict(review(1, "unavailable", "- no review model could serve (not a judgement on the change)", "-7h"), seq=4),
        ev(5, "attempt.started", "-6h", {"number": 2}),
        dict(review(2, "request_changes", "- In `desktop/lock.conf:27`, the theme folder is fixed to one path.\n"
                                          "- Add a headless check with the real parser.", "-6h"), seq=6),
        dict(review(3, "request_changes", "- [prior] The theme folder still ignores a nondefault state folder.", "-5h"), seq=7),
        ev(8, "attempt.started", "-4h", {"number": 3}),
        ev(9, "decision.recorded", "-4h", {"what": "Read the colours the theme command writes, and keep the defaults when there are none",
                                           "why": "The desktop already reads them there"}),
        dict(review(4, "request_changes", "- [ok] Brackets in the folder's path now work, with a test.\n"
                                          "- [new] `core/src/lock.rs` drops a theme whose folder path has a $ in it.\n"
                                          "- [new] Started by hand, the lock screen falls back to the default colours.", "-3h"), seq=10),
        ev(11, "ticket.filed", "-25m", {"title": "Run the headless parser suite in desktop CI"}, ("ghost", "lynx")),
        ev(12, "state.changed", "-20m", {"lane": "needs_you", "phrase": "Stuck · the reviewer turned it down 2 times"}, ("planner", "tick")),
    ]
    # when each open request was asked (the full record's created_at), so its card shows its age
    for q, at in (("Q-41", "-50m"), ("Q-42", "-2h")):
        for r in t.get("requests") or []:
            if r.get("short_id") == q:
                r["created_at"] = at
    # the finished change: who answered is a person with a name (never initials made from a role word),
    # and its pull request says in plain words what changed in the product
    # (the shared fixture records the cofounder's "Use the house track", a trailer's answer, on the
    # captions ticket's session: answered_of() joins per session, so the board showed it over the
    # captions ticket. Here it is an answer that belongs to that ticket.)
    for e in t["events"].get("ses_" + "f" * 26, []):
        if e.get("type") == "decision.recorded" and (e.get("actor") or {}).get("kind") == "person":
            e["actor"] = dict(e["actor"], name="Ada Example")
            e["payload"] = dict(e["payload"], what="Wrap long captions rather than shrink them",
                                why="Small captions are hard to read on a phone.")
        if e.get("type") == "pr.opened":
            e["payload"] = dict(e["payload"], plain_summary="Captions now wrap inside the portrait frame at both sizes, so none spill past the cut.")
    # a second person's answer, on another ticket (the sign-up fix): each answer sits over its own ticket
    signup = "ses_" + "b" * 26
    evs = t["events"][signup]
    evs.append(dict(evs[-1], seq=evs[-1]["seq"] + 1, event_id=f"evt_bbbbbb{evs[-1]['seq'] + 1:04d}", type="decision.recorded",
                    occurred_at="-2m", recorded_at="-2m", actor={"kind": "person", "id": "member", "name": "Sam Example"},
                    payload={"what": "Check the link's age on the server", "why": "A link in an old email must stop working."},
                    source={"adapter": "gh-ledger", "key": str(evs[-1]["seq"] + 1), "url": None}))
    for x in t["sessions"]:
        if x["session_id"] == signup:
            x["last_seq"] = evs[-1]["seq"]
    # a working ticket with an issue link and no usable Stop (issue #300): the local docs session
    # names its ticket, but its store offers no Stop (control is not enabled: you type in its pane),
    # so its page says nothing about Stop and never tells anyone to take `agent-ready` off
    for x in t["sessions"]:
        if x["short_id"] == "GS-235":
            x["provider_refs"] = [{"provider": "github", "display": "example-co/app#236",
                                   "url": "https://github.com/example-co/app/issues/236"}]
            assert x["capabilities"]["control"]["state"] == "not_enabled"
    # the finished change's review as the gate writes it now (agents #228): structured points, a pass among them
    for e in t["events"].get("ses_" + "f" * 26, []):
        if e.get("type") == "review.verdict":
            e["payload"] = dict(e["payload"], points=[
                {"status": "passed", "plain": "Captions stay inside the portrait cut at both sizes."},
                {"status": "fixed", "severity": "nit", "plain": "The caption's padding now matches the portrait frame.",
                 "where": "app/captions.css:14"}])
    add_cards(t)


# The store's card and purpose line (agents #280, docs/sessions.md "Cards" and "Purpose"), as its
# card_for_session and card_for_request build them: placeholder words, added here and not to the
# shared fixture, which other suites count.
STUCK_WHAT = ("Reviewed 4 times and sent back 3 times. The last one found: started by hand, the lock screen falls back to the "
              "default colours (1 more point is still open).")
PURPOSE = {
    SID: ("The lock screen follows the world.", "Sent back; waiting for your call.", 50, "model"),
    "ses_" + "a" * 26: ("Tests pass again after the upgrade.", "Waiting for your answers.", 50, "model"),
    "ses_" + "b" * 26: ("Old confirm links stop working.", "Checks are running.", 75, "model"),
    "ses_" + "c" * 26: ("Sort the new tracker tickets", "Being worked on.", 50, "facts"),
    "ses_" + "d" * 26: ("Tidy the widget docs", "Being worked on.", 50, "facts"),
    "ses_" + "f" * 26: ("Captions stay inside the frame.", "Merged.", 100, "model"),
}
CHECKED = {"Q-41": "The support inbox already answers replies to other emails.",
           "Q-42": "Two free tracks in the library fit the video's length."}
PICK_WHY = {"Q-41": "A reply to a broken link reaches someone who can help.",
            "Q-42": "A free track is enough for an internal demo."}


def add_cards(t):
    for s in t["sessions"]:
        if s["session_id"] in PURPOSE:
            goal, state, stage, by = PURPOSE[s["session_id"]]
            s["purpose"] = {"goal": goal, "state": state, "stage": stage, "by": by, "updated_at": "2026-11-28T11:32:00Z"}
        if s["session_id"] == SID:
            # the stuck ticket's card: its plain sentence, why it's yours, what was counted, and the
            # feed's rule of thumb for a change the reviewer keeps sending back (narrower)
            s["snapshot"] = dict(s["snapshot"], plain=STUCK_WHAT)
            s["card"] = {
                "what": STUCK_WHAT, "why_you": "Whether to spend more tries on it, hand it over or drop it is your call.",
                "checked": "A ghost tried 3 times; the reviewer sent it back 3 times.",
                "pick": {"choice": "retry_narrow", "label": "Try again, narrower",
                         "why": "The reviewer keeps finding rarer cases in the whole change; a smaller one usually passes."},
                "choices": [{"id": "retry_narrow", "label": "Try again, narrower", "does": "One more try with a narrower brief.", "kind": "retry_narrow"},
                            {"id": "handoff", "label": "Hand to the coordinator", "does": "The coordinator decides how to finish it.", "kind": "handoff"},
                            {"id": "drop", "label": "Drop it", "does": "Closes the ticket and its branch.", "kind": "drop"}]}
    for r in t.get("requests") or []:
        q = r.get("short_id")
        if q not in CHECKED:
            continue
        r.update(checked=CHECKED[q], pick_why=PICK_WHY[q])
        reserved = r.get("category") == "money"
        chosen = next(o for o in r["options"] if o["id"] == r["recommendation"])
        r["card"] = {"what": r.get("scope") or r["question"],
                     "why_you": "Only you decide money: nobody else may answer this." if reserved else r.get("why"),
                     "checked": r["checked"], "pick": {"choice": chosen["id"], "label": chosen["label"], "why": r["pick_why"]},
                     "choices": [{"id": o["id"], "label": o["label"], "does": o.get("effect"), "kind": o.get("kind")} for o in r["options"]]}


def build():
    os.environ["TZ"] = "UTC"
    import time
    time.tzset()
    import bromigos_labjobs as L
    from bromigos_homelab import fleet as F
    from bromigos_homelab import shift as S
    import tempfile
    store = json.loads((REPO / "homelab/tests/fixtures/shift/example-co.json").read_text())
    add_stuck(store["tenants"]["example-co"])
    tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(store, tmp)
    tmp.close()
    src = S.FixtureSource(tmp.name, now=NOW)
    mirror = json.loads((REPO / "homelab/tests/fixtures/fleet-mirror.json").read_text())
    view = F.view(mirror["feeds"][0]["feed"], NOW)
    ms = int(NOW.timestamp() * 1000)
    company = L.shift_company(S, S.room(src, "example-co", now=NOW), view, source="example-co", state="ok", words="",
                              read_at=ms, acts=True)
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
