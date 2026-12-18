"""Every company at once on the board (docs/shift.md, "The Command Center on the Lab board"):
GET /api/overview, what the real follower (bromigos_labjobs.Follower) writes from the [[shift]]
tables' session stores. The store is the two-company fixture (homelab/tests/fixtures/shift/
overview.json) standing in for its service port. The API never reads the store itself: no
network, and nothing on the board answers, gives feedback or sends direction."""
import json
import os
import re
import sys
import unittest
from datetime import datetime, timezone
from unittest import mock

from common import REPO, mock_env

sys.path.insert(0, str(REPO / "tests" / "activity"))

from test_api import Base  # noqa: E402

import bromigos_activity as A  # noqa: E402
import bromigos_labjobs as L  # noqa: E402
from bromigos_homelab import overview as O  # noqa: E402
from bromigos_homelab import shift as S  # noqa: E402

REAL_STORE_SOURCE = S.StoreSource       # the setUp patches it to the fixture source
FIXTURE = json.loads((REPO / "homelab/tests/fixtures/shift/overview.json").read_text())
NOW = int(datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc).timestamp() * 1000)
# what the service port never sends and the board never shows, wherever it hides
NEVER = ("eligible_me", "seen_seq", "feedback", "comment", "detail", "token")


def keys(doc):
    if isinstance(doc, dict):
        for k, v in doc.items():
            yield k
            yield from keys(v)
    elif isinstance(doc, list):
        for v in doc:
            yield from keys(v)


class Overview(Base):
    def setUp(self):
        super().setUp()
        clock = mock_env({"BROMIGOS_ACTIVITY_NOW_MS": str(NOW), "BROMIGOS_BOARD_NOW_MS": str(NOW)})
        clock.start()
        self.addCleanup(clock.stop)
        folder = self.root / "srv/store"
        folder.mkdir(parents=True)
        self.store = folder / "overview.json"
        self.store.write_text(json.dumps(FIXTURE))
        self.token = folder / "token"
        self.token.write_text("a-token\n")
        self.config = self.root / "etc/bromigos/labjobs.toml"
        self.config.write_text(f'[[shift]]\nurl = "https://store.example.com"\ncompany = "example-co"\ntoken_file = "{self.token}"\n\n'
                               f'[[shift]]\nurl = "https://store.example.com"\ncompany = "example-labs"\ntoken_file = "{self.token}"\n')
        self.reads = []

        def source(url, token):
            self.reads.append((url, token))
            return O.FixtureSource(str(self.store))
        for target, fake in ((O, "source"), (S, "StoreSource")):
            patch = mock.patch.object(target, fake, source if target is O else (lambda url, token=None, opener=None: S.FixtureSource(
                str(REPO / "homelab/tests/fixtures/shift/example-co.json"))))
            patch.start()
            self.addCleanup(patch.stop)

    def follow(self):
        L.Follower(L.Where(A.Env(), system=True), websocket=False, log=lambda w: None).pass_once()

    def overview(self):
        r = self.c.get("/api/overview")
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_signed_out(self):
        self.follow()
        r = self.c.get("/api/overview")
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (401, "signed-out"))

    def test_every_company_at_once(self):
        self.follow()
        self.sign_in()
        doc = self.overview()
        # one store, read once for both of its companies, with the board's reader token as it is
        self.assertEqual(self.reads, [("https://store.example.com", "a-token")])
        self.assertTrue(doc["available"] and doc["configured"] and doc["following"])
        self.assertEqual(doc["errors"], {})
        self.assertEqual(doc["read_at"], NOW)
        self.assertEqual([(c["slug"], c["color"]) for c in doc["companies"]], [("example-co", 0), ("example-labs", 1)])
        # Needs you: by urgency, then the soonest due; each with its company
        self.assertEqual([n["urgency"] for n in doc["needs_you"]], sorted((n["urgency"] for n in doc["needs_you"]), reverse=True))
        self.assertEqual(doc["needs_you"][0]["kind"], "request")
        self.assertEqual({n["company"] for n in doc["needs_you"]}, {"example-co", "example-labs"})
        draft = next(n for n in doc["needs_you"] if n["kind"] == "schedule_draft")
        self.assertEqual((draft["schedule"]["when"], draft["schedule"]["model_tier"], draft["schedule"]["may_file"]), ("mon 09:00", "subscription", 0))
        self.assertEqual(draft["request"]["options"], ["Add it", "Not now"])
        # Going on now, Coming up, Done; the calendar's week; the catalog; the crew
        self.assertEqual(len(doc["now"]), 3)
        self.assertEqual(doc["upcoming"], sorted(doc["upcoming"], key=lambda i: i["at"]))
        self.assertTrue(all(i["at"] >= "2026-11-30T18:00:00Z" for i in doc["upcoming"]))
        self.assertEqual(doc["done"], sorted(doc["done"], key=lambda i: i["at"], reverse=True))   # newest first
        self.assertEqual({d["kind"] for d in doc["done"]}, {"merged", "digest", "finding"})
        self.assertEqual({i["kind"] for i in doc["calendar"]}, {"run", "ran", "deadline", "due", "cycle_end"})
        # the company's tracker: a ticket's due date and a cycle's end, all day; a proposal in
        # intake under Needs you; each ghost's plate
        due = next(i for i in doc["calendar"] if i["kind"] == "due")
        self.assertEqual((due["ref"], due["all_day"], due["date"], due["state"]), ("EX-12", True, "2026-12-02", "due"))
        cycle = next(i for i in doc["calendar"] if i["kind"] == "cycle_end")
        self.assertEqual((cycle["done"], cycle["total"]), (5, 12))
        intake = next(n for n in doc["needs_you"] if n["kind"] == "intake")
        self.assertEqual((intake["ref"], intake["ghost"], intake["urgency"]), ("EX-40", "tester", 0))
        fold = next(i for i in doc["calendar"] if i["kind"] == "due" and i["folded"] and i["count"] > 1)
        self.assertEqual((fold["count"], fold["refs"][:2], fold["title"]), (23, ["EX-20", "EX-21"], "23 tickets due"))
        # a member's own ticket (the store's `for`): this browser is not signed in with that account,
        # so it goes back into its day's fold, and whose it is never shows
        back = next(i for i in doc["calendar"] if i["kind"] == "due" and i["folded"] and "EX-13" in i["refs"])
        self.assertEqual((back["count"], back["yours"]), (1, False))
        self.assertNotIn("EX-13", [i.get("ref") for i in doc["calendar"] if not i["folded"]])
        self.assertEqual([(p["company"], p["open"]) for p in doc["any_ghost"]], [("example-co", 15)])
        # how old each project's ticket list is, in the store's words
        self.assertEqual(doc["ticket_lists"], [{"company": "example-co", "project": "EX", "synced_at": "2026-11-30T17:56:00Z", "age": "4 minutes", "stale": False}])
        plate = next(g for g in doc["crew"] if g["company"] == "example-co" and g["ghost"] == "tester")["plate"]
        self.assertEqual((plate["open"], plate["started"], plate["due_soon"], [i["ref"] for i in plate["items"]]), (2, 1, 1, ["EX-12", "EX-14"]))
        hourly = [i for i in doc["calendar"] if i["every"]]
        self.assertTrue(hourly and all(i["count"] for i in hourly))      # an hourly job folded to a line a day
        self.assertEqual(len(doc["schedules"]), 15)
        self.assertEqual({g["ghost"] for g in doc["crew"] if g["company"] == "example-labs"} >= {"analyst", "writer"}, True)
        for k in NEVER:
            self.assertNotIn(k, set(keys(doc)), k)

    def test_projects_health_from_the_project_keeper(self):
        """The Projects strip: each company's active and maintained projects once, the newest
        check winning, numbers and states only; the projects view from the [[shift]] table."""
        self.config.write_text(self.config.read_text().replace(
            'company = "example-co"\n', 'company = "example-co"\nprojects_url = "https://tracker.example.com/example-co/projects/views/projects"\n', 1))
        self.follow()
        self.sign_in()
        doc = self.overview()
        rows = {(p["company"], p["project"]): p for p in doc["projects"]}
        self.assertEqual(sorted(rows), [("example-co", "cli-tool"), ("example-co", "docs-site"), ("example-co", "formula-tap"), ("example-co", "web-app")])
        web = rows[("example-co", "web-app")]
        self.assertEqual((web["overall"], web["ci"], web["open_bugs"], web["untriaged_bugs"], web["days_since_release"], web["docs_gaps"]),
                         ("attention", "green", 2, 1, 41, 1))
        self.assertEqual(web["checked_at"], "2026-11-30T13:42:00Z")          # the newer of its two records
        self.assertEqual(web["checks"]["release_cadence"], "attention")
        self.assertEqual(web["url"], "https://tracker.example.com/example-co/projects/views/projects")
        self.assertEqual(rows[("example-co", "docs-site")]["days_since_release"], None)
        self.assertNotIn("title", set(keys(doc["projects"])))
        self.assertEqual(set(web), {"company", "project", "status", "overall", "ci", "open_bugs", "untriaged_bugs", "days_since_release",
                                    "unreleased_commits", "docs_gaps", "checked_at", "checks", "url"})

    def test_a_project_without_a_view_has_no_link(self):
        self.follow()
        self.sign_in()
        self.assertEqual({p["url"] for p in self.overview()["projects"]}, {""})

    def test_an_older_store_is_absent_and_the_rooms_stay(self):
        self.store.write_text(json.dumps({}))                     # 404 on every route
        self.follow()
        self.sign_in()
        doc = self.overview()
        self.assertEqual((doc["configured"], doc["available"], doc["companies"], doc["errors"]), (True, False, [], {}))
        self.assertTrue(self.c.get("/api/shift").json()["companies"])   # the rooms are still read

    def test_a_store_that_doesnt_answer_keeps_its_last_answers(self):
        self.follow()
        os.environ["BROMIGOS_ACTIVITY_NOW_MS"] = str(NOW + L.SHIFT_POLL_MS + 1)
        with mock.patch.object(L, "overview_read", lambda O, src, now: ("down", "Can't reach the session store (refused).")):
            self.follow()
        self.sign_in()
        doc = self.overview()
        self.assertTrue(doc["available"])
        self.assertEqual(len(doc["companies"]), 2)
        (words,) = doc["errors"].values()
        self.assertIn("refused", words)
        self.assertIn("last it gave", words)
        # since when, and how old what is shown is
        at = NOW + L.SHIFT_POLL_MS + 1
        for h in doc["health"]:
            self.assertEqual((h["state"], h["failing"], h["down_since"], h["last_ok_at"], h["checked_at"]), ("down", True, at, NOW, at))
        self.assertEqual({h["down_since"] for h in self.c.get("/api/health").json()["stores"]}, {at})
        self.assertIn("bromigos_board_last_look_seconds ", self.c.get("/api/metrics").text)

    def test_the_real_store_source_reads_the_calendar(self):
        """The follower reads the store with shift.StoreSource, not the fixture: the calendar's
        window goes as the store's UTC times. (The board in the lab read nothing: a TypeError
        from a datetime where seconds were expected, which the fixture source never saw.)"""
        asked = []

        def across(path, companies, **params):
            asked.append((path, params))
            if path.rsplit("/", 1)[-1] not in FIXTURE:            # a route the fixture's store is from before
                raise S.NoCommandCenter()
            return FIXTURE[path.rsplit("/", 1)[-1]]
        src = REAL_STORE_SOURCE("http://store.example.com:8094", token="a-token")
        with mock.patch.object(src, "_across", across):
            got = O.read(src, ["example-co", "example-labs"], datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc))
        self.assertIsNotNone(got["calendar"])
        cal = next(p for path, p in asked if path.endswith("/calendar"))
        self.assertEqual((cal["from"], cal["to"]), ("2026-11-23T18:00:00Z", "2026-12-08T18:00:00Z"))

    def test_health_says_whether_each_company_was_read(self):
        """The board says, without a sign-in and without any words a store said, whether it reads
        each company's store, so a board that never read one cannot hide (/api/health,
        /api/metrics for the lab's scraper and the shift doctor)."""
        self.follow()
        r = self.c.get("/api/health")
        self.assertEqual(r.status_code, 200)
        rows = {x["company"]: x for x in r.json()["stores"]}
        self.assertEqual(set(rows), {"example-co", "example-labs"})
        self.assertEqual((rows["example-co"]["state"], rows["example-co"]["ever_read"], rows["example-co"]["last_ok_at"]), ("ok", True, NOW))
        self.assertNotIn("words", rows["example-co"])
        text = self.c.get("/api/metrics").text
        self.assertIn('bromigos_board_store_read_ok{company="example-co"} 1', text)
        self.assertIn('bromigos_board_store_down{company="example-co"} 0', text)
        self.assertIn(f'bromigos_board_store_last_read_seconds{{company="example-labs"}} {NOW // 1000}', text)
        # the page says it too, signed in, with the reason
        self.sign_in()
        self.assertEqual({h["company"]: h["state"] for h in self.overview()["health"]}, {"example-co": "ok", "example-labs": "ok"})
        # whose a ticket is (the store's `for`, members' subs) never reaches the browser
        self.assertNotIn('"for"', json.dumps(self.overview()))

    def test_a_board_nobody_looked_at_is_not_down(self):
        rows = {x["company"]: x for x in self.c.get("/api/health").json()["stores"]}
        self.assertTrue(all(not x["failing"] for x in rows.values()), rows)
        self.assertNotIn(" 1", "\n".join(line for line in self.c.get("/api/metrics").text.splitlines() if line.startswith("bromigos_board_store_down")))

    def test_a_store_never_read_says_never(self):
        with mock.patch.object(L, "overview_read", lambda O, src, now: ("down", "the token file can't be read")):
            self.follow()
        rows = {x["company"]: x for x in self.c.get("/api/health").json()["stores"]}
        self.assertEqual({k: (v["state"], v["ever_read"], v["last_ok_at"]) for k, v in rows.items()},
                         {"example-co": ("never", False, None), "example-labs": ("never", False, None)})
        text = self.c.get("/api/metrics").text
        self.assertIn('bromigos_board_store_ever_read{company="example-co"} 0', text)
        # tried and failed, not "nobody looked yet": what the lab's alert fires on
        self.assertIn('bromigos_board_store_down{company="example-co"} 1', text)
        self.assertTrue(all(x["failing"] for x in rows.values()))
        self.assertNotIn("bromigos_board_store_last_read_seconds{", text)
        self.sign_in()
        doc = self.overview()
        self.assertFalse(doc["available"])
        self.assertEqual({h["company"]: (h["state"], h["words"]) for h in doc["health"]},
                         {"example-co": ("never", "the token file can't be read"), "example-labs": ("never", "the token file can't be read")})

    def test_no_store_set_up(self):
        self.config.write_text('[[comfyui]]\nname = "studio"\nurl = "http://127.0.0.1:8188"\n')
        self.follow()
        self.sign_in()
        doc = self.overview()
        self.assertEqual((doc["configured"], doc["available"], doc["companies"]), (False, False, []))
        self.assertEqual(self.reads, [])

    def test_the_pages_contract_is_current(self):
        """board/web/tests/contract/overview.json, the page's fixtures' source, is what this code makes."""
        import subprocess
        r = subprocess.run([sys.executable, str(REPO / "board/web/scripts/make-overview-contract.py"), "--check"],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)


class MergeLine(unittest.TestCase):
    def test_clean_line(self):
        route = "/c/example-co/s/ses_" + "a" * 26
        url = "https://github.com/example-co/app/actions/runs/1"
        entry = {"number": 12, "doing": "testing", "title": "Fix\0 exports", "verdict": "pending",
                 "pr_url": "https://github.com.example.org/pull/12", "checks_url": "https://example.org/checks",
                 "work": {"ghost": {"id": "builder"}, "open": route}, "queue_commit": "076eba3a",
                 "runs": [{"name": "Unit\0 tests", "status": "completed", "waited_s": 60, "ran_s": 120, "url": url},
                          {"name": "Lint", "url": "https://example.org/run"}]}
        event = {"number": 11, "what": "dequeued", "work": {"open": route.replace("example-co", "night-block")},
                 "why": "checks failed on 076eba3a (main): Unit tests=FAILURE; #123 behind it fails too — " + url}
        line = O.clean_line({"company": "example-co", "state": "ok", "repos": [
            {"repo": "example-co/app", "build": 3, "entries": [entry, {"doing": "testing"}], "events": [event]}]})
        repo, = line["repos"]
        self.assertEqual((line["state"], repo["company"], repo["build"]), ("ok", "example-co", 3))
        pull, = repo["entries"]
        self.assertEqual((pull["title"], pull["ghost"], pull["open"]), ("Fix exports", "builder", route))
        self.assertNotIn("queue_commit", pull)
        self.assertIsNone(pull["pr_url"])
        self.assertIsNone(pull["checks_url"])
        done, lint = pull["runs"]
        self.assertEqual((done["name"], done["waited_s"], done["ran_s"], done["url"]), ("Unit tests", 60, 120, url))
        self.assertIsNone(lint["url"])
        taken, = repo["events"]
        self.assertIsNone(taken["open"])
        self.assertEqual(taken["why"], "checks failed on (main): Unit tests failed; behind it fails too")
        self.assertEqual(O.clean_line({"state": "unavailable", "repos": [repo]}), O.empty_line())

    def test_merge_keeps_each_company_first_store_only(self):
        def store(company, repo):
            command = {"companies": [{"slug": company, "name": company, "color": None}]}
            line = O.clean_line({"state": "ok", "company": company, "repos": [{"repo": repo}]})
            return {"got": {"command": command, "line": line}}

        merged = O.merge([store("example-co", "example-co/app"), store("night-block", "night-block/site"),
                          store("example-co", "example-co/other")])
        self.assertEqual([r["repo"] for r in merged["merge_line"]["repos"]], ["example-co/app", "night-block/site"])


class Hostile(unittest.TestCase):
    """What a store sends is other people's words: rebuilt from a fixed list of fields."""

    def test_only_known_fields_and_clean_text(self):
        doc = json.loads(json.dumps(FIXTURE["command"]))
        n = doc["needs_you"][0]
        n["title"] = "\x1b[31mred\x1b]52;c;cGF3bmVk\x07 <b>Approve</b>‮ here"
        n["request"]["detail"] = "the request's detail"
        n["request"]["eligible_me"] = True
        n["comment"] = "owner words"
        n["open"] = "javascript:alert(1)"
        n["ghost"] = {"id": "Not A Roster Id"}
        doc["done"][0]["url"] = "javascript:alert(1)"
        doc["done"][0]["feedback"] = {"rating": "up"}
        doc["now"].append({"company": "someone-else", "title": "a company the store didn't list"})
        doc["companies"][0]["color"] = 99
        doc["extra"] = {"anything": 1}
        # the store's card and purpose line (agents #280): text only, a pick only among the choices,
        # choices only of the kinds the board knows, purpose words only short and plain
        n["card"] = {"what": "Use `rm -rf`\x1b[2J now", "why_you": "Yours.", "checked": {"x": 1},
                     "pick": {"choice": "nowhere", "label": "Approve", "why": "x"},
                     "choices": [{"id": "house", "label": "House track", "kind": "choose"}, {"id": "skip", "label": "Not now", "kind": "decline"}]}
        doc["needs_you"][3]["card"] = {"what": "Stopped.", "why_you": "Yours.", "pick": {"choice": "sh", "label": "Run it", "why": "x"},
                                       "choices": [{"id": "sh", "label": "Run it", "kind": "shell"},
                                                   {"id": "handoff", "label": "Hand over", "kind": "handoff"}]}
        doc["needs_you"][3]["purpose"] = {"goal": "Fix GS-199 in core/src/a.rs now", "state": "A fix is being written.", "stage": 60}
        out = O.clean_command(doc)
        first = next(x for x in out["needs_you"] if x["urgency"] == 3)
        self.assertEqual((first["card"]["what"], first["card"]["checked"], first["card"]["pick"]), ("Use rm -rf now", "", None))
        self.assertEqual([c["id"] for c in first["card"]["choices"]], ["option-0", "option-2"])
        stuck = next(x for x in out["needs_you"] if x["kind"] == "stuck")
        self.assertEqual(([c["kind"] for c in stuck["card"]["choices"]], stuck["card"]["pick"]), (["handoff"], None))
        self.assertEqual(stuck["purpose"], {"goal": "", "state": "A fix is being written.", "stage": None, "stage_words": "", "by": "facts"})
        self.assertNotRegex(first["title"], r"[\x00-\x1f‮]")
        self.assertIn("<b>Approve</b>", first["title"])            # text, drawn as text by the page
        self.assertIsNone(first["open"])
        self.assertIsNone(first["ghost"])
        self.assertNotIn("detail", first["request"])
        self.assertEqual(out["done"][0]["url"], "")
        self.assertNotIn("someone-else", {x["company"] for x in out["now"]})
        self.assertIsNone(out["companies"][0]["color"])
        for k in NEVER + ("extra",):
            self.assertNotIn(k, set(keys(out)), k)
        # a company without a colour gets the next free one when stores are put together
        self.assertEqual(O.merge([{"got": {"command": out}}])["companies"][0]["color"], 0)

    def test_a_reserved_request_says_so_whatever_its_flag(self):
        r = O._request({"short_id": "Q-9", "category": "money", "reserved": False, "question": "Pay?", "options": []})
        self.assertTrue(r["reserved"])


class NeverWrites(unittest.TestCase):
    def test_no_write_path_to_the_store(self):
        api = (REPO / "board/lib/bromigos_board/api.py").read_text()
        routes = [ln.strip() for ln in api.splitlines() if "Route(" in ln and "overview" in ln]
        self.assertEqual(routes, ['Route("/api/overview", get_overview, methods=["GET"]),'])
        mod = (REPO / "homelab/lib/bromigos_homelab/overview.py").read_text()
        labjobs = (REPO / "lib/bromigos_labjobs.py").read_text()
        follower = labjobs[labjobs.index("def overview_read("):labjobs.index("def read_overview(")]
        for text in (mod, follower):
            self.assertIsNone(re.search(r"(?i)method=[\"'](POST|PUT|DELETE)|/feedback|/direction|/answer|/seen", text))
        for call in ("src.command(", "src.calendar(", "src.crew(", '_across("/v1/svc/schedules"'):
            self.assertIn(call, mod)
        self.assertNotRegex(mod, r"\._post\(|feedback\(|direct\(")


if __name__ == "__main__":
    unittest.main()
