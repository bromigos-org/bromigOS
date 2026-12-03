"""`bromigos ghosts pages` and `bromigos ghosts page` (docs/ghosts.md, "Pages"; BROMI-597, BROMI-598): a company's
pages, pinned first, and one page's widgets as plain lines with their state and age, against the stand-in store.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_pages.py
"""
import json
import unittest

import bromigos_pages as P
from test_ghosts import Base, G, NOW  # noqa: F401


class Pages(Base):
    def test_the_list_pinned_first(self):
        code, out, err = self.run_cli("pages")
        self.assertEqual((code, err), (0, ""))
        lines = out.splitlines()
        self.assertTrue(lines[0].startswith("📌 Money · Revenue, costs and margins"), lines)
        self.assertIn("Weekly notes · What we said", lines[1])
        self.assertIn("changed", lines[1])
        self.assertNotIn("pg_", out, "names, never ids")

    def test_words_narrow_the_list_and_json(self):
        code, out, _ = self.run_cli("pages", "notes", "--json")
        doc = json.loads(out)
        self.assertEqual((code, doc["kind"], [p["title"] for p in doc["pages"]]), (0, "ghosts.pages", ["Weekly notes"]))
        self.assertEqual(doc["pages"][0]["company"], "example-co")

    def test_one_page_as_plain_lines(self):
        code, out, err = self.run_cli("page", "money")
        self.assertEqual((code, err), (0, ""), err)
        self.assertIn("Money · Revenue, costs and margins", out)
        self.assertIn("MRR  [ok, 5 min old]", out)
        self.assertIn("$4,123 (+$323 from $3,800)", out)
        self.assertIn("Signups  [ok, 1 min old]", out)
        self.assertIn("412 (+12 from 400)", out)
        self.assertIn("month | revenue | net", out)
        self.assertIn("2026-10 | $3,180 | –", out, "a blank is a dash, never a zero")
        self.assertIn("blank: No acquisition spend is counted yet.", out)
        self.assertIn("Old bars  [broken]", out)
        self.assertIn('no field "x" in what the source answers', out)
        self.assertIn("Every number is in cents.", out)
        self.assertIn("[x] Price the studio plan", out)
        self.assertIn("[ ] Ship", out)

    def test_no_match_and_too_many(self):
        code, _, err = self.run_cli("page", "pricing")
        self.assertEqual(code, 2)
        self.assertIn("no page", err)
        self.store.pages.append({"page_id": "pg_" + "c" * 26, "title": "Money plan", "about": "", "pinned": False, "updated_at": "2026-11-28T09:00:00Z"})
        code, _, err = self.run_cli("page", "mon")
        self.assertEqual(code, 2)
        self.assertIn("more than one page matches", err)
        self.assertEqual(self.run_cli("page", "money")[0], 0, "an exact title wins")
        self.assertEqual(self.run_cli("page")[0], 2)


class Numbers(unittest.TestCase):
    def test_figures_as_the_page_shows_them(self):
        self.assertEqual(P.number(1.4523, {"format": "money", "cents": True, "decimals": 4}), "$0.0145")
        self.assertEqual(P.number(0.8, {"unit": "%"}), "0.8 %")
        self.assertEqual(P.number(69.7, {"format": "percent"}), "69.7%")
        self.assertEqual(P.number("<3", {}), "<3")
        self.assertEqual(P.number(None, {}), "–")
        self.assertEqual(P.number(-11800, {"format": "money", "cents": True}), "-$118")


if __name__ == "__main__":
    unittest.main()
