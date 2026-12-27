"""Session notes in the desktop environment, saved and loaded on the live-store path.

This is the desktop's half of a session's notes. The desktop's shift reader is what
`bromigos_shiftdesk` builds with `S.source()` from ~/.config/bromigos/ghosts.toml, the same
reader the bar, Peek and the panels use. It is bromigos_homelab.shift's StoreSource, signed in
as the person through bromigos_ghostmail. The test checks five things:

- A note and an ask are saved to a session in the session store.
- The session's mailbox loads from the store with those notes waiting (`shift.extras`, which a
  session's page reads).
- A refused, held, empty, unregistered or unreachable case says so.
- The desktop (`bromigos shift open`) opens that session in BRODEC.
- The stand-in store refuses what the store's documented note routes refuse.

BRODEC's session page has the note box (docs/shift.md, "What BRODEC shows"). That screen is the
brodec repository's. The SHIFT tab's notes in the lab console are tested in
tests/ghosts/test_shift_notes.py and homelab/tests/test_lab_shift_notes.py.

The store is tests/ghosts/fake.py's stand-in on 127.0.0.1, with its message and mailbox routes
(fake_mail.py) written to the store's documented contract (docs/ghosts.md:821-825). The last
class holds the stand-in to that contract. The session is registered on this computer by the
real `bromigos ghosts register`. Every name is made up and nothing is shown on a screen.

    cd desktop && PYTHONPATH=lib python3 -m unittest discover -s tests -p 'test_shift_notes_desktop.py'
"""
import contextlib
import importlib.machinery
import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
DESKTOP = os.path.dirname(HERE)
ROOT = os.path.dirname(DESKTOP)
BIN = os.path.join(DESKTOP, "bin", "bromigos-shift")
sys.path.insert(0, os.path.join(DESKTOP, "lib"))
# appended, so a desktop test module never loses its name to one of the ghosts' tests
for p in (os.path.join(ROOT, "lib"), os.path.join(ROOT, "tests", "ghosts")):
    if p not in sys.path:
        sys.path.append(p)

import bromigos_shiftdesk as D  # noqa: E402
import bromigos_ghosts as G  # noqa: E402
import bromigos_ghostmail as M  # noqa: E402
import fake  # noqa: E402
import fake_mail as FM  # noqa: E402

S = D.S
CO = "example-co"
UUID = "0f1e2d3c-4b5a-4968-8776-655443322110"    # the Claude Code session that registers here
PANE = "w1-p3"
TEXT = "The staging database was reset at noon."
NOW = 1795867200.0                                # 2026-11-28 12:00:00 UTC, the stand-in store's day


def load_ghosts_cli():
    """bin/bromigos-ghosts, the command a person runs to register a session on this computer."""
    path = os.path.join(ROOT, "bin", "bromigos-ghosts")
    loader = importlib.machinery.SourceFileLoader("ghosts_cli_desktop_notes", path)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class NotesBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="shift-notes-")
        self.srv, self.store, self.url = fake.serve()
        for d in ("home", "config/bromigos", "cache", "run", "state", "claude"):
            os.makedirs(os.path.join(self.tmp, d), exist_ok=True)
        with open(os.path.join(self.tmp, "config", "bromigos", "ghosts.toml"), "w") as f:
            f.write(f'url = "{self.url}"\ncompany = "{CO}"\n')
        mid = os.path.join(self.tmp, "machine-id")
        with open(mid, "w") as f:
            f.write("0123456789abcdef0123456789abcdef\n")
        # a throwaway home and no session bus: nothing here can reach a real sign-in or keyring
        self.env = {"HOME": os.path.join(self.tmp, "home"), "XDG_CONFIG_HOME": os.path.join(self.tmp, "config"),
                    "XDG_CACHE_HOME": os.path.join(self.tmp, "cache"), "XDG_RUNTIME_DIR": os.path.join(self.tmp, "run"),
                    "XDG_STATE_HOME": os.path.join(self.tmp, "state"),
                    "CLAUDE_CONFIG_DIR": os.path.join(self.tmp, "claude"),
                    "BROMIGOS_GHOSTS_CONFIG": os.path.join(self.tmp, "config", "bromigos", "ghosts.toml"),
                    "DBUS_SESSION_BUS_ADDRESS": "unix:path=" + os.path.join(self.tmp, "no-bus"),
                    "CLAUDE_CODE_SESSION_ID": UUID, "HERDR_PANE_ID": PANE,
                    "BROMIGOS_TOKEN": fake.TOKEN, "TZ": "UTC"}
        self.patches = [mock.patch.dict(os.environ, self.env), mock.patch.object(G, "now", lambda: NOW),
                        mock.patch.object(G, "sleep", lambda s: None),
                        mock.patch.object(M, "MACHINE_ID_FILE", mid)]
        for p in self.patches:
            p.start()
        for k in ("BROMIGOS_SHIFT_DEMO", "TMUX_PANE", "KITTY_WINDOW_ID"):
            os.environ.pop(k, None)
        time.tzset()
        self.src = S.source()           # the desktop's reader, from ghosts.toml, with the person's own sign-in

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        time.tzset()
        self.srv.shutdown()
        self.srv.server_close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def register(self):
        """`bromigos ghosts register --no-hook`, as a person runs it in a Claude Code session: the
        session's id in the store, now registered on this computer."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = load_ghosts_cli().main(["register", "--no-hook"])
        self.assertEqual(code, 0, err.getvalue())
        self.assertIn("Registered as GS-20 in example-co", out.getvalue())
        return M.Registrations().get(UUID)["session_id"]

    def box(self, sid):
        """What a session's page loads for its note box: (mailbox, shelf)[0], as the shift's
        reader reads it for a screen."""
        evs = self.src.events(CO, sid).get("events") or []
        return S.extras(self.src, CO, sid, evs)[0]

    def kept(self, sid):
        return [(n["kind"], n["text"], n["from_actor"]["kind"], n["state"])
                for n in self.store.mail.messages if n["to_session"] == sid]


@unittest.skipIf(S is None, "the shift's reader (homelab/lib) isn't in this checkout")
class DesktopNotes(NotesBase):
    def test_the_desktop_reads_the_store_in_its_config(self):
        self.assertIsInstance(self.src, S.StoreSource)
        self.assertEqual(self.src.url, self.url)

    def test_a_note_is_saved_and_loads_as_waiting(self):
        sid = self.register()
        self.assertEqual(self.src.local_sessions(CO), [{"session_id": sid, "short_id": "GS-20", "engine": "claude"}])
        # a new registration's mailbox is off: it loads, with nothing waiting
        self.assertEqual(self.box(sid), {"accept": "off", "from": ["ghost", "vector", "person"], "waiting": 0})
        self.assertEqual(self.src.set_mailbox(CO, sid, "on"), "On: notes arrive between turns. From ghost, vector, person.")
        # saved: the store has the note from the person, queued for the session
        got = self.src.send_note(CO, sid, TEXT, "note")
        self.assertEqual(got["state"], "queued")
        self.assertRegex(got["words"], r"^Sent to the session \(msg_[0-9a-z]{26}\)\. It waits in the session's mailbox")
        self.assertEqual(self.kept(sid), [("note", TEXT, "person", "queued")])
        # loaded: the session's page reads it as waiting
        self.assertEqual(self.box(sid), {"accept": "on", "from": ["ghost", "vector", "person"], "waiting": 1})
        # an ask is a note too, and loads beside it
        self.assertEqual(self.src.send_note(CO, sid, "Is the fix on main yet?", "ask")["state"], "queued")
        self.assertEqual(self.box(sid)["waiting"], 2)
        self.assertEqual([k for k, *_ in self.kept(sid)], ["note", "ask"])

    def test_preview_and_off_change_what_loads(self):
        sid = self.register()
        self.src.set_mailbox(CO, sid, "preview")
        self.src.send_note(CO, sid, TEXT, "note")
        self.assertEqual(self.box(sid), {"accept": "preview", "from": ["ghost", "vector", "person"], "waiting": 1})
        # off: the note stays in the store, but none reaches the session, so none loads as waiting
        self.assertEqual(self.src.set_mailbox(CO, sid, "off"), "Off: no note reaches it.")
        self.assertEqual(self.box(sid)["waiting"], 0)
        self.assertEqual(self.kept(sid), [("note", TEXT, "person", "queued")])

    def test_a_note_the_mailbox_refuses_is_said_and_doesnt_load(self):
        sid = self.register()
        self.src.set_mailbox(CO, sid, "on", ["ghost"])
        got = self.src.send_note(CO, sid, TEXT, "note")
        self.assertEqual(got["state"], "refused")
        self.assertEqual(got["words"].split(". ", 1)[1],
                         "The session's mailbox doesn't take notes from people: it was recorded and won't be delivered.")
        self.assertEqual(self.box(sid), {"accept": "on", "from": ["ghost"], "waiting": 0})

    def test_the_ninth_note_is_held(self):
        states = [self.src.send_note(CO, FM.GHOST_SES, f"note {n}", "note")["state"] for n in range(9)]
        self.assertEqual(states, ["queued"] * 8 + ["held"])
        self.assertIn("held", self.src.send_note(CO, FM.GHOST_SES, "one more", "note")["words"])

    def test_an_empty_note_or_another_kind_never_reaches_the_store(self):
        sid = self.register()
        for text, kind in (("   ", "note"), (TEXT, "order")):
            with self.assertRaises(S.ShiftError) as e:
                self.src.send_note(CO, sid, text, kind)
            self.assertEqual(e.exception.code, 2)
        self.assertEqual(self.kept(sid), [])

    def test_a_session_not_registered_here_has_no_mailbox(self):
        # GS-13 is a fleet task: no note box loads for it on this computer, and asking says why
        self.assertIsNone(self.box(FM.GHOST_SES))
        with self.assertRaises(S.ShiftError) as e:
            self.src.mailbox(CO, FM.GHOST_SES)
        self.assertEqual(e.exception.code, 3)
        self.assertIn("isn't registered on this computer", str(e.exception))

    def test_a_store_that_cant_be_reached(self):
        sid = self.register()
        self.srv.shutdown()
        self.srv.server_close()
        # the page shows the mailbox couldn't be read, never a made-up count
        box = S.extras(self.src, CO, sid, [])[0]
        self.assertEqual(set(box), {"error"})
        with self.assertRaises(S.ShiftError):
            self.src.send_note(CO, sid, TEXT, "note")
        self.srv, self.store, self.url = fake.serve()          # for tearDown

    def test_the_desktop_opens_the_notes_session_in_brodec(self):
        sid = self.register()
        route = S.route(CO, sid)
        # what BRODEC must be given, written out as docs/shift.md says a session's route is
        # (/c/COMPANY/s/SESSION): BRODEC's session page has the note box
        want = "/c/example-co/s/" + sid
        bindir = os.path.join(self.tmp, "bin")
        os.makedirs(bindir)
        said = os.path.join(self.tmp, "brodec-argv")
        stand_in = os.path.join(bindir, "brodec-desktop")
        with open(stand_in, "w") as f:
            f.write("#!/bin/sh\n"
                    "if [ \"$1\" = --help-all ]; then echo '  --route  With --open: the screen to show'; exit 0; fi\n"
                    f"printf '%s\\n' \"$@\" > '{said}.part' && mv '{said}.part' '{said}'\n")
        os.chmod(stand_in, 0o755)
        env = dict(os.environ, PATH=bindir + os.pathsep + os.environ.get("PATH", ""))
        r = subprocess.run([sys.executable, BIN, "open", route], capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        for _ in range(100):                                    # BRODEC is started detached
            if os.path.exists(said):
                break
            time.sleep(0.05)
        with open(said) as f:
            self.assertEqual(f.read().split("\n")[:-1], ["--open", "--route", want])


class TheStandInRefusesWhatTheStoreDocuments(NotesBase):
    """The stand-in store is held to the store's note routes as docs/ghosts.md writes them (its
    table at "Your sessions, notes and editions", lines 821-825, "send and ask" at 905-919, and
    its exit codes at 1053).
    Each refusal is asked of it raw, through the store's one client, so the stand-in can't be
    kinder than the documented store without this failing."""

    def test_each_documented_refusal(self):
        sid = self.register()
        rec = M.Registrations().get(UUID)
        st = G.Store(self.url)
        box = f"/v1/t/{CO}/sessions/{sid}/mailbox"
        live = {"generation": rec["generation"], "engine_session": UUID}
        self.assertEqual(st.get(box, live, cached=False)["accept"], "off")
        # a generation that isn't the pane's live one: 409 stale_pane, with the live one (docs/ghosts.md:821)
        with self.assertRaises(G.Conflict) as e:
            st.get(box, dict(live, generation=rec["generation"] + 1), cached=False)
        self.assertEqual((e.exception.status, e.exception.reason), (409, "stale_pane"))
        # someone who didn't register it: 403 (docs/ghosts.md:821)
        with mock.patch.dict(os.environ, {"BROMIGOS_TOKEN": "member-token"}):
            with self.assertRaises(G.Denied) as e:
                G.Store(self.url).get(box, live, cached=False)
            self.assertEqual(e.exception.status, 403)
        # the message body is exactly the documented one (docs/ghosts.md:823; `expires_in` 1 minute to
        # 24 hours, docs/ghosts.md:910-911): anything else is 400
        msgs = f"/v1/t/{CO}/sessions/{sid}/messages"
        good = {"schema": 1, "key": "0" * 32, "kind": "note", "text": TEXT, "reply_to": None, "refs": [],
                "from_session": None, "expires_in": 3600}
        for bad in ({"colour": "red"}, {"kind": "order"}, {"text": ""}, {"key": "short"}, {"schema": 2},
                    {"expires_in": 5}):
            with self.assertRaises(G.Bad, msg=bad):
                st.send("POST", msgs, dict(good, **bad))
        self.assertEqual(self.kept(sid), [])
        # sent again with the same key: `duplicate`, the first note and no second one (docs/ghosts.md:907-908)
        first = st.send("POST", msgs, good)
        self.assertEqual(first["status"], "sent")
        again = st.send("POST", msgs, good)
        self.assertEqual((again["status"], again["message_id"]), ("duplicate", first["message_id"]))
        self.assertEqual(len(self.kept(sid)), 1)
        # not a member of the company: 404, as for a session it can't see (docs/ghosts.md:919, 1053)
        with mock.patch.dict(os.environ, {"BROMIGOS_TOKEN": "faction-token"}):
            with self.assertRaises(G.NotFound):
                G.Store(self.url).send("POST", msgs, dict(good, key="1" * 32))
            with self.assertRaises(G.NotFound):
                G.Store(self.url).get(box, live, cached=False)
        self.assertEqual(len(self.kept(sid)), 1, "a refused note is not kept")
        # a session that doesn't exist: 404 for a member too, the same answer (docs/ghosts.md:919)
        nobody = "ses_" + "z" * 26
        with self.assertRaises(G.NotFound):
            st.send("POST", f"/v1/t/{CO}/sessions/{nobody}/messages", dict(good, key="2" * 32))
        self.assertEqual(self.kept(nobody), [])
        # and the desktop's reader says it was refused (exit code 3, docs/ghosts.md:1053)
        with self.assertRaises(S.ShiftError) as e:
            self.src.send_note(CO, nobody, TEXT, "note")
        self.assertEqual(e.exception.code, 3)


if __name__ == "__main__":
    unittest.main()
