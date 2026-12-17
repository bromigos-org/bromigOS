"""docs/lab-names-triage.md is a reading of the code: each `file:line` it cites lands on the code it
describes, and the gap it reports (a join whose repair stopped partway still says the names resolve)
is what the code does. When the code moves, this fails and the note is brought up to date with it."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(REPO, "homelab", "lib"))

from bromigos_homelab import labnames as L
from bromigos_homelab import reach as R

sys.path.insert(0, HERE)  # test_labnames.Computer: the repository's own stand-in computer
from test_labnames import ME, Computer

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
    ("lib/bromigos_ghosts.py", 2921, 2923): ["PRIVATE_NAMES =", "set this computer's name", "lookups"],
    ("bin/bromigos-connect", 352, 352): ["G.PRIVATE_NAMES"],
    ("bin/bromigos-connect", 438, 438): ["G.PRIVATE_NAMES"],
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
    """The note's stand-in, on test_labnames.Computer (the repository's own stand-in computer: a fake
    root with NetworkManager's plain /etc/resolv.conf, systemd-resolved off, a recorded `tailscale
    status`). The repair's steps are labnames.steps' own for that computer. pkexec refuses the second
    one, NetworkManager's file: pkexec exits 126 when the person dismisses its password dialog
    (pkexec(1), "RETURN VALUE"). Afterwards labnames.check, the doctor's own check, says the names
    don't resolve, while join_now has said they do."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        env = mock.patch.dict(os.environ, {"BROMIGOS_TAILSCALE": "tailscale"})
        env.start()
        self.addCleanup(env.stop)

    def quoted(self):
        """The join's words as the note quotes them: the text block after "A stand-in run shows this"."""
        with open(NOTE, encoding="utf-8") as f:
            text = f.read()
        block = re.search(r"A stand-in run shows this.*?```text\n(.*?)\n```", text, re.DOTALL)
        self.assertIsNotNone(block, "the note quotes the stand-in's words")
        return block.group(1)

    def test_partway_repair_is_reported_as_names_resolving(self):
        pc = Computer(self.root)
        planned = [words for words, _, _ in L.steps(self.root, pc.run)]
        self.assertEqual(planned[:2], ["Turn on systemd-resolved", "NetworkManager hands DNS to systemd-resolved"])
        self.assertIn("Point /etc/resolv.conf at systemd-resolved", planned)

        asked = []

        def tailscale_ip(argv, args):
            """`tailscale ip [-4|-6]`: this computer's addresses on the network, one per line, IPv4
            first; -4 only the IPv4 one (Tailscale's CLI reference, https://tailscale.com/kb/1080/cli,
            "ip", read 2026-12-16). The addresses are the recorded `tailscale status`'s own
            (test_labnames.ME). Anything else, such as another flag or a machine's name this stand-in
            doesn't know, is refused, as the real command refuses what it can't answer."""
            ips = ME["TailscaleIPs"]
            v4 = [a for a in ips if ":" not in a]
            v6 = [a for a in ips if ":" in a]
            answers = {(): v4 + v6, ("-4",): v4, ("-6",): v6}
            if tuple(args) not in answers:
                return subprocess.CompletedProcess(argv, 1, "", "stand-in: unsupported tailscale ip " + " ".join(args))
            return subprocess.CompletedProcess(argv, 0, "".join(a + "\n" for a in answers[tuple(args)]), "")

        def run(argv, input=None, **kw):
            bare = list(argv[1:]) if argv[:1] == ["pkexec"] else list(argv)
            if argv[:1] == ["pkexec"] and bare[:1] == ["install"]:
                return subprocess.CompletedProcess(argv, 126, "", "Error executing command as another user: "
                                                                  "Request dismissed")
            if bare[:2] == ["tailscale", "ip"]:
                asked.append(bare)
                return tailscale_ip(argv, bare[2:])
            return pc.run(bare, input=input, **kw)

        real_steps = L.steps
        with mock.patch.object(L, "steps", lambda root, run: real_steps(self.root, run)), \
                mock.patch.object(R, "_elevate", lambda: ["pkexec"]):
            out = R.join_now(R.encode("https://net.example.org", "k" * 48), run=run,
                             names=lambda run, prefix: L.ensure(run, prefix))

        self.assertEqual(asked, [["tailscale", "ip", "-4"]], "join_now asks only for its IPv4 address")
        self.assertTrue(out["ok"], "the join is reported as a success")
        self.assertEqual(out["names"], ["Turn on systemd-resolved"], "the repair stopped at its second step")
        self.assertIn("Its names now resolve here", out["words"])
        self.assertFalse(pc.linked, "/etc/resolv.conf still doesn't point at systemd-resolved")
        found = {f["id"]: f["status"] for f in L.check(self.root, pc.run, pc.resolve)}
        self.assertEqual(found["names.resolver"], "fail")
        self.assertEqual(found["names.self"], "fail", "the computer's own name doesn't resolve to it")
        self.assertEqual(self.quoted(), out["words"], "the note quotes what join_now says today")


if __name__ == "__main__":
    unittest.main()
