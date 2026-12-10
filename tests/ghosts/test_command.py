"""`bromigos ghosts` with no command: the Command Center across every company, and the
calendar, the crew, feedback and direction, against the stand-in store (fake_command.py), with
golden texts in golden/.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_command.py
"""
import json
import time
import unittest

import bromigos_ghostwords as W  # noqa: E402
from test_ghosts import Base, G, NOW  # noqa: F401


class CommandCenter(Base):
    def test_no_command_is_the_command_center(self):
        code, out, err = self.run_cli()
        self.assertEqual((code, err), (0, ""))
        self.golden("command.txt", out)
        for section in ("Needs you (4)", "Going on now (2)", "Coming up today", "This week", "Done since you last looked (3)",
                        "Tell VECTOR"):
            self.assertIn(section, out)
        self.assertIn("[Other Co]", out)                     # every company, each line with its chip
        self.assertIn("Not reporting: Other Co", out)        # a company whose tick went quiet says so

    def test_the_week_strip_dates_each_day(self):
        _, out, _ = self.run_cli()
        lines = out.splitlines()
        strip = lines[next(n for n, ln in enumerate(lines) if "This week" in ln) + 1]
        self.assertIn("Sat 28*", strip)                       # today, marked
        for day in ("Sun 29", "Mon 30", "Tue 1", "Fri 4"):
            self.assertIn(day, strip)

    def test_it_asks_for_every_company(self):
        self.run_cli()
        paths = [p for p, _ in self.store.requests if p.startswith("/v1/command")]
        self.assertEqual(len(paths), 1)
        self.assertNotIn("companies=", paths[0])

    def test_the_config_company_does_not_gate_it(self):
        self.write_config(f'url = "{self.url}"\ncompany = "example-co"\n')
        _, out, _ = self.run_cli()
        self.assertIn("[Other Co]", out)

    def test_company_narrows(self):
        code, out, _ = self.run_cli("--company", "other-co")
        self.assertEqual(code, 0)
        self.assertNotIn("[Example Co]", out)
        self.assertIn("Command Center · Other Co", out)
        self.assertTrue(any("companies=other-co" in p for p, _ in self.store.requests))

    def test_a_request_says_how_to_answer_it(self):
        _, out, _ = self.run_cli()
        self.assertIn("bromigos ghosts answer Q-41 --choice house --company example-co", out)

    def test_a_drafted_job_shows_its_preview(self):
        _, out, _ = self.run_cli()
        self.assertIn("mon 09:00 Los Angeles · reads the tracker · digest only · Plan tokens", out)

    def test_json(self):
        code, out, _ = self.run_cli("--json")
        doc = json.loads(out)
        self.assertEqual((code, doc["schema"], doc["kind"]), (0, 1, "ghosts.command"))
        self.assertEqual([c["slug"] for c in doc["companies"]], ["example-co", "other-co"])
        self.assertEqual(len(doc["needs_you"]), 4)

    def test_an_older_store_falls_back_to_the_list(self):
        self.store.command.enabled = False
        code, out, err = self.run_cli()
        self.assertEqual(code, 0)
        self.assertIn("no Command Center yet", err)
        self.assertIn("GS-13", out)                         # the per-company session list

    def test_list_still_lists(self):
        code, out, _ = self.run_cli("list")
        self.assertEqual(code, 0)
        self.assertIn("example-co: 3 sessions", out)

    def test_the_lists_own_options_still_list(self):
        code, out, _ = self.run_cli("--limit", "2")
        self.assertEqual(code, 0)
        self.assertIn("example-co: 2 sessions", out)


class Calendar(Base):
    def test_week(self):
        code, out, _ = self.run_cli("calendar")
        self.assertEqual(code, 0)
        self.golden("calendar-week.txt", out)
        frm = next(p for p, _ in self.store.requests if p.startswith("/v1/calendar"))
        self.assertIn("from=2026-11-28T00%3A00%3A00Z", frm)
        self.assertIn("to=2026-12-05T00%3A00%3A00Z", frm)

    def test_day(self):
        code, out, _ = self.run_cli("calendar", "--day")
        self.assertEqual(code, 0)
        self.assertIn("Saturday 28 November", out)
        self.assertNotIn("Mon 30 Nov", out)

    def test_month(self):
        code, out, _ = self.run_cli("calendar", "--month")
        self.assertEqual(code, 0)
        self.golden("calendar-month.txt", out)
        frm = next(p for p, _ in self.store.requests if p.startswith("/v1/calendar"))
        self.assertIn("from=2026-10-26T00%3A00%3A00Z", frm)  # the Monday before the 1st, six weeks

    def test_one_view_only(self):
        code, _, err = self.run_cli("calendar", "--day", "--week")
        self.assertEqual(code, 2)
        self.assertIn("one of --day, --week or --month", err)

    def test_json(self):
        code, out, _ = self.run_cli("calendar", "--json", "--company", "example-co")
        doc = json.loads(out)
        self.assertEqual((doc["kind"], doc["view"]), ("ghosts.calendar", "week"))
        self.assertTrue(all(i["company"] == "example-co" for i in doc["items"]))


class Crew(Base):
    def test_crew(self):
        code, out, _ = self.run_cli("crew")
        self.assertEqual(code, 0)
        self.golden("crew.txt", out)
        self.assertNotIn("not_on_the_roster", out)           # an unlisted ghost is the plain mark

    def test_json(self):
        doc = json.loads(self.run_cli("crew", "--json")[1])
        self.assertEqual(doc["kind"], "ghosts.crew")


class Feedback(Base):
    def test_thumbs_down_with_a_comment(self):
        code, out, _ = self.run_cli("feedback", "gs-12", "down", "--comment", "too long")
        self.assertEqual(code, 0)
        self.assertIn("Kept: thumbs down on GS-12 (example-co)", out)
        body = self.store.command.feedback[-1]
        self.assertEqual((body["target"], body["rating"], body["comment"], body["device"]["surface"]),
                         ({"kind": "session", "ref": "GS-12"}, "down", "too long", "cli"))
        self.assertRegex(body["key"], r"^[0-9a-f]{32}$")

    def test_a_job_and_a_ghost(self):
        self.assertEqual(self.run_cli("feedback", "--schedule", "weekly-recap", "up", "--company", "other-co")[0], 0)
        self.assertEqual(self.store.command.feedback[-1]["target"], {"kind": "schedule", "ref": "weekly-recap"})
        self.assertEqual(self.run_cli("feedback", "--ghost", "@tester", "up")[0], 0)
        self.assertEqual(self.store.command.feedback[-1]["target"], {"kind": "ghost", "ref": "tester"})
        # an old lore id is the cast ghost it became
        self.assertEqual(self.run_cli("feedback", "--ghost", "fandroid", "up")[0], 0)
        self.assertEqual(self.store.command.feedback[-1]["target"], {"kind": "ghost", "ref": W.LEGACY["fandroid"]})

    def test_bad_input_is_2(self):
        for argv in (("feedback", "GS-12"), ("feedback", "GS-12", "meh"), ("feedback", "my-org/x#3", "up"),
                     ("feedback", "GS-12", "none"), ("feedback", "GS-12", "up", "--comment", "x" * 501)):
            self.assertEqual(self.run_cli(*argv)[0], 2, argv)
        self.assertEqual(self.store.command.feedback, [])

    def test_a_member_is_refused(self):
        self.env["BROMIGOS_TOKEN"] = "member-token"
        import os
        os.environ["BROMIGOS_TOKEN"] = "member-token"
        code, _, err = self.run_cli("feedback", "GS-12", "up")
        self.assertEqual(code, 3)
        self.assertIn("only an owner", err)


class Direction(Base):
    def test_direct(self):
        code, out, _ = self.run_cli("direct", "pause", "the", "research", "job", "--company", "other-co")
        self.assertEqual(code, 0)
        self.assertIn("Sent to VECTOR for other-co", out)
        body = self.store.command.directions[-1]
        self.assertEqual((body["company"], body["text"], body["voice"]), ("other-co", "pause the research job", False))

    def test_empty_is_2(self):
        self.assertEqual(self.run_cli("direct")[0], 2)

    def test_an_older_store(self):
        self.store.command.enabled = False
        code, _, err = self.run_cli("direct", "hello", "--company", "example-co")
        self.assertEqual(code, 3)
        self.assertIn("takes no direction yet", err)


class Words(unittest.TestCase):
    def test_writes_words(self):
        W = G.W
        self.assertEqual(W.writes_words(0), "digest only")
        self.assertEqual(W.writes_words(1), "up to 1 ticket")
        self.assertEqual(W.writes_words(3, True), "up to 3 tickets, starts ghosts")

    def test_tier_words(self):
        W = G.W
        self.assertEqual([W.tier_words(t) for t in ("local", "frontier", "subscription", None)],
                         ["Local model", "Frontier model", "Plan tokens", "Plan tokens"])

    def test_a_company_the_answer_did_not_list_is_still_drawn(self):
        self.assertEqual(G.W.chip({}, "acme")["name"], "acme")

    def test_titles_are_cleaned(self):
        v = G.W.need_view({"kind": "stuck", "title": "a \x1b[31mred\x1b[0m title", "company": "example-co"}, {}, NOW)
        self.assertEqual(v["title"], "a red title")

    def test_calendar_window(self):
        start, end, _ = G.calendar_window("week", NOW)
        self.assertEqual((time.gmtime(start).tm_mday, (end - start) // 86400), (28, 7))


if __name__ == "__main__":
    unittest.main()
