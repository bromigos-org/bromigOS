"""Which one company a session's tools are for (docs/coordinator-mcp.md, "One company to a session").

ghost starts one tool server for each folder a session or one of its jobs works in, and ghost.json says which company a
folder belongs to. So the server asks nobody: `bromigos mcp serve --folder-company` reads it there, and its tools then stay
in that company. The folders are read as ghost reads them (packages/transfer/src/mirror.js, `companyNamed`). Before them comes
one thing ghost doesn't look at there: the company of the copy of a repository a job works in (`repositories`). In a folder
nothing names, no company is guessed and none is read by itself: each call has to name one
(`seat` alone answers without: it says which companies the account is a member of, so that one can be named, and reads nothing of any).

A person opens another one for a while with `bromigos mcp open COMPANY`, at a terminal. That is a wall against
mistakes, not against intent: a program that makes itself a terminal gets through. What an account may read at all is
the store's to say, by its members.
"""
import json
import os
import re
import tempfile
import time

COMPANY = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
PERSONAL = "personal"                 # a folder of the person's own: no company
OPEN_S = 12 * 3600                    # how long an opened company stays open
OPEN_FILE = "bromigos-mcp-open.json"


class Unreadable(ValueError):
    """ghost.json is there and can't be read: whose the folder is can't be told, and isn't guessed."""


def _home(environ):
    return environ.get("HOME") or os.path.expanduser("~")


def _config(environ):
    path = os.path.join(environ.get("XDG_CONFIG_HOME") or os.path.join(_home(environ), ".config"), "ghost-shift", "ghost.json")
    try:
        with open(path, encoding="utf-8") as f:
            config = json.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        raise Unreadable(f"{path} couldn't be read ({type(e).__name__}), so the company of this folder isn't known") from None
    if not isinstance(config, dict):
        raise Unreadable(f"{path} isn't one JSON object, so the company of this folder isn't known")
    return config


def _within(folder, top):
    return folder == top or folder.startswith(top + os.sep)          # as ghost: "/" holds nothing but itself


def _repository(folder, environ):
    """(`folder`, in a worktree ghost made for a job, as the same folder of the repository it was made from, and that repository; else
    `folder` as it is, and None). It is the same folder by its name below the repository, and where the person's own checkout has a link
    by that name now isn't followed: the job's files are this repository's. The worktree's .git file names the repository, and counts only
    when it is a file of its own, no link to another's, and that repository, by a git folder of its own, names this very worktree. Where the person has no
    checkout, that is ghost's own copy of the repository (`mirror.git` in the copy's folder). A worktree whose repository can't be read,
    is gone, isn't named in a form known here or names another one is said (Unreadable), and so is a folder among the worktrees with no
    .git file to say whose it is: that isn't guessed, nor is a default company taken for it. (A repository inside a worktree, such as a submodule, has a .git file of its own: the worktree around it counts.)"""
    top = os.path.realpath(os.path.join(environ.get("XDG_STATE_HOME") or os.path.join(_home(environ), ".local", "state"), "ghost-shift", "worktrees"))
    at, other = folder, ""
    while at != top and _within(at, top):
        try:
            if os.path.islink(os.path.join(at, ".git")):
                raise Unreadable(f"{at}/.git is a link and no file of its own, so the company of this folder isn't known")
            with open(os.path.join(at, ".git"), encoding="utf-8") as f:
                kept = re.fullmatch(r"gitdir: ((.+)/((?:\.git|mirror\.git)/worktrees/[^/]+))", f.read().strip())
            other = other or at
        except (FileNotFoundError, NotADirectoryError, IsADirectoryError):
            kept = None                     # no worktree's top
        except Unreadable:
            raise
        except (OSError, ValueError) as e:
            raise Unreadable(f"{at}/.git couldn't be read ({type(e).__name__}), so the company of this folder isn't known") from None
        if kept:
            own, repository = os.path.join(at, kept[1]), os.path.realpath(os.path.join(at, kept[2]))       # git may write either from where it stands
            try:
                with open(os.path.join(own, "gitdir"), encoding="utf-8") as f:
                    named = os.path.join(own, f.read().strip())
                with open(os.path.join(own, "commondir"), encoding="utf-8") as f:
                    shared = os.path.realpath(os.path.join(own, f.read().strip()))
            except (OSError, ValueError) as e:
                raise Unreadable(f"the repository of {at} couldn't be read ({type(e).__name__}), so the company of this folder isn't known") from None
            if (os.path.realpath(os.path.dirname(named)), os.path.basename(named)) != (at, ".git"):
                raise Unreadable(f"the repository {at} says it is of doesn't name it, so the company of this folder isn't known")
            # Git's own folder for it has to be right there, with no link on the way: a link leads to another repository's, also to one further down in this one.
            if os.path.realpath(own) != os.path.join(repository, kept[3]) or shared != os.path.dirname(os.path.dirname(os.path.join(repository, kept[3]))):
                raise Unreadable(f"{at}/.git names {repository}, whose git folder is a link or belongs to another one, so the company of this folder isn't known")
            return os.path.normpath(os.path.join(repository, os.path.relpath(folder, at))), repository
        at = os.path.dirname(at)
    if other:
        raise Unreadable(f"{other}/.git names no repository in a form known here, so the company of this folder isn't known")
    if folder != top and _within(folder, top):
        raise Unreadable(f"{folder} is among the worktrees of ghost's jobs, and no .git file says of which repository, so the company of this folder isn't known")
    return folder, None


def company_of(folder, environ=os.environ):
    """The company of a session in `folder`, or None where nothing names one: the copy of a repository it is in, the longest
    of `companyFolders` that holds it (both as they really are; when none does, as they are written), GHOST_COMPANY, then ghost.json's own
    `company`. Where two entries name different companies for one real folder, ghost goes by how the session's folder was written. A server
    isn't told that, only where it really is, so it says so (Unreadable) and takes neither."""
    config, (real, repository), home, written = _config(environ), _repository(os.path.realpath(folder), environ), _home(environ), os.path.abspath(folder)

    def tops(key):
        """Where the folder an entry names really is; for a job's worktree also its place in the repository by name, whatever the checkout has there now."""
        at, inside = os.path.realpath(key), key
        while repository and inside != os.path.dirname(inside):
            if os.path.realpath(inside) == repository:
                return {at, os.path.normpath(os.path.join(repository, os.path.relpath(key, inside)))}
            inside = os.path.dirname(inside)
        return {at}

    def named(name):
        return name if isinstance(name, str) and COMPANY.fullmatch(name) else None
    copies = os.path.realpath(os.path.join(environ.get("XDG_DATA_HOME") or os.path.join(_home(environ), ".local", "share"), "ghost-shift", "repositories"))
    found = None
    if real != copies and _within(real, copies):
        entry = (config.get("repositories") or {}).get(os.path.relpath(real, copies).split(os.sep)[0])
        found = named(entry.get("company")) if isinstance(entry, dict) else None
    if not found:
        folders = config.get("companyFolders") if isinstance(config.get("companyFolders"), dict) else {}
        rows = [(os.path.abspath(os.path.join(home, key[2:]) if key.startswith("~/") else home if key == "~" else key), name) for key, name in folders.items() if named(name)]
        rows.sort(key=lambda row: -len(row[0]))
        holds = [(top, name) for key, name in rows for top in tops(key) if _within(real, top)]
        nearest = {name for top, name in holds if top == max((h[0] for h in holds), key=len)}
        if len(nearest) > 1:
            raise Unreadable(f"ghost.json names {' and '.join(sorted(nearest))} for one folder, so the company of this folder isn't known")
        found = nearest.pop() if nearest else next((name for key, name in rows if _within(written, key)), None)
    found = found or named(environ.get("GHOST_COMPANY")) or named(config.get("company"))
    return None if found == PERSONAL else found


def _open_path(environ):
    return os.path.join(environ.get("XDG_STATE_HOME") or os.path.join(_home(environ), ".local", "state"), OPEN_FILE)


def opened(environ=os.environ, clock=time.time):
    """{company: until} a person has open now, in every session of this computer. None where there is no file; one that can't be read is said
    (Unreadable), and opens nothing either."""
    path = _open_path(environ)
    try:
        with open(path, encoding="utf-8") as f:
            kept = json.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        raise Unreadable(f"{path}, which says what a person opened, couldn't be read ({type(e).__name__})") from None
    if not isinstance(kept, dict):
        raise Unreadable(f"{path}, which says what a person opened, isn't one JSON object")
    return {c: until for c, until in kept.items() if isinstance(until, (int, float)) and clock() < until <= clock() + OPEN_S}


def open_for_a_while(company, environ=os.environ, clock=time.time):
    """Opens `company` for OPEN_S from now; the time it ends. A damaged file is written anew, with this one alone."""
    until, path = int(clock()) + OPEN_S, _open_path(environ)
    try:
        others = opened(environ, clock)
    except Unreadable:
        others = {}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix="." + OPEN_FILE)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({**others, company: until}, f)
    os.replace(tmp, path)
    return until
