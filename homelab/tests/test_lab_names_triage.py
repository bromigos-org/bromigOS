"""docs/lab-names-triage.md is a reading of the code: each `file:line` it cites lands on the code it
describes, and the gap it reports (a join whose repair stopped partway still says the names resolve)
is what the code does. When the code moves, this fails and the note is brought up to date with it."""
import os
import re
import subprocess
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(REPO, "homelab", "lib"))

from bromigos_homelab import labnames as L
from bromigos_homelab import reach as R

NOTE = os.path.join(REPO, "docs", "lab-names-triage.md")
CITE = re.compile(r"`((?:[\w.-]+/)*[\w.-]+\.[\w]+|bin/[\w.-]+):(\d+)(?:-(\d+))?`")
H = "homelab/lib/bromigos_homelab/"
ISO = "iso/profile/airootfs/usr/local/share/bromigos-iso/archinstall.json"

# Each citation in the note, and text its lines must hold: what the note says is there.
WHAT = {
    (H + "labnet.py", 241, 242): ['"magic_dns": True', '"override_local_dns": False', '"global": []'],
    (H + "reach.py", 220, 231): ["def up_args", '"--accept-dns=true"'],
    (H + "reach.py", 287, 287): ["names(run, root)"],
    (H + "reach.py", 287, 291): ["names(run, root)", "Its names now resolve here", '"ok": True'],
    (H + "reach.py", 379, 382): ['mode in ("lab-network", "tailscale")', "labnames.stage(root)"],
    (H + "reach.py", 52, 52): ['"id": "brodec"', '"default": True'],
    (H + "reach.py", 255, 255): ["sudo pacman -S tailscale"],
    (H + "labnames.py", 194, 227): ["def steps", "systemd-resolved.service", "NM_CONF", "STUB, RESOLV_CONF",
                                    "restart", "tailscaled.service"],
    (H + "labnames.py", 137, 137): ["def check"],
    (H + "labnames.py", 262, 275): ["def ensure", "break", "return done"],
    (H + "labnet.py", 773, 773): ["sudo tailscale up --login-server", "--auth-key"],
    (H + "labnet.py", 1073, 1073): ["Or on any Linux machine with Tailscale's app:", 'doc["command"]'],
    (H + "ghostsdoctor.py", 85, 91): ["def resolver_fix", "labnames.FIX"],
    (ISO, 30, 32): ['"network_config"', '"type": "nm"'],
    (ISO, 85, 92): ['"services"', '"NetworkManager"'],
    ("lib/bromigos_ghosts.py", 2839, 2841): ["PRIVATE_NAMES =", "set this computer's name", "lookups"],
    ("bin/bromigos-connect", 333, 333): ["G.PRIVATE_NAMES"],
    ("bin/bromigos-connect", 419, 419): ["G.PRIVATE_NAMES"],
}


def citations():
    with open(NOTE, encoding="utf-8") as f:
        text = f.read()
    return {(p, int(a), int(b or a)) for p, a, b in CITE.findall(text)}


def lines(path, first, last):
    with open(os.path.join(REPO, path), encoding="utf-8") as f:
        whole = f.read().split("\n")  # not splitlines(): it also breaks at U+2028 and the like
    return whole, "\n".join(whole[first - 1:last])


class Citations(unittest.TestCase):
    def test_every_citation_is_checked_here(self):
        found = citations()
        self.assertTrue(found, "the note cites the code it reads")
        self.assertEqual(found - set(WHAT), set(), "a citation this test doesn't check: add it to WHAT")
        self.assertEqual(set(WHAT) - found, set(), "WHAT holds a citation the note no longer makes")

    def test_each_citation_lands_on_the_code_it_names(self):
        for (path, first, last), needles in WHAT.items():
            with self.subTest(cite=f"{path}:{first}-{last}"):
                self.assertTrue(os.path.isfile(os.path.join(REPO, path)), path)
                whole, cited = lines(path, first, last)
                self.assertLessEqual(first, last)
                self.assertLessEqual(last, len(whole), "the cited lines exist")
                for n in needles:
                    self.assertIn(n, cited)

    def test_the_fix_the_doctor_names_is_the_one_the_note_names(self):
        self.assertEqual(L.FIX, "bromigos lab network names --fix")
        with open(NOTE, encoding="utf-8") as f:
            self.assertIn("`" + L.FIX + "`", f.read())


class RepairStoppedPartway(unittest.TestCase):
    """The note's stand-in: tailscale up works, systemd-resolved is off, and the second repair step
    (NetworkManager's file, written through pkexec) is refused. The steps are labnames.steps' own words
    and commands for a computer whose resolver is off (labnames.py:200-216)."""

    def test_partway_repair_is_reported_as_names_resolving(self):
        steps = [("Turn on systemd-resolved", ["systemctl", "enable", "--now", "systemd-resolved.service"], None),
                 ("NetworkManager hands DNS to systemd-resolved",
                  ["install", "-D", "-m", "0644", "/dev/stdin", L.NM_CONF], L.NM_TEXT),
                 ("Point /etc/resolv.conf at systemd-resolved", ["ln", "-sfn", L.STUB, L.RESOLV_CONF], None)]
        ran = []

        def run(argv, **kw):
            ran.append(argv)
            bare = [a for a in argv if a not in ("sudo", "pkexec")]
            if bare[:1] == ["install"]:
                return subprocess.CompletedProcess(argv, 126, "", "Request dismissed")  # pkexec's refusal code
            return subprocess.CompletedProcess(argv, 0, "100.64.0.5\n" if "ip" in bare else "", "")

        with mock.patch.object(L, "steps", lambda root, run: steps), \
                mock.patch.object(R.shutil, "which", lambda name: "/usr/bin/" + name), \
                mock.patch.object(R, "_elevate", lambda: ["pkexec"]), \
                mock.patch.dict(os.environ, {"BROMIGOS_TAILSCALE": ""}):
            out = R.join_now(R.encode("https://net.example.org", "k" * 48), run=run,
                             names=lambda run, prefix: L.ensure(run, prefix))
        self.assertFalse(any(a[1:2] == ["ln"] for a in ran), "the repair stopped before /etc/resolv.conf")
        self.assertTrue(out["ok"])
        self.assertEqual(out["names"], ["Turn on systemd-resolved"])
        self.assertEqual(out["words"], "This machine is on your lab's network as 100.64.0.5. "
                                       "Its names now resolve here: turn on systemd-resolved.")
        with open(NOTE, encoding="utf-8") as f:
            self.assertIn(out["words"], f.read(), "the note quotes what join_now says")


if __name__ == "__main__":
    unittest.main()
