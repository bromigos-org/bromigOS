"""A session's proof shelf in the desktop environment, end to end on the live-store path.

The desktop's half of the shelf: the shift's reader (bromigos_homelab.shift's StoreSource, with a
person's own sign-in through bromigos_ghostmail, as on the desktop) loads a session's editions
from the session store (`shift.extras`, `edition_row`), the shelf's three actions (Preview,
Seal, Revoke) reach the store and the shelf loads again with their result, and the desktop
(`bromigos shift open`, what Peek, the bar and the panels run) opens that session in BRODEC,
whose session page shows the shelf (docs/shift.md, "What BRODEC shows"). BRODEC's own screen is
the brodec repository's.

The store is tests/ghosts/fake.py's stand-in on 127.0.0.1, written to the store's documented
contract for proof editions (fake_mail.py: an unknown or unseen edition is 404, Seal before
Preview is 409 not_previewed, Seal with a body is 400, an edition is seen only by who cut it,
an owner or, once sealed, its audience). The stand-in brodec-desktop only records what it was
given, and says `--route` in its --help-all as a BRODEC with routes does (docs/shift.md,
"One route for every entry point"). Every name is made up and nothing is shown on a screen.

    cd desktop && PYTHONPATH=lib python3 -m unittest discover -s tests -p 'test_shift_proof_shelf.py'
"""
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
SID = FM.FILES_SES                         # GS-14: a finished run that stored three files
FILES = ["demo.webm", "diff.patch", "receipt.json"]
NOW = 1795867200.0                         # 2026-11-28 12:00:00 UTC, the stand-in store's day


class ShelfBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="shift-shelf-")
        self.srv, self.store, self.url = fake.serve()
        for d in ("home", "config/bromigos", "cache", "run", "state"):
            os.makedirs(os.path.join(self.tmp, d), exist_ok=True)
        with open(os.path.join(self.tmp, "config", "bromigos", "ghosts.toml"), "w") as f:
            f.write(f'url = "{self.url}"\ncompany = "{CO}"\n')
        # a throwaway home and no session bus: nothing here can reach a real sign-in or keyring
        self.env = {"HOME": os.path.join(self.tmp, "home"), "XDG_CONFIG_HOME": os.path.join(self.tmp, "config"),
                    "XDG_CACHE_HOME": os.path.join(self.tmp, "cache"), "XDG_RUNTIME_DIR": os.path.join(self.tmp, "run"),
                    "XDG_STATE_HOME": os.path.join(self.tmp, "state"),
                    "BROMIGOS_GHOSTS_CONFIG": os.path.join(self.tmp, "config", "bromigos", "ghosts.toml"),
                    "DBUS_SESSION_BUS_ADDRESS": "unix:path=" + os.path.join(self.tmp, "no-bus"),
                    "BROMIGOS_TOKEN": fake.TOKEN, "TZ": "UTC"}
        self.patches = [mock.patch.dict(os.environ, self.env), mock.patch.object(G, "now", lambda: NOW),
                        mock.patch.object(G, "sleep", lambda s: None)]
        for p in self.patches:
            p.start()
        os.environ.pop("BROMIGOS_SHIFT_DEMO", None)
        time.tzset()
        self.src = S.StoreSource(self.url)  # no token given: the person's own sign-in, as on the desktop

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        time.tzset()
        self.srv.shutdown()
        self.srv.server_close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def cut(self, audience=None):
        """An edition of GS-14's three files, cut as `bromigos ghosts edition new` cuts one at a
        terminal (the desktop doesn't cut editions): the store's id of it."""
        items = [{"artifact_id": a} for a in FM.ART]
        got = M.new_edition(G.Store(self.url), CO, SID, items, audience or {"subs": ["user-9"], "roles": ["owner"]},
                            note="the demo")
        self.assertEqual(got["status"], "created")
        return got["edition_id"]

    def shelf(self, src=None):
        """What the session page reads: its events, then (mailbox, shelf), as the shift's reader
        loads them for a screen."""
        src = src or self.src
        evs = src.events(CO, SID).get("events") or []
        return S.extras(src, CO, SID, evs)

    def rows(self, src=None):
        return [S.edition_row(e, tenant=CO) for e in self.shelf(src)[1]]

    def state_in_store(self, eid):
        return self.store.mail.editions[eid]["state"]


@unittest.skipIf(S is None, "the shift's reader (homelab/lib) isn't in this checkout")
class ProofShelf(ShelfBase):
    def test_the_shelf_loads_from_the_store(self):
        # stored files and no edition yet: the shelf says so (None) rather than showing nothing
        box, shelf = self.shelf()
        self.assertIsNone(box, "GS-14 isn't registered on this computer: no mailbox")
        self.assertIsNone(shelf)
        eid = self.cut()
        _, shelf = self.shelf()
        self.assertEqual([e["edition_id"] for e in shelf], [eid])
        self.assertEqual([i["name"] for i in shelf[0]["items"]], FILES, "each edition is read in full")
        (row,) = self.rows()
        self.assertEqual(row["id"], eid)
        self.assertTrue(row["label"].startswith("Edition 1 · draft · 3 items · until "), row["label"])
        self.assertEqual(row["files"], FILES)
        self.assertEqual(row["note"], "the demo")
        self.assertEqual(row["audience"], "the owners, 1 account (user-9)")
        self.assertEqual((row["can_seal"], row["can_revoke"], row["preview_as"]), (True, True, "user-9"))
        self.assertEqual(row["link"], f"brodec://edition/{CO}/{eid}")

    def test_preview_seal_and_revoke_reach_the_store(self):
        eid = self.cut()
        (row,) = self.rows()
        # Seal first: the store refuses it (409 not_previewed) and the shelf says so in its words
        with self.assertRaises(S.ShiftError) as e:
            self.src.seal_edition(CO, row["id"])
        self.assertEqual(e.exception.code, 4)
        self.assertIn("Preview it first", str(e.exception))
        self.assertEqual(self.state_in_store(eid), "draft")
        # Preview, as the row's own recipient: exactly what they would see
        said = S.preview_words(self.src.preview_edition(CO, row["id"], row["preview_as"]))
        self.assertEqual(said, "As user-9: they'd see 3 items (demo.webm, diff.patch, receipt.json) "
                               "and nothing else of the company.")
        self.assertIn("they'd see nothing", S.preview_words(self.src.preview_edition(CO, row["id"], "member")))
        # Seal: fixed for good, and the shelf loads it sealed
        self.assertEqual(self.src.seal_edition(CO, row["id"])["state"], "sealed")
        self.assertEqual(self.state_in_store(eid), "sealed")
        (row,) = self.rows()
        self.assertTrue(row["label"].startswith("Edition 1 · sealed · 3 items"), row["label"])
        self.assertEqual((row["can_seal"], row["can_revoke"]), (False, True))
        self.assertEqual(self.src.seal_edition(CO, row["id"])["status"], "unchanged", "sealing twice changes nothing")
        # Revoke: withdrawn for its whole audience, and the shelf loads it revoked
        self.assertEqual(self.src.revoke_edition(CO, row["id"])["state"], "revoked")
        (row,) = self.rows()
        self.assertTrue(row["label"].startswith("Edition 1 · revoked · 3 items"), row["label"])
        self.assertEqual((row["can_seal"], row["can_revoke"]), (False, False))

    def test_only_who_may_see_an_edition_finds_it_on_the_shelf(self):
        eid = self.cut()
        with mock.patch.dict(os.environ, {"BROMIGOS_TOKEN": "member-token"}):
            member = S.StoreSource(self.url)
            self.assertIsNone(self.shelf(member)[1], "a draft someone else cut isn't a member's to see")
            with self.assertRaises(S.ShiftError):
                member.seal_edition(CO, eid)
        self.assertEqual(self.state_in_store(eid), "draft", "a refused action changes nothing")
        with self.assertRaises(S.ShiftError):
            self.src.seal_edition(CO, "edn_" + "z" * 26)          # no such edition: the store's 404

    def test_a_store_that_cant_be_reached_shows_no_shelf(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.assertEqual(S.StoreSource(self.url).editions(CO, SID), [])
        self.assertEqual(S.extras(S.StoreSource(self.url), CO, SID, []), (None, []))
        self.srv, self.store, self.url = fake.serve()          # for tearDown

    def test_the_desktop_opens_the_shelfs_session_in_brodec(self):
        eid = self.cut()
        # the route comes from the store's own record of the edition: the session it belongs to
        _, edition = M.find_edition(G.Store(self.url), [CO], eid)
        route = S.route(CO, edition["session_id"])
        # what BRODEC must be given, written out as docs/shift.md says a session's route is
        # (/c/COMPANY/s/SESSION), so a wrong session or a changed route shape fails here
        want = "/c/example-co/s/" + FM.FILES_SES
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
        # a bromigos-shift: link to the session (what any app opens) goes to the same place
        os.remove(said)
        r = subprocess.run([sys.executable, BIN, "bromigos-shift:" + route], capture_output=True, text=True,
                           env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        for _ in range(100):
            if os.path.exists(said):
                break
            time.sleep(0.05)
        with open(said) as f:
            got = f.read().split("\n")[:-1]
        # the link reaches BRODEC as given: BRODEC registers the scheme and reads the link itself
        # (docs/shift.md:648, manual/src/shift.md:148)
        self.assertEqual(got, ["--open", "--route", "bromigos-shift:" + want])


class TheStandInRefusesWhatTheStoreDocuments(ShelfBase):
    """The stand-in store is held to the store's edition routes as docs/ghosts.md writes them
    (its table at "Your sessions, notes and editions", lines 827-830, its exit codes at 1053, and
    the store's own contract in the fleet's docs/sessions.md, "Proof editions"): each refusal the
    shelf meets is asked of it raw, through the store's one client, so the stand-in can't be
    kinder than the documented store without this failing."""

    def test_each_documented_refusal(self):
        st = G.Store(self.url)
        eid = self.cut()
        base = f"/v1/t/{CO}/editions/{eid}"
        # seal before a preview: 409 not_previewed (docs/ghosts.md:830)
        with self.assertRaises(G.Conflict) as e:
            st.send("POST", base + "/seal", {})
        self.assertEqual((e.exception.status, e.exception.reason), (409, "not_previewed"))
        # a draft is seen by who cut it or an owner, and nobody else: 404 (docs/ghosts.md:1053)
        with mock.patch.dict(os.environ, {"BROMIGOS_TOKEN": "member-token"}):
            with self.assertRaises(G.NotFound):
                G.Store(self.url).get(base, cached=False)
            with self.assertRaises(G.NotFound):
                G.Store(self.url).send("POST", base + "/seal", {})
        # no such edition: 404
        with self.assertRaises(G.NotFound):
            st.send("POST", f"/v1/t/{CO}/editions/edn_{'z' * 26}/revoke", {})
        # seal takes an empty body (docs/ghosts.md:830): anything else is refused
        st.get(base + "/preview", {"as": "user-9"}, cached=False)
        with self.assertRaises(G.Bad):
            st.send("POST", base + "/seal", {"note": "x"})
        self.assertEqual(self.state_in_store(eid), "draft")
        st.send("POST", base + "/seal", {})
        # sealed, its audience opens it; revoked, it is withdrawn for them: 410 (docs/ghosts.md:828)
        with mock.patch.dict(os.environ, {"BROMIGOS_TOKEN": "faction-token"}):
            self.assertEqual(G.Store(self.url).get(base, cached=False)["state"], "sealed")
        st.send("POST", base + "/revoke", {})
        with mock.patch.dict(os.environ, {"BROMIGOS_TOKEN": "faction-token"}):
            with self.assertRaises(G.Denied) as e:
                G.Store(self.url).get(base, cached=False)
            self.assertEqual(e.exception.status, 410)


if __name__ == "__main__":
    unittest.main()
