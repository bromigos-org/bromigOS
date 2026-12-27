"""Your recent projects and the folders you use most: what the WORKBENCH panel lists and
what `Start ghost` offers (desktop/bin/bromigos-ghost-start). Nothing is kept: both are read
from what is already there, the Git repositories in the usual places and zoxide's database.
"""
import glob
import os
import subprocess

ROOTS = ["~/github.com/*/*", "~/.dotfiles", "~/Repos/*", "~/*"]


def activity(repo):
    """Last local activity: commits/checkouts/pulls (logs/HEAD) or staging (index)."""
    t = 0
    for f in ("logs/HEAD", "index", "HEAD"):
        try:
            t = max(t, os.path.getmtime(os.path.join(repo, ".git", f)))
        except OSError:
            pass
    return t


def recent(n, roots=None):
    """The `n` Git repositories you last worked in, newest first."""
    repos = set()
    for pat in ROOTS if roots is None else roots:
        for d in glob.glob(os.path.expanduser(pat)):
            if os.path.isdir(os.path.join(d, ".git")):
                repos.add(os.path.realpath(d))
    return sorted(repos, key=activity, reverse=True)[:n]


def visited(n, skip=()):
    """[(score, folder)]: the `n` folders you visit most (zoxide), home and `skip` left out."""
    home = os.path.expanduser("~")
    try:
        out = subprocess.run(["zoxide", "query", "-ls"], capture_output=True, text=True, timeout=3,
                             env={**os.environ, "PATH": os.environ.get("PATH", "") + ":" + home + "/.cargo/bin"}).stdout
    except (OSError, subprocess.SubprocessError):
        out = ""
    found = []
    for line in out.splitlines():
        score, _, path = line.strip().partition(" ")
        path = path.strip()
        if len(found) >= n:
            break
        if path and path not in skip and path != home and os.path.isdir(path):
            found.append((float(score or 0), path))
    return found
