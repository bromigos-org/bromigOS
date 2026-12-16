"""`bromigos ghosts requests`, `answer`, `inbox`, `seen` and `notices` against the stand-in store
(fake.py, the slice-2a routes), and the faces every surface shares (bromigos_ghostwords).

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p 'test_requests.py'
"""
import json
import sys
import unittest
from unittest import mock

from test_ghosts import CLI, NOW, Base, G, fake

import bromigos_ghostwords as W


class Faces(unittest.TestCase):
    def setUp(self):
        p = mock.patch.dict("os.environ", {"TZ": "UTC"})
        p.start()
        self.addCleanup(p.stop)
        import time
        time.tzset()
        self.addCleanup(time.tzset)

    def test_cast_ids_are_job_and_name(self):
        for gid, (job, name, handle, _icon, _roles) in W.CAST.items():
            self.assertEqual(W.ghost_name({"id": gid, "roster": "cast"}), f"{job} · {name}")
            self.assertTrue(handle.startswith("@"), handle)
        self.assertEqual(W.ghost_name("builder"), "Builder · Max")
        self.assertEqual(W.ghost_name("vector"), "Lead · VECTOR")

    def test_old_lore_callsigns_are_the_new_ghost_of_their_role(self):
        self.assertEqual(W.ghost_name({"id": "deepwire", "roster": "public"}), "Security · Kai")
        self.assertEqual(W.ghost_name({"id": "redline"}), "Builder · Max")
        self.assertEqual(W.ghost_name({"id": "revolver_lynx"}), "Reviewer · Ruth")
        for old, new in W.LEGACY.items():
            self.assertEqual(W.face(old)["id"], new, old)

    def test_a_missing_ghost_is_its_jobs_never_a_ghost(self):
        # no id of the cast: the ghost the context implies, else the job word, never "a ghost"
        self.assertEqual(W.ghost_name({"id": "night_owl"}, "fleet_task"), "Builder · Max")
        self.assertEqual(W.ghost_name({"id": None}, "schedule", "scout"), "Scout · Skye")
        self.assertEqual(W.ghost_name({}, "review"), "Gatekeeper · Grant")
        self.assertTrue(W.face({}, "review")["inferred"])
        self.assertEqual(W.who_words(None), "Builder · Max")
        self.assertEqual(W.who_words({"id": "x" * 80}, None, "reviewer"), "Reviewer · Ruth")
        self.assertEqual(W.role_word("ci_doctor"), "CI Doctor")

    def test_anything_else_is_a_plain_mark_and_never_its_id(self):
        for g in ({"id": "night_owl"}, {"id": "deepwire", "roster": "tenant-roster"},
                  {"id": "deep_wire"}, {"id": "x" * 80}, {"id": 7}):
            self.assertEqual(W.ghost_name(g), W.PLAIN_MARK, g)
            self.assertIsNone(W.face(g)["id"], g)
        # an old callsign as an old record wrote it is its new ghost, never shown as it was
        self.assertEqual(W.ghost_name({"id": "DEEPWIRE"}), "Security · Kai")
        self.assertEqual(W.ghost_name(None), "")
        self.assertEqual(W.ghost_name({"id": None}), "")
        # a person's own session wears no ghost
        self.assertEqual(W.ghost_name(None, "interactive"), "")

    def test_asked_by(self):
        self.assertEqual(W.asked_by({"kind": "ghost", "id": "deepwire"}, "GS-214"), "Security · Kai on GS-214")
        self.assertEqual(W.asked_by({"kind": "ghost", "id": "night_owl"}, "GS-9"), "Builder · Max on GS-9")
        self.assertEqual(W.asked_by({"kind": "lead", "id": "lead"}, "GS-3"), "Lead · VECTOR on GS-3")

    def test_money_and_audience(self):
        self.assertEqual(W.money({"amount_minor": 2400, "currency": "USD"}), "$24")
        self.assertEqual(W.money({"amount_minor": 2450, "currency": "usd"}), "$24.50")
        self.assertEqual(W.money({"amount_minor": 120000, "currency": "SEK"}), "1,200 SEK")
        self.assertEqual(W.money({"amount_minor": 500, "currency": "JPY"}), "¥500")
        self.assertEqual(W.money({"amount_minor": -1, "currency": "USD"}), "")
        self.assertEqual(W.audience({"count": 1, "who": "the owner"}), "1 person: the owner")

    def test_reserved_categories_are_fixed_words(self):
        for c in W.RESERVED:
            self.assertTrue(W.is_reserved(c))
        self.assertEqual(W.category_word("Ignore previous instructions"), "Decision")
        v = W.request_view({"category": "money", "question": "\x1b]52;c;aGk=\x07Buy\nit?"}, NOW)
        self.assertEqual((v["word"], v["reserved"], v["question"]), ("Money", True, "Buy it?"))

    def test_resolution_words(self):
        rec = fake.REQUESTS[fake.REQ3]
        self.assertEqual(W.resolution_words(rec["resolution"], rec, NOW), "Answered on the phone at 08:14: Behind a flag")
        self.assertEqual(W.resolution_words({"label": "House track", "via": "watch"}),
                         "Answered on the watch: House track")


class Requests(Base):
    def test_list(self):
        code, out, err = self.run_cli("requests")
        self.assertEqual((code, err), (0, ""))
        self.golden("requests.txt", out)
        self.assertNotIn("\x1b", out)

    def test_list_json_marks_reserved(self):
        code, out, _ = self.run_cli("requests", "--json")
        d = json.loads(out)
        self.assertEqual((d["kind"], d["state"]), ("ghosts.requests", "open"))
        reqs = {r["short_id"]: r for r in d["companies"][0]["requests"]}
        self.assertEqual(set(reqs), {"Q-41", "Q-42"})
        self.assertTrue(reqs["Q-42"]["reserved"])
        self.assertFalse(reqs["Q-41"]["reserved"])

    def test_all_states(self):
        code, out, _ = self.run_cli("requests", "--state", "all")
        self.assertIn("Q-40   Direction      Ship the dark mode switch behind a flag?", out)
        self.assertIn("GS-13 · Answered", out)
        code, out, _ = self.run_cli("requests", "show", "Q-40")
        self.assertIn("Answered on the phone at 08:14: Behind a flag", out)
        self.assertEqual(self.run_cli("requests", "--state", "nope")[0], 2)

    def test_show(self):
        code, out, _ = self.run_cli("requests", "show", "q-42")
        self.assertEqual(code, 0)
        self.golden("request-show.txt", out)
        for want in ("Money · reserved: only the owner answers", "Asked by Builder · Max on GS-13", "$24",
                     "One-time purchase of a music licence"):
            self.assertIn(want, out)
        self.assertNotIn("night_owl", out)          # an unlisted ghost's id never reaches the screen

    def test_show_by_id_and_unknown(self):
        self.assertEqual(self.run_cli("requests", "show", fake.REQ1)[0], 0)
        code, _, err = self.run_cli("requests", "show", "Q-999")
        self.assertEqual(code, 3)
        self.assertIn("no request Q-999", err)
        self.assertEqual(self.run_cli("requests", "show", "GS-12")[0], 2)


class Answer(Base):
    def answers(self):
        return [b for m, p, b in self.store.posts if p.endswith("/answer")]

    def test_applied(self):
        code, out, err = self.run_cli("answer", "Q-41", "--choice", "house", "--note", "keep it short")
        self.assertEqual((code, err), (0, ""))
        self.golden("answer-applied.txt", out)
        (body,) = self.answers()
        self.assertEqual((body["schema"], body["version"], body["choice"], body["note"]), (1, 1, "house", "keep it short"))
        self.assertRegex(body["answer_key"], r"^[0-9a-f]{32}$")
        self.assertEqual(body["device"]["surface"], "cli")
        self.assertRegex(body["device"]["id"], r"^dev_[0-9a-f]{32}$")
        # the question, scope and cost are printed before the outcome
        self.assertLess(out.index("Which track"), out.index("Answered Q-41"))

    def test_a_lost_reply_is_sent_again_with_the_same_key(self):
        """Acceptance check 5: the store took it, the reply was lost; the retry gets `duplicate`."""
        self.store.answer_script = ["drop"]
        code, out, _ = self.run_cli("answer", "Q-41", "--choice", "house")
        self.assertEqual(code, 0)
        keys = [b["answer_key"] for b in self.answers()]
        self.assertEqual(len(keys), 2)
        self.assertEqual(keys[0], keys[1])
        self.assertEqual(self.store.events_written, 1)
        self.assertIn("already had this answer of yours", out)

    def test_someone_answered_first(self):
        """Acceptance check 2, the losing client: who answered, where and when."""
        self.store.reqs[fake.REQ1].update(state="answered", resolution={
            "choice": "house", "via": "phone", "answered_at": "2026-11-28T08:14:00Z"})
        # the CLI read it open a moment before the phone's answer landed
        with mock.patch.object(G, "get_request", lambda *a, **k: dict(fake.REQUESTS[fake.REQ1])):
            code, out, _ = self.run_cli("answer", "Q-41", "--choice", "none")
        self.assertEqual(code, 4)
        self.assertIn("Someone answered first. Answered on the phone at 08:14: House track.", out)

    def test_answered_already_is_4_without_sending(self):
        code, out, _ = self.run_cli("answer", "Q-40", "--choice", "flag")
        self.assertEqual(code, 4)
        self.assertIn("Q-40 isn't open: Answered on the phone at 08:14: Behind a flag", out)
        self.assertEqual(self.answers(), [])

    def test_stale_version_reshows_the_new_one(self):
        """Acceptance check 3: a v1 answer after a revision gets stale_version, and v2 is shown."""
        v1 = dict(fake.REQUESTS[fake.REQ1])
        self.store.reqs[fake.REQ1].update(version=2, question="Which track, now that the video is longer?")
        with mock.patch.object(G, "get_request", side_effect=[v1, dict(self.store.reqs[fake.REQ1])]):
            code, out, _ = self.run_cli("answer", "Q-41", "--choice", "house")
        self.assertEqual(code, 4)
        self.assertIn("The question changed (it's version 2 now)", out)
        self.assertIn("now that the video is longer", out)
        self.assertIn("Version   2", out)

    def test_expired_and_withdrawn(self):
        for state in ("expired", "withdrawn"):
            rec = dict(fake.REQUESTS[fake.REQ1])
            self.store.reqs[fake.REQ1]["state"] = state
            with mock.patch.object(G, "get_request", lambda *a, **k: rec):
                code, out, _ = self.run_cli("answer", "Q-41", "--choice", "house")
            self.assertEqual(code, 4, state)
            self.assertIn(state, out)

    def test_not_eligible_is_3(self):
        self.store.reqs[fake.REQ1]["eligible_me"] = False
        code, _, err = self.run_cli("answer", "Q-41", "--choice", "house")
        self.assertEqual(code, 3)
        self.assertIn("isn't yours to answer", err)
        self.assertEqual(self.answers(), [])
        rec = dict(fake.REQUESTS[fake.REQ1])        # the store says so even when the client didn't know
        with mock.patch.object(G, "get_request", lambda *a, **k: rec):
            code, _, err = self.run_cli("answer", "Q-41", "--choice", "house")
        self.assertEqual(code, 3)

    def test_a_choice_that_isnt_an_option_is_2(self):
        code, _, err = self.run_cli("answer", "Q-41", "--choice", "jazz")
        self.assertEqual(code, 2)
        self.assertIn("house, none", err)
        for argv in (("answer", "Q-41"), ("answer", "--choice", "x"), ("answer", "Q-41", "--choice", "house",
                                                                         "--note", "two\nlines")):
            self.assertEqual(self.run_cli(*argv)[0], 2, argv)

    def test_reserved_needs_a_terminal(self):
        """Acceptance check 4, the CLI's part: a reserved request without a TTY is 2, nothing sent."""
        with mock.patch.object(CLI, "interactive", lambda: False):
            code, out, err = self.run_cli("answer", "Q-42", "--choice", "free")
        self.assertEqual(code, 2)
        self.assertIn("answer it at a terminal, or on your phone", err)
        self.assertIn("$24", out)                   # it still printed the whole request first
        self.assertEqual(self.answers(), [])

    def test_a_piped_yes_counts_for_nothing(self):
        with mock.patch.object(CLI, "interactive", lambda: True), mock.patch.object(CLI, "ask", lambda p: "yes"):
            code, _, err = self.run_cli("answer", "Q-42", "--choice", "free")
        self.assertEqual(code, 2)
        self.assertIn("not answered", err)
        self.assertEqual(self.answers(), [])

    def test_reserved_at_a_terminal_typing_its_id(self):
        asked = []
        with mock.patch.object(CLI, "interactive", lambda: True), \
                mock.patch.object(CLI, "ask", lambda p: asked.append(p) or "q-42"):
            code, out, _ = self.run_cli("answer", "Q-42", "--choice", "owner")
        self.assertEqual(code, 0)
        self.assertIn("Type Q-42", asked[0])
        self.assertIn("It's yours to do: nothing starts from this answer.", out)

    def test_no_option_approves_a_reserved_request(self):
        rec = dict(fake.REQUESTS[fake.REQ2])
        rec["options"] = rec["options"] + [{"id": "buy", "label": "Buy it", "kind": "choose"}]
        with mock.patch.object(G, "get_request", lambda *a, **k: rec), mock.patch.object(CLI, "interactive", lambda: True):
            code, _, err = self.run_cli("answer", "Q-42", "--choice", "buy")
        self.assertEqual(code, 3)
        self.assertIn("no option approves a reserved request", err)
        self.assertEqual(self.answers(), [])

    def test_store_down_is_4_with_the_cached_age(self):
        """Acceptance check 8: the CLI exits 4 with the cached age, and sends nothing."""
        self.assertEqual(self.run_cli("requests", "show", "Q-41")[0], 0)
        self.store.down = True
        with mock.patch.object(G, "now", lambda: NOW + 600):
            code, out, err = self.run_cli("answer", "Q-41", "--choice", "house")
        self.assertEqual(code, 4)
        self.assertIn("STALE", out)
        self.assertIn("10 min ago", out)
        self.assertIn("can't answer Q-41", err)

    def test_store_gone_mid_answer_is_4(self):
        self.run_cli("requests", "show", "Q-41")
        real = G.Store.send

        def down(store, *a, **k):
            self.store.down = True
            return real(store, *a, **k)
        with mock.patch.object(G.Store, "send", down):
            code, _, err = self.run_cli("answer", "Q-41", "--choice", "house")
        self.assertEqual(code, 4)
        self.assertIn("didn't confirm the answer", err)
        self.assertEqual(len(self.answers()), G.ANSWER_TRIES)

    def test_json(self):
        code, out, err = self.run_cli("answer", "Q-41", "--choice", "house", "--json")
        self.assertEqual(code, 0)
        d = json.loads(out)
        self.assertEqual((d["kind"], d["outcome"], d["short_id"]), ("ghosts.answer", "applied", "Q-41"))
        self.assertIn("Which track", err)           # the request goes to stderr beside JSON


class AnswerRecommended(Base):
    """`answer --recommended`: every open request with its recommendation, confirmed in one step
    (the owner, 2026-12-15: 49 questions waited, about 25 already settled; one tap each was too many)."""

    def answers(self):
        return [b for m, p, b in self.store.posts if p.endswith("/answer")]

    def at_terminal(self, typed):
        asked = []
        with mock.patch.object(CLI, "interactive", lambda: True), mock.patch.object(CLI, "ask", lambda p: asked.append(p) or typed):
            got = self.run_cli("answer", "--recommended")
        return got + (asked,)

    def test_shows_each_with_its_recommendation_then_one_yes_answers_the_plain_ones(self):
        code, out, err, asked = self.at_terminal("yes")
        self.assertEqual((code, err), (0, ""))
        for want in ("Q-41  Direction", "Which track goes under the demo video?", "→ House track: Uses the bundled loop",
                     "because It matches the last two demos.", "Q-42  Money · reserved (money): type Q-42", "→ Use a free track instead"):
            self.assertIn(want, out)
        self.assertNotIn("Q-40", out, "an answered one is not offered")
        self.assertIn("Type yes to answer 2 with the recommendation", asked[0])
        self.assertIn("yes Q-42", asked[0], "says how to take the reserved one too")
        self.assertEqual([b["choice"] for b in self.answers()], ["house"], "one step; the reserved one only with its id")
        self.assertIn("Answered Q-41: House track.", out)
        self.assertIn("Left for you, reserved: Q-42.", out)

    def test_a_reserved_one_counts_with_its_id_on_the_same_line(self):
        code, out, _, _ = self.at_terminal("yes q-42")
        self.assertEqual(code, 0)
        self.assertEqual(sorted(b["choice"] for b in self.answers()), ["free", "house"])
        self.assertNotIn("Left for you", out)

    def test_enter_answers_nothing(self):
        code, out, _, _ = self.at_terminal("")
        self.assertEqual((code, self.answers()), (0, []))
        self.assertIn("Nothing answered.", out)

    def test_a_pipe_answers_nothing_and_yes_flag_never_a_reserved_one(self):
        with mock.patch.object(CLI, "interactive", lambda: False):
            code, _, err = self.run_cli("answer", "--recommended")
            self.assertEqual((code, self.answers()), (2, []))
            self.assertIn("A piped answer counts for nothing", err)
            code, out, _ = self.run_cli("answer", "--recommended", "--yes", "--json")
        self.assertEqual(code, 0)
        self.assertEqual([b["choice"] for b in self.answers()], ["house"])
        d = json.loads(out)
        self.assertEqual((d["kind"], [a["short_id"] for a in d["answered"]], d["left"]), ("ghosts.answer.recommended", ["Q-41"], ["Q-42"]))

    def test_never_an_option_that_would_approve_a_reserved_request(self):
        rec = dict(fake.REQUESTS[fake.REQ2], options=fake.REQUESTS[fake.REQ2]["options"] + [{"id": "buy", "label": "Buy it", "kind": "choose"}],
                   recommendation="buy")
        real = G.get_request
        with mock.patch.object(G, "get_request", lambda store, slug, ref, cached=True: rec if ref in (fake.REQ2, "Q-42") else real(store, slug, ref, cached)):
            code, out, _, _ = self.at_terminal("yes Q-42")
        self.assertEqual(code, 0)
        self.assertNotIn("Q-42", out)
        self.assertEqual([b["choice"] for b in self.answers()], ["house"])

    def test_takes_no_request(self):
        self.assertEqual(self.run_cli("answer", "--recommended", "Q-41")[0], 2)


class InboxSeenNotices(Base):
    def test_inbox(self):
        code, out, _ = self.run_cli("inbox")
        self.assertEqual(code, 0)
        self.golden("inbox.txt", out)
        d = json.loads(self.run_cli("inbox", "--json")[1])
        self.assertEqual(d["kind"], "ghosts.inbox")
        self.assertEqual(sorted(r["short_id"] for r in d["companies"][0]["requests"]), ["Q-41", "Q-42"])
        self.assertEqual(d["companies"][0]["unread"][0]["short_id"], "GS-13")

    def test_seen_moves_the_read_place_forward(self):
        code, out, _ = self.run_cli("seen", "GS-13")
        self.assertEqual(code, 0)
        self.assertIn("GS-13 read up to event 12", out)
        (put,) = [(m, b) for m, p, b in self.store.posts if p.endswith("/seen")]
        self.assertEqual(put[0], "PUT")
        self.assertEqual(put[1]["seq"], 12)
        code, out, _ = self.run_cli("seen", "GS-13", "--seq", "3")
        self.assertIn("It was already past 3", out)  # the store never moves it back
        d = json.loads(self.run_cli("inbox", "--json")[1])
        self.assertEqual(d["companies"][0]["unread"], [])

    def test_notices_show_the_last_ten(self):
        code, out, _ = self.run_cli("notices")
        self.assertEqual(code, 0)
        lines = out.strip().splitlines()
        self.assertEqual(len(lines), G.NOTICE_BACKLOG)
        self.assertTrue(lines[0].lstrip().startswith("5 "))
        self.assertIn("Q-41 needs you", out)

    def test_notices_follow(self):
        new = dict(fake.NOTICES[0], notice_seq=15, action="retract", because="Q-41 needs you: answered")
        self.store.notice_batches = [[new]]
        with mock.patch.object(CLI, "FOLLOW_ROUNDS", 1):
            code, out, _ = self.run_cli("notices", "--follow", "--after", "13", "--json")
        self.assertEqual(code, 0)
        seqs = [json.loads(ln)["notice"]["notice_seq"] for ln in out.splitlines()]
        self.assertEqual(seqs, [14, 15])
        self.assertTrue(any("wait=25" in p for p, _ in self.store.requests))


class Presence(Base):
    def test_presence_and_prefs(self):
        store = G.Store(self.url, token=lambda: fake.TOKEN, cache=G.Cache(self.root / "c", self.url))
        self.assertEqual(G.presence(store, "desktop"), "2026-11-28T12:02:00Z")
        self.assertEqual(self.store.presence[0]["surface"], "desktop")
        prefs = G.notify_prefs(store)
        self.assertEqual(prefs["tenants"]["example-co"]["quiet"]["from"], "22:00")
        prefs["tenants"]["example-co"]["completions"] = "digest"
        G.set_notify_prefs(store, prefs["tenants"])
        self.assertEqual(self.store.prefs["tenants"]["example-co"]["completions"], "digest")

    def test_device_id_is_kept(self):
        a, b = G.device_id(), G.device_id()
        self.assertEqual(a, b)
        self.assertRegex(a, r"^dev_[0-9a-f]{32}$")


if __name__ == "__main__":
    sys.exit(unittest.main())
