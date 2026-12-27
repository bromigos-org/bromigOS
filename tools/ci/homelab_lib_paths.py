#!/usr/bin/env python3
"""What the homelab tests load from outside their own folders, so the homelab-tests workflow runs on a change to
exactly that (22 Dec 2026: it ran on every change under lib/):

- every lib/ module that homelab/ (its code, its commands, its tests), server/bromigos-server and tests/mascot
  import, by an import statement or by importlib.import_module("name") / __import__("name") with a fixed name, and
  every lib/ module those import in turn;
- every other file of this repository those read as text by a fixed path: a string such as
  "lib/bromigos_ghosts.py" or "bin/bromigos-connect", or os.path.join(REPO, "docs", "x.md") and REPO / "docs" / "x.md".

  python3 tools/ci/homelab_lib_paths.py           the list, one path a line
  python3 tools/ci/homelab_lib_paths.py --check   exit 1 when the workflow's list isn't that list
"""
from __future__ import annotations

import ast
import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
WORKFLOW = REPO / ".github" / "workflows" / "homelab-tests.yml"
# what the homelab-tests workflow runs, its own paths: what is in them needs no line of its own
ROOTS = ["homelab", "server/bromigos-server", "tests/mascot"]
OWN = ("homelab/", "server/bromigos-server", "tests/mascot/", "packaging/bromigos-homelab/", "packaging/bromigos-lab/")
# the workflow's list this tool keeps: from the line after this comment to the tool's own line
START = "# the lib/ modules the homelab code and tests load"
END = '- "tools/ci/homelab_lib_paths.py"'


def python_files(root: pathlib.Path):
    paths = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    for p in paths:
        if p.suffix == ".py":
            yield p
        elif not p.suffix and p.stat().st_size < 4_000_000:
            try:
                with open(p, "rb") as f:
                    first = f.readline()
            except OSError:
                continue
            if first.startswith(b"#!") and b"python" in first:
                yield p


def parse(path: pathlib.Path):
    try:
        return ast.parse(path.read_bytes(), filename=str(path))
    except (SyntaxError, ValueError):
        return None


def _text(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def imported(path: pathlib.Path) -> set[str]:
    """The top-level names a file imports, anywhere in it: import statements, and importlib.import_module("name")
    or __import__("name") with a fixed name."""
    tree = parse(path)
    if tree is None:
        return set()
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names.add(node.module.split(".")[0])
        elif isinstance(node, ast.Call) and node.args:
            called = node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id if isinstance(node.func, ast.Name) else None
            name = _text(node.args[0])
            if called in ("import_module", "__import__") and name:
                names.add(name.split(".")[0])
    return names


# The names a test gives the repository's top folder: a path joined onto one of these is a path of the repository.
TOP = {"REPO", "ROOT", "REPO_ROOT", "TOP"}


def _top(node) -> bool:
    return isinstance(node, ast.Name) and node.id in TOP


def _joined(node) -> str | None:
    """os.path.join(REPO, "a", "b") or REPO / "a" / "b", with fixed parts: "a/b"."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "join" and len(node.args) > 1 and _top(node.args[0]):
        parts = [_text(arg) for arg in node.args[1:]]
        return "/".join(parts) if all(parts) else None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        parts = []
        while isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div) and _text(node.right):
            parts.insert(0, _text(node.right))
            node = node.left
        return "/".join(parts) if parts and _top(node) else None
    return None


def _elsewhere(tree) -> set[int]:
    """The strings joined onto a folder that isn't this repository's top: tmp / ".github/workflows", os.path.join(HERE, "x/y").
    Until 25 Dec 2026 a test that made that folder in its temp folder had every workflow file on the list."""
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div) and isinstance(node.left, ast.Name) and not _top(node.left):
            found.add(id(node.right))
        elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "join" and len(node.args) > 1
              and isinstance(node.args[0], ast.Name) and not _top(node.args[0])):
            found.update(id(arg) for arg in node.args[1:])
    return found


def read_paths(path: pathlib.Path) -> set[str]:
    """Files of this repository a file names by a fixed path (outside the workflow's own folders)."""
    tree = parse(path)
    if tree is None:
        return set()
    found, elsewhere = set(), _elsewhere(tree)
    for node in ast.walk(tree):
        text = _text(node) if id(node) not in elsewhere else None
        # a plain string names a path only with a folder in it ("bin/x"); joined onto the top, any name is one
        for candidate in ((text if text and "/" in text else None), _joined(node)):
            if not candidate or " " in candidate or candidate.startswith("/") or candidate.split("/")[0] == ".git":
                continue
            candidate = candidate.rstrip("/")
            target = REPO / candidate
            if candidate.startswith(OWN) or ".." in candidate.split("/") or candidate.startswith("./") or not target.exists():
                continue
            if target.is_dir():
                if "/" not in candidate:
                    continue            # a whole top folder (lib/, docs/): only what is named in it counts
                found.add(f"{candidate}/**")
            else:
                found.add(candidate)
    return found


def needed() -> list[str]:
    lib = {p.stem: p for p in (REPO / "lib").glob("*.py")}
    todo, files = set(), set()
    for root in ROOTS:
        for path in python_files(REPO / root):
            todo |= imported(path) & lib.keys()
            files |= read_paths(path)
    seen: set[str] = set()
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        todo |= imported(lib[name]) & lib.keys()
    files.discard("tools/ci/homelab_lib_paths.py")       # listed after the list, as its end
    return sorted({f"lib/{name}.py" for name in seen} | files)


def in_workflow() -> list[list[str]]:
    """The workflow's lists this tool keeps (pull_request's and push's), in order."""
    lists, current = [], None
    for line in WORKFLOW.read_text().splitlines():
        stripped = line.strip()
        if stripped.startswith(START):
            current = []
            lists.append(current)
        elif current is not None and stripped == END:
            current = None
        elif current is not None and stripped.startswith('- "'):
            current.append(re.fullmatch(r'- "([^"]*)"', stripped).group(1))
    return lists


def main(argv: list[str]) -> int:
    want = needed()
    if "--check" not in argv:
        print("\n".join(want))
        return 0
    lists = in_workflow()
    if len(lists) != 2 or any(sorted(have) != want for have in lists):
        print(f"{WORKFLOW.relative_to(REPO)}: its list isn't what the homelab tests load. Run: python3 tools/ci/homelab_lib_paths.py, "
              "and put that list under both pull_request and push.", file=sys.stderr)
        have = set(lists[0]) if lists else set()
        if missing := sorted(set(want) - have):
            print("  missing: " + ", ".join(missing), file=sys.stderr)
        if extra := sorted(have - set(want)):
            print("  not needed: " + ", ".join(extra), file=sys.stderr)
        return 1
    print(f"{WORKFLOW.relative_to(REPO)}: the list matches ({len(want)} paths)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
