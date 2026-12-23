"""The manual's ghosts page lists the whole cast: every ghost of the bundled cast.json, by its
"Job · Name", its handle and the line that says what it does, so a ghost added to the cast
(Artist · Iris, #603) can't be missing from the manual."""
import json
import pathlib
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]
CAST = json.loads((REPO / "desktop" / "art" / "ghosts" / "cast.json").read_text())
PAGE = (REPO / "manual" / "src" / "ghosts.md").read_text()


def rows():
    """The cast table on the page: {display: (handle, line)}."""
    start = PAGE.index("### The cast")
    out = {}
    for row in PAGE[start:].splitlines()[1:]:
        if row.startswith("#"):
            break
        if not row.startswith("| ") or row.startswith("| Ghost") or row.startswith("|---"):
            continue
        cells = [c.strip() for c in row.strip("|").split("|")]
        out[cells[0]] = (cells[1].strip("`"), cells[2])
    return out


class ManualCast(unittest.TestCase):
    def test_every_ghost_of_the_cast_is_on_the_page(self):
        table = rows()
        for g in CAST["ghosts"]:
            with self.subTest(ghost=g["display"]):
                self.assertIn(g["display"], table, "manual/src/ghosts.md, The cast, lists every ghost")
                self.assertEqual(table[g["display"]], (g["handle"], g["line"]))

    def test_the_page_lists_no_ghost_that_is_not_in_the_cast(self):
        self.assertEqual(set(rows()), {g["display"] for g in CAST["ghosts"]})

    def test_artist_iris_is_listed(self):
        self.assertIn("Artist · Iris", rows())


if __name__ == "__main__":
    unittest.main()
