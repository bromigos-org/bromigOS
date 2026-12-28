"""bromigOS's own media.toml and media.lock.json, read the way `media.py status` reads them.

test_media.py checks the tool on a throwaway repository. This file checks this repository's
list: every asset has its lock entry, and `status` gives every asset the state that its
recorded digests say it has. The expected states are worked out here a second way: blob ids
hashed in Python (git's "blob <size>\\0<bytes>" SHA-1), not by `git hash-object`, and the
rules of docs/media.md ("Check what is out of date") applied by hand. Only the glob reading
(`media.glob_re`, tested in test_media.py) is shared with the tool.
"""
import collections
import hashlib
import io
import json
import re
import subprocess
import sys
import tomllib
import unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
import media  # noqa: E402

STATES = {"fresh", "stale", "missing", "unverified", "unlocked"}


def git_blob_id(path: Path) -> str:
    data = path.read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def working_tree():
    """Tracked and new, not ignored files of the checkout, with their blob ids."""
    out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                         capture_output=True, check=True).stdout.decode()
    paths = sorted({p for p in out.split("\0") if p and (ROOT / p).is_file()})
    return {p: git_blob_id(ROOT / p) for p in paths}


def expected_state(asset, lock_entry, blobs):
    outs = asset["out"] if isinstance(asset["out"], list) else [asset["out"]]
    now_outs = {o: blobs.get(o) for o in outs}
    if any(v is None for v in now_outs.values()):
        return "missing"
    if lock_entry is None:
        return "unlocked"
    if lock_entry.get("outs") != now_outs:
        return "unverified"
    regs = [media.glob_re(s) for s in asset.get("sources", [])]
    h = hashlib.sha256()
    for p in sorted(blobs):
        if any(r.match(p) for r in regs):
            h.update(f"{p} {blobs[p]}\n".encode())
    return "fresh" if lock_entry.get("sources") == h.hexdigest() else "stale"


class Manifest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.toml = tomllib.loads((ROOT / "media.toml").read_text())
        cls.lock = json.loads((ROOT / "media.lock.json").read_text())
        cls.ids = [a["id"] for a in cls.toml["assets"]]

    def status_rows(self, args=("status", "--json")):
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(media.main(list(args)), 0)
        return buf.getvalue()

    def test_every_asset_has_one_lock_entry_and_no_more(self):
        self.assertTrue(self.ids, "media.toml lists no assets")
        dupes = [i for i, n in collections.Counter(self.ids).items() if n > 1]
        self.assertEqual(dupes, [], "an id listed twice in media.toml")
        self.assertEqual(sorted(set(self.ids) - set(self.lock)), [], "assets with no media.lock.json entry")
        self.assertEqual(sorted(set(self.lock) - set(self.ids)), [], "media.lock.json entries with no asset")

    def test_each_state_matches_an_independent_digest(self):
        rows = json.loads(self.status_rows())["assets"]
        self.assertEqual(sorted(r["id"] for r in rows), sorted(self.ids), "status left out or added an asset")
        blobs = working_tree()
        got = {r["id"]: r["state"] for r in rows}
        want = {a["id"]: expected_state(a, self.lock.get(a["id"]), blobs) for a in self.toml["assets"]}
        self.assertEqual({i: (got[i], want[i]) for i in self.ids if got[i] != want[i]}, {},
                         "status disagrees with the digests worked out here (status, here)")
        self.assertLessEqual(set(got.values()), STATES)

    def test_the_summary_line_counts_every_asset(self):
        text = self.status_rows(("status",))
        lines = text.splitlines()
        self.assertEqual(len(lines), len(self.ids) + 1, "one line per asset, then the summary")
        summary = lines[-1]
        self.assertTrue(summary.startswith("media: "), summary)
        counts = {k: int(n) for n, k in re.findall(r"(\d+) (\w+)", summary)}
        self.assertEqual(sum(counts.values()), len(self.ids), summary)
        per_row = collections.Counter(line.split()[0] for line in lines[:-1])
        self.assertEqual(dict(per_row), counts, summary)


if __name__ == "__main__":
    unittest.main()
