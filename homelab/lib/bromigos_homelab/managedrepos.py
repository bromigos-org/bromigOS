"""The repositories a bromigos command needs, fetched and kept by bromigos itself.

A command that needs another repository's files (the platform's seeder, the lab's playbooks)
asks this module for them instead of asking the user for a path. Each repository has one
copy of its own under ~/.cache/bromigos/repos/<name> ($XDG_CACHE_HOME), which:

  - is cloned the first time a command needs it;
  - is brought to the newest commit of origin's default branch on every run that needs it
    (fetched, then the local branch moved to it): a copy nobody works in, so nothing is lost;
  - when GitHub can't be reached, is used as it is, and the command says how old it is.

A clone already at that path (one made by hand with a plain `git clone`) is used and kept up
to date the same way: never cloned again, never refused.

The user's own checkouts are never changed: no fetch, pull or switch in them. The most it does
with one is read its `origin` address, to clone the same way the user's own `git pull` reaches
GitHub (SSH or HTTPS, their keys or credential helper).

Where a repository comes from, first found:
  1. the private overlay's repos.<name>: OWNER/NAME, a git URL, or a path to a checkout (whose
     origin address is used; the checkout itself is not);
  2. the overlay's repos.default: the address of a Git server's folder of repositories, such as
     https://git.example.net/my-lab, for every repository without a line of its own. A lab that
     moves its repositories changes this one setting;
  3. the origin address of ~/github.com/bromigos-org/<name>, when that checkout is there;
  4. github.com/bromigos-org/<name>, over SSH when gh's git_protocol says ssh or there is an
     SSH key, else HTTPS.

A copy that is already there follows 1 and 2 when they give a full address: its origin is moved to
it on the next run.

A command's own --<name> PATH (or its environment variable) is an explicit override: that
folder is used as it is, untouched.
"""
from __future__ import annotations

import contextlib
import os
import re
import subprocess
import time

ORG = "bromigos-org"
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
OWNER_NAME = re.compile(r"([A-Za-z0-9][A-Za-z0-9-]{0,38})/([A-Za-z0-9._-]{1,100})")


class RepoError(Exception):
    pass


def cache_root():
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, "bromigos", "repos")


def _overlay(key):
    try:
        import bromigos_private
    except ImportError:
        return ""
    return str(bromigos_private.get(key, "") or "")


def git(args, cwd=None, quiet=True):
    """(exit code, stdout) of one git command. Quiet ones keep git's words; a clone or fetch
    that may ask for a passphrase is not quiet (the terminal stays the user's)."""
    try:
        if quiet:
            p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=300,
                               stdin=subprocess.DEVNULL)
            return p.returncode, p.stdout.strip()
        p = subprocess.run(["git", *args], cwd=cwd, stdout=subprocess.PIPE, text=True, timeout=900)
        return p.returncode, (p.stdout or "").strip()
    except (OSError, subprocess.TimeoutExpired):
        return 1, ""


def _gh_protocol():
    try:
        p = subprocess.run(["gh", "config", "get", "git_protocol", "-h", "github.com"], capture_output=True,
                           text=True, timeout=10, stdin=subprocess.DEVNULL)
        return p.stdout.strip() if p.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _has_ssh_key(home):
    folder = os.path.join(home, ".ssh")
    try:
        return any(n.startswith("id_") and n.endswith(".pub") for n in os.listdir(folder))
    except OSError:
        return False


ADDRESS = re.compile(r"^(?:[a-z+]+://|[\w.-]+@[\w.-]+:)")


def set_address(name):
    """The full address the private overlay gives for `name` (repos.<name>, else repos.default), or ""."""
    own = _overlay(f"repos.{name}").strip()
    if own:
        return own if ADDRESS.match(own) else ""
    base = _overlay("repos.default").strip().rstrip("/")
    return f"{base}/{name}.git" if ADDRESS.match(base) else ""


def source(name, org=ORG, run=git, home=None, protocol=_gh_protocol):
    """Where to clone `name` from: the address the user's own git would use."""
    home = home or os.path.expanduser("~")
    given = set_address(name)
    if given:
        return given
    own = _overlay(f"repos.{name}").strip()
    if own:
        if OWNER_NAME.fullmatch(own):
            org, name = own.split("/", 1)
        else:
            code, url = run(["remote", "get-url", "origin"], cwd=os.path.expanduser(own))
            if code == 0 and url:
                return url
    checkout = os.path.join(home, "github.com", org, name)
    if os.path.isdir(os.path.join(checkout, ".git")) or os.path.isfile(os.path.join(checkout, ".git")):
        code, url = run(["remote", "get-url", "origin"], cwd=checkout)
        if code == 0 and url:
            return url
    if protocol() == "ssh" or (not protocol() and _has_ssh_key(home)):
        return f"git@github.com:{org}/{name}.git"
    return f"https://github.com/{org}/{name}.git"


def _age(seconds):
    seconds = max(0, int(seconds))
    for unit, size in (("day", 86400), ("hour", 3600), ("minute", 60)):
        if seconds >= size:
            n = seconds // size
            return f"{n} {unit}{'' if n == 1 else 's'}"
    return "less than a minute"


FETCHED = "bromigos-fetched"


def _fetched_at(path):
    """When the copy last reached origin: our own marker (a failed fetch rewrites FETCH_HEAD,
    so that one only counts for a clone that predates the marker), else the clone's HEAD."""
    for marker in (FETCHED, "FETCH_HEAD", "HEAD"):
        try:
            return os.path.getmtime(os.path.join(path, ".git", marker))
        except OSError:
            continue
    return None


def _mark(path):
    try:
        with open(os.path.join(path, ".git", FETCHED), "w"):
            pass
    except OSError:
        pass


@contextlib.contextmanager
def _locked(root, name):
    """One run at a time updates a copy (two commands at once wait for each other)."""
    os.makedirs(root, exist_ok=True)
    try:
        import fcntl
    except ImportError:  # pragma: no cover
        yield
        return
    with open(os.path.join(root, f".{name}.lock"), "w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def _default_branch(path, run):
    code, ref = run(["symbolic-ref", "--short", "refs/remotes/origin/HEAD"], cwd=path)
    # unknown, or gone from the server (a renamed default branch)
    if code != 0 or not ref or run(["rev-parse", "--verify", "--quiet", f"refs/remotes/{ref}"], cwd=path)[0] != 0:
        run(["remote", "set-head", "origin", "--auto"], cwd=path)
        code, ref = run(["symbolic-ref", "--short", "refs/remotes/origin/HEAD"], cwd=path)
    if code == 0 and ref.startswith("origin/"):
        return ref[len("origin/"):]
    for guess in ("main", "master"):
        if run(["rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{guess}"], cwd=path)[0] == 0:
            return guess
    return ""


def get(name, override="", env="", org=ORG, say=print, run=git, root=None, now=time.time, home=None,
        protocol=_gh_protocol):
    """The folder of `name`'s files, newest from origin. `override`: the command's own --NAME
    PATH; `env`: an environment variable that does the same. Raises RepoError when there is no
    copy and none can be made."""
    if not NAME.fullmatch(name):
        raise RepoError(f"{name!r} isn't a repository name")
    given = override or (os.environ.get(env, "") if env else "")
    if given:
        path = os.path.expanduser(given)
        if not os.path.isdir(path):
            raise RepoError(f"{path} is not a folder (given for the {name} repository)")
        return path
    root = root or cache_root()
    path = os.path.join(root, name)
    with _locked(root, name):
        if not os.path.exists(os.path.join(path, ".git")):
            if os.path.isdir(path) and os.listdir(path):
                raise RepoError(f"{path} is there but isn't a git clone: move it away, and bromigos fetches "
                                f"the {name} repository there itself")
            url = source(name, org, run, home, protocol)
            shown = re.sub(r"//[^/@]+@", "//", url)
            say(f"{name}: getting the repository from GitHub ({shown}), kept up to date in {path}")
            code, _ = run(["clone", "--quiet", url, path], quiet=False)
            if code != 0:
                raise RepoError(f"couldn't get the {name} repository from {shown} (git's own words are above). "
                                "It uses the same access your own git push and pull do")
            _mark(path)
            return path
        before = run(["rev-parse", "HEAD"], cwd=path)[1]
        at = _fetched_at(path)
        given = set_address(name)
        old = run(["config", "--get", "remote.origin.url"], cwd=path)[1]
        moved = bool(given) and old != given
        if moved:   # first, so a run stopped anywhere from here on leaves no default branch of the old server's
            run(["remote", "set-head", "origin", "--delete"], cwd=path)
        if moved and run(["remote", "set-url", "origin", given], cwd=path)[0] != 0:
            raise RepoError(f"couldn't point {path} at the {name} repository's new address")
        code, _ = run(["fetch", "--quiet", "--prune", "origin"], cwd=path, quiet=False)
        if code != 0:
            if moved:   # not reached: the next run moves it, and its default branch with it
                run(["remote", "set-url", "origin", old], cwd=path)
            how_old = f"from {_age(now() - at)} ago" if at else "of unknown age"
            say(f"{name}: couldn't reach GitHub; using the copy {how_old}")
            return path
        _mark(path)
        if moved and run(["remote", "set-head", "origin", "--auto"], cwd=path)[0] != 0:   # the new server's default branch
            run(["remote", "set-url", "origin", old], cwd=path)   # the next run moves it again, and asks again
            raise RepoError(f"couldn't learn the {name} repository's default branch from its new address")
        branch = _default_branch(path, run)
        if not branch:
            say(f"{name}: origin has no default branch to follow; using the copy as it is")
            return path
        code, _ = run(["checkout", "--quiet", "--force", "-B", branch, f"origin/{branch}"], cwd=path)
        if code != 0:
            raise RepoError(f"couldn't move {path} to origin/{branch}: remove that folder and bromigos "
                            "fetches it again")
        after = run(["rev-parse", "HEAD"], cwd=path)[1]
        if after != before:
            count = run(["rev-list", "--count", f"{before}..{after}"], cwd=path)[1] if before else ""
            new = f"{count} new commit{'' if count == '1' else 's'}" if count.isdigit() else "newest"
            say(f"{name}: brought up to date with origin/{branch} ({new}, at {after[:8]})")
        return path
