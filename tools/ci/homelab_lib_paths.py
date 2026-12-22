#!/usr/bin/env python3
"""Which modules of lib/ the homelab tests can load: every module that homelab/ (its code, its commands, its tests),
server/bromigos-server and tests/mascot import by name, and every lib module those import in turn. The
homelab-tests workflow runs on a change to exactly these (and not on every change under lib/, 22 Dec 2026).

  python3 tools/ci/homelab_lib_paths.py           the list, one `lib/<module>.py` a line
  python3 tools/ci/homelab_lib_paths.py --check   exit 1 when the workflow's lib paths aren't that list
"""
from __future__ import annotations

import ast
import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
WORKFLOW = REPO / ".github" / "workflows" / "homelab-tests.yml"
# what the homelab-tests workflow runs, apart from lib/ itself (its own paths)
ROOTS = ["homelab", "server/bromigos-server", "tests/mascot"]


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


def imported(path: pathlib.Path) -> set[str]:
    """The top-level names a file imports, anywhere in it (inside functions too)."""
    try:
        tree = ast.parse(path.read_bytes(), filename=str(path))
    except (SyntaxError, ValueError):
        return set()
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names.add(node.module.split(".")[0])
    return names


def needed() -> list[str]:
    lib = {p.stem: p for p in (REPO / "lib").glob("*.py")}
    todo = set()
    for root in ROOTS:
        for path in python_files(REPO / root):
            todo |= imported(path) & lib.keys()
    seen: set[str] = set()
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        todo |= imported(lib[name]) & lib.keys()
    return sorted(f"lib/{name}.py" for name in seen)


def in_workflow() -> list[str]:
    """The workflow's lib/ paths, from both its pull_request and its push lists."""
    lists = re.findall(r'^\s+- "(lib/[^"]*)"', WORKFLOW.read_text(), re.M)
    return lists


def main(argv: list[str]) -> int:
    want = needed()
    if "--check" not in argv:
        print("\n".join(want))
        return 0
    have = in_workflow()
    half = len(have) // 2
    lists = [have[:half], have[half:]]
    if len(have) % 2 or any(sorted(set(x)) != want for x in lists):
        print(f"{WORKFLOW.relative_to(REPO)}: its lib/ paths aren't the modules the homelab tests load. "
              "Run: python3 tools/ci/homelab_lib_paths.py, and put that list under both pull_request and push.", file=sys.stderr)
        missing = sorted(set(want) - set(have))
        extra = sorted(set(have) - set(want))
        if missing:
            print("  missing: " + ", ".join(missing), file=sys.stderr)
        if extra:
            print("  not needed: " + ", ".join(extra), file=sys.stderr)
        return 1
    print(f"{WORKFLOW.relative_to(REPO)}: lib/ paths match ({len(want)} modules)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
