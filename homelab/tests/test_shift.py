"""bromigos_homelab/shift.py: the shift every surface reads, on the example-co fixture and a
stand-in store (no network, no real company).

    cd homelab && PYTHONPATH=lib python -m unittest discover -s tests -p 'test_shift.py'
"""
import io
import json
import os
import tempfile
import unittest
import urllib.error
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from bromigos_homelab import shift as S

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURE = os.path.join(HERE, "fixtures", "shift", "example-co.json")
NOW = datetime(2026, 11, 28, 18, 0, tzinfo=timezone.utc)


def fixture():
    return S.FixtureSource(FIXTURE, now=NOW)


class Answer(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class StandIn:
    """urlopen for StoreSource: answers from a dict of path → body, and keeps the requests."""

    def __init__(self, answers):
        self.answers, self.asked = answers, []

    def __call__(self, req, timeout=None):
        self.asked.append(req)
        path = req.full_url.split("://", 1)[1].split("/", 1)[1]
        path = "/" + path
        for prefix, body in self.answers.items():
            if path.startswith(prefix):
                if isinstance(body, int):
                    raise urllib.error.HTTPError(req.full_url, body, "no", {}, io.BytesIO(b""))
                return Answer(json.dumps(body).encode())
        raise urllib.error.URLError("refused")


class ViewTest(unittest.TestCase):
    def test_lanes_counts_and_headline(self):
        v = S.shift_view(fixture().sessions("example-co"), now=NOW)
        self.assertEqual([lane["id"] for lane in v["lanes"]], ["needs_you", "working", "waiting", "finished"])
        self.assertEqual(v["counts"]["needs_you"], 1)
        self.assertEqual(v["counts"]["working"], 3)
        self.assertTrue(v["headline"].startswith("1 needs you · 3 working · 1 waiting"))
        # each session once, in its lane
        ids = [r["id"] for r in v["rows"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_what_vector_decides_never_needs_you(self):
        """A stop the lead decides (the store's `lead` lane, or a Needs-you state whose
        owner_level is false) waits on VECTOR: never under Needs you, never Working."""
        mk = lambda snap, open_requests=0: {"session_id": "s", "snapshot": snap, "open_requests": open_requests}
        self.assertEqual(S.lane_of(mk({"lane": "lead", "owner_level": False})), "waiting")
        self.assertEqual(S.lane_of(mk({"lane": "needs_you", "owner_level": False})), "waiting")
        self.assertEqual(S.lane_of(mk({"lane": "needs_you", "owner_level": True})), "needs_you")
        self.assertEqual(S.lane_of(mk({"lane": "needs_you"})), "needs_you")
        self.assertEqual(S.lane_of(mk({"lane": "lead"}, open_requests=1)), "needs_you", "a question for you still is")

    def test_quiet_shift_says_so(self):
        self.assertEqual(S.headline({"needs_you": 0}), "Nothing needs you")

    def test_next_unread_follows_screen_order_and_wraps(self):
        src = fixture()
        rows = src.sessions("example-co")
        seen = {r["session_id"]: r["last_seq"] for r in rows}
        v = S.shift_view(rows, seen=seen, now=NOW)
        self.assertIsNone(v["next_unread"])
        self.assertIsNone(S.next_unread(v))
        two = [r for r in rows if r["short_id"] in ("GS-231", "GS-214")]
        for r in two:
            seen[r["session_id"]] = r["last_seq"] - 1
        v = S.shift_view(rows, seen=seen, now=NOW)
        first = next(r["id"] for r in v["rows"] if r["short"] == "GS-231")
        last = next(r["id"] for r in v["rows"] if r["short"] == "GS-214")
        self.assertEqual(v["next_unread"], first)
        self.assertEqual(S.next_unread(v, after=first), last)
        self.assertEqual(S.next_unread(v, after=last), first)

    def test_capabilities_say_the_stores_words(self):
        src = fixture()
        sid = src.resolve("example-co", "GS-226")
        caps = {c["name"]: c for c in S.capabilities(src.session("example-co", sid))}
        self.assertEqual(caps["screen"]["say"], "Screen isn't recorded for fleet runs.")
        self.assertEqual(caps["screen"]["state"], "unavailable")
        self.assertEqual(caps["transcript"]["open"], "https://github.com/example-co/agents/actions/runs/9001")
        self.assertEqual([c["name"] for c in S.capabilities({})], [c[0] for c in S.CAPS])
        self.assertTrue(all(c["state"] == "not_enabled" for c in S.capabilities({})))

    def test_places_name_the_native_homes(self):
        src = fixture()
        fleet = src.session("example-co", src.resolve("example-co", "GS-226"))
        self.assertEqual([p["place"] for p in S.places(fleet)], ["github", "plane"])
        job = src.session("example-co", src.resolve("example-co", "GS-233"))
        self.assertEqual([p["place"] for p in S.places(job)], ["brodec"])
        local = src.session("example-co", src.resolve("example-co", "GS-235"))
        self.assertEqual(S.places(local)[0]["open"], "herdr:pane/3")

    def test_top_finding_is_evidence_first(self):
        src = fixture()
        sid = src.resolve("example-co", "GS-226")
        f = S.top_finding(src.session("example-co", sid), src.events("example-co", sid)["events"])
        self.assertEqual(f["verb"], "Blocking finding · risk high")
        self.assertIn("never checked for expiry", f["text"])
        self.assertEqual(f["who"], "Reviewer · Ruth")   # the fixture's old id: the new ghost
        self.assertIsNone(S.top_finding({}, []))
        stuck = src.resolve("example-co", "GS-231")
        f = S.top_finding(src.session("example-co", stuck), src.events("example-co", stuck)["events"])
        self.assertEqual((f["verb"], f["text"]), ("Last attempt failed", "route test timed out"))

    def test_usage_never_invents_a_number(self):
        lines = S.usage_lines(fixture().usage("example-co"))
        words = " ".join(ln["words"] for ln in lines)
        self.assertNotIn("%", words)
        unknown = next(ln for ln in lines if ln["state"] == "unknown")
        self.assertEqual(unknown["words"], "unknown · source 4m old")
        self.assertEqual(S.usage_lines(None), [])
        self.assertEqual(S.usage_lines({"accounts": [{"number": 1, "state": "full"}]})[0]["words"], "unknown · no report")

    def test_schedules_keep_their_last_outcome(self):
        sch = S.schedule_lines(fixture().usage("example-co"))
        self.assertEqual(sch[0]["outcome"], "3 notes filed")
        self.assertEqual(S.schedule_lines({"schedules": [{"name": "x"}]})[0]["outcome"], "no outcome reported")

    def test_hostile_text_is_one_plain_line(self):
        s = {"session_id": "ses_x", "title": "\x1b[31mred\x1b[0m\nline two‮", "snapshot": {"phrase": "a\tb"}}
        r = S.row(s)
        self.assertEqual(r["title"], "red line two")
        self.assertEqual(r["phrase"], "a b")
        raw = S.raw_line({"payload": {"t": "\x1b]0;title\x07x"}})
        self.assertNotIn("\x1b", raw)
        self.assertEqual(S.link("javascript:alert(1)"), "")
        self.assertEqual(S.capabilities({"capabilities": {"diff": {"state": "available", "open": "file:///etc"}}})[2]["open"], "")


class RoomTest(unittest.TestCase):
    def test_the_company_room(self):
        d = S.room(fixture(), "example-co", now=NOW)
        self.assertEqual([lane["id"] for lane in d["lanes"]], ["needs_you", "working", "waiting", "finished"])
        self.assertEqual([r["short"] for r in d["shelf"]], ["GS-214"])
        self.assertEqual([p["label"] for p in d["shelf"][0]["proof"]],
                         ["receipt · 2 checks passed", "merged #205", "review approved · Reviewer · Ruth"])
        self.assertEqual((d["answered"][0]["who"], d["answered"][0]["what"]), ("cofounder", "Use the house track"))
        stuck = d["lanes"][0]["rows"][0]
        self.assertEqual(stuck["finding"]["verb"], "Last attempt failed")
        self.assertEqual([a["outcome"] for a in stuck["attempts"]], ["failed", "failed"])

    def test_an_old_post_names_the_new_ghost(self):
        """A session from before the cast: its ghost "fandroid", an old reviewer, and comments that say
        "@FANDROID" and "@Governor Voss". The room shows the new ghosts; no old callsign reaches a surface."""
        import re
        posts = ["@FANDROID I narrowed agents#1286 to the parser fix.", "@Governor Voss approved agents#1136, low risk."]

        class Src:
            def sessions(self, tenant, limit=50):
                return [{"session_id": f"ses_{1:026d}", "short_id": "GS-1", "kind": "fleet_task", "ghost": "fandroid",
                         "title": posts[0], "snapshot": {"lane": "working", "phrase": posts[1]}}]

            def session(self, tenant, sid):
                return {}

            def events(self, tenant, sid):
                return {"events": [
                    {"seq": 1, "type": "comment", "actor": {"kind": "ghost", "id": "fandroid"}, "occurred_at": "2026-11-28T17:00:00Z",
                     "payload": {"text": posts[0]}},
                    {"seq": 2, "type": "review.verdict", "actor": {"kind": "ghost", "id": "governor_voss"}, "occurred_at": "2026-11-28T17:10:00Z",
                     "payload": {"verdict": "approved", "reviewer": "Governor Voss", "summary": posts[1]}}]}

            def requests(self, tenant, state):
                return []

            def sources(self, tenant):
                return []

        out = json.dumps(S.room(Src(), "example-co", now=NOW), ensure_ascii=False)
        self.assertIn("Builder · Max", out)
        old = sorted(list(S.W.LEGACY_CALLSIGNS) + list(S.W.LEGACY), key=len, reverse=True)
        self.assertIsNone(re.search(r"(?i)(?<![A-Za-z])(" + "|".join(map(re.escape, old)) + r")(?![A-Za-z])", out), out[:400])
        # the lab console's fleet tab reads the same words
        from bromigos_homelab import fleet
        self.assertEqual([fleet.clean(p) for p in posts], ["@Builder · Max I narrowed agents#1286 to the parser fix.",
                                                           "@Release · Leo approved agents#1136, low risk."])

    def test_the_room_shows_work_only(self):
        """A scheduled job between runs, a tracker's index, VECTOR's own session and an untitled one
        hold no work: the room leaves them out and counts them, so its Waiting is work."""
        class Src:
            def sessions(self, tenant, limit=50):
                self.limit = limit
                mk = lambda n, kind, title, lane="waiting": {"session_id": f"ses_{n:026d}", "short_id": f"GS-{n}", "kind": kind,
                                                             "title": title, "snapshot": {"lane": lane}}
                return [mk(1, "fleet_task", "Fix the parser", "working"), mk(2, "fleet_task", "Docs: release notes"),
                        mk(3, "schedule", "CI doctor"), mk(4, "schedule", "Mission Control"), mk(5, "tracker", "Tracker: EX"),
                        mk(6, "assistant", "VECTOR"), mk(7, "interactive", ""), mk(8, "interactive", "  ​ ")]

            def session(self, tenant, sid):
                return {}

            def events(self, tenant, sid):
                return {"events": []}

            def requests(self, tenant, state):
                return []

            def sources(self, tenant):
                return []

        src = Src()
        d = S.room(src, "example-co", now=NOW)
        rows = [r["title"] for lane in d["lanes"] for r in lane["rows"]]
        self.assertEqual(rows, ["Fix the parser", "Docs: release notes"])
        self.assertEqual(d["counts"]["waiting"], 1)
        self.assertEqual(d["set_aside"], {"schedules": 2, "other": 4})
        self.assertNotIn("(untitled)", json.dumps(d))
        self.assertGreaterEqual(src.limit, 100)                # set-aside sessions don't crowd work out of the read

    def test_a_merge_keeps_its_number(self):
        evs = [{"seq": 1, "type": "pr.merged", "payload": {"display": "example-org/a-rather-long-repository-name#235"}}]
        self.assertEqual(S.proof_of(evs)[0]["label"], "merged a-rather-long-repository-name#235")

    def test_proof_is_only_what_the_store_recorded(self):
        evs = [{"seq": 1, "type": "review.verdict", "payload": {"verdict": "blocking", "summary": "no"}},
               {"seq": 2, "type": "attempt.finished", "payload": {"outcome": "failed", "summary": "x"}},
               {"seq": 3, "type": "state.changed", "payload": {"phrase": "Merged"}}]
        self.assertEqual(S.proof_of(evs), [])
        self.assertEqual(S.answered_of([{"type": "decision.recorded", "actor": {"kind": "ghost", "id": "g"},
                                          "payload": {"summary": "y"}}]), [])


class StoryTest(unittest.TestCase):
    """A ticket in plain words (the board's card and page): derived in fixed words from what the
    store holds, never the ledger's phrase or the reviewer's raw notes."""

    EVS = [{"seq": 1, "type": "session.opened", "occurred_at": "2026-11-30T07:20:00Z"},
           {"seq": 2, "type": "state.changed", "occurred_at": "2026-11-30T07:20:01Z", "payload": {"phrase": "Queued · no free work slot"}},
           {"seq": 3, "type": "attempt.started", "occurred_at": "2026-11-30T08:20:00Z", "payload": {"number": 1}},
           {"seq": 4, "type": "review.verdict", "occurred_at": "2026-11-30T08:33:00Z",
            "payload": {"verdict": "unavailable", "error": "engine", "round": 1, "reasons": "- no gate model could serve"}},
           {"seq": 5, "type": "attempt.started", "occurred_at": "2026-11-30T08:41:00Z", "payload": {"number": 2}},
           {"seq": 6, "type": "review.verdict", "occurred_at": "2026-11-30T08:52:00Z", "payload": {"verdict": "request_changes", "round": 2,
            "reasons": "- In `desktop/hypr/lock.conf:27`, the path is fixed.\n- Revert the edit to `docs/a.md`."}},
           {"seq": 7, "type": "review.verdict", "occurred_at": "2026-11-30T09:02:00Z", "payload": {"verdict": "request_changes", "round": 3,
            "reasons": "- [prior] Still fixed."}},
           {"seq": 8, "type": "attempt.started", "occurred_at": "2026-11-30T09:22:00Z", "payload": {"number": 3}},
           {"seq": 9, "type": "review.verdict", "occurred_at": "2026-11-30T10:07:00Z", "payload": {"verdict": "request_changes", "round": 4,
            "url": "https://github.com/example-org/agents/actions/runs/1",
            "reasons": "- [ok] Brackets in the path now work.\n- [new] `core/src/lock.rs` drops a render whose path has a $ in it.\n"
                       "- [new] A direct launch falls back to the default colours."}},
           {"seq": 10, "type": "ticket.filed", "occurred_at": "2026-11-30T14:54:00Z", "payload": {"title": "Run the parser suite in CI"}},
           {"seq": 11, "type": "state.changed", "occurred_at": "2026-11-30T14:54:30Z", "payload": {"lane": "needs_you",
            "phrase": "Stuck · The reviewer has turned down 2 attempts at this issue since `agent-ready` went on; a fix gets one more review, not more."}}]

    def test_a_stuck_ticket(self):
        r = {"lane": "needs_you", "title": "lock: `hyprlock` follows the world", "phrase": self.EVS[-1]["payload"]["phrase"],
             "ghost": "Builder · Max", "open_requests": 0, "next": "you"}
        st = S.story(r, {"work": {"origin": "owner"}, "attempts": [{}, {}, {}]}, self.EVS, "GS-33")
        self.assertEqual(st["plain_title"], "lock: hyprlock follows the world")
        self.assertEqual(st["counts"], {"tries": 3, "reviews": 4, "turned_down": 2, "sent_back": 3})
        # one count, one wording: the card's sentence and the page's facts both say "sent back 3 times"
        self.assertEqual(st["plain"], "Reviewed 4 times and sent back 3 times. The last one found: a direct launch falls back to the "
                                      "default colours (1 more point is still open).")
        self.assertEqual(st["said"], "Reviewed 4 times and sent back 3 times")
        self.assertNotIn("`", json.dumps(st))
        self.assertNotIn("agent-ready", json.dumps(st))
        self.assertEqual([p["status"] for p in st["points"]], ["fixed", "new", "new"])
        self.assertEqual(st["points"][1], {"status": "new", "severity": "blocking", "text": "lock.rs drops a render whose path has a $ in it.",
                                           "where": "core/src/lock.rs"})
        # how serious, apart from whether it's fixed: an unfixed point of a turned-down review blocks, the rest should
        self.assertEqual([p["severity"] for p in st["points"]], ["should", "blocking", "blocking"])
        self.assertEqual(st["verdict"], {"round": 4, "word": "sent back", "url": "https://github.com/example-org/agents/actions/runs/1"})
        self.assertEqual(st["ask"]["question"], "Try once more, or stop here?")
        self.assertEqual([c["kind"] for c in st["ask"]["choices"]], ["retry_narrow", "handoff", "drop"])
        self.assertIn("Builder · Max gets one more try scoped to the 2 points", st["ask"]["choices"][0]["does"])
        self.assertTrue(st["ask"]["choices"][0]["direction"].startswith("Try GS-33 again with a narrower task"))
        self.assertEqual([t["text"] for t in st["timeline"]], [
            "You asked for it.", "It waited for a free work slot.", "Started.", "Review 1 couldn't run (not a judgement on the change).",
            "Try 2 started.", "Reviews 2 to 3 each sent it back.", "Try 3 started.", "Review 4 sent it back (3 points).",
            "A follow-up was filed: Run the parser suite in CI.", "Stopped: it needs your call."])

    # The store's card (agents #280, docs/sessions.md "Cards"), as card_for_session builds it
    STORE_CARD = {"what": "Reviewed and sent back 2 times, so it stopped for a decision.",
                  "why_you": "Whether to spend more tries on it, hand it over or drop it is your call.",
                  "checked": "Builder · Max tried once; the reviewer sent it back 2 times.",
                  "pick": {"choice": "retry_narrow", "label": "Try again, narrower",
                           "why": "The reviewer keeps finding problems in the whole change; a smaller one usually passes."},
                  "choices": [{"id": "retry_narrow", "label": "Try again, narrower", "does": "One more try.", "kind": "retry_narrow"},
                              {"id": "handoff", "label": "Hand to the coordinator", "does": "The coordinator decides.", "kind": "handoff"},
                              {"id": "rm", "label": "Run `rm -rf`", "does": "Not a kind the board knows.", "kind": "shell"},
                              {"id": "drop", "label": "Drop it", "does": "Closes it.", "kind": "drop"}]}

    def test_the_stores_card_and_purpose(self):
        """The store's card on a stopped session: its four parts in plain words, its pick only when
        it is one of the choices, and choices only of the kinds the board knows. The purpose line
        is the goal and state in at most six words, and a stage of the six."""
        r = {"lane": "needs_you", "title": "x", "phrase": "Stuck", "ghost": "", "open_requests": 0}
        full = {"snapshot": {"plain": "Nearly there.", "ask": {"question": "Try once more?", "choices": self.STORE_CARD["choices"]}},
                "card": self.STORE_CARD,
                "purpose": {"goal": "Fixing the empty input crash.", "state": "A fix is being written.", "stage": 50, "by": "model",
                            "updated_at": "2026-11-30T16:20:00Z"}}
        st = S.story(r, full, [], "GS-1")
        card = st["card"]
        self.assertEqual((card["what"], card["why_you"], card["checked"]), (self.STORE_CARD["what"], self.STORE_CARD["why_you"],
                                                                         self.STORE_CARD["checked"]))
        self.assertEqual(card["pick"], {"choice": "retry_narrow", "label": "Try again, narrower",
                                        "why": "The reviewer keeps finding problems in the whole change; a smaller one usually passes."})
        self.assertEqual([c["id"] for c in card["choices"]], ["retry_narrow", "handoff", "drop"])
        self.assertNotIn("`", json.dumps(card))
        self.assertEqual(st["purpose"], {"goal": "Fixing the empty input crash.", "state": "A fix is being written.", "stage": 50,
                                         "stage_words": "being built", "by": "model"})
        # a pick that names no choice is no pick; a card with no words is none
        odd = dict(self.STORE_CARD, pick={"choice": "rm", "label": "Run it", "why": "Because."})
        self.assertIsNone(S.card_of(odd)["pick"])
        self.assertIsNone(S.card_of({"what": "", "why_you": "", "choices": []}))
        self.assertIsNone(S.card_of("Reviewed."))
        # the session's list row carries them when the detail wasn't read
        listed = S.story(r, {"snapshot": full["snapshot"]}, [], "GS-1", {"card": self.STORE_CARD, "purpose": full["purpose"]})
        self.assertEqual((listed["card"], listed["purpose"]), (card, st["purpose"]))
        # a working session asks nothing: no card, though its purpose line shows
        working = S.story(dict(r, lane="working"), full, [], "GS-1")
        self.assertEqual((working["card"], working["purpose"]["state"]), (None, "A fix is being written."))

    def test_an_older_store_keeps_the_boards_words(self):
        """No `card` and no `purpose` (a store from before agents #280): the board's own words, as today."""
        r = {"lane": "needs_you", "title": "lock: `hyprlock` follows the world", "phrase": self.EVS[-1]["payload"]["phrase"],
             "ghost": "Builder · Max", "open_requests": 0, "next": "you"}
        st = S.story(r, {"work": {"origin": "owner"}, "attempts": [{}, {}, {}]}, self.EVS, "GS-33")
        self.assertEqual((st["card"], st["purpose"]), (None, None))
        self.assertEqual(st["ask"]["question"], "Try once more, or stop here?")

    def test_purpose_words_are_short_and_plain(self):
        P = S.purpose_of
        self.assertIsNone(P(None))
        self.assertIsNone(P({"goal": "", "state": ""}))
        # more than six words, an id, a path, code or a link is not shown
        for bad in ("One two three four five six seven.", "Fixing GS-240 now.", "Editing core/src/lock.rs.", "Run `make`.",
                    "See https://example.com", "A" * 41):
            self.assertEqual(P({"goal": bad, "state": "Merged."})["goal"], "", bad)
        # a stage the store never sends is none
        self.assertIsNone(P({"goal": "Fixing it.", "state": "Merged.", "stage": 60})["stage"])
        self.assertIsNone(P({"goal": "Fixing it.", "state": "Merged.", "stage": True})["stage"])
        self.assertEqual(P({"goal": "Fixing it.", "state": "Merged.", "stage": 100, "by": "who"})["by"], "facts")

    def test_a_requests_card_answers_by_place(self):
        """A request's card (card_for_request): its options become the board's answers by their
        place, so its pick marks the button the acting path takes (option-N)."""
        c = {"what": "One-time purchase of a music licence", "why_you": "Only you decide money: nobody else may answer this.",
             "checked": "Two free tracks fit the video's length.", "pick": {"choice": "free", "label": "Use a free track", "why": "Enough for a demo."},
             "choices": [{"id": "owner", "label": "I'll buy it myself", "does": "You buy it", "kind": "owner_does_it"},
                         {"id": "free", "label": "Use a free track", "does": "No purchase", "kind": "alternative"}]}
        card = S.card_of(c, request=["owner", "free"])
        self.assertEqual([(x["id"], x["kind"]) for x in card["choices"]], [("option-0", "answer"), ("option-1", "answer")])
        self.assertEqual(card["pick"]["choice"], "option-1")
        # a list row has no card: the room reads the request's full record for it
        class Src:
            def __init__(self):
                self.asked = []

            def sessions(self, tenant, limit=50):
                return []

            def requests(self, tenant, state):
                return [{"short_id": "Q-42", "state": "open", "question": "A music licence", "category": "money",
                         "options": [{"id": "owner", "label": "I'll buy it myself"}, {"id": "free", "label": "Use a free track"}]}]

            def request(self, tenant, ref):
                self.asked.append(ref)
                return {"short_id": ref, "card": c}

            def sources(self, tenant):
                return []

        src = Src()
        d = S.room(src, "example-co", now=NOW)
        self.assertEqual(src.asked, ["Q-42"])
        self.assertEqual(d["requests"][0]["card"]["pick"], {"choice": "option-1", "label": "Use a free track", "why": "Enough for a demo."})

    def test_the_tickets_own_words_win(self):
        r = {"lane": "needs_you", "title": "x", "phrase": "Stuck", "ghost": "", "open_requests": 0}
        full = {"work": {"plain_title": "The lock screen follows the world's colours", "what": "What it is.", "why": "Why."},
                "snapshot": {"plain": "Nearly there.", "ask": {"question": "Ship it?", "choices": [
                    {"id": "a", "kind": "accept", "label": "Accept", "does": "Merges it."},
                    {"id": "d", "kind": "decline", "label": "Decline", "does": "Closes it."}]}}}
        st = S.story(r, full, [], "GS-1")
        self.assertEqual((st["plain_title"], st["plain"], st["what"], st["why"]), ("The lock screen follows the world's colours", "Nearly there.", "What it is.", "Why."))
        self.assertEqual([c["kind"] for c in st["ask"]["choices"]], ["accept", "decline"])
        # the tick's choices carry no words for VECTOR: they're made from the label and the ticket
        self.assertEqual(st["ask"]["choices"][0]["direction"], "Accept: GS-1.")
        waiting = S.story({"lane": "waiting", "title": "t", "phrase": "Queued", "next": "", "ghost": "", "open_requests": 0},
                          {"snapshot": {"waiting_on": "reviewer"}}, [], "")
        self.assertEqual(waiting["plain"], "Waiting for the reviewer.")

    def test_other_lanes_in_plain_words(self):
        mk = lambda lane, phrase, nxt="": S.story({"lane": lane, "title": "t", "phrase": phrase, "next": nxt, "ghost": "", "open_requests": 0}, {}, [], "")
        self.assertEqual(mk("working", "Checking the change · fix round 1 of 2")["plain"], "Checking the fix for what the review found (round 1 of 2).")
        self.assertEqual(mk("working", "Reviewing")["plain"], "The reviewer is checking it.")
        self.assertEqual(mk("waiting", "Queued · no free work slot")["plain"], "Waiting for a free work slot.")
        self.assertEqual(mk("waiting", "Queued", "a reviewer")["plain"], "Waiting for a reviewer.")
        self.assertEqual(mk("finished", "Not merged · the reviewer asked for changes")["plain"], "Closed without merging: the reviewer asked for changes.")
        self.assertIsNone(mk("working", "Writing")["ask"])
        # a ghost's open question is its own card: no derived choices on top
        self.assertIsNone(S.story({"lane": "needs_you", "title": "t", "phrase": "", "ghost": "", "open_requests": 1}, {}, [], "")["ask"])

    def test_a_working_card_keeps_the_reviews_warning(self):
        """The newest review sent it back with a point open: the card says so in plain words, in Working
        and Waiting too, before what the ghost is doing now; never "Checks running" alone."""
        evs = self.EVS[:-1]
        r = {"lane": "working", "title": "t", "phrase": "Checks running", "next": "", "ghost": "Builder · Max", "open_requests": 0}
        self.assertEqual(S.story(r, {}, evs, "GS-33")["plain"],
                         "The last review sent it back: a direct launch falls back to the default colours (1 more point is still open). "
                         "Checks are running on the change.")
        waiting = dict(r, lane="waiting", phrase="Queued · no free work slot")
        self.assertTrue(S.story(waiting, {}, evs, "")["plain"].startswith("The last review sent it back: a direct launch"))
        # the problem in plain words, never led by a source file's name
        self.assertNotIn("lock.rs", S.story(waiting, {}, evs, "")["plain"])
        self.assertTrue(S.story(waiting, {}, evs, "")["plain"].endswith("Waiting for a free work slot."))
        # untagged notes are open points too; the tick's own sentence follows the warning
        one = [{"seq": 1, "type": "review.verdict", "payload": {"verdict": "request_changes", "reasons": "- The confirm token never expires."}}]
        self.assertEqual(S.story(r, {"snapshot": {"plain": "Fixing it."}}, one, "")["plain"],
                         "The last review sent it back: the confirm token never expires. Fixing it.")
        # a newer review that approved it, or one that only couldn't run, leaves no warning
        ok = one + [{"seq": 2, "type": "review.verdict", "payload": {"verdict": "approve", "reasons": "- [ok] Fixed."}}]
        self.assertEqual(S.story(r, {}, ok, "")["plain"], "Checks are running on the change.")
        fixed = [{"seq": 1, "type": "review.verdict", "payload": {"verdict": "request_changes", "reasons": "- [ok] Done."}}]
        self.assertEqual(S.story(r, {}, fixed, "")["plain"], "Checks are running on the change.")

    def test_each_room_row_carries_its_own_story(self):
        """story() runs per session in room(): a row's points, verdict and sentence are its own session's,
        never another's (the busy fixture once copied one card's story onto made-up rows)."""
        src = fixture()
        r = S.room(src, "example-co", now=NOW)
        rows = {x["id"]: x for lane in r["lanes"] for x in lane["rows"]}
        for sid, row in rows.items():
            evs = src.events("example-co", sid).get("events") or []
            last = next((e.get("payload") or {} for e in reversed(evs) if e.get("type") == "review.verdict"), None)
            self.assertEqual(row["points"], S.verdict_points(last) if last else [], sid)
        signup = rows["ses_" + "b" * 26]
        self.assertTrue(signup["points"])
        others = [x for sid, x in rows.items() if sid != signup["id"]]
        for x in others:
            self.assertNotIn(signup["points"][0]["text"], json.dumps(x))

    def test_each_answer_sits_over_its_own_ticket(self):
        """Two people's answers on two tickets: room()["answered"] puts each over the ticket whose session
        recorded it, never another's."""
        raw = json.loads((Path(__file__).parent / "fixtures/shift/example-co.json").read_text())
        t = raw["tenants"]["example-co"]
        evs = t["events"]["ses_" + "b" * 26]
        evs.append({"seq": 10, "type": "decision.recorded", "occurred_at": "-2m", "actor": {"kind": "person", "id": "member", "name": "Sam Example"},
                    "payload": {"what": "Check the link's age on the server"}})
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(raw, f)
        try:
            r = S.room(S.FixtureSource(f.name, now=NOW), "example-co", now=NOW)
        finally:
            os.unlink(f.name)
        got = {a["what"]: (a["who"], a["title"]) for a in r["answered"]}
        self.assertEqual(got["Check the link's age on the server"], ("Sam Example", "Fix the signup confirm link"))
        self.assertEqual(got["Use the house track"], ("cofounder", "Keep captions inside the portrait cut"))

    def test_editing_names_who(self):
        mk = lambda ghost: S.story({"lane": "working", "title": "t", "phrase": "Editing", "next": "", "ghost": ghost, "open_requests": 0}, {}, [], "")["plain"]
        self.assertEqual((mk("Builder · Max"), mk("")), ("Builder · Max is editing.", "You are editing."))

    def test_severity_and_a_pass(self):
        p = {"verdict": "approve", "points": [{"status": "passed", "plain": "Captions fit."},
                                              {"status": "fixed", "severity": "nit", "plain": "Padding matches.", "where": "a.css:1"},
                                              {"status": "new", "plain": "A should, unsaid."}, {"status": "odd", "plain": "Kept as open."}]}
        self.assertEqual([(x["status"], x["severity"]) for x in S.verdict_points(p)],
                         [("passed", ""), ("fixed", "nit"), ("new", "should"), ("open", "should")])
        blocked = dict(p, verdict="request_changes")
        self.assertEqual([x["severity"] for x in S.verdict_points(blocked)], ["", "nit", "blocking", "blocking"])
        self.assertEqual(S.verdict_points({"verdict": "request_changes", "points": [{"status": "new", "severity": "should", "plain": "x"}]})[0]["severity"], "should")

    def test_the_change_links_to_itself(self):
        r = {"lane": "working", "title": "t", "phrase": "", "next": "", "ghost": "", "open_requests": 0}
        # a pull request without its own address takes the session's ref for it
        pr = [{"seq": 1, "type": "pr.opened", "payload": {"display": "example-org/app#212", "plain_summary": "Checks the token's age."}}]
        full = {"provider_refs": [{"display": "example-org/app#211", "url": "https://github.com/example-org/app/issues/211"},
                                  {"display": "example-org/app#212", "url": "https://github.com/example-org/app/pull/212"}]}
        ch = S.story(r, full, pr, "")["change"]
        self.assertEqual(ch["pr"], {"display": "app#212", "url": "https://github.com/example-org/app/pull/212"})
        self.assertIsNone(ch["branch"])
        self.assertEqual((ch["what"], ch["why"]), ("Checks the token's age.", ""))
        # no pull request: the branch the store names, as a compare page on the ticket's repository
        full = {"provider_refs": [{"display": "example-org/app#250", "url": "https://github.com/example-org/app/issues/250"},
                                  {"provider": "github", "native_kind": "branch", "native_id": "redline/gs-1",
                                   "url": "https://github.com/example-org/app/tree/redline/gs-1"}]}
        dec = [{"seq": 1, "type": "decision.recorded", "actor": {"kind": "ghost"}, "payload": {"what": "Read the theme", "why": "The desktop does"}}]
        ch = S.story(r, full, dec, "")["change"]
        self.assertEqual(ch["branch"], {"display": "redline/gs-1", "url": "https://github.com/example-org/app/compare/redline/gs-1"})
        self.assertEqual((ch["what"], ch["why"]), ("Read the theme", "The desktop does"))
        # a branch named on a closed pull request's event, with the repository from the ticket
        evs = [{"seq": 1, "type": "pr.closed", "payload": {"branch": "fix/a b"}}]
        self.assertIsNone(S.story(r, full | {"provider_refs": full["provider_refs"][:1]}, evs, "")["change"]["branch"])
        evs = [{"seq": 1, "type": "pr.closed", "payload": {"branch": "fix/ab"}}]
        self.assertEqual(S.story(r, {"provider_refs": full["provider_refs"][:1]}, evs, "")["change"]["branch"]["url"],
                         "https://github.com/example-org/app/compare/fix/ab")
        # nothing named: no link is made up
        self.assertEqual(S.story(r, {}, [], "")["change"]["branch"], None)

    def test_sentences_end_cleanly(self):
        long = "The reviewer has turned down 2 attempts at this issue since `agent-ready` went on; a fix gets one more review, not more."
        self.assertEqual(S.sentence(long, 90), "The reviewer has turned down 2 attempts at this issue since agent-ready went on.")
        self.assertNotIn("…", S.sentence(long, 90))
        self.assertTrue(S.sentence(long, 40).endswith("…") and "`" not in S.sentence(long, 40))


class ContractTest(unittest.TestCase):
    """The store's merged contract (bromigos-org/agents docs/sessions.md)."""

    def test_control_is_read_and_steer_is_the_fallback(self):
        src = fixture()
        new = {c["name"]: c for c in S.capabilities(src.session("example-co", src.resolve("example-co", "GS-226")))}
        self.assertEqual(new["control"]["say"], "Queue, steer and stop are GitHub labels: take agent-ready off to stop.")
        old = {c["name"]: c for c in S.capabilities(src.session("example-co", src.resolve("example-co", "GS-233")))}
        self.assertEqual(old["control"]["say"], "Stop it in BRODEC (signed).")
        self.assertNotIn("steer", new)

    def test_next_actor_and_its_wait(self):
        self.assertEqual(S.next_words({"next_actor": "owner"}), "you")
        self.assertEqual(S.next_words({"next_actor": "nobody"}), "")
        self.assertTrue(S.next_words({"next_actor": "quota", "until": "2026-11-28T20:00:00Z"}).startswith("account reset at "))
        self.assertEqual(S.next_words({}), "")

    def test_a_stopped_source_is_named(self):
        src = fixture()
        src.sessions("example-co")
        self.assertEqual(S.source_words(src.sources("example-co"), now=NOW), ["gh-ledger stopped reporting 50m ago"])

    def test_verdict_words(self):
        self.assertEqual(S.verdict_text({"verdict": "request_changes", "risk": "high", "coverage": {"checked": 2, "total": 3},
                                         "note": "no expiry check"}),
                         "request changes · risk high · coverage 2 of 3: no expiry check")
        self.assertEqual(S.receipt_label({"verification": [{"outcome": "passed"}, {"outcome": "failed"}]}),
                         "receipt · 1 check passed, 1 failed")

    def test_the_session_list_is_under_sessions(self):
        stand = StandIn({"/v1/t/example-co/sessions": {"schema": 1, "sessions": [{"session_id": "ses_1"}], "next": None,
                                                        "sources": [{"adapter": "feed"}]}})
        src = S.StoreSource("https://store.example.com", token="tok", opener=stand)
        self.assertEqual(src.sessions("example-co"), [{"session_id": "ses_1"}])
        self.assertEqual(src.sources("example-co"), [{"adapter": "feed"}])

    @unittest.skipIf(S._ghosts() is None, "lib/bromigos_ghosts.py isn't on the path")
    def test_the_store_is_read_through_bromigos_ghosts(self):
        G = S._ghosts()
        stand = StandIn({"/v1/me": {"schema": 1, "sub": "u", "tenants": [{"slug": "example-co", "role": "owner"}]},
                         "/v1/t/example-co/sessions/ses_x": 404})
        with mock.patch.object(G.urllib.request, "urlopen", stand):
            src = S.StoreSource("https://store.example.com", token="tok")
            self.assertIsNotNone(src._store)
            self.assertEqual(S.company(src), "example-co")
            with self.assertRaises(S.ShiftError) as e:
                src.session("example-co", "ses_x")
        self.assertEqual(e.exception.code, 3)
        self.assertEqual(stand.asked[0].get_header("Authorization"), "Bearer tok")
        self.assertIn("bromigos-ghosts", stand.asked[0].get_header("User-agent"))


class MailAndEditionsTest(unittest.TestCase):
    """Slice 2b on the fixture: a session registered here and its mailbox, and the proof shelf."""

    def test_mailbox_of_a_local_session(self):
        src = fixture()
        self.assertEqual([r["short_id"] for r in src.local_sessions("example-co")], ["GS-235"])
        box = src.mailbox("example-co", "ses_dddddddddddddddddddddddddd")
        self.assertEqual((box["accept"], box["waiting"]), ("preview", 1))
        self.assertEqual(S.mailbox_words(box["accept"], box["from"]), "On preview: you see each note first. From ghost, vector.")
        with self.assertRaises(S.ShiftError):
            src.mailbox("example-co", "ses_bbbbbbbbbbbbbbbbbbbbbbbbbb")       # not registered here
        self.assertEqual(src.set_mailbox("example-co", "ses_dddddddddddddddddddddddddd", "off"), "Off: no note reaches it.")
        with self.assertRaises(S.ShiftError):
            src.set_mailbox("example-co", "ses_dddddddddddddddddddddddddd", "maybe")

    def test_extras(self):
        src = fixture()
        box, shelf = S.extras(src, "example-co", "ses_dddddddddddddddddddddddddd", [])
        self.assertEqual(box["accept"], "preview")
        self.assertEqual(shelf, [])
        box, shelf = S.extras(src, "example-co", "ses_ffffffffffffffffffffffffff", [])
        self.assertIsNone(box)
        self.assertEqual([e["number"] for e in shelf], [1, 2])
        _, shelf = S.extras(src, "example-co", "ses_bbbbbbbbbbbbbbbbbbbbbbbbbb", [{"type": "artifact.recorded"}])
        self.assertIsNone(shelf)                    # files, no edition yet: the screens say how to cut one

    def test_edition_rows_and_preview(self):
        src = fixture()
        sealed, draft = (S.edition_row(src.edition("example-co", e["edition_id"]), NOW, tenant="example-co")
                         for e in src.editions("example-co", "ses_ffffffffffffffffffffffffff"))
        self.assertTrue(sealed["label"].startswith("Edition 1 · sealed · 3 items · until "))
        self.assertTrue(sealed["label"].endswith("· published"))
        self.assertEqual((sealed["audience"], sealed["can_seal"], sealed["preview_as"]), ("the owners, the members", False, "member"))
        self.assertEqual(sealed["link"], "brodec://edition/example-co/edn_aaaaaaaaaaaaaaaaaaaaaaaaaa")
        self.assertEqual(S.edition_row({"edition_id": "edn_x"}, NOW, tenant="example-co")["link"], "")
        self.assertEqual((draft["audience"], draft["can_seal"], draft["preview_as"]), ("1 account (user-9)", True, "user-9"))
        with self.assertRaises(S.ShiftError) as e:
            src.seal_edition("example-co", draft["id"])
        self.assertIn("Preview it first", str(e.exception))
        words = S.preview_words(src.preview_edition("example-co", draft["id"], "user-9"))
        self.assertEqual(words, "As user-9: they'd see 1 item (captions-before-after.webm) and nothing else of the company.")
        self.assertIn("they'd see nothing", S.preview_words(src.preview_edition("example-co", draft["id"], "member")))
        src.seal_edition("example-co", draft["id"])
        src.revoke_edition("example-co", sealed["id"])
        states = [e["state"] for e in src.editions("example-co", "ses_ffffffffffffffffffffffffff")]
        self.assertEqual(states, ["revoked", "sealed"])

    def test_the_board_gets_sealed_editions_metadata_only(self):
        r = S.room(fixture(), "example-co", now=NOW)
        (row,) = [x for x in r["shelf"] if x["short"] == "GS-214"]
        self.assertEqual([(e["number"], e["items"], e["published"]) for e in row["editions"]], [(1, 3, True)])
        self.assertNotIn("edn_", json.dumps(r))

    @unittest.skipIf(S._ghosts() is None, "lib/bromigos_ghosts.py isn't on the path")
    def test_a_reader_token_reads_editions_and_never_writes(self):
        G = S._ghosts()
        stand = StandIn({"/v1/t/example-co/sessions/ses_f/editions": {"schema": 1, "editions": [
            {"edition_id": "edn_x", "number": 1, "state": "sealed", "items": 2, "note": None, "expires_at": None,
             "sealed_at": None, "published": False}]}, "/v1/t/example-co/sessions/ses_g/editions": 404})
        with mock.patch.object(G.urllib.request, "urlopen", stand):
            src = S.StoreSource("https://store.example.com", token="reader")
            self.assertEqual([e["number"] for e in src.editions("example-co", "ses_f")], [1])
            self.assertEqual(src.editions("example-co", "ses_g"), [])           # an older store
            self.assertEqual(src.local_sessions("example-co"), [])              # a reader has no own sessions
            with self.assertRaises(S.ShiftError):
                src.seal_edition("example-co", "edn_x")


class RouteTest(unittest.TestCase):
    def test_round_trip(self):
        r = S.route("example-co", "ses_" + "b" * 26, 6)
        self.assertEqual(r, "/c/example-co/s/ses_" + "b" * 26 + "/event/6")
        self.assertEqual(S.parse_route(r), ("example-co", "ses_" + "b" * 26, 6))
        self.assertEqual(S.parse_route(S.link_for("example-co", "GS-226")), ("example-co", "GS-226", None))
        self.assertEqual(S.parse_route("example-co/GS-226"), ("example-co", "GS-226", None))

    def test_bad_addresses_are_bad_input(self):
        for bad in ("", "nope", "/c/Example/s/x", "/c/a/s/", "https://example.com/c/a/s/b"):
            with self.assertRaises(S.ShiftError) as e:
                S.parse_route(bad)
            self.assertEqual(e.exception.code, 2, bad)


class SourceTest(unittest.TestCase):
    def test_not_set_up(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"BROMIGOS_GHOSTS_CONFIG": d + "/none.toml"}):
            os.environ.pop(S.DEMO_ENV, None)
            with self.assertRaises(S.NotSetUp) as e:
                S.source()
            self.assertEqual(e.exception.code, 4)

    def test_config_and_demo(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "ghosts.toml")
            with open(p, "w") as f:
                f.write('url = "https://store.example.com/"\ncompany = "example-co"\n')
            self.assertEqual(S.config(p), {"url": "https://store.example.com", "company": "example-co"})
            with mock.patch.dict(os.environ, {"BROMIGOS_GHOSTS_CONFIG": p}):
                os.environ.pop(S.DEMO_ENV, None)
                self.assertIsInstance(S.source(), S.StoreSource)
            with mock.patch.dict(os.environ, {S.DEMO_ENV: FIXTURE}):
                self.assertIsInstance(S.source(), S.FixtureSource)
            with open(p, "w") as f:
                f.write('url = "file:///etc/passwd"\ncompany = "Bad Name"\n')
            self.assertEqual(S.config(p), {"url": "", "company": ""})

    def test_store_reads_with_token_and_schema(self):
        stand = StandIn({"/v1/me": {"schema": 1, "sub": "u", "tenants": [{"slug": "example-co", "role": "owner"}]},
                         "/v1/t/example-co/sessions/ses_1/events": {"schema": 1, "events": [{"seq": 1}], "next": None},
                         "/v1/t/example-co/sessions": {"schema": 1, "rows": [{"session_id": "ses_1"}]}})
        src = S.StoreSource("https://store.example.com", token="tok", opener=stand)
        self.assertEqual(S.company(src), "example-co")
        self.assertEqual(src.sessions("example-co")[0]["session_id"], "ses_1")
        self.assertEqual(src.events("example-co", "ses_1")["events"], [{"seq": 1}])
        self.assertEqual(stand.asked[0].get_header("Authorization"), "Bearer tok")
        self.assertIn("limit=50", stand.asked[1].full_url)
        with self.assertRaises(S.ShiftError) as e:
            src.sessions("Bad Name")
        self.assertEqual(e.exception.code, 2)

    def test_store_errors_have_exit_codes(self):
        for status, code in ((401, 3), (404, 3), (400, 2), (503, 4)):
            src = S.StoreSource("https://store.example.com", token="tok", opener=StandIn({"/v1/me": status}))
            with self.assertRaises(S.ShiftError) as e:
                src.me()
            self.assertEqual(e.exception.code, code, status)
        src = S.StoreSource("https://store.example.com", token="tok", opener=StandIn({}))
        with self.assertRaises(S.ShiftError) as e:
            src.me()
        self.assertEqual(e.exception.code, 4)
        src = S.StoreSource("https://store.example.com", token="tok", opener=StandIn({"/v1/me": {"schema": 2}}))
        with self.assertRaises(S.ShiftError):
            src.me()

    def test_your_own_sign_in_expired_is_sign_in_needed(self):
        """Read through bromigos ghosts with your own `bromigos login`: an expired sign-in, or the
        store's 401 to it, is SignInNeeded, so every screen can say "Sign in again"."""
        src = S.StoreSource("https://store.example.com")
        if src._g is None:
            self.skipTest("bromigos_ghosts isn't on the path")
        G = src._g

        class Store:
            def __init__(self, err):
                self.err = err

            def get(self, *a, **k):
                raise self.err
        for err in (G.SignedOut(G.SIGN_IN_EXPIRED), G.Denied("refused", 401)):
            src._store = Store(err)
            with self.assertRaises(S.SignInNeeded) as e:
                src.me()
            self.assertTrue(e.exception.signin)
            self.assertEqual(e.exception.code, 3)
            self.assertIn("bromigos login", str(e.exception))
        # a reader's token refused is the token file's problem, not a sign-in
        reader = S.StoreSource("https://store.example.com", token="tok")
        reader._store = Store(G.Denied("refused", 401))
        with self.assertRaises(S.ShiftError) as e:
            reader.me()
        self.assertFalse(getattr(e.exception, "signin", False))

    def test_not_a_member_is_not_found(self):
        with self.assertRaises(S.ShiftError) as e:
            fixture().sessions("other-co")
        self.assertEqual(e.exception.code, 3)


class CommandCenterTest(unittest.TestCase):
    """The Command Center (every company at once), from the fixture's example-co.command.json."""

    def test_every_company_and_its_sections(self):
        v = S.command_view(fixture().command(), NOW.timestamp())
        self.assertEqual([c["slug"] for c in v["companies"]], ["example-co", "other-co"])
        self.assertEqual([c["color"] for c in v["companies"]], [0, 1])
        self.assertEqual(v["count"], 6)
        self.assertEqual(v["needs"][0]["kind"], "request")
        self.assertTrue(v["needs"][0]["request"]["reserved"], "the money request heads Needs you")
        draft = next(n for n in v["needs"] if n["kind"] == "schedule_draft")
        self.assertEqual((draft["schedule"]["reads"], draft["schedule"]["writes"], draft["schedule"]["tier"]),
                         ("the tracker", "digest only", "Plan tokens"))
        self.assertEqual(len(v["now"]), 4)
        self.assertEqual(S.command_headline(v), "All companies · 6 need you · 4 running")
        self.assertEqual(v["stale"], [])

    def test_the_filter_narrows(self):
        doc = fixture().command(["other-co"])
        self.assertEqual([c["slug"] for c in doc["companies"]], ["other-co"])
        self.assertTrue(all(i["company"] == "other-co" for i in doc["needs_you"] + doc["now"] + doc["done"]))

    def test_calendar_windows_and_items(self):
        src = fixture()
        start, end, _ = S.cal_window("week", NOW.timestamp())
        self.assertEqual(round((end - start) / 86400), 7)
        items, cos = S.cal_items(src.calendar(start, end))
        self.assertTrue(items and all(start <= i["at"] < end for i in items))
        self.assertIn("other-co", {i["company"]["slug"] for i in items})
        week = S.week_counts(items, start)
        self.assertEqual(len(week), 7)
        today = datetime.fromtimestamp(NOW.timestamp())
        self.assertEqual((week[0]["date"], week[0]["key"]), (today.day, today.strftime("%Y-%m-%d")))
        self.assertEqual(len({d["key"] for d in week}), 7, "each day its own date")
        self.assertTrue(all(d["runs"] >= d["jobs"] for d in week))
        mstart, mend, first = S.cal_window("month", NOW.timestamp())
        self.assertEqual(round((mend - mstart) / 86400), 42)
        self.assertLessEqual(mstart, first)

    def test_tier_words_for_every_tier(self):
        self.assertEqual([S.W.tier_words(t) for t in ("local", "frontier", "subscription")],
                         ["Local model", "Frontier model", "Plan tokens"])

    def test_crew(self):
        rows = [S.W.crew_view(m) for m in fixture().crew()["crew"]]
        self.assertIn("Builder · Max", [r["ghost"] for r in rows])

    def test_a_store_without_it(self):
        src = S.StoreSource("https://store.example.com", token="tok", opener=StandIn({"/v1/svc/command": 404}))
        with self.assertRaises(S.NoCommandCenter):
            src.command()
        stand = StandIn({"/v1/svc/command": {"schema": 1, "companies": [], "needs_you": []}})
        src = S.StoreSource("https://store.example.com", token="tok", opener=stand)
        src.command(["example-co"])
        self.assertIn("companies=example-co", stand.asked[0].full_url)

    def test_a_fixture_without_it(self):
        import json as _json
        with tempfile.TemporaryDirectory() as d:
            with open(FIXTURE) as f:
                doc = _json.load(f)
            doc.pop("command", None)
            p = os.path.join(d, "x.json")
            with open(p, "w") as f:
                _json.dump(doc, f)
            with self.assertRaises(S.NoCommandCenter):
                S.FixtureSource(p, now=NOW).command()


class SeenTest(unittest.TestCase):
    def test_marks_last_and_tour(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "shift.json")
            seen = S.Seen(p)
            self.assertEqual(seen.last(), (None, None))
            seen.mark("example-co", "ses_1", 5)
            seen.mark("example-co", "ses_1", 3)               # never goes back
            seen.remember("example-co", "ses_1")
            seen.tour_done()
            again = S.Seen(p)
            self.assertEqual(again.all("example-co"), {"ses_1": 5})
            self.assertEqual(again.last(), ("example-co", "ses_1"))
            self.assertTrue(again.toured)
            with open(p, "w") as f:
                f.write("not json")
            self.assertEqual(S.Seen(p).all("example-co"), {})


if __name__ == "__main__":
    unittest.main()
