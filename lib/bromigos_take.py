"""Taking a ghost's work onto this computer, safely (docs/ghosts.md, "take and accept").

A ghost hands its work over as git commits: a git bundle (the file the ghost engine writes,
`branch.bundle`) or a branch at a git address. That work can hold files that run things on
the computer that opens it: Claude Code's and Codex's project settings (hooks, MCP servers,
permissions), the files that steer coding agents, direnv's `.envrc`, an editor's tasks,
git hook folders. `take` clones the work into a new folder with a sparse checkout that
leaves every such path out, at any depth, so they are never written to the disk; they stay
in git, listed, until `accept` turns the sparse checkout off and writes them.

Nothing from the work is run while it is fetched: the clone runs no hook of the work's
(git never copies hooks), recurses into no submodule, and refuses git's `ext::` transport.
"""
import json
import os
import re
import shutil
import subprocess

MARK = "bromigos-take.json"     # in the clone's .git: this folder was made by `take`
SCHEMA = 1

# What is held back until the work is accepted, matched at any depth. A folder is held
# whole. Each one either runs something on this computer when the folder is opened or a
# tool is started in it, or steers the coding agent that is opened there.
HELD_DIRS = (
    ".claude",          # Claude Code: settings.json (hooks, permissions, env), commands, agents, skills
    ".codex",           # Codex: config.toml (MCP servers, sandbox, approvals)
    ".cursor",          # Cursor: rules, MCP servers
    ".gemini",          # Gemini CLI: settings
    ".opencode",        # opencode: plugins, agents
    ".agents",          # skills shared by several agents
    ".vscode",          # tasks.json can run a task when the folder opens; settings
    ".devcontainer",    # a container definition and its commands
    ".husky",           # git hooks, installed by a package script
    ".githooks",        # git hooks, for a core.hooksPath set elsewhere
    ".mise",            # mise's tasks and hooks
)
HELD_FILES = (
    ".mcp.json",                # Claude Code's project MCP servers
    "CLAUDE.md", "CLAUDE.local.md",
    "AGENTS.md", "AGENTS.override.md",
    "GEMINI.md",
    ".cursorrules",
    "opencode.json", "opencode.jsonc",
    ".envrc",                   # direnv runs it on entering the folder
    "mise.toml", ".mise.toml",  # mise: env scripts and hooks
    ".pre-commit-config.yaml",  # the hooks pre-commit installs
)


class TakeError(Exception):
    """What to tell the person, and the exit code (2 a wrong source or folder, 4 couldn't fetch)."""

    def __init__(self, words, code=2):
        super().__init__(words)
        self.words = words
        self.code = code


def sparse_patterns():
    """The sparse checkout's patterns (git's non-cone mode, gitignore rules): everything,
    then each held name at any depth left out."""
    return ["/*"] + [f"!{d}/" for d in HELD_DIRS] + [f"!{f}" for f in HELD_FILES]


def git(args, cwd=None, check=True, given=None):
    """Run git with the work's own settings out of reach: no `ext::` transport, no
    submodule recursion, no terminal prompt for a sign-in."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    argv = ["git", "-c", "protocol.ext.allow=never", "-c", "submodule.recurse=false"] + args
    r = subprocess.run(argv, cwd=cwd, env=env, input=given, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise TakeError("git " + args[0] + " failed: " + (r.stderr.strip().splitlines() or ["no reason given"])[-1], 4)
    return r


_URL = re.compile(r"^(https?|ssh|git|file)://|^[\w.-]+@[\w.-]+:")


def is_address(source):
    return bool(_URL.match(source))


def default_folder(source):
    """git clone's own rule: the last part of the source, without `.bundle` or `.git`."""
    name = re.split(r"[/:]", source.rstrip("/"))[-1]
    for end in (".bundle", ".git"):
        if name.endswith(end) and len(name) > len(end):
            name = name[: -len(end)]
    name = re.sub(r"[^\w.-]", "-", name).strip(".-") or "ghost-work"
    return name


def check_source(source):
    if not source or source.startswith("-"):
        raise TakeError("name the work to take: a git bundle file or a git address")
    if source.startswith("ext::") or "::" in source.split("/")[0]:
        raise TakeError("that kind of git address can run a command; give a bundle file or an https or ssh address")
    if not is_address(source) and not os.path.isfile(source):
        raise TakeError(f"no such file: {source}")


def take(source, folder, branch=None):
    """Clone `source` into `folder` with every held path left out. Returns the record kept in
    the clone's .git: {schema, source, branch, head, held[]}."""
    check_source(source)
    if os.path.lexists(folder) and (not os.path.isdir(folder) or os.listdir(folder)):
        raise TakeError(f"{folder} is already there and isn't an empty folder; name another with --into")
    if branch is not None and (not branch or branch.startswith("-")):
        raise TakeError("--branch takes a branch name")
    made = not os.path.lexists(folder)
    try:
        clone = ["clone", "--no-checkout", "--no-recurse-submodules"]
        if branch:
            clone += ["--branch", branch]
        git(clone + ["--", os.path.abspath(source) if not is_address(source) else source, folder])
        if git(["rev-parse", "--verify", "--quiet", "HEAD^{commit}"], cwd=folder, check=False).returncode != 0:
            refs = git(["for-each-ref", "--format=%(refname:short)", "refs/remotes/origin"], cwd=folder).stdout.split()
            refs = [r.split("/", 1)[1] for r in refs if r != "origin/HEAD" and "/" in r]
            raise TakeError("the work names no branch to open; pick one with --branch"
                            + (": " + ", ".join(refs[:10]) if refs else ""))
        git(["sparse-checkout", "set", "--no-cone", "--stdin"], cwd=folder, given="\n".join(sparse_patterns()) + "\n")
        git(["checkout", "--quiet"], cwd=folder)
        record = {"schema": SCHEMA, "source": source, "branch": branch or current_branch(folder),
                  "head": git(["rev-parse", "HEAD"], cwd=folder).stdout.strip(), "held": held(folder)}
        with open(os.path.join(git_dir(folder), MARK), "w") as f:
            json.dump(record, f, indent=1)
        return record
    except BaseException:
        if made:
            shutil.rmtree(folder, ignore_errors=True)
        else:
            for name in os.listdir(folder):
                p = os.path.join(folder, name)
                if os.path.isdir(p) and not os.path.islink(p):
                    shutil.rmtree(p, ignore_errors=True)
                else:
                    os.unlink(p)
        raise


def git_dir(folder):
    return os.path.join(folder, ".git")


def current_branch(folder):
    r = git(["symbolic-ref", "--quiet", "--short", "HEAD"], cwd=folder, check=False)
    return r.stdout.strip() or None


def held(folder):
    """The files git keeps out of the folder (skip-worktree entries), in order."""
    out = git(["ls-files", "-t", "-z"], cwd=folder).stdout
    return sorted(e[2:] for e in out.split("\0") if e.startswith("S "))


def record_of(folder):
    """The record `take` left, or raise: only a folder `take` made is accepted."""
    path = os.path.join(git_dir(folder), MARK)
    if not os.path.isfile(path) or os.path.islink(path):
        raise TakeError(f"{folder} wasn't fetched by `bromigos ghosts take`, or was accepted already")
    with open(path) as f:
        return json.load(f)


def accept(folder):
    """Write the held files into the folder and drop the sparse checkout. Returns the list
    of what came back. Refuses when a file of that name is in the folder now: it would be
    overwritten by the ghost's."""
    rec = record_of(folder)
    # The list `take` recorded, not git's skip-worktree bits now: git drops the bit of a held
    # path once a file appears there, and that file is the one that would be replaced.
    back = sorted(set(rec.get("held", [])) | set(held(folder)))
    there = [p for p in back if os.path.lexists(os.path.join(folder, p))]
    if there:
        raise TakeError("these are in the folder now and would be replaced by the ghost's: "
                        + ", ".join(there[:5]) + ("…" if len(there) > 5 else "") + "; move them away first")
    git(["sparse-checkout", "disable"], cwd=folder)
    os.unlink(os.path.join(git_dir(folder), MARK))
    return back


ENGINES = ("claude", "codex")


def editor_argv(engine):
    """How each editor is opened on work that isn't accepted yet. Claude Code reads only the
    user's settings (`--setting-sources user`; the project's and the local ones are not
    loaded). Codex has no such switch: its project config (`.codex/`) is held back instead."""
    if engine == "claude":
        return ["claude", "--setting-sources", "user"]
    if engine == "codex":
        return ["codex"]
    raise TakeError(f"--engine takes {' or '.join(ENGINES)}")


def open_editor(engine, folder, run=subprocess.call):
    """Start the editor in `folder`. Returns its exit code, or None when it isn't installed."""
    argv = editor_argv(engine)
    exe = shutil.which(argv[0])
    if not exe:
        return None
    return run([exe] + argv[1:], cwd=folder)
