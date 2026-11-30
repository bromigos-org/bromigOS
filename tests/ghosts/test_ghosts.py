"""`bromigos ghosts` against a stand-in session store and a stand-in brodecd (fake.py), with
golden texts in golden/. BROMIGOS_UPDATE_GOLDEN=1 writes them again; read the diff before
committing it.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts
"""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "lib"))

import fake  # noqa: E402
import bromigos_ghosts as G  # noqa: E402

NOW = 1795867200.0                     # 2026-11-28 12:00:00 UTC
GOLDEN = HERE / "golden"


def load_cli():
    loader = importlib.machinery.SourceFileLoader("ghosts_cli", str(REPO / "bin" / "bromigos-ghosts"))
    spec = importlib.util.spec_from_loader("ghosts_cli", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


CLI = load_cli()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ghosts-")
        root = pathlib.Path(self.tmp.name)
        self.root = root
        self.srv, self.store, self.url = fake.serve()
        self.env = {"HOME": str(root / "home"), "XDG_CONFIG_HOME": str(root / "config"),
                    "XDG_CACHE_HOME": str(root / "cache"), "XDG_RUNTIME_DIR": str(root / "run"),
                    "CLAUDE_CONFIG_DIR": str(root / "claude"), "BROMIGOS_TOKEN": fake.TOKEN, "TZ": "UTC"}
        for d in ("home", "config/bromigos", "cache", "run", "claude"):
            (root / d).mkdir(parents=True, exist_ok=True)
        self.write_config(f'url = "{self.url}"\n')
        self.patches = [mock.patch.dict(os.environ, self.env), mock.patch.object(G, "now", lambda: NOW),
                        mock.patch.object(G, "sleep", lambda s: None)]
        for p in self.patches:
            p.start()
        time.tzset()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        time.tzset()
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def write_config(self, text):
        (self.root / "config" / "bromigos" / "ghosts.toml").write_text(text)

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = CLI.main(list(argv))
        host = self.url.split("//")[1]
        return code, out.getvalue().replace(host, "store.test"), err.getvalue().replace(host, "store.test")

    def golden(self, name, text):
        path = GOLDEN / name
        if os.environ.get("BROMIGOS_UPDATE_GOLDEN"):
            path.parent.mkdir(exist_ok=True)
            path.write_text(text)
        self.assertEqual(text, path.read_text(), f"golden/{name} differs (BROMIGOS_UPDATE_GOLDEN=1 writes it)")
        for n, line in enumerate(text.splitlines(), 1):
            self.assertLessEqual(len(line), G.WIDTH + 30 if "https://" in line else G.WIDTH,
                                 f"golden/{name}:{n} is wider than 80 columns")


class ListAndShow(Base):
    def test_list(self):
        code, out, err = self.run_cli("list")
        self.assertEqual((code, err), (0, ""))
        self.golden("list.txt", out)
        self.assertNotIn("\x1b", out)              # someone else's title never reaches the terminal as escapes

    def test_list_json_is_versioned(self):
        code, out, _ = self.run_cli("list", "--company", "example-co", "--json")
        self.assertEqual(code, 0)
        d = json.loads(out)
        self.assertEqual((d["schema"], d["kind"], d["stale"]), (1, "ghosts.list", False))
        self.assertEqual([s["short_id"] for s in d["companies"][0]["sessions"]], ["GS-13", "GS-12", "GS-11"])

    def test_list_pages_with_all(self):
        code, out, _ = self.run_cli("--limit", "2")
        self.assertIn("example-co: 2 sessions (more: --all)", out)
        code, out, _ = self.run_cli("--limit", "2", "--all")
        self.assertIn("example-co: 3 sessions\n", out)

    def test_legacy_github_item(self):
        """Acceptance check 1: native ids, every run, the verdicts with coverage, the
        capabilities' own sentences, actions in GitHub, and only the events the store has."""
        code, out, err = self.run_cli("show", "example-co/widgets#34")
        self.assertEqual((code, err), (0, ""))
        self.golden("show-legacy.txt", out)
        for want in ("example-co/widgets#34", "example-co/widgets#35", "7000000001", "7000000002",
                     "changes requested, coverage 9 of 12", "approve, coverage 12 of 12",
                     f"{fake.RUNS}/7000000002", "Screen isn't recorded for fleet runs.",
                     "In GitHub: take the agent-ready label off to stop."):
            self.assertIn(want, out)
        self.assertRegex(out, r"Transcript: +No transcript was captured; open the run log\s+https://")
        self.assertNotIn("a type this client doesn't know", out)   # readers skip types they don't know

    def test_every_ref_form_finds_the_same_session(self):
        for ref in ("GS-12", "gs-12", "example-co/widgets#34", "example-co/widgets#35", "plane:WID-7",
                    "plane:wid-7", "lead:4f9c2a7e1b3d5f6a8c0e2b4d6f8a1c3e", fake.SES):
            code, out, _ = self.run_cli("show", ref, "--json")
            self.assertEqual(code, 0, ref)
            self.assertEqual(json.loads(out)["session"]["session_id"], fake.SES, ref)

    def test_show_json(self):
        code, out, _ = self.run_cli("show", "GS-12", "--json")
        d = json.loads(out)
        self.assertEqual((d["schema"], d["kind"], d["company"]), (1, "ghosts.show", "example-co"))
        self.assertEqual([e["seq"] for e in d["events"]], list(range(1, 12)))   # paged, 4 at a time
        self.assertEqual(d["session"]["capabilities"]["screen"]["state"], "unavailable")

    def test_ref_is_quoted(self):
        self.run_cli("show", "plane:WID-7")
        self.assertTrue(any("ref=plane%3AWID-7" in p for p, _ in self.store.requests))


class Refusals(Base):
    def test_bad_input_is_2(self):
        for argv in (("show", "widgets"), ("show",), ("show", "GS-1", "GS-2"), ("--limit", "0"), ("--nope",),
                     ("watch", "GS-12", "--after", "x"), ("frobnicate",), ("--company", "Example Co")):
            code, _, err = self.run_cli(*argv)
            self.assertEqual(code, 2, argv)
            self.assertTrue(err.startswith("bromigos ghosts: "), argv)

    def test_no_url_is_2_and_says_where(self):
        self.write_config("")
        code, _, err = self.run_cli("list")
        self.assertEqual(code, 2)
        self.assertIn("ghosts.toml", err)
        self.assertIn('url = "https://sessions.example.org"', err)

    def test_a_bad_url_is_2(self):
        self.write_config('url = "ftp://store.test"\n')
        self.assertEqual(self.run_cli("list")[0], 2)

    def test_signed_out_is_3(self):
        with mock.patch.object(G, "_default_token", lambda: None):
            code, _, err = self.run_cli("list")
        self.assertEqual(code, 3)
        self.assertIn("bromigos login", err)
        self.assertEqual(self.store.requests, [])  # nothing sent without a token

    def test_an_expired_sign_in_says_so_and_sends_nothing(self):
        """The refresh was refused for good (bromigos_account marked it): the words say the
        sign-in expired and how to sign in again, never a blank screen."""
        import bromigos_account
        with mock.patch.object(G, "_default_token", lambda: None), \
                mock.patch.object(bromigos_account, "status", lambda *a, **k: {"signed_in": False, "expired": True}):
            code, _, err = self.run_cli("list")
        self.assertEqual(code, 3)
        self.assertIn("sign-in expired", err)
        self.assertIn("bromigos login", err)
        self.assertEqual(self.store.requests, [])

    def test_a_401_passes_the_token_it_used_to_the_refresh(self):
        """So a program holding an old copy takes the newer token instead of rotating again."""
        self.store.accept = {"fresh-token"}
        seen = []
        with mock.patch.object(G, "_default_token", lambda: "old-copy"), \
                mock.patch.object(G, "_default_refresh", lambda used=None: seen.append(used) or "fresh-token"):
            code, _, _ = self.run_cli("list")
        self.assertEqual((code, seen), (0, ["old-copy"]))

    def test_refused_twice_is_3(self):
        self.store.accept = set()
        with mock.patch.object(G, "_default_refresh", lambda used=None: "still-wrong"):
            code, _, err = self.run_cli("list")
        self.assertEqual(code, 3)
        self.assertIn("refused your sign-in", err)

    def test_an_expired_token_is_refreshed_once(self):
        self.store.accept = {"fresh-token"}
        with mock.patch.object(G, "_default_refresh", lambda used=None: "fresh-token"):
            code, out, _ = self.run_cli("list")
        self.assertEqual(code, 0)
        self.assertIn("GS-12", out)

    def test_no_such_session_is_3(self):
        code, _, err = self.run_cli("show", "GS-999")
        self.assertEqual(code, 3)
        self.assertIn("no session GS-999 that you can see", err)

    def test_another_company_is_3(self):
        code, _, _ = self.run_cli("show", "GS-12", "--company", "other-co")
        self.assertEqual(code, 3)


class Unreachable(Base):
    """Acceptance check 8, the client's part: exit 4, with the cached answer and its age."""

    def test_list_shows_the_cache_with_its_age(self):
        self.assertEqual(self.run_cli("list")[0], 0)               # the store answers: kept
        self.store.down = True
        with mock.patch.object(G, "now", lambda: NOW + 2 * 3600 + 300):
            code, out, err = self.run_cli("list")
        self.assertEqual(code, 4)
        self.golden("list-stale.txt", out)
        self.assertIn("This is what it said 2 h 5 min ago.", out)

    def test_show_shows_the_cache(self):
        self.run_cli("show", "GS-12")
        self.store.down = True
        code, out, _ = self.run_cli("show", "GS-12")
        self.assertEqual(code, 4)
        self.assertTrue(" ".join(out.split()).startswith(
            "STALE: The session store at store.test isn't answering (error 503"), out)
        self.assertIn("approve, coverage 12 of 12", out)
        code, out, _ = self.run_cli("show", "GS-12", "--json")
        d = json.loads(out)
        self.assertEqual((code, d["stale"], d["cached_age_s"]), (4, True, 0))

    def test_nothing_cached_is_4(self):
        self.store.down = True
        code, out, err = self.run_cli("list")
        self.assertEqual((code, out), (4, ""))
        self.assertIn("didn't answer: error 503, it asks to try again in 30 s", err)
        self.assertIn("Nothing from it is kept on this computer yet.", err)

    def test_no_server_at_all_is_4(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.srv, self.store, _ = fake.serve()             # (for tearDown)
        code, _, err = self.run_cli("list")
        self.assertEqual(code, 4)
        self.assertIn("didn't answer", err)


class Watch(Base):
    """Acceptance check 6, the client's part: a drop resumes after the last seq shown, a gap is
    read from the store before going on, and no seq shows twice or goes missing."""

    def script(self):
        live = self.store.events[fake.SES2]

        def first(h, st):                      # 13 and 14, a heartbeat, then the connection drops
            st.visible[fake.SES2] = 14
            h.sse(live[12])
            h.heartbeat()
            h.sse(live[13])

        def second(h, st):                     # 14 again (a replay), then 17: 15 and 16 were missed
            st.visible[fake.SES2] = 17
            h.sse(live[13])
            h.sse(live[16])

        def third(h, st):                      # 18, and the session closes
            st.visible[fake.SES2] = 18
            st.sessions[fake.SES2]["session"]["closed_at"] = "2026-11-28T11:59:00Z"
            h.sse(live[17])

        self.store.script = {1: first, 2: second, 3: third}

    def test_resume_gap_and_no_duplicates(self):
        self.script()
        code, out, err = self.run_cli("watch", "GS-13", "--after", "8")
        self.assertEqual(code, 0, err)
        self.golden("watch.txt", out)
        self.golden("watch-notes.txt", err)
        seqs = [int(line.split()[0]) for line in out.splitlines() if line[:5].strip().isdigit()]
        self.assertEqual(seqs, list(range(9, 19)))
        streams = [(p, h) for p, h in self.store.requests if p.split("?")[0].endswith("/stream")]
        self.assertEqual([h.get("last-event-id") for _, h in streams], ["12", "14", "17"])
        self.assertTrue(streams[1][0].endswith("?after=14"))

    def test_json_lines(self):
        self.script()
        code, out, _ = self.run_cli("watch", "GS-13", "--after", "10", "--json")
        self.assertEqual(code, 0)
        lines = [json.loads(x) for x in out.splitlines()]
        self.assertEqual({(x["schema"], x["kind"]) for x in lines}, {(1, "ghosts.event")})
        self.assertEqual([x["event"]["seq"] for x in lines], list(range(11, 19)))

    def test_starts_with_the_last_ten(self):
        self.script()
        code, out, _ = self.run_cli("watch", "GS-13")
        self.assertIn("after event 2.", out)
        self.assertEqual([int(x.split()[0]) for x in out.splitlines() if x[:5].strip().isdigit()][:2], [3, 4])

    def test_a_store_that_goes_away_mid_watch_is_retried_then_4(self):
        def first(h, st):
            st.down = True                     # everything after this answers 503
            h.sse(st.events[fake.SES2][12])
        self.store.script = {1: first}
        code, out, err = self.run_cli("watch", "GS-13", "--after", "10")
        self.assertEqual(code, 4)
        self.assertIn("stopped answering", err)
        self.assertIn("The last event shown was 13.", err)
        self.assertEqual(err.count("trying again after 13"), G.RECONNECTS)

    def test_down_from_the_start_shows_the_cache(self):
        self.run_cli("show", "GS-13")
        self.store.down = True
        code, out, err = self.run_cli("watch", "GS-13")
        self.assertEqual(code, 4, err)
        self.assertTrue(out.startswith("STALE: "), out + err)


class Local(Base):
    """Acceptance checks 2 and 3: the BRODEC jobs and Claude Code sessions on this computer,
    read here and never sent to the store."""

    UUID_A = "6f1c2d3e-4a5b-4c6d-8e7f-0a1b2c3d4e5f"
    UUID_B = "0b9a8c7d-6e5f-4a3b-9c2d-1e0f9a8b7c6d"

    def setUp(self):
        super().setUp()
        self.sock = os.path.join(self.env["XDG_RUNTIME_DIR"], "brodec", "brodecd.sock")
        claude = pathlib.Path(self.env["CLAUDE_CONFIG_DIR"])
        proj = claude / "projects" / "-home-user-src-widgets"
        proj.mkdir(parents=True)
        lines = [{"type": "user", "cwd": os.path.join(self.env["HOME"], "src", "widgets"),
                  "message": {"role": "user", "content": "SECRET PROMPT TEXT"}},
                 {"type": "ai-title", "aiTitle": "Theme previews", "sessionId": self.UUID_A},
                 {"type": "assistant", "message": {"content": [{"type": "text", "text": "SECRET REPLY"}]}},
                 {"type": "ai-title", "aiTitle": "Theme switcher previews on wide screens", "sessionId": self.UUID_A}]
        a = proj / f"{self.UUID_A}.jsonl"
        a.write_text("\n".join(json.dumps(x, separators=(",", ":")) for x in lines) + "\n")
        os.utime(a, (NOW - 60, NOW - 60))
        b = proj / f"{self.UUID_B}.jsonl"
        b.write_text(json.dumps({"type": "user", "cwd": "/srv/other", "message": {"content": "SECRET"}}) + "\n")
        os.utime(b, (NOW - 3 * 86400, NOW - 3 * 86400))
        (claude / ".credentials.json").write_text('{"token": "never read"}')
        (proj / "not-a-session.jsonl").write_text("{}\n")

    def brodecd(self, answer):
        d = fake.Brodecd(self.sock, answer)
        self.addCleanup(d.close)
        return d

    def test_jobs_and_sessions(self):
        d = self.brodecd(lambda req: {"ok": True, "result": fake.machines(int(NOW * 1000))})
        code, out, err = self.run_cli("local")
        self.assertEqual((code, err), (0, ""))
        self.golden("local.txt", out)
        self.assertEqual(d.seen, [{"v": 1, "id": "ghosts", "cmd": "machines"}])
        self.assertIn(fake.JOB_RUNNING, out)
        self.assertIn("workbench", out)
        self.assertIn("Diff, Stop, Terminal: In BRODEC.", out)
        self.assertIn(self.UUID_A, out)
        self.assertIn("Transcript: Available on this computer.", out)
        self.assertIn("Screen: Unavailable", out)
        self.assertIn("Message: Not enabled.", out)
        for private in ("SECRET", "private words", "never read"):
            self.assertNotIn(private, out)
        self.assertEqual(self.store.requests, [])  # nothing went to the store

    def test_json(self):
        self.brodecd(lambda req: {"ok": True, "result": fake.machines(int(NOW * 1000))})
        code, out, _ = self.run_cli("local", "--json")
        d = json.loads(out)
        self.assertEqual((d["schema"], d["kind"], d["uploaded"]), (1, "ghosts.local", False))
        self.assertEqual([j["job_id"] for j in d["brodec"]["jobs"]], [fake.JOB_RUNNING, fake.JOB_DONE])
        self.assertEqual(d["claude"]["sessions"][0]["capabilities"]["transcript"]["state"], "available")
        self.assertEqual(d["claude"]["sessions"][0]["capabilities"]["screen"]["state"], "unavailable")
        self.assertEqual(d["claude"]["sessions"][0]["capabilities"]["message"]["state"], "not_enabled")
        self.assertNotIn("SECRET", out)
        self.assertNotIn("items", d["brodec"]["jobs"][0])

    def test_brodecd_not_running(self):
        code, out, _ = self.run_cli("local")
        self.assertEqual(code, 0)
        self.assertIn("BRODEC machine jobs\n  BRODEC isn't running on this computer.\n", out)
        self.assertIn(self.UUID_A, out)

    def test_a_stale_socket(self):
        os.makedirs(os.path.dirname(self.sock))
        import socket
        s = socket.socket(socket.AF_UNIX)
        s.bind(self.sock)
        s.close()                                  # the file is there; nobody listens
        code, out, _ = self.run_cli("local")
        self.assertEqual(code, 0)
        self.assertIn("BRODEC isn't running on this computer.", out)

    def test_brodec_signed_out(self):
        self.brodecd(lambda req: {"ok": False, "error": {"code": "not_logged_in", "message": "not logged in"}})
        code, out, _ = self.run_cli("local")
        self.assertIn("BRODEC isn't signed in on this computer.", out)

    def test_no_runtime_dir(self):
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": ""}):
            code, out, _ = self.run_cli("local")
        self.assertEqual(code, 0)
        self.assertIn("BRODEC isn't running", out)

    def test_show_a_brodec_job_the_store_does_not_have(self):
        self.brodecd(lambda req: {"ok": True, "result": fake.machines(int(NOW * 1000))})
        code, out, err = self.run_cli("show", f"brodec:{fake.JOB_DONE}")
        self.assertEqual((code, err), (0, ""))
        self.golden("show-brodec.txt", out)
        resolves = [p for p, _ in self.store.requests if "/resolve" in p]
        self.assertEqual(len(resolves), 1)         # asked the store first; it has no row

    def test_show_a_brodec_job_signed_out(self):
        self.brodecd(lambda req: {"ok": True, "result": fake.machines(int(NOW * 1000))})
        with mock.patch.object(G, "_default_token", lambda: None):
            code, out, _ = self.run_cli("show", f"brodec:{fake.JOB_RUNNING}")
        self.assertEqual(code, 0)
        self.assertIn("On workbench · running", out)
        code, _, err = self.run_cli("show", "brodec:0000aaaa-bbbb")
        self.assertEqual(code, 3)
        self.assertIn("no such job on your machines", err)

    def test_only_transcripts_are_readable(self):
        root = G.claude_root()
        self.assertFalse(G._readable(root, os.path.join(root, ".credentials.json")))
        self.assertFalse(G._readable(root, os.path.join(root, "projects", "-home-user-src-widgets",
                                                        "not-a-session.jsonl")))
        self.assertTrue(G._readable(root, os.path.join(root, "projects", "-home-user-src-widgets",
                                                       f"{self.UUID_A}.jsonl")))
        os.symlink(os.path.join(root, ".credentials.json"),
                   os.path.join(root, "projects", "-home-user-src-widgets", "11111111-2222-4333-8444-555555555555.jsonl"))
        sessions, total = G.claude_sessions(root, 10, NOW)
        self.assertEqual(total, 2)


class Text(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(G.clean("a\x1b[31mred\x1b[0m\nb‮ c"), "ared b c")
        self.assertEqual(G.clean("x" * 30, 10), "xxxxxxxxx…")

    def test_parse_ref(self):
        self.assertEqual(G.parse_ref("gs-007"), ("gs", "GS-7"))
        self.assertEqual(G.parse_ref("plane:wid-7"), ("plane", "plane:WID-7"))
        with self.assertRaises(G.Bad):
            G.parse_ref("brodec:NOT-A-JOB")

    def test_title_is_found_far_from_the_end(self):
        with tempfile.NamedTemporaryFile("w+b") as f:
            f.write(b'{"type":"ai-title","aiTitle":"early"}\n' + (b'{"type":"user","x":"' + b"y" * 4000 + b'"}\n') * 600)
            f.flush()
            self.assertEqual(G._last_record(f, os.path.getsize(f.name), b'{"type":"ai-title"')["aiTitle"], "early")

    def test_the_command_runs(self):
        r = subprocess.run([sys.executable, str(REPO / "bin" / "bromigos-ghosts"), "--help"], capture_output=True,
                           text=True)
        self.assertEqual(r.returncode, 0)
        self.assertIn("bromigos ghosts watch REF", r.stdout)


if __name__ == "__main__":
    unittest.main()
