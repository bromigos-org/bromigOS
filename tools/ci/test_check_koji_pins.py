"""tools/ci/check_koji_pins.py, without the network: Koji's answers stood in for."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_koji_pins as c  # noqa: E402

URL = "https://kojipkgs.fedoraproject.org/packages/shim/16.1/10/x86_64/shim-x64-16.1-10.x86_64.rpm"


class Hub:
    def __init__(self, build, tags):
        self.build, self.tags = build, tags

    def getBuild(self, nvr):
        return self.build

    def listTags(self, build_id):
        return [{"name": t} for t in self.tags]


def run(build, tags, reachable=True):
    found = {"shim-16.1-10": [f"packaging/bromigos-secureboot/PKGBUILD: {URL}"]}
    return c.check_koji(found, hub=Hub(build, tags), fetch=lambda url: reachable)


class KojiPins(unittest.TestCase):
    def test_a_build_only_in_a_candidate_tag_is_refused(self):
        # shim 16.1-10 on 2026-10-30, when it was pinned: in f44-updates-candidate alone,
        # never released, and so deleted by Koji's garbage collector on 2026-12-09
        errors = run({"build_id": 3106300, "state": 1}, ["f44-updates-candidate"])
        self.assertEqual(len(errors), 1)
        self.assertIn("never released", errors[0])

    def test_a_deleted_build_is_refused(self):
        errors = run({"build_id": 3106300, "state": 2}, [])
        self.assertIn("isn't complete", errors[0])

    def test_steps_on_the_way_are_not_a_release(self):
        self.assertEqual(c.released(["f45-updates-testing", "f45-signing-pending", "trashcan",
                                     "f44-updates-testing-pending", "f45-updates-candidate"]), [])
        self.assertEqual(c.released(["f44-updates", "f45", "f44-updates-candidate"]), ["f44-updates", "f45"])

    def test_a_released_build_whose_file_is_gone_is_refused(self):
        errors = run({"build_id": 1, "state": 1}, ["f45"], reachable=False)
        self.assertIn("isn't there", errors[0])

    def test_a_released_reachable_build_passes(self):
        self.assertEqual(run({"build_id": 1, "state": 1}, ["f44-updates", "f45"]), [])

    def test_the_repos_pins_are_found_and_the_shim_pins_agree(self):
        found = c.pins()
        self.assertTrue(any(nvr.startswith("shim-") for nvr in found), found)
        self.assertNotIn("shim-16.1-10", found)  # the examples here aren't pins
        self.assertEqual(c.shim_pins(), [])


if __name__ == "__main__":
    unittest.main()
