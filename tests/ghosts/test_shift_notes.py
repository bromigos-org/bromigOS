"""Session notes as the lab console's SHIFT tab sends and loads them (bromigos_homelab.shift's
StoreSource, with a person's own sign-in, through bromigos_ghostmail), against the stand-in
store's message and mailbox routes (fake_mail.py, written to the store's documented contract).
And the tab's test stand-in, FixtureSource, given the same inputs: what the store path refuses,
it refuses too.

    PYTHONPATH=lib python3 -m unittest discover -s tests/ghosts -p 'test_shift_notes.py'
"""
import json
import pathlib
import sys
import tempfile

from test_mail import FM, MailBase

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "homelab" / "lib"))
from bromigos_homelab import shift as S  # noqa: E402

CO = "example-co"
TEXT = "The staging database was reset at noon."


class StoreNotes(MailBase):
    """The TUI's own source on the live-store path: what the note dialog (`q`) and the MAILBOX
    line (`b`) call."""

    def setUp(self):
        super().setUp()
        self.rec = self.registered()                 # GS-20, registered on this computer
        self.sid = self.rec["session_id"]
        self.src = S.StoreSource(self.url)           # no token: the person's own sign-in

    def test_a_note_is_saved_and_then_loads_as_waiting(self):
        self.assertEqual(self.src.local_sessions(CO), [{"session_id": self.sid, "short_id": "GS-20", "engine": "claude"}])
        self.assertEqual(self.src.set_mailbox(CO, self.sid, "on"), "On: notes arrive between turns. From ghost, vector, person.")
        self.assertEqual(self.src.mailbox(CO, self.sid)["waiting"], 0)
        got = self.src.send_note(CO, self.sid, TEXT, "note")
        self.assertEqual(got["state"], "queued")
        self.assertRegex(got["words"], r"^Sent to the session \(msg_[0-9a-z]{26}\)\. It waits in the session's mailbox")
        kept = [n for n in self.store.mail.messages if n["to_session"] == self.sid]
        self.assertEqual([(n["kind"], n["text"], n["from_actor"]["kind"], n["state"]) for n in kept],
                         [("note", TEXT, "person", "queued")])
        self.assertEqual(self.src.mailbox(CO, self.sid), {"accept": "on", "from": ["ghost", "vector", "person"], "waiting": 1})
        self.assertEqual(self.src.send_note(CO, self.sid, "Is the fix on main yet?", "ask")["state"], "queued")
        self.assertEqual(self.src.mailbox(CO, self.sid)["waiting"], 2)
        self.assertEqual([n["kind"] for n in self.store.mail.messages], ["note", "ask"])

    def test_refused_by_the_mailbox_is_said_in_sentences(self):
        self.src.set_mailbox(CO, self.sid, "on", ["ghost"])
        got = self.src.send_note(CO, self.sid, TEXT, "note")
        self.assertEqual(got["state"], "refused")
        said = got["words"].split(". ", 1)[1]
        self.assertEqual(said, "The session's mailbox doesn't take notes from people: it was recorded and won't be delivered.")
        self.assertEqual(self.src.mailbox(CO, self.sid)["waiting"], 0)

    def test_held_at_the_cap(self):
        states = [self.src.send_note(CO, FM.GHOST_SES, f"note {n}", "note")["state"] for n in range(9)]
        self.assertEqual(states, ["queued"] * 8 + ["held"])

    def test_nothing_is_sent_for_what_the_store_path_refuses(self):
        for text, kind, words, code in (("", "note", "A note needs some text", 2),
                                        ("   \n ", "note", "A note needs some text", 2),
                                        (TEXT, "shout", "A message is a note or an ask", 2)):
            with self.subTest(text=text, kind=kind):
                with self.assertRaises(S.ShiftError) as e:
                    self.src.send_note(CO, self.sid, text, kind)
                self.assertEqual((str(e.exception), e.exception.code), (words, code))
        with self.assertRaises(S.ShiftError) as e:
            self.src.send_note(CO, "ses_0000000000000000000000000z", TEXT, "note")    # no such session
        self.assertEqual(e.exception.code, 3)
        self.assertEqual(self.store.mail.messages, [])


class SameRefusals(MailBase):
    """FixtureSource, which the SHIFT tab's own tests drive, against StoreSource: the same
    inputs give the same refusals and the same states."""

    def setUp(self):
        super().setUp()
        self.rec = self.registered()
        self.live = S.StoreSource(self.url)
        self.tmp2 = tempfile.TemporaryDirectory(prefix="shift-notes-")
        fx = {"schema": 1, "tenants": {CO: {
            "sessions": [{"session_id": self.rec["session_id"], "short_id": "GS-20", "kind": "interactive", "title": ""},
                         {"session_id": FM.GHOST_SES, "short_id": "GS-13", "kind": "fleet_task", "title": ""}],
            "local": [{"session_id": self.rec["session_id"], "short_id": "GS-20", "engine": "claude"}],
            "mailboxes": {self.rec["session_id"]: {"accept": "on", "from": ["ghost", "vector", "person"], "waiting": 0}}}}}
        path = pathlib.Path(self.tmp2.name) / "fx.json"
        path.write_text(json.dumps(fx))
        self.fx = S.FixtureSource(str(path))
        self.live.set_mailbox(CO, self.rec["session_id"], "on")

    def tearDown(self):
        self.tmp2.cleanup()
        super().tearDown()

    def both(self, call):
        out = []
        for src in (self.live, self.fx):
            try:
                out.append(("ok", call(src)))
            except S.ShiftError as e:
                out.append(("refused", e.code))
        return out

    def test_the_same_refusals(self):
        sid = self.rec["session_id"]
        for text, kind, sess in (("", "note", sid), ("  ", "ask", sid), (TEXT, "shout", sid), (TEXT, None, sid),
                                 (TEXT, "note", "ses_0000000000000000000000000z"), (TEXT, "note", "GS-20")):
            with self.subTest(text=text, kind=kind, session=sess):
                live, fx = self.both(lambda s: s.send_note(CO, sess, text, kind))
                self.assertEqual(live[0], "refused")
                self.assertEqual(fx, live)

    def test_the_same_states(self):
        sid = self.rec["session_id"]
        live, fx = self.both(lambda s: s.send_note(CO, sid, TEXT, "note")["state"])
        self.assertEqual((live, fx), (("ok", "queued"), ("ok", "queued")))
        live, fx = self.both(lambda s: s.mailbox(CO, sid)["waiting"])
        self.assertEqual((live, fx), (("ok", 1), ("ok", 1)))
        for src in (self.live, self.fx):
            src.set_mailbox(CO, sid, "on", ["ghost"])
        live, fx = self.both(lambda s: s.send_note(CO, sid, TEXT, "note")["state"])
        self.assertEqual((live, fx), (("ok", "refused"), ("ok", "refused")))
        live, fx = self.both(lambda s: s.mailbox(CO, sid)["waiting"])
        self.assertEqual(fx, live)
        states = self.both(lambda s: [s.send_note(CO, FM.GHOST_SES, f"note {n}", "note")["state"] for n in range(9)])
        self.assertEqual(states[1], states[0])
        self.assertEqual(states[0], ("ok", ["queued"] * 8 + ["held"]))
