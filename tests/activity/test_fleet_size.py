"""How large a status mirror's answer the follower takes (lib/bromigos_labjobs.py, FLEET_MAX): the
Lab board shows what the follower keeps in fleet.json, so an answer the follower refuses is a board
with no company's work on it. An answer of 5 MiB is kept whole; one over 8 MiB is refused in plain
words. The mirror is test_fleet_tasks's stand-in on this machine: no network."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bromigos_labjobs as L  # noqa: E402
from test_fleet_tasks import MIRROR, Base  # noqa: E402

MIB = 1024 * 1024


def big(size):
    """A mirror's answer of at least `size` bytes, shaped as a real one: one entry per business,
    each the recorded feed with a long `warnings` list, every list under the follower's 500 rows
    and every text under its 2000 characters, so nothing in it is cut on the way."""
    def one(n):
        feed = json.loads(json.dumps(MIRROR["feeds"][0]["feed"]))
        feed["warnings"] = [f"warning {n}.{i}: " + "x" * 1900 for i in range(400)]
        return {"business": f"business-{n}", "received_at": "2026-11-28T11:40:09Z", "feed": feed}
    each = len(json.dumps(one(0)))
    doc = {"schema": 1, "feeds": [one(n) for n in range(size // each + 1)]}
    body = json.dumps(doc).encode()
    assert len(body) > size, len(body)
    return doc, body


class Size(Base):
    def test_a_5_mib_answer_is_kept_whole_and_the_board_shows_every_business(self):
        doc, body = big(5 * MIB)
        self.assertLess(len(body), 6 * MIB)
        m = self.mirror()
        m.raw = body
        self.follower().pass_once()
        (src,) = self.state()["sources"]
        self.assertEqual((src["state"], src["words"]), ("ok", ""))
        self.assertEqual([e["feed"] for e in src["feeds"]], [e["feed"] for e in doc["feeds"]])
        shown = L.fleet_document(self.where)
        self.assertEqual(shown["errors"], {})
        self.assertEqual([f["mirror"] for f in shown["fleets"]], [e["business"] for e in doc["feeds"]])

    def test_an_answer_over_8_mib_is_refused_in_plain_words(self):
        _doc, body = big(8 * MIB)
        m = self.mirror()
        m.raw = body
        self.assertEqual(self.follower().pass_once(), [])
        (src,) = self.state()["sources"]
        self.assertEqual((src["state"], src["words"]), ("down", "the answer is larger than any feed"))


if __name__ == "__main__":
    unittest.main()
