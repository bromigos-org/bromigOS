#!/usr/bin/env python3
"""Every container image CI starts comes from a registry that needs no login, and pulls.

On 2026-12-16 from about 20:17 UTC every job on GitHub's runners that started in
`archlinux:base` or `archlinux:base-devel` failed before its first step: the runner's
`docker pull` of Docker Hub's image answered "unauthorized: incorrect username or
password", then "too many failed login attempts". No workflow passed any Docker Hub
credentials (no `container.credentials`, no `docker login`): the credentials Docker Hub
refused were the runner's own, which no change of ours could mend. A plain `docker run
koalaman/shellcheck` in a step failed the same way. So CI no longer pulls from Docker Hub:
Arch Linux's own images on GHCR (ghcr.io/archlinux/archlinux, published by the Arch
Linux project, daily), Docker's official images through Amazon's public mirror
(public.ecr.aws/docker/library), ShellCheck as its release binary
(.github/scripts/shellcheck.sh). image-pulls.yml runs this script.

  image_pulls.py list    the images, one per line, with where each is named
  image_pulls.py lint    fail if a workflow, a CI script or a Containerfile names a
                         Docker Hub image (no registry, or docker.io)
  image_pulls.py pull    pull each image with this runner's own Docker set-up, as a job
                         container is pulled; fail, naming the image and the registry's
                         answer, when one does not pull. Then say (never fail) whether
                         Docker Hub still refuses this runner, and whether the runner's
                         Docker config carries Docker Hub credentials (their names only)

Standard library only.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Where CI names images: the workflows, the scripts they run that start containers, and every
# Containerfile/Dockerfile (CI builds the board, mcp and brodec-lab images; the lab builds the rest).
SCANNED = [".github/workflows/*.yml", ".github/workflows/*.yaml", ".github/scripts/*.sh", "iso/*.sh",
           "iso/fieldkit/*.sh", "packaging/ci/*.sh"]
BUILD_FILES = ("Containerfile", "Dockerfile")
SKIP_DIRS = {".git", "node_modules", "target", "dist", "build", ".venv"}

# `container: X`, `image: X` (a job's container or a service), `FROM X`
KEYED = re.compile(r"^[ \t]*(?:-[ \t]*)?(?:container|image)[ \t]*:[ \t]*['\"]?([^\s'\"#|>]+)", re.M)
FROM = re.compile(r"^\s*FROM\s+(?:--platform=\S+\s+)?(\S+)", re.M | re.I)
# an image with an explicit registry this policy allows, anywhere in a line (`docker run ... IMAGE`);
# this repository's own images and charts are what CI publishes, never what it starts in
OWN = re.compile(r"^ghcr\.io/bromigos-org/")
ALLOWED_REGISTRIES = ("ghcr.io", "public.ecr.aws", "quay.io", "registry.archlinux.org")
EXPLICIT = re.compile(r"(?<![\w./-])((?:" + "|".join(re.escape(r) for r in ALLOWED_REGISTRIES)
                      + r")/[a-z0-9._/-]+(?::[\w.-]+)?(?:@sha256:[0-9a-f]{64})?)")
# a Docker Hub image named in a command line: docker.io/..., or a bare official image with a tag
HUB_IN_TEXT = re.compile(r"(?<![\w./-])((?:docker\.io/|index\.docker\.io/|registry-1\.docker\.io/)[a-z0-9._/-]+(?::[\w.-]+)?"
                         r"|(?:archlinux|ubuntu|debian|fedora|alpine|busybox|koalaman/shellcheck):[\w.-]+(?:@sha256:[0-9a-f]{64})?)"
                         r"(?![\w./-])")


def registry_of(ref: str) -> str:
    """The registry an image reference pulls from, as Docker reads it."""
    first, slash, _ = ref.partition("/")
    if slash and ("." in first or ":" in first or first == "localhost"):
        return first
    return "docker.io"


def is_hub(ref: str) -> bool:
    return registry_of(ref) in ("docker.io", "index.docker.io", "registry-1.docker.io")


def _files() -> list[Path]:
    seen: list[Path] = []
    for pattern in SCANNED:
        seen.extend(sorted(ROOT.glob(pattern)))
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            if name.startswith(BUILD_FILES):
                seen.append(Path(dirpath) / name)
    return list(dict.fromkeys(seen))


def _code_lines(text: str):
    """(line number, line) for each line that is not a comment: a command can name an image anywhere."""
    for number, line in enumerate(text.splitlines(), 1):
        if not line.lstrip().startswith("#"):
            yield number, line


def references(files=None) -> list[tuple[str, str, int]]:
    """(image, file, line) for every image a scanned file names; `${{ }}` expressions and local builds skipped."""
    out: list[tuple[str, str, int]] = []
    for path in files or _files():
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        rel = str(path.relative_to(ROOT)) if path.is_absolute() and ROOT in path.parents else str(path)
        build_file = path.name.startswith(BUILD_FILES)
        found: dict[tuple[str, int], None] = {}

        def add(ref: str, offset: int):
            ref = ref.strip().rstrip(",;)")
            if not ref or "${" in ref or "$(" in ref or ref.startswith("$"):
                return
            found[(ref, text.count("\n", 0, offset) + 1)] = None

        if build_file:
            stages = set()
            for m in FROM.finditer(text):
                ref = m.group(1)
                tail = text[m.end(): text.find("\n", m.end()) if "\n" in text[m.end():] else len(text)]
                alias = re.match(r"\s+AS\s+(\S+)", tail, re.I)
                if ref.lower() != "scratch" and ref not in stages:
                    add(ref, m.start(1))
                if alias:
                    stages.add(alias.group(1))
        elif path.suffix in (".yml", ".yaml"):
            for m in KEYED.finditer(text):
                add(m.group(1), m.start(1))
        starts = [0]
        for line in text.splitlines(keepends=True):
            starts.append(starts[-1] + len(line))
        for number, line in _code_lines(text):
            for m in EXPLICIT.finditer(line):
                if not OWN.match(m.group(1)):
                    add(m.group(1), starts[number - 1])
            for m in HUB_IN_TEXT.finditer(line):
                add(m.group(1), starts[number - 1])
        out.extend((ref, rel, line) for ref, line in found)
    return out


def lint(refs) -> list[str]:
    problems = []
    for ref, where, line in refs:
        if is_hub(ref):
            problems.append(f"{where}:{line}: {ref} is a Docker Hub image. GitHub's runners pull it with credentials of "
                            "their own that Docker Hub refused on 2026-12-16; use ghcr.io/archlinux/archlinux:<tag> for Arch, "
                            "public.ecr.aws/docker/library/<name>:<tag> for Docker's official images (same digests), or a "
                            "release binary (.github/scripts/shellcheck.sh)")
    return problems


AUTH = re.compile(r"unauthorized|incorrect username or password|authentication required|denied|too many failed login", re.I)
LIMIT = re.compile(r"toomanyrequests|rate limit", re.I)


def explain(ref: str, output: str) -> str:
    registry = registry_of(ref)
    answer = next((line.strip() for line in reversed(output.splitlines()) if line.strip()), "no answer")
    if AUTH.search(output):
        why = (f"{registry} refused this runner's credentials. The workflows pass none, so they are the runner's own "
               f"(its Docker config, below). Pull from a registry that needs no login")
    elif LIMIT.search(output):
        why = f"{registry} is rate-limiting this runner"
    else:
        why = f"{registry} did not serve it"
    return f"{ref}: {why}. The registry answered: {answer}"


def docker_config_report() -> list[str]:
    """Which registries the runner's Docker client holds credentials for: names only, never a value."""
    out = []
    home = Path(os.environ.get("DOCKER_CONFIG") or Path.home() / ".docker")
    config = home / "config.json"
    if not config.exists():
        out.append(f"{config}: none (Docker pulls anonymously)")
    else:
        try:
            data = json.loads(config.read_text())
        except (OSError, ValueError) as error:
            return [f"{config}: unreadable ({error.__class__.__name__})"]
        auths = sorted((data.get("auths") or {}).keys())
        helpers = data.get("credHelpers") or {}
        out.append(f"{config}: auths for {', '.join(auths) or 'no registry'}; credsStore "
                   f"{data.get('credsStore') or 'none'}; credHelpers for {', '.join(sorted(helpers)) or 'no registry'}")
    daemon = Path("/etc/docker/daemon.json")
    if daemon.exists():
        try:
            mirrors = json.loads(daemon.read_text()).get("registry-mirrors") or []
            out.append(f"{daemon}: registry mirrors {', '.join(mirrors) or 'none'}")
        except (OSError, ValueError):
            out.append(f"{daemon}: unreadable")
    return out


# A registry's rate limit is not a missing image: the pull is tried again, a little apart
# (2026-12-16: public.ecr.aws answered "toomanyrequests: Rate exceeded" to one run on main,
# and that red run held the release for five days).
LIMIT_WAITS = (30, 60, 120)
# All the waiting one run may do, across every image: the job's 20 minutes must still see each image
# tried and the failures reported.
LIMIT_BUDGET_S = 300


def pull_one(ref: str, run=None, sleep=None, budget=None) -> tuple[int, str]:
    """docker pull, again after each of LIMIT_WAITS seconds while the registry rate-limits and the
    run's shared budget (a one-item list of seconds left) lasts."""
    run = run or (lambda: docker("pull", "--quiet", ref))
    sleep = sleep or time.sleep
    budget = budget if budget is not None else [LIMIT_BUDGET_S]
    code, output = run()
    for wait in LIMIT_WAITS:
        if code == 0 or not LIMIT.search(output):
            break
        if wait > budget[0]:
            print(f"rate-limited {ref}; this run's {LIMIT_BUDGET_S} s of waiting is spent", flush=True)
            break
        budget[0] -= wait
        print(f"rate-limited {ref}; trying again in {wait} s", flush=True)
        sleep(wait)
        code, output = run()
    return code, output


def docker(*args: str) -> tuple[int, str]:
    run = subprocess.run(["docker", *args], capture_output=True, text=True, timeout=900)
    return run.returncode, (run.stdout + run.stderr)


def annotate(kind: str, title: str, message: str) -> None:
    message = message.replace("%", "%25").replace("\r", "").replace("\n", "%0A")
    print(f"::{kind} title={title}::{message}", flush=True)


def summary(lines: list[str]) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")


def pull(refs) -> int:
    images: dict[str, list[str]] = {}
    for ref, where, line in refs:
        if not is_hub(ref):
            images.setdefault(ref, []).append(f"{where}:{line}")
    failed, report = [], ["### Images CI starts", ""]
    budget = [LIMIT_BUDGET_S]
    for ref, places in sorted(images.items()):
        code, output = pull_one(ref, budget=budget)
        if code == 0:
            print(f"ok      {ref}", flush=True)
            report.append(f"- ok `{ref}`")
        else:
            failed.append(ref)
            text = explain(ref, output) + f" (named at {', '.join(places[:3])}{' and more' if len(places) > 3 else ''})"
            annotate("error", "An image CI starts does not pull", text)
            report.append(f"- **failed** `{ref}`: {text}")
    # Docker Hub itself: what a job naming archlinux:base would get here. Reported, never a failure:
    # CI does not pull from it any more.
    code, output = docker("pull", "--quiet", "docker.io/library/hello-world:latest")
    hub = "Docker Hub serves this runner" if code == 0 else explain("docker.io/library/hello-world:latest", output)
    (print if code == 0 else lambda m: annotate("warning", "Docker Hub refuses this runner", m))(hub)
    config = docker_config_report()
    for line in config:
        print(line)
    report += ["", "### Docker Hub from this runner", "", f"- {hub}", *[f"- {line}" for line in config]]
    summary(report)
    if failed:
        print(f"\n{len(failed)} of {len(images)} images did not pull: {', '.join(failed)}", file=sys.stderr)
        return 1
    print(f"\nall {len(images)} images pulled")
    return 0


def main(argv: list[str]) -> int:
    command = argv[1] if len(argv) > 1 else "lint"
    refs = references()
    if command == "list":
        for ref, where, line in sorted(refs):
            print(f"{ref}\t{where}:{line}")
        return 0
    if command == "lint":
        problems = lint(refs)
        for problem in problems:
            where, _, rest = problem.partition(": ")
            file, _, line = where.rpartition(":")
            print(f"::error file={file},line={line},title=A Docker Hub image in CI::{rest}")
        print(f"{len(refs)} image references, {len(problems)} from Docker Hub")
        return 1 if problems else 0
    if command == "pull":
        problems = lint(refs)
        if problems:
            print("\n".join(problems), file=sys.stderr)
        return pull(refs) or (1 if problems else 0)
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
