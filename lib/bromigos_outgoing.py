"""bromigos_outgoing: what a builder may not publish in a public repository (docs/builders.md, "Public repositories").

    words = Words(card="ABC-12", card_url=..., org="example-org", private_repos=[...])
    words.why("some text")            why it may not go out, or None
    words.found(said, names, added)   [(commit, where, why)] of every commit about to be pushed: git's answers to
                                      SAID, NAMES and ADDED

What it looks for: the card's number (any number of its project), a link to where the card lives, this computer's
private names (its private settings: the lab, its machines, its addresses and the patterns under guard.patterns), the
private repositories' names as `name#12`, `org/name` or `name:path`, this person's home folder, private addresses and
tokens. The finders are the repository's own (tools/privacy/private_words.py, tools/release/privacy_guard.py; the
package installs them beside this file). A finding names its reason and its place, never the words themselves.

A computer whose private settings can't be read can't tell what is private: Unreadable, and nothing goes out.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

for _there in ("privacy", "release"):               # in a checkout; installed, both are beside this file
    _dir = Path(__file__).resolve().parent.parent / "tools" / _there
    if _dir.is_dir() and str(_dir) not in sys.path:
        sys.path.append(str(_dir))

import privacy_guard  # noqa: E402
import private_words  # noqa: E402

# What git is asked about the commits about to go out, each thing apart, so nothing in one can pass for another: who
# wrote them and what they say, the names of their files, and their added lines. Every commit, not only their sum: what
# one adds and the next takes out can still be read in the history.
MARK = re.compile(r"\x01commit ([0-9a-f]{40})")      # a whole line, or it is one of a message and looked at
SAID = ("log", "--no-color", "--format=%x01commit %H%n%an <%ae>%n%cn <%ce>%n%B")
NAMES = ("log", "--no-color", "--name-only", "-z", "--diff-merges=remerge", "--format=")
ADDED = ("log", "--no-color", "--no-ext-diff", "--no-textconv", "--text", "--unified=0", "--diff-merges=remerge", "-p",
         "--format=%x01commit %H")


class Unreadable(Exception):
    """Why this computer can't tell what is private, in plain words."""


def _word(text):
    return re.compile(r"(?<![A-Za-z0-9])" + re.escape(text) + r"(?![A-Za-z0-9])", re.I)


class Words:
    def __init__(self, card, card_url=None, org="", private_repos=(), environ=os.environ):
        home = environ.get("HOME") or os.path.expanduser("~")
        settings = environ.get("BROMIGOS_PRIVATE_CONFIG") or os.path.join(home, ".config/bromigos/private/config.json")
        try:
            data = json.loads(Path(settings).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = None
        if not isinstance(data, dict) or not data:
            raise Unreadable("this computer's private settings can't be read, so it can't tell which names are private")
        self.own = []               # (what finds it, why): never excused by a mark in the line
        project = re.fullmatch(r"(?:[a-z]+:)?([A-Za-z][A-Za-z0-9]*)-[0-9]+", str(card or ""))
        if project:
            self.own.append((re.compile(r"(?<![A-Za-z0-9])" + re.escape(project.group(1)) + r"-[0-9]+(?![0-9])", re.I), "a card's number"))
        host = urlsplit(str(card_url or "")).hostname
        if host and host != "github.com":
            self.own.append((_word(host), "the address where the cards live"))
        for name in sorted(set(private_repos)):
            n, o = re.escape(name), re.escape(org)
            self.own.append((re.compile(rf"(?<![A-Za-z0-9_.-]){n}#[0-9]+|(?<![A-Za-z0-9_.-]){o}/{n}(?![A-Za-z0-9_-])"
                                        rf"|(?<![A-Za-z0-9_./-]){n}:(?=[A-Za-z0-9_.][A-Za-z0-9_.+-]*/|[A-Za-z0-9_+-]+\.[A-Za-z0-9]+\b)", re.I),
                             "a private repository"))
        if len(home) > 5:
            self.own.append((re.compile(re.escape(home) + r"(?![A-Za-z0-9_-])"), "this person's home folder"))
        self.own += private_words.overlay_terms(data)
        self.own.append((private_words.HashedWords(), "a private name"))
        for pattern in (data.get("guard") or {}).get("patterns") or []:
            try:
                self.own.append((re.compile("(?i)" + pattern), "a private name"))
            except re.error:
                raise Unreadable("one of this computer's private patterns (guard.patterns) can't be read") from None
        self.shapes = [(re.compile(p), label) for label, p in privacy_guard.PUBLIC]

    def why(self, text):
        for finder, why in self.own:
            if finder.search(text):
                return why
        # A made-up address in a test may say so (`privacy: allow`), as everywhere in the repository.
        plain = "" if privacy_guard.ALLOW_MARK in text else privacy_guard.GENERIC.sub("", text)
        return next((why for finder, why in self.shapes if finder.search(plain)), None)

    def found(self, said, names, added):
        """[(commit, where, why)], each place once: a commit's message (or its author), a file's name, a file."""
        out = []

        def look(commit, where, text):
            why = self.why(text)
            if why and (commit, where, why) not in out:
                out.append((commit, where, why))

        commit = ""
        for text in said.split("\n"):
            if mark := MARK.fullmatch(text):
                commit = mark.group(1)[:12]
            else:
                look(commit, "its message or author", text)
        for name in {n.strip("\n") for n in names.split("\0")}:
            look("", "a file's name", name)
        commit, where, hunk = "", "", False
        for text in added.split("\n"):
            if mark := MARK.fullmatch(text):
                commit, hunk = mark.group(1)[:12], False
            elif text.startswith("diff --git "):        # a line of a file starts with +, - or \\, never so
                hunk, where = False, "a file"
            elif text.startswith("@@"):
                hunk = True
            elif not hunk:
                if text.startswith("+++ ") and not self.why(text):
                    where = text[4:].strip().strip('"').removeprefix("b/")
            elif text.startswith("+"):
                look(commit, where, text[1:])
        return out
