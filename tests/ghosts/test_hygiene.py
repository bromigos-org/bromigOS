"""Public hygiene for `bromigos ghosts`: its code, tests, golden texts and docs name no lab host,
private address, Vault path, company other than the fixtures' example-co, or internal project.

This repository is public, and the session store it reads is private. So the client and its
docs must carry only the generic API. The check uses the release guard's shapes
(tools/release/privacy_guard.py: private addresses, internal DNS names, tokens), the private
words the repository refuses (tools/privacy/private_words.py: salted hashes, and the
operator's own overlay when there is one), and a few more hashed words of its own. Nothing
private is spelled here.

    PYTHONPATH=lib python -m unittest discover -s tests/ghosts -p test_hygiene.py
"""
import pathlib
import re
import sys
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / "tools" / "privacy"))
sys.path.insert(0, str(REPO / "tools" / "release"))

import private_words  # noqa: E402
import privacy_guard  # noqa: E402

# sha256(private_words.SALT + word) -> why: a tenant of the store that isn't ours to name, and a
# distribution the docs don't name
MORE = {
    "b37c7717a8b2e06a9dad7c8b54b132874a7a19a6ce8956681ffe86aa2b3b4571": "a tenant's name",
    "094e8387acb73857d7e4a32f843b2229ee5f1a80b18706a32199e9f30c5c52c2": "another distribution's name",
}
SHAPES = [
    ("a Vault path", re.compile(r"(?i)\b(?:vault|kv)\b[^\n]{0,40}\b[a-z0-9_-]+/[a-z0-9_-]+/[a-z0-9_/-]+")),
    ("an account id", re.compile(r"(?i)\b(?:account|acct)[_ ]?id\b\W{0,3}[0-9a-f]{12,}")),
    ("a company other than example-co", re.compile(r"/v1/t/(?!example-co\b|other-co\b|\{)[a-z0-9-]+")),
]
# sha256(private_words.SALT + two neighbouring words run together) -> why: a name of two words,
# spelled with a space, a dash or none. Empty: Ghost Shift, once listed here, is the in-product
# name of the ghost system inside BRODEC and Bromigos, and public text may use it.
PAIRS = {}


def files():
    out = [REPO / "bin" / "bromigos-ghosts", REPO / "lib" / "bromigos_ghosts.py", REPO / "lib" / "bromigos_ghostwords.py",
           REPO / "lib" / "bromigos_pages.py", REPO / "docs" / "ghosts.md",
           # the Lab board's company room: its follower's reader token, open requests and ghost cards
           REPO / "board" / "web" / "views" / "Room.tsx", REPO / "board" / "web" / "tests" / "room.spec.ts",
           REPO / "board" / "web" / "tests" / "contract" / "shift.json", REPO / "board" / "tests" / "test_shift.py",
           REPO / "docs" / "shift.md", REPO / "manual" / "src" / "lab-board.md",
           REPO / "manual" / "src" / "ghosts.md", REPO / ".github" / "workflows" / "ghosts-tests.yml"]
    # the shift's surfaces that show requests, faces and notices (desktop and lab console)
    out += [REPO / "homelab" / "lib" / "bromigos_homelab" / n for n in ("shift.py", "shifttab.py")]
    out += sorted((REPO / "desktop" / "lib").glob("bromigos_shift*.py"))
    out += [REPO / "desktop" / "bin" / "bromigos-shift", REPO / "desktop" / "systemd" / "shift-notices-hook",
            REPO / "desktop" / "settings" / "pages" / "shift.py", REPO / "docs" / "shift.md",
            REPO / "homelab" / "tests" / "fixtures" / "shift" / "example-co.json",
            REPO / "homelab" / "tests" / "fixtures" / "shift" / "example-co.command.json",
            REPO / "desktop" / "tests" / "test_shift_notices.py"]
    # slice 2b: your own sessions, notes, mailboxes, editions, the hook and the MCP server
    out += [REPO / "lib" / "bromigos_ghostmail.py", REPO / "bin" / "bromigos-ghosts-mcp"]
    # the coordinator's MCP server and its seat's sign-in
    out += [REPO / "bin" / "bromigos-mcp", REPO / "lib" / "bromigos_mcp.py", REPO / "lib" / "bromigos_seat.py",
            REPO / "docs" / "coordinator-mcp.md", REPO / "manual" / "src" / "coordinator-mcp.md",
            # VECTOR's builders: the host, its command, its unit and its page
            REPO / "lib" / "bromigos_builders.py", REPO / "lib" / "bromigos_area.py", REPO / "lib" / "bromigos_ownpath.py", REPO / "lib" / "bromigos_outgoing.py", REPO / "lib" / "bromigos_site_connect.py", REPO / "bin" / "bromigos-builders", REPO / "docs" / "builders.md",
            REPO / "packaging" / "bromigos-core" / "bromigos-builders-host.service"]
    # a person's delegation, and the standalone build a Mac gets
    out += [REPO / "lib" / "bromigos_delegate.py", REPO / ".github" / "workflows" / "mcp-standalone.yml"]
    out += sorted(p for p in (REPO / "packaging" / "standalone" / "bromigos-mcp").iterdir() if p.is_file() and p.name != "requirements.txt")
    # connections, and the doctor's ghosts checks
    out += [REPO / "bin" / "bromigos-connect", REPO / "lib" / "bromigos_gcloud_connect.py", REPO / "lib" / "bromigos_claude_connect.py", REPO / "lib" / "bromigos_term.py", REPO / "bin" / "bromigos-company", REPO / "bin" / "bromigos-import", REPO / "bin" / "bromigos-desk", REPO / "lib" / "bromigos_claude_export.py", REPO / "homelab" / "lib" / "bromigos_homelab" / "ghostsdoctor.py",
            REPO / "homelab" / "tests" / "test_lab_ghosts_doctor.py"]
    here = REPO / "tests" / "ghosts"
    out += sorted(p for p in here.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    return out


def findings(text, rules, finder):
    bad = []
    for n, line in enumerate(text.splitlines(), 1):
        if privacy_guard.ALLOW_MARK in line or privacy_guard.GENERIC.search(line):
            continue
        for label, rx in rules:
            if rx.search(line):
                bad.append((n, label))
        for why in finder.reasons(line):
            bad.append((n, why))
        words = re.findall(r"[a-z0-9]+", line.lower())
        for word in words:
            why = MORE.get(private_words.digest(word)) or PAIRS.get(private_words.digest(word))
            if why:
                bad.append((n, why))
        for a, b in zip(words, words[1:]):
            why = PAIRS.get(private_words.digest(a + b))
            if why:
                bad.append((n, why))
    return bad


class Hygiene(unittest.TestCase):
    def test_nothing_private(self):
        rules = privacy_guard.rules() + SHAPES
        finder = private_words.Finder()
        bad = []
        for path in files():
            if not path.exists():
                self.fail(f"{path.relative_to(REPO)} is missing")
            if path.name == "test_hygiene.py":
                continue                           # the hashes above are this file's own
            for n, why in findings(path.read_text(errors="replace"), rules, finder):
                bad.append(f"{path.relative_to(REPO)}:{n}: {why}")
        self.assertEqual(bad, [], "\n".join(bad))

    def test_the_rules_catch_what_they_should(self):
        rules = privacy_guard.rules() + SHAPES
        finder = private_words.Finder()
        for line in ["url = http://sessions.lab.internal",                         # privacy: allow
                     "GET /v1/t/acme-labs/sessions",
                     "from vault at secret/data/store/writer",
                     "the 10.0.4.2 address"]:                                       # privacy: allow
            self.assertTrue(findings(line, rules, finder), line)
        self.assertEqual(findings("GET /v1/t/example-co/sessions from sessions.example.org", rules, finder), [])
        # Ghost Shift is the in-product name of the ghost system: public text may use it
        for joined in ("Ghost Shift", "ghost-shift", "GHOSTSHIFT"):
            self.assertEqual(findings(f"the {joined} app", rules, finder), [], joined)
        self.assertEqual(findings("a ghost on the night shift", rules, finder), [])


if __name__ == "__main__":
    unittest.main()
