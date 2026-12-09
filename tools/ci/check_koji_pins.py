#!/usr/bin/env python3
"""Every file pinned from Fedora's Koji comes from a build Fedora released.

Koji keeps a build's files only while the build is tagged in a release or its updates
(f45, f44-updates, ...). A build that never leaves its -candidate tag is moved to the
trashcan by Koji's garbage collector and then deleted, its files with it. shim 16.1-10
was one: pinned on 2026-10-30 while it sat in f44-updates-candidate, deleted on
2026-12-09 08:00 UTC, and every packages run on main failed from then on
(bromigos-secureboot's source, a 404).

    tools/ci/check_koji_pins.py            the pins in the repo's files, checked against Koji
    tools/ci/check_koji_pins.py --offline  only that the shim pins agree with each other

Also: packaging/bromigos-secureboot/PKGBUILD and iso/secureboot/medium.sh pin the same
shim (the package, shimx64.efi and mmx64.efi), so the stick and an installed system boot
through the same one.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import urllib.request
import xmlrpc.client
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KOJI_HUB = "https://koji.fedoraproject.org/kojihub"
PIN = re.compile(r"https://kojipkgs\.fedoraproject\.org/packages/([^/\s\"'()]+)/([^/\s\"'()]+)/([^/\s\"'()]+)/[^\s\"'()]*")
# tags a build passes through before (or instead of) a release: none of them keeps it
TRANSIENT = re.compile(r"(-candidate|-pending|-testing|-signing-pending|-override)$|^trashcan$")
COMPLETE = 1  # koji.BUILD_STATES['COMPLETE']


def pins(root: Path = ROOT) -> dict[str, list[str]]:
    """Koji builds (name-version-release) pinned in the repo's tracked files, with where."""
    files = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], capture_output=True,
                           check=True).stdout.decode().split("\0")
    found: dict[str, list[str]] = {}
    # this check and its test name pins as examples (16.1-10's, deleted), not as sources
    own = {"tools/ci/check_koji_pins.py", "tools/ci/test_check_koji_pins.py"}
    for name in filter(None, files):
        path = root / name
        if name in own or not path.is_file():
            continue
        try:
            text = path.read_text()
        except (UnicodeDecodeError, OSError):
            continue
        if "kojipkgs.fedoraproject.org" not in text:
            continue
        # a PKGBUILD's ${_shimrel}: the file's own assignments filled in
        assigned = _vars(text)
        text = re.sub(r"\$\{?([A-Za-z_][A-Za-z0-9_]*)\}?", lambda v: assigned.get(v.group(1), v.group(0)), text)
        for m in PIN.finditer(text):
            if "$" in m.group(0):
                print(f"{name}: a Koji URL with a variable the file doesn't set: {m.group(0)}", file=sys.stderr)
                sys.exit(1)
            at = found.setdefault("-".join(m.groups()), [])
            if f"{name}: {m.group(0)}" not in at:
                at.append(f"{name}: {m.group(0)}")
    return found


def released(tags: list[str]) -> list[str]:
    """The tags that keep a build: a release or its updates, not a step on the way."""
    return [t for t in tags if not TRANSIENT.search(t)]


def problem(build: dict | None, tags: list[str]) -> str | None:
    if not build:
        return "Koji has no such build"
    if build.get("state") != COMPLETE:
        return f"the build isn't complete in Koji (state {build.get('state')}: deleted, failed or cancelled)"
    if not released(tags):
        shown = ", ".join(tags) or "no tag"
        return (f"Fedora never released it ({shown}): Koji deletes such a build, its files with it."
                " Pin a build tagged in a release or its updates")
    return None


def check_koji(found: dict[str, list[str]], hub=None, fetch=None) -> list[str]:
    hub = hub or xmlrpc.client.ServerProxy(KOJI_HUB, allow_none=True)
    fetch = fetch or _reachable
    errors = []
    for nvr, where in sorted(found.items()):
        build = hub.getBuild(nvr)
        tags = [t["name"] for t in hub.listTags(build["build_id"])] if build else []
        for line in where:
            why = problem(build, tags)
            if why is None and not fetch(line.split(": ", 1)[1]):
                why = "the file isn't there"
            if why:
                errors.append(f"{line}\n  {nvr}: {why}")
            else:
                print(f"ok {nvr} ({', '.join(released(tags))}): {line}")
    return errors


def _reachable(url: str) -> bool:
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "bromigos-ci"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status == 200
    except OSError:
        return False


def _vars(text: str) -> dict[str, str]:
    return {k: v.strip("'\"") for k, v in re.findall(r"^\s*([A-Za-z_][A-Za-z0-9_]*)=(\S+)", text, re.M)}


def shim_pins(root: Path = ROOT) -> list[str]:
    """packaging/bromigos-secureboot and iso/secureboot/medium.sh pin the same shim."""
    pkgbuild = (root / "packaging/bromigos-secureboot/PKGBUILD").read_text()
    medium = (root / "iso/secureboot/medium.sh").read_text()
    p, m = _vars(pkgbuild), _vars(medium)
    sums = re.search(r"sha256sums=\('([0-9a-f]{64})'", pkgbuild)
    rel = p.get("_shimrel", "")
    url_rel = re.search(r"shim-x64-(\S+)\.x86_64\.rpm$", m.get("SHIM_URL", ""))
    pairs = {
        "the release": (rel, url_rel and url_rel.group(1)),
        "the package's SHA-256": (sums and sums.group(1), m.get("SHIM_RPM_SHA256")),
        "shimx64.efi's SHA-256": (p.get("_shim_sha256"), m.get("SHIM_SHA256")),
        "mmx64.efi's SHA-256": (p.get("_mm_sha256"), m.get("MM_SHA256")),
    }
    errors = [f"shim: {what} differs: PKGBUILD {a!r}, medium.sh {b!r}"
              for what, (a, b) in pairs.items() if not a or a != b]
    if rel and f"/usr/lib/efi/shim/{rel}/" not in medium:
        errors.append(f"shim: medium.sh doesn't take the files from /usr/lib/efi/shim/{rel}/")
    return errors


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--offline", action="store_true", help="don't ask Koji")
    args = ap.parse_args(argv)
    errors = shim_pins()
    if not args.offline:
        found = pins()
        if not found:
            errors.append("no Koji pins found: the scan is broken")
        errors += check_koji(found)
    for e in errors:
        print(f"::error::{e}" if "GITHUB_ACTIONS" in os.environ else e, file=sys.stderr)
    if not errors:
        print("koji pins: all released, reachable and in agreement")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
