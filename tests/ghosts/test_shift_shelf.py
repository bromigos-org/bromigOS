"""The proof shelf as the lab console's SHIFT tab loads it and acts on it (bromigos_homelab.shift's
StoreSource with a person's own sign-in, through bromigos_ghostmail), against the stand-in
store's edition routes (fake_mail.py, written to the store's documented contract: docs/ghosts.md,
"Your sessions, notes and editions"). And the tab's test stand-in, FixtureSource, given the same
editions: it shows the same shelf and refuses what the store path refuses, for an owner and for a
member who is only in an edition's audience (homelab/tests/test_lab_shift_shelf.py drives the
tab on it). Both of those are stand-ins, so FixtureSource is also held to the real store's own
answers, recorded from its code in store_edition_access.json (SameShelfAsTheRealStore).

    PYTHONPATH=lib python3 -m unittest discover -s tests/ghosts -p 'test_shift_shelf.py'
"""
import contextlib
import json
import os
import pathlib
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from test_mail import FM, MailBase

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "homelab" / "lib"))
from bromigos_homelab import shift as S  # noqa: E402

CO = "example-co"
NOW = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)
MEMBER = {"BROMIGOS_TOKEN": "member-token"}         # user-2, a member of example-co (fake_mail.SUBS)


def shelf_rows(src, evs):
    """What the tab does when it reads a session, then `e`: the session's extras, as shelf rows."""
    _, shelf = S.extras(src, CO, FM.FILES_SES, evs)
    return None if shelf is None else [S.edition_row(e, NOW, tenant=CO) for e in shelf]


def acts(row):
    return {k: row[k] for k in ("state", "can_preview", "can_seal", "can_revoke")}


class Base(MailBase):
    def setUp(self):
        super().setUp()
        self.src = S.StoreSource(self.url)           # no token: the person's own sign-in (user-1, an owner)
        self.evs = self.src.events(CO, FM.FILES_SES)["events"]

    def cut(self, to, note="the demo"):
        code, out, err = self.run_cli("edition", "new", "GS-14", "--json", "--to", to, "--note", note)
        self.assertEqual(code, 0, err)
        return json.loads(out)["edition"]["edition_id"]

    @contextlib.contextmanager
    def as_member(self):
        with mock.patch.dict(os.environ, MEMBER):
            yield S.StoreSource(self.url)


class StoreShelf(Base):
    """The tab's own source on the live-store path: what the session's PROOF line and the shelf
    dialog (`e`) read, and what Preview, Seal and Revoke call."""

    def test_no_edition_yet_names_the_stored_files(self):
        self.assertIsNone(shelf_rows(self.src, self.evs))            # PROOF: stored files, no edition yet
        self.assertEqual(shelf_rows(self.src, []), [])

    def test_preview_seal_revoke(self):
        eid = self.cut("owner,user-9")
        (row,) = shelf_rows(self.src, self.evs)
        self.assertEqual(row["id"], eid)
        self.assertEqual(row["label"], "Edition 1 · draft · 3 items · until 12-28")
        self.assertEqual((row["note"], row["audience"], row["preview_as"]), ("the demo", "the owners, 1 account (user-9)",
                                                                             "user-9"))
        self.assertEqual(row["files"], ["demo.webm", "diff.patch", "receipt.json"])
        self.assertEqual(row["link"], f"brodec://edition/{CO}/{eid}")
        self.assertEqual(acts(row), {"state": "draft", "can_preview": True, "can_seal": True, "can_revoke": True})
        with self.assertRaises(S.ShiftError) as e:
            self.src.seal_edition(CO, eid)                           # the store's 409 not_previewed
        self.assertEqual((str(e.exception), e.exception.code),
                         ("Preview it first, as its audience will see it: it's sealed exactly that way.", 4))
        self.assertEqual(self.store.mail.editions[eid]["state"], "draft")
        words = S.preview_words(self.src.preview_edition(CO, eid, row["preview_as"]))
        self.assertEqual(words, "As user-9: they'd see 3 items (demo.webm, diff.patch, receipt.json) and nothing else "
                                "of the company.")
        self.assertEqual(self.src.seal_edition(CO, eid)["state"], "sealed")
        (row,) = shelf_rows(self.src, self.evs)
        self.assertEqual(acts(row), {"state": "sealed", "can_preview": True, "can_seal": False, "can_revoke": True})
        self.assertEqual(self.src.revoke_edition(CO, eid)["state"], "revoked")
        (row,) = shelf_rows(self.src, self.evs)
        self.assertEqual(acts(row), {"state": "revoked", "can_preview": True, "can_seal": False, "can_revoke": False})
        self.assertEqual(self.store.mail.editions[eid]["state"], "revoked")

    def test_in_the_audience_only_offers_nothing_to_press(self):
        """A member the owner cut an edition for sees it on the shelf once it is sealed, without its
        audience, and with no Preview, Seal or Revoke: the store answers each with 404."""
        eid = self.cut("member")
        with self.as_member() as member:
            self.assertIsNone(shelf_rows(member, self.evs))          # a draft: nobody in its audience sees it yet
        self.src.preview_edition(CO, eid, "member")
        self.src.seal_edition(CO, eid)
        with self.as_member() as member:
            (row,) = shelf_rows(member, self.evs)
            self.assertEqual((row["label"], row["audience"]), ("Edition 1 · sealed · 3 items · until 12-28", ""))
            self.assertEqual(acts(row), {"state": "sealed", "can_preview": False, "can_seal": False, "can_revoke": False})
            for call in (lambda: member.preview_edition(CO, eid, row["preview_as"]),
                         lambda: member.seal_edition(CO, eid), lambda: member.revoke_edition(CO, eid)):
                with self.assertRaises(S.ShiftError) as e:
                    call()
                self.assertEqual(e.exception.code, 3)
        self.assertEqual(self.store.mail.editions[eid]["state"], "sealed")


class SameShelf(Base):
    """FixtureSource, which the SHIFT tab's own tests drive, against StoreSource on the stand-in
    store: given the editions the stand-in holds, the same shelf rows, the same refusals and the
    same states, read as the owner and as a member. This ties the tab's tests to the store path
    the TUI takes; it is two stand-ins side by side, so what the real store decides is checked
    in SameShelfAsTheRealStore, against answers recorded from the store itself."""

    def setUp(self):
        super().setUp()
        self.tmp2 = tempfile.TemporaryDirectory(prefix="shift-shelf-")

    def tearDown(self):
        self.tmp2.cleanup()
        super().tearDown()

    def fixture(self, sub, role):
        """The store's editions, as a fixture file read by `sub` with `role`."""
        eds = []
        for e in self.store.mail.editions.values():
            full = FM.MailRoutes.edition_view(None, e, True)
            full.pop("manage")
            eds.append(dict(full, state=e["state"]))
        fx = {"schema": 1, "me": {"sub": sub, "tenants": [{"slug": CO, "role": role}]}, "tenants": {CO: {
            "sessions": [{"session_id": FM.FILES_SES, "short_id": "GS-14", "kind": "fleet_task", "title": ""}],
            "events": {FM.FILES_SES: self.evs}, "editions": {FM.FILES_SES: eds}}}}
        path = pathlib.Path(self.tmp2.name) / f"{sub}.json"
        path.write_text(json.dumps(fx))
        return S.FixtureSource(str(path), now=NOW)

    @staticmethod
    def outcome(call):
        try:
            got = call()
            return ("ok", got.get("state") if isinstance(got, dict) and "state" in got else got)
        except S.ShiftError as e:
            return ("refused", e.code)

    def test_the_owner_sees_and_does_the_same(self):
        eid = self.cut("owner,user-9")
        fx = self.fixture("user-1", "owner")
        self.assertEqual(shelf_rows(fx, self.evs), shelf_rows(self.src, self.evs))
        for call in (lambda s: s.seal_edition(CO, eid),
                     lambda s: S.preview_words(s.preview_edition(CO, eid, "user-9")),
                     lambda s: S.preview_words(s.preview_edition(CO, eid, "user-2")),
                     lambda s: s.seal_edition(CO, eid),
                     lambda s: s.revoke_edition(CO, eid),
                     lambda s: s.seal_edition(CO, "edn_" + "z" * 26)):
            live, fake = self.outcome(lambda: call(self.src)), self.outcome(lambda: call(fx))
            self.assertEqual(fake, live)
        self.assertEqual(shelf_rows(fx, self.evs), shelf_rows(self.src, self.evs))

    def test_audience_member_sees_and_is_refused_the_same(self):
        draft = self.cut("member", note="not sealed yet")
        sealed = self.cut("member", note="sealed")
        other = self.cut("owner", note="for the owners only")
        for eid in (sealed, other):
            self.src.preview_edition(CO, eid, "owner")
            self.src.seal_edition(CO, eid)
        fx = self.fixture("user-2", "member")
        with self.as_member() as member:
            live = shelf_rows(member, self.evs)
            self.assertEqual([r["id"] for r in live], [sealed])      # not the draft, not the owners' edition
            self.assertEqual(shelf_rows(fx, self.evs), live)
            for eid in (draft, sealed, other):
                for call in (lambda s: s.edition(CO, eid)["manage"],
                             lambda s: s.preview_edition(CO, eid, "member"),
                             lambda s: s.seal_edition(CO, eid),
                             lambda s: s.revoke_edition(CO, eid)):
                    with self.subTest(edition=eid):
                        self.assertEqual(self.outcome(lambda: call(fx)), self.outcome(lambda: call(member)))
        self.src.revoke_edition(CO, sealed)
        fx = self.fixture("user-2", "member")
        with self.as_member() as member:
            self.assertEqual(self.outcome(lambda: fx.edition(CO, sealed)),
                             self.outcome(lambda: member.edition(CO, sealed)))     # 410 withdrawn, said as refused
        # The real store lists no withdrawn edition to its audience (store_edition_access.json, "list"); the
        # stand-in (fake_mail.py) still does, so the shelf is held to the real rule here, not to the stand-in.
        self.assertIsNone(shelf_rows(fx, self.evs))     # nothing left to show: "stored files, no edition yet"


REAL = json.loads((pathlib.Path(__file__).resolve().parent / "store_edition_access.json").read_text())


class SameShelfAsTheRealStore(unittest.TestCase):
    """FixtureSource against the real session store's own decisions: every reader, author, state
    and audience in store_edition_access.json, recorded by running the store's
    Store.edition_access, and the store's list, show and write answers built on it ("rules").
    Seen through what the SHIFT tab reads: the list, the edition, the shelf row, and Preview,
    Seal and Revoke."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="shift-real-")

    def tearDown(self):
        self.tmp.cleanup()

    def fixture(self, reader, edition, expires=NOW + timedelta(days=30)):
        tenants = [{"slug": CO, "role": reader["role"]}] if reader["role"] else []
        ed = dict(edition, edition_id="edn_" + "a" * 26, session_id=FM.FILES_SES, number=1, note=None,
                  expires_at=expires.strftime("%Y-%m-%dT%H:%M:%SZ"), sealed_at=None, published=None,
                  previewed_at=None, items=[{"n": 1, "artifact_id": FM.ART[0], "name": "demo.webm"}])
        fx = {"schema": 1, "me": {"sub": reader["sub"], "tenants": tenants}, "tenants": {CO: {
            "sessions": [{"session_id": FM.FILES_SES, "short_id": "GS-14", "kind": "fleet_task", "title": ""}],
            "events": {FM.FILES_SES: []}, "editions": {FM.FILES_SES: [ed]}}}}
        path = pathlib.Path(self.tmp.name) / "fx.json"
        path.write_text(json.dumps(fx))
        return S.FixtureSource(str(path), now=NOW), ed["edition_id"]

    def refused(self, call):
        with self.assertRaises(S.ShiftError) as e:
            call()
        self.assertEqual(e.exception.code, 3)          # the store's 404 or 410, as every screen says it

    def test_every_recorded_case(self):
        self.assertEqual(len(REAL["cases"]), 135)
        for case in REAL["cases"]:
            access, state = case["access"], case["edition"]["state"]
            with self.subTest(**case["reader"], **case["edition"]):
                fx, eid = self.fixture(case["reader"], case["edition"])
                listed = [e["edition_id"] for e in fx.editions(CO, FM.FILES_SES)]
                # list: manage, or audience while neither withdrawn nor expired
                self.assertEqual(listed, [eid] if access == "manage" or (access == "audience" and state != "revoked") else [])
                # show: 404 without access, 410 for the audience of a withdrawn edition; the view's manage
                if access is None or (access == "audience" and state == "revoked"):
                    self.refused(lambda: fx.edition(CO, eid))
                else:
                    view = fx.edition(CO, eid)
                    self.assertIs(view["manage"], access == "manage")
                    self.assertEqual("audience" in view, access == "manage")
                    row = S.edition_row(view, NOW, tenant=CO)
                    self.assertEqual((row["can_preview"], row["can_revoke"]),
                                     (access == "manage", access == "manage" and state != "revoked"))
                    self.assertEqual(row["can_seal"], access == "manage" and state == "draft")
                # write: 404 unless manage
                if access != "manage":
                    self.refused(lambda: fx.preview_edition(CO, eid, "owner"))
                    self.refused(lambda: fx.seal_edition(CO, eid))
                    self.refused(lambda: fx.revoke_edition(CO, eid))

    def test_an_expired_edition_is_gone_for_its_audience_only(self):
        """"list" and "show": past its expiry, the audience no longer sees it (410 expired); who cut it does."""
        edition = {"created_by": "user-3", "state": "sealed", "audience": {"subs": [], "roles": ["member"]}}
        past = NOW - timedelta(hours=1)
        fx, eid = self.fixture({"sub": "user-2", "role": "member"}, edition, expires=past)
        self.assertEqual(fx.editions(CO, FM.FILES_SES), [])
        self.refused(lambda: fx.edition(CO, eid))
        fx, eid = self.fixture({"sub": "user-3", "role": "member"}, edition, expires=past)
        self.assertEqual([e["edition_id"] for e in fx.editions(CO, FM.FILES_SES)], [eid])
        self.assertTrue(fx.edition(CO, eid)["manage"])
