"""Which of the repository's files a job on a machine of its own really opened (docs/ci-runners.md, "On our own git server").

Such a job starts only when a file on its short list changes, so the list has to be whole. start.sh puts this module into the
system the job runs in, where every Python loads it as it starts and calls `watch`. In the job's last step

    loaded.py check       with PATHS, the job's list, as JSON

fails when one of those files isn't on the list. A file a test installed elsewhere first is known by its content. What it
doesn't see: a file that only a shell script or systemd reads, and a Python that is started without its site packages or can't
write to /lab. Those have to be on the list by hand (tools/ci/forge_checks.py, SHORT).
"""
import hashlib
import json
import os
import re
import subprocess
import sys

SEEN, WORK, SOURCE = "/lab/loaded", "/home/runner/work/", "/lab/src"
ROOTS = (WORK, "/usr/lib/bromigos/", "/usr/share/bromigos/", "/usr/share/bromigos-board/")


def watch(out=SEEN, roots=ROOTS):
    known = set()

    def opened(event, args):
        if event != "open" or not args or not isinstance(args[0], str) or (len(args) > 2 and isinstance(args[2], int) and args[2] & (os.O_WRONLY | os.O_RDWR)):
            return
        path = os.path.abspath(args[0]) if args[0] not in known else ""
        if path in known or not path.startswith(roots):
            return
        known.update((path, args[0]))
        try:
            handle = os.open(f"{out}/{os.getpid()}", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
            os.write(handle, path.encode() + b"\n")
            os.close(handle)
        except OSError:
            pass
    sys.addaudithook(opened)


def names(paths, blobs, work=WORK):
    """The repository's own names of these paths. `blobs`: {what git calls a content: [names with it]}."""
    ours, found = {name for of in blobs.values() for name in of}, {}
    for path in paths:
        path = re.sub(r"__pycache__/([^/]+?)\.cpython-\d+(?:\.opt-\d)?\.pyc$", r"\1.py", path)
        if path.startswith(work):
            if path[len(work):] in ours:
                found[path] = [path[len(work):]]
            continue
        try:
            with open(path, "rb") as handle:
                data = handle.read()
        except OSError:
            continue
        same = blobs.get(hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest())
        if same:
            found[path] = same
    return found


def check(wanted):
    sys.path.insert(0, os.path.join(SOURCE, ".forgejo"))
    from which import chosen
    blobs = {}
    for line in subprocess.run(["git", "-c", "safe.directory=*", "-C", SOURCE, "ls-tree", "-r", "HEAD"], capture_output=True, text=True, check=True).stdout.splitlines():
        about, _, name = line.partition("\t")
        blobs.setdefault(about.split()[2], []).append(name)
    paths = set()
    for name in os.listdir(SEEN):
        with open(os.path.join(SEEN, name), encoding="utf-8") as handle:
            paths.update(handle.read().splitlines())
    found = names(paths, blobs)
    missing = sorted({same[0] for same in found.values() if not any(chosen(wanted, name) for name in same)})
    for name in missing:
        print(f"::error::this job opens {name}, and its list doesn't have it: a change of that file would land without this job. Add it to SHORT in tools/ci/forge_checks.py")
    if not found:
        print("::error::no Python here opened a file of the repository: either nothing was tested, or this didn't see it")
    print(f"{len(found)} file(s) of the repository opened, {len(missing)} of them not on the list")
    return 1 if missing or not found else 0


if __name__ == "__main__":
    sys.exit(check(json.loads(os.environ["PATHS"])))
