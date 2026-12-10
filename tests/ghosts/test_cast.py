"""The ghosts' cast (docs/ghosts.md): every ghost is "Job · Name", the bundled cast.json and
bromigos_ghostwords agree, and no surface's words ever name "a ghost"."""
import importlib.util
import json
import pathlib
import re
import sys
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "lib"))
import bromigos_ghostwords as W  # noqa: E402

CAST = json.loads((REPO / "desktop" / "art" / "ghosts" / "cast.json").read_text())
spec = importlib.util.spec_from_file_location("castsync", REPO / "tools" / "ghost-cast" / "sync.py")
SYNC = importlib.util.module_from_spec(spec)
spec.loader.exec_module(SYNC)

NOW = "2026-11-30T18:00:00Z"
SESSION_KINDS = ("fleet_task", "schedule", "review", "call", "tracker", "release", "pages", "keeper", "goals")


class Cast(unittest.TestCase):
    def test_ghostwords_is_the_bundled_cast(self):
        text = (REPO / "lib" / "bromigos_ghostwords.py").read_text()
        self.assertEqual(SYNC.render(CAST, text, SYNC.callsigns()), text, "tools/ghost-cast/sync.py writes the cast into bromigos_ghostwords")

    def test_every_ghost_is_job_and_name(self):
        names = set()
        for g in CAST["ghosts"]:
            self.assertEqual(g["display"], f"{g['job']} · {g['name']}")
            self.assertEqual(W.ROSTER[g["id"]], g["display"])
            self.assertRegex(g["id"], r"^[a-z][a-z0-9_]{0,40}$")
            self.assertTrue(g["handle"].startswith("@"))
            self.assertTrue(g["icon"], g["id"])
            names.add(g["name"])
        self.assertEqual(len(names), len(CAST["ghosts"]), "names are distinct across the cast")

    def test_every_legacy_and_kind_lands_on_the_cast(self):
        for old, new in CAST["legacy"].items():
            self.assertIn(new, W.CAST, old)
            self.assertEqual(W.face(old)["callsign"], W.ROSTER[new])
        for kind, gid in CAST["kinds"].items():
            self.assertIn(gid, W.CAST, kind)


    def test_a_ghost_is_called_by_its_job(self):
        for word in ("@builder", "builder", "Builder", "Builder · Max", "max", "redline", "FANDROID"):
            self.assertEqual(W.ghost_id(word), "builder", word)
        self.assertEqual(W.ghost_id("@ci-doctor"), "ci_doctor")
        self.assertEqual(W.ghost_id("CI Doctor"), "ci_doctor")
        self.assertIsNone(W.ghost_id("night_owl"))

    def test_the_cli_lists_the_cast(self):
        import os
        import subprocess
        env = dict(os.environ, PYTHONPATH=str(REPO / "lib"))
        out = subprocess.run([sys.executable, str(REPO / "bin" / "bromigos-ghosts"), "cast"], env=env,
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        for gid, name in W.ROSTER.items():
            self.assertIn(name, out.stdout)
            self.assertIn(W.CAST[gid][2], out.stdout)
        out = subprocess.run([sys.executable, str(REPO / "bin" / "bromigos-ghosts"), "cast", "--json"], env=env,
                             capture_output=True, text=True, timeout=60)
        doc = json.loads(out.stdout)
        self.assertEqual([g["display"] for g in doc["ghosts"]], [g["display"] for g in CAST["ghosts"]])


class NeverAGhost(unittest.TestCase):
    """Render the lists every surface shows with a missing id, an unknown id, an old callsign and
    every cast id: no "a ghost", and the right "Job · Name"."""

    GHOSTS = [None, {}, {"id": None}, {"id": "night_owl"}, "redline", {"id": "deepwire", "roster": "public"}] + list(W.CAST)

    def words(self, view):
        return json.dumps(view, ensure_ascii=False)

    def assert_clean(self, text):
        self.assertIsNone(re.search(r"\b[Aa]n? (unlisted |unknown )?ghost\b(?!')", text), text)

    def test_shift_lists_cards_and_comments(self):
        for g in self.GHOSTS:
            for kind in SESSION_KINDS:
                item = {"company": "example-co", "kind": kind, "session_id": "ses_x", "title": "Fix it", "ghost": g,
                        "at": NOW, "since": NOW, "schedule_id": "ci-doctor" if kind == "schedule" else None}
                run = dict(item, kind="run", ghost_role="scout" if kind == "schedule" else None)
                for view in (W.now_view(item, now=0), W.done_view(item), W.need_view(item, now=0), W.calendar_view(run)):
                    self.assert_clean(self.words(view))
                    self.assertIn(" · ", view["ghost"], (g, kind, view["ghost"]))
                # a person's own session wears no ghost, and says nothing of one
                self.assertEqual(W.now_view(dict(item, kind="interactive", ghost=None), now=0)["ghost"], "")
            ticket = W.ticket_view({"ref": "EX-1", "assignees": [{"kind": "ghost", "ghost": g if isinstance(g, str) else None}]})
            self.assert_clean(self.words(ticket))
            self.assertTrue(ticket["who"] and " · " in ticket["who"][0], ticket)
            asked = W.asked_by({"kind": "ghost", "id": g if isinstance(g, str) else None}, "GS-9")
            self.assert_clean(asked)
            self.assertIn(" · ", asked)
        for gid, name in W.ROSTER.items():
            self.assertEqual(W.now_view({"ghost": {"id": gid}, "kind": "fleet_task"}, now=0)["ghost"], name)

    def test_ghost_mail_names_the_sender(self):
        import bromigos_ghostmail as M
        for g in self.GHOSTS:
            head = M.note_head({"from": {"short_id": "GS-9", "kind": "ghost", "ghost": g if isinstance(g, str) else None}})
            self.assert_clean(head)
            self.assertIn(" · ", head)

    def test_no_source_falls_back_to_a_ghost(self):
        # the words a screen may fall back to: never "a ghost" as a name
        pat = re.compile(r"""(?:or|\?\?|\|\||else)\s*\(?\s*["'][Aa]n? (?:unlisted |unknown )?ghost["']""")
        roots = ["lib", "bin", "desktop/lib", "desktop/bin", "homelab/lib", "widgets", "board/lib", "board/web/views",
                 "board/web/components", "board/web/lib"]
        bad = []
        for r in roots:
            for p in (REPO / r).rglob("*"):
                if p.suffix in (".py", ".ts", ".tsx", "") and p.is_file() and "node_modules" not in p.parts:
                    try:
                        text = p.read_text()
                    except (UnicodeDecodeError, OSError):
                        continue
                    for m in pat.finditer(text):
                        bad.append(f"{p.relative_to(REPO)}: {m.group(0)}")
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()


POSTS = ["@FANDROID I narrowed agents#1286 to the parser fix.", "@Governor Voss approved agents#1136, low risk."]
OLD = re.compile(r"(?i)(?<![A-Za-z])(" + "|".join(map(re.escape, sorted(list(W.LEGACY_CALLSIGNS) + list(W.LEGACY), key=len, reverse=True)))
                 + r")(?![A-Za-z])")


class OldPosts(unittest.TestCase):
    """A record from before the cast: its ghost "fandroid", its text "@FANDROID …" and "@Governor Voss
    …". Every surface shows the new ghost; no old callsign is printed. What is stored is not changed."""

    def assert_new(self, text):
        self.assertIsNone(OLD.search(text), text)

    def test_the_words_every_surface_prints(self):
        self.assertEqual([W.clean(p) for p in POSTS], ["@Builder · Max I narrowed agents#1286 to the parser fix.",
                                                       "@Release · Leo approved agents#1136, low risk."])
        # only a name is read as one: a mention, or a callsign before one of the shift's phrases
        self.assertEqual(W.unlegacy("Sable asks for a review; REDLINE picked this up; from Lynx about the gate"),
                         "Planner · Owen asks for a review; Builder · Max picked this up; from Reviewer · Ruth about the gate")
        self.assertEqual(W.unlegacy("sage advice, sable fur and a lynx"), "sage advice, sable fur and a lynx")

    def test_lists_cards_tickets_crew_and_requests(self):
        for kind in SESSION_KINDS:
            item = {"company": "example-co", "kind": kind, "session_id": "ses_x", "title": POSTS[0], "phrase": POSTS[1],
                    "ghost": "fandroid", "at": NOW, "since": NOW}
            for view in (W.now_view(item, now=0), W.done_view(item), W.need_view(item, now=0), W.calendar_view(dict(item, kind="run"))):
                self.assert_new(json.dumps(view, ensure_ascii=False))
        self.assertEqual(W.now_view(dict(item, kind="fleet_task"), now=0)["ghost"], "Builder · Max")
        for g in ("fandroid", "FANDROID", "Governor Voss"):
            self.assert_new(json.dumps(W.ticket_view({"ref": "EX-1", "title": POSTS[1], "assignees": [{"kind": "ghost", "ghost": g}]}),
                                       ensure_ascii=False))
            self.assert_new(W.asked_by({"kind": "ghost", "id": g}, "GS-9"))
            self.assert_new(W.ghost_name(g))
        self.assert_new(json.dumps(W.crew_view({"ghost": "fandroid", "company": "example-co", "roles": ["coder"]}), ensure_ascii=False))
        self.assert_new(json.dumps(W.request_view({"short_id": "Q-1", "question": POSTS[0], "why": POSTS[1],
                                                   "requester": {"kind": "ghost", "id": "fandroid"}}, now=0), ensure_ascii=False))

    def test_mail_and_the_cli_reader(self):
        import bromigos_ghostmail as M
        import bromigos_ghosts as G
        note = {"from": {"short_id": "GS-9", "kind": "ghost", "ghost": "fandroid"}, "text": POSTS[0] + "\n\n" + POSTS[1],
                "message_id": "msg_1", "kind": "note"}
        for text in (M.note_block(note), "\n".join(M.preview_lines(note)), G.clean(POSTS[0]), G.clean(POSTS[1]),
                     G.ghost_of({"ghost": "fandroid", "kind": "fleet_task"})):
            self.assert_new(text)
        self.assertIn("@Builder · Max I narrowed", M.note_block(note))
