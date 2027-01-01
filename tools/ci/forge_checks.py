#!/usr/bin/env python3
"""The checks on our own git server, made from GitHub's workflows (docs/ci-runners.md, "On our own git server").

    python3 tools/ci/forge_checks.py write    makes .forgejo/workflows/lab-checks.yml anew
    python3 tools/ci/forge_checks.py          exit 1 when that file isn't what this makes, or a job has no answer here

There is one file there, on purpose: which of its jobs run is chosen inside it (.forgejo/which.py). The steps are GitHub's own,
so both sides test the same. Every job that GitHub runs on a pull request is either in that file or in LEFT below, with the
reason: a new one that is in neither fails here, so none is dropped unseen.

What a job tests is its workflow's own `paths`. Two kinds say it more closely, since they take long or need a machine:
SHORT (from the imports of what they run) and PACKAGES.

Needs PyYAML.
"""
from __future__ import annotations

import ast
import json
import pathlib
import re
import sys

import yaml

REPO = pathlib.Path(__file__).resolve().parents[2]
OUT = REPO / ".forgejo" / "workflows" / "lab-checks.yml"
# Arch's image, as GitHub's files name it, and the same one (its digest too) where our server's machines get it: they have a cache of Docker Hub.
ARCH, ARCH_HERE = "ghcr.io/archlinux/archlinux:", "docker.io/archlinux/archlinux:"

# (workflow, job): why it stays at GitHub, where it runs after the change has landed or by hand.
MAC, KVM = "a Mac: ours has none", "starts whole installed systems in virtual machines, up to five hours: GitHub's machine, on main"
LEFT = {
    ("mcp-standalone", "which"): "no check: it says whether the two Mac jobs run before a change lands",
    ("mcp-standalone", "build"): MAC,
    ("mcp-standalone", "install"): MAC,
    ("iso", "plan"): KVM,
    ("iso", "build"): KVM,
    ("image-pulls", "pull"): "asks whether GitHub's own machine gets every image",
    ("image-pulls", "pull-paid"): "asks the same of the paid machine",
    ("release", "release"): "no check: it starts when a release's pull request has been merged",
    ("release", "aur-lab"): "no check: a part of the release",
    ("rerun-stopped", "rerun"): "no check: it starts another run's stopped job again, at GitHub",
    ("assets", "blocked"): "switched off at GitHub on 3 December 2026",
    ("assets", "lab-only"): "switched off at GitHub on 3 December 2026",
}
# Tested by the three that run on every change, and by no other: a change of these alone starts nothing more.
ALWAYS = {("media", "manifest"), ("every-test-runs", "check")}
ELSEWHERE = [".github/workflows/**", ".github/scripts/**", "docs/images/**", "media.toml", "media.lock.json", "tools/media/**", "tools/screenshots/**",
             "tools/ci/forge_checks.py", "tools/ci/test_forge_checks.py", "tools/ci/tests_run.py", "tools/ci/test_tests_run.py", "tools/ci/tests-not-in-ci.txt"]

HL = "homelab/lib/bromigos_homelab/"
LAB_START = ("homelab/bin/bromigos-lab", "bin/bromigos-activity", "lib/bromigos_backups.py", "lib/bromigos_backup_drive.py",
             *(f"{HL}{name}.py" for name in ("labapps", "localprovision", "labbackup", "hardware", "studio", "provision", "reach")))
LAB_READS = ("homelab/share/lab/jobs.toml", "core/crates/bromigos-art/workflows/**", "lib/bromigos_notify.py")
# The jobs on a machine of their own: (what starts, only what those load as they start, and what else they read).
# Each writes down which files it really loaded and fails when one isn't here (.forgejo/machine/loaded.py).
SHORT = {
    ("ghosts-tests", "builder-scopes"): (("lib/bromigos_area.py", "lib/bromigos_builders.py"), False, ("tests/ghosts/test_area.py", "packaging/bromigos-core/bromigos-builders-host.service.d/**")),
    ("ghosts-tests", "site-browser"): (("lib/bromigos_site_connect.py",), False, ("tests/ghosts/test_site_browser.py", "tools/ci/tmpguard.py", "tools/ci/skips-allowed.txt")),
    ("homelab-tests", "apps"): (LAB_START, True, (*LAB_READS, "homelab/tests/apps-integration.sh", "homelab/tests/fixtures/apps-integration/**")),
    ("homelab-tests", "databases"): (LAB_START, True, (*LAB_READS, "homelab/tests/apps-databases.sh", "homelab/share/provision-catalogue.toml", "homelab/share/quadlet/**")),
    ("board-tests", "integration"): (
        ("board/bin/bromigos-board", "bin/bromigos-activity", "lib/bromigos_labjobs.py", *(f"{HL}{name}.py" for name in ("provcatalog", "localprovision", "fleet", "shift"))), True,
        ("board/bin/**", "board/lib/**", "board/caddy/**", "board/systemd/**", "board/placeholder/**", "board/*.sysusers", "board/*.tmpfiles", "board/tests/board-integration.sh",
         "board/tests/fixtures/**", "lib/bromigos_alerts*.py", "homelab/share/provision-catalogue.toml")),
    # The image's own files. A change of the server's code runs its unit tests before it lands. In the image it is tested at
    # GitHub, after it has landed and before that image is published (tools/release/test_workflow_mcp_image.py holds it to that).
    ("mcp-image", "test"): ((), False, ("packaging/containers/bromigos-mcp/**",)),
    ("board-image", "test"): None,           # its workflow's own list
}
SERVER = {key for key in SHORT if not key[0].endswith("-image")}      # those that need a whole system: systemd, podman, a browser

# package-checks.yml's packages one by one: what each check() reads besides its own recipe.
PACKAGES = {
    "bromigos-widgets": (("widgets",), ("widgets/**", "tools/launcher/**")),
    "bromigos-server": (("server",), ("server/**",)),
    "bromigos-lab-catalog": ((f"{HL}catalog.py",), ("homelab/share/lab/models.toml",)),
    "bromigos-mascot-art": ((), ("mascot/**",)),
    "bromigos-apps-terminal": ((), ("apps/**",)),
    "bromigos-boot": ((), ("settings/**", "themes/**", "desktop/wallpaper/**")),
    "bromigos-settings": ((), ("settings/**", "themes/**", "desktop/wallpaper/**")),
}
CHECK_SH = ("packaging/check.sh", "tools/ci/tmpguard.py", "tools/ci/skips-allowed.txt")

# An empty machine for one job. Where there are such machines (the server's variable LAB_MACHINES is `true`) every job asks for
# one: our server gives a repository's machines nothing while an ordinary runner could take its jobs too.
MACHINE = "lab-candidate-amd64"
# What GitHub's machine brings and ours doesn't, for the jobs without a container of their own, beside what each of them gets
# (.forgejo/machine/brings.sh): Debian's packages.
BRINGS = {
    ("every-test-runs", "check"): "python3-yaml",
    ("media", "manifest"): "python3-yaml python3-pil",
    ("board-web", "web"): "unzip",
    ("board-web", "shapes"): "python3-pip",
    ("brodec-lab", "chart-tests"): "python3-pip",
    ("mcp-standalone", "linux"): "pipx",
    # what the headless Chrome loads that the diagrams' own tool fetches
    ("diagrams", "render"): "libnss3 libnspr4 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 libdbus-1-3 libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libgbm1 libasound2 libpango-1.0-0 libcairo2 fonts-liberation",
}
# Without the container its workflow names: Ubuntu's image fetches packages over port 80, which is closed there.
NO_CONTAINER = {("jetson", "build")}
# As an ordinary user, as on GitHub's machines: the runner is root, and this job tests what root isn't let do.
PERSON = {("board-web", "shapes")}
PYTHON = "python:3.13-bookworm@sha256:24350ce1cdf71fde4eb3d42047cb2e822b461d9ec32308138e0fec7d450c4135"
# Actions left out, and what stands in for them. Any other action fails here.
DROPPED = {"actions/cache": "no cache there", "actions/setup-node": "the runner has Node 22", "actions/setup-python": "the runner has Python 3",
           "actions/upload-artifact": "nobody fetches it from there", "azure/setup-helm": "HELM below"}
HELM = '''\
curl -fsSLo /tmp/helm.tar.gz "https://get.helm.sh/helm-$HELM_VERSION-linux-amd64.tar.gz"
curl -fsSL "https://get.helm.sh/helm-$HELM_VERSION-linux-amd64.tar.gz.sha256sum" | awk '{print $1 "  /tmp/helm.tar.gz"}' | sha256sum -c -
tar -xzf /tmp/helm.tar.gz -C /tmp && install -m0755 /tmp/linux-amd64/helm /usr/local/bin/helm
'''

HEAD = '''\
# Made by tools/ci/forge_checks.py from .github/workflows. Change those, then run
#   python3 tools/ci/forge_checks.py write
#
# The checks a change needs before it lands, on our own git server (docs/ci-runners.md, "On our own git server"). GitHub
# never reads this folder. The first job compares the change with where it left main and says which of the others run: each
# says in its first line what it tests. One that isn't needed has an empty matrix. It takes no runner, and the first job
# names it on the commit ("left out"). An `if:` would take a runner to say no, and a last job over all the others never
# starts while one of them has an empty matrix.
#
# Nothing here publishes, no job has a secret, and none runs on main.
name: Lab checks

on:
  push:
    # When main moves to our own git server, "agent/**" belongs here too. Until then the agents' changes are checked at GitHub.
    branches: ["builder/**", "candidate/**"]

concurrency:
  group: lab-checks-${{ github.ref }}
  cancel-in-progress: true

env:
  # Says on the commit that a job began, and that it reached its end. One that did the first alone has lost its machine, and the
  # queue tests the change again instead of closing it. Only for a commit that lands.
  SAY_MARK: |
    case "$GITHUB_REF" in refs/heads/candidate/*) ;; *) exit 0 ;; esac
    [ "$STATE" = pending ] && says="At work, or its machine is gone" || says="It ran to its end. This is not its result"
    curl -fsS --retry 3 --max-time 20 -X POST -H "Authorization: token $TOKEN" -H "Content-Type: application/json" \\
      -d "{\\"state\\": \\"$STATE\\", \\"context\\": \\"reached-end / Lab checks / $JOB\\", \\"description\\": \\"$says\\"}" \\
      "$FORGE_INTERNAL_URL/api/v1/repos/$GITHUB_REPOSITORY/statuses/$GITHUB_SHA" >/dev/null || echo "::warning::the mark could not be written"

jobs:
'''
CHECKOUT = '''\
set -euo pipefail
umask 022
command -v git >/dev/null || pacman -Sy --noconfirm --needed git >/dev/null
git config --global --add safe.directory "$PWD"
git init -q .
auth="Authorization: Basic $(printf 'forge:%s' "$TOKEN" | base64 -w0)"
git -c "http.extraHeader=$auth" fetch -q --no-tags {depth}"$FORGE_INTERNAL_URL/$REPO.git" "+$REF:refs/lab/head"{more}
if ! git checkout -q --detach "$SHA"; then
  echo "::error::$SHA is not in the history of $REF that was fetched: this run tested nothing"
  exit 1
fi
git log -1 --format="%H %s"
'''
SEEN = {"TOKEN": "${{ github.token }}", "REPO": "${{ github.repository }}", "REF": "${{ github.ref }}", "SHA": "${{ github.sha }}"}
# Two kinds of checks that didn't run here: what they test didn't change, or they need a machine that isn't here. The second is
# named one by one, as something still to come.
SAY = '''\
say() {
  curl -fsS -X POST -H "Authorization: token $TOKEN" -H "Content-Type: application/json" \\
    -d "{\\"state\\": \\"success\\", \\"context\\": \\"$1\\", \\"description\\": \\"$2\\", \\"target_url\\": \\"$RUN\\"}" \\
    "$FORGE_INTERNAL_URL/api/v1/repos/$REPO/statuses/$SHA" >/dev/null
}
[ "$LEFT" = 0 ] || say "left out / $LEFT checks" "Nothing they test changed. The run says which."
when="GitHub tests it once this has landed."; [ "$WHERE" = "at GitHub" ] || when="The commit that lands is tested with it."
IFS="|" read -r -a names <<<"$LATER"
for name in "${names[@]}"; do say "not tested here, $WHERE / $name" "It needs a machine of its own. $when"; done
'''
# A job whose machine is lost fails like any other. The queue that lands changes tells them apart by this mark: a failed job
# that began and never reached its end is no result, and is tested again. It makes nothing green, and no job fails for want of it.
# The script itself is SAY_MARK in HEAD.
MARK = 'eval "$SAY_MARK"'
# As GitHub starts a step, and with the usual umask: the runner's is 0000.
SHELL = {"sh": "sh -c 'umask 022; exec sh -e \"$0\"' {0}", "bash": "bash -c 'umask 022; exec bash -e \"$0\"' {0}",
         "strict": "bash -c 'umask 022; exec bash --noprofile --norc -eo pipefail \"$0\"' {0}"}


class Unknown(Exception):
    """Something GitHub's file says that has no answer here yet."""


# ---------------------------------------------------------------- what a program loads

def _module(name: str, near: pathlib.Path) -> list[pathlib.Path]:
    parts = name.split(".")
    for base in (near.parent, REPO / "lib", REPO / "homelab/lib", REPO / "board/lib"):
        path = base.joinpath(*parts)
        if path.with_suffix(".py").is_file():
            return [path.with_suffix(".py")]
        if path.is_dir() and (path / "__init__.py").is_file():
            return [path / "__init__.py"]
    return []


def _imports(path: pathlib.Path, start: bool) -> set[pathlib.Path]:
    """The repository's modules a program imports: anywhere in it, or only (`start`) as it is loaded."""
    try:
        tree = ast.parse(path.read_bytes())
    except (SyntaxError, ValueError):
        return set()
    found: set[pathlib.Path] = set()
    todo = list(tree.body) if start else list(ast.walk(tree))
    while todo:
        node = todo.pop()
        if start and not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            todo += ast.iter_child_nodes(node)
        if isinstance(node, ast.Import):
            for one in node.names:
                found.update(_module(one.name, path))
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = path.parents[node.level - 1].joinpath(*(node.module or "").split(".")) if node.module else path.parents[node.level - 1]
                found.update(p for p in (base.with_suffix(".py"), base / "__init__.py", *(base / f"{one.name}.py" for one in node.names)) if p.is_file())
            else:
                found.update(_module(node.module, path))
                for one in node.names:
                    found.update(_module(f"{node.module}.{one.name}", path))
        elif isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            if getattr(node.func, "attr", getattr(node.func, "id", "")) in ("import_module", "__import__"):
                found.update(_module(node.args[0].value.lstrip("."), path))
    return found


def loads(roots, start: bool = False) -> list[str]:
    """What these programs, or every program in these folders, load of the repository's modules, and what those load."""
    todo: list[pathlib.Path] = []
    for root in roots:
        path = REPO / root
        if not path.exists():
            raise Unknown(f"{root} isn't there any more")
        todo += [path] if path.is_file() else [p for p in path.rglob("*") if p.is_file() and (p.suffix == ".py" or (not p.suffix and p.read_bytes()[:80].startswith(b"#!") and b"python" in p.read_bytes()[:80]))]
    seen: set[pathlib.Path] = set()
    while todo:
        path = todo.pop()
        if path not in seen:
            seen.add(path)
            todo += _imports(path, start)
    return sorted(str(p.relative_to(REPO)) for p in seen)


# ---------------------------------------------------------------- GitHub's jobs

def workflows() -> dict:
    """{file's name: its content} of those that run on a pull request."""
    out = {}
    for path in sorted((REPO / ".github" / "workflows").glob("*.y*ml")):
        data = yaml.safe_load(path.read_text())
        on = data.get("on", data.get(True))
        if "pull_request" in ([on] if isinstance(on, str) else on):
            out[path.stem] = data
    return out


def on_pull(condition) -> bool:
    """Does a job, or a step, with this `if:` run on a pull request?"""
    text = " ".join(str(condition or "").split())
    if text in ("", "github.event_name == 'pull_request'") or text.startswith(("github.event_name == 'pull_request' ||", "github.event_name == 'push' || github.event_name == 'pull_request'")):
        return True
    if text.startswith(("github.ref == 'refs/heads/main'", "github.event_name == 'workflow_dispatch'", "startsWith(github.ref, 'refs/tags/")) or "needs." in text:
        return False
    raise Unknown(f"the condition {text[:90]}")


def wants(key: tuple, data: dict, package: str = "") -> list[str]:
    """What starts it, as paths."""
    if package:
        roots, more = PACKAGES[package]
        return sorted({*CHECK_SH, f"packaging/{package}/**", *more, *loads(roots)})
    if SHORT.get(key):
        roots, start, more = SHORT[key]
        return sorted({*loads(roots, start), *more})
    on = data.get("on", data.get(True))
    paths = ((on.get("pull_request") if isinstance(on, dict) else None) or {}).get("paths")
    if not paths:
        raise Unknown("it runs on every change: put it into ALWAYS, or give its workflow `paths`")
    # its own file is left out: what matters of it is in the job made from it, which runs when that changes
    return [p for p in paths if p != f".github/workflows/{key[0]}.yml"]


def step(key: tuple, one: dict, container: bool) -> list[dict]:
    """A step of GitHub's as steps here."""
    action = str(one.get("uses") or "").split("@")[0]
    condition = " ".join(str(one.get("if") or "").split())
    if action == "actions/checkout":
        given = one.get("with") or {}
        if set(given) - {"fetch-depth", "sparse-checkout", "persist-credentials"} or condition:
            raise Unknown(f"a checkout with {sorted(given)}")
        depth = "" if given.get("fetch-depth") == 0 else "--depth 50 "
        return [{"name": "Check out", "working-directory": "${{ github.workspace }}", "env": SEEN, "shell": "bash", "run": CHECKOUT.format(depth=depth, more="")}]
    if action == "azure/setup-helm":
        return [{"name": "Helm", "run": HELM}]
    if action in DROPPED or condition in ("github.ref == 'refs/heads/main'", "github.event_name == 'pull_request'"):
        return []
    if action:
        raise Unknown(f"the action {action}")
    if condition and condition not in ("failure()", "always()") and not re.fullmatch(r"steps\.[a-z]+\.outputs\.[a-z]+ [!=]= '[a-z0-9]*'", condition):
        raise Unknown(f"the condition {condition}")
    one = said(one)
    out = {k: one[k] for k in ("name", "id", "if", "working-directory", "env", "run") if k in one}
    out.setdefault("name", str(one["run"]).splitlines()[0][:70])
    if key in SERVER:
        if one.get("shell"):
            raise Unknown("a step with a shell of its own, in a system of its own")
        out["working-directory"] = "/lab/src" + (f"/{one['working-directory']}" if one.get("working-directory") else "")
    elif one.get("shell") == "bash":
        out["shell"] = SHELL["strict"]
    elif one.get("shell") not in (None, "bash"):
        raise Unknown(f"the shell {one['shell']}")
    return [out]


def said(value):
    """GitHub's ${{ }} as a pull request has them, where the file itself says what that is. Any other is refused, a secret above all."""
    if isinstance(value, dict):
        return {k: said(v) for k, v in value.items()}
    if not isinstance(value, str):
        return value

    def one(found):
        text = found[1]
        if re.fullmatch(r"matrix\.[a-z]+|steps\.[a-z]+\.outputs\.[a-z]+|github\.(?:repository|ref|sha|workspace)", text):
            return found[0]
        if re.fullmatch(r"github\.event_name != 'pull_request' && [^|]+ \|\| ''", text):
            return ""
        usual = re.fullmatch(r"inputs\.[a-z_]+ \|\| '([^']*)'", text)
        if usual:
            return usual[1]
        raise Unknown(f"${{{{ {text} }}}}")
    return re.sub(r"\$\{\{ *(.*?) *\}\}", one, value)


def filled(value, words: dict):
    """${{ matrix.x }} with what it stands for."""
    if isinstance(value, str):
        return re.sub(r"\$\{\{ *matrix\.([a-z]+) *\}\}", lambda m: str(words[m[1]]), value)
    if isinstance(value, dict):
        return {k: filled(v, words) for k, v in value.items()}
    return [filled(v, words) for v in value] if isinstance(value, list) else value


def variants(job: dict) -> list[dict]:
    matrix = (job.get("strategy") or {}).get("matrix") or {}
    if not matrix:
        return [{}]
    if set(matrix) == {"include"}:
        return matrix["include"]
    (name, values), = matrix.items()
    return [{name: value} for value in values]


def taken() -> list[tuple]:
    """[(id here, name, what starts it or None, the job here)], in the order of GitHub's files."""
    out, seen, unused = [], set(), set(LEFT)
    for file, data in workflows().items():
        for id_, job in data["jobs"].items():
            key = (file, id_)
            try:
                if key in LEFT:
                    unused.discard(key)
                    continue
                before = job.get("needs") or []
                if not on_pull(job.get("if")) or any(not on_pull(data["jobs"][one].get("if")) for one in ([before] if isinstance(before, str) else before)):
                    continue
                if before:
                    raise Unknown("it needs another job")
                image = job.get("container")
                image = image.get("image") if isinstance(image, dict) else image
                image = None if key in NO_CONTAINER else image and image.replace(ARCH, ARCH_HERE)
                for words in variants(job):
                    package = words.get("package", "") if file == "package-checks" else ""
                    name = str(filled(job.get("name") or data["name"], words))
                    if name in seen:
                        name = f"{data['name']}: {name}"
                    seen.add(name)
                    mine = "-".join(re.sub(r"[^a-z0-9]+", "-", part.lower()).strip("-") for part in (file, id_ if len(data["jobs"]) > 1 and not words else "", *map(str, (words.get("package") or words.get("name"),) if words else ())) if part)
                    made = {"name": name, "runs-on": MACHINE if key in SHORT else runner("lab-amd64" if image else "lab-ubuntu-amd64")}
                    if image or key in SHORT:
                        made["container"] = {"image": image or PYTHON}
                    made["timeout-minutes"] = 2 * (job.get("timeout-minutes") or 20)      # a machine there does other work too
                    env = {**(data.get("env") or {}), **(job.get("env") or {})}
                    if not image and key not in SHORT:
                        env["PIP_BREAK_SYSTEM_PACKAGES"] = "1"      # as on GitHub's machines, where pip may install beside the system's own
                        env["PIPX_BIN_DIR"] = "/usr/local/bin"         # and where a program from pipx is found
                    if env:
                        made["env"] = said(env)
                    here = (job.get("defaults") or {}).get("run") or {}
                    if key in SERVER:
                        here = {**here, "working-directory": "/lab/src"}
                    made["defaults"] = {"run": {**here, "shell": "bash /lab/src/.forgejo/machine/in-server.sh {0}" if key in SERVER else SHELL["sh" if image else "bash"]}}
                    steps = [s for one in job["steps"] for s in step(key, one, bool(image))]
                    made["steps"] = around(key, steps, None if key in ALWAYS else wants(key, data, package), bool(image))
                    out.append((mine, name, None if key in ALWAYS else wants(key, data, package), filled(made, words)))
            except (Unknown, KeyError, ValueError) as error:
                raise Unknown(f"{file}.yml, job {id_}: {error if isinstance(error, Unknown) else type(error).__name__ + ' ' + str(error)}. "
                              "Teach tools/ci/forge_checks.py, or put it into LEFT with the reason") from error
    if unused:
        raise Unknown(f"LEFT names jobs that aren't there any more: {sorted(unused)}")
    return out


def runner(ordinary: str) -> str:
    return f"${{{{ vars.LAB_MACHINES == 'true' && '{MACHINE}' || '{ordinary}' }}}}"


def around(key: tuple, steps: list[dict], paths, container: bool) -> list[dict]:
    """What comes before and after GitHub's steps here."""
    if key in SHORT:
        checkout = {**steps[0], "working-directory": "/", "run": "mkdir -p /lab/src && cd /lab/src\n" + steps[0]["run"]}
        if key not in SERVER:
            for one in steps[1:]:
                one.setdefault("working-directory", "/lab/src")
            # Under the name its Containerfile starts from: a build takes an image that is there before it asks for one.
            base = {"name": "Arch's image, from Docker Hub", "working-directory": "/", "run": f"docker pull -q {ARCH_HERE}base\ndocker tag {ARCH_HERE}base {ARCH}base\n"}
            return [checkout, base, *steps[1:]]
        begin = {"name": "Start a system of its own", "working-directory": "/lab/src", "shell": "bash", "run": "bash .forgejo/machine/start.sh"}
        end = {"name": "It loaded nothing that its list doesn't have", "working-directory": "/lab/src", "shell": "bash",
               "env": {"PATHS": json.dumps(paths)}, "run": "docker exec -e PATHS lab-server python3 /lab/src/.forgejo/machine/loaded.py check"}
        return [checkout, begin, *steps[1:], end]
    if key in PERSON:
        user = {"name": "An ordinary user, as at GitHub", "shell": "bash", "run": 'useradd -m checks-user\nchown -R checks-user: .\n'}
        steps = [steps[0], user, *(one if "id" in one else {**one, "shell": "runuser -u checks-user -- env HOME=/home/checks-user " + one.get("shell", SHELL["bash"])} for one in steps[1:])]      # a step with an id writes into the runner's own file
    if not container:
        brings = {"name": "What GitHub's machines bring", "working-directory": "${{ github.workspace }}", "shell": "bash", "run": f"bash .forgejo/machine/brings.sh {BRINGS.get(key, '')}".rstrip() + "\n"}
        after = 1 + next(at for at, one in enumerate(steps) if one["name"] == "Check out")
        return [*steps[:after], brings, *steps[after:]]
    return steps


# ---------------------------------------------------------------- the file

def marked(name: str, steps: list[dict]) -> list[dict]:
    """The steps, with the mark at both ends. `name`: the job's, as our server shows it."""
    if re.search(r'["\\\\$`|]', name):
        raise Unknown(f"the name {name}: its mark would not be readable")
    def say(title, state, **more):
        return {"name": title, **more, "working-directory": "/", "shell": "bash", "env": {"TOKEN": SEEN["TOKEN"], "STATE": state, "JOB": name}, "run": MARK}
    return [say("Say that it began", "pending"), *steps, say("Say that it reached its end", "success", **{"if": "always()"})]


class Text(yaml.SafeDumper):
    """Scripts as they are written, not in quotes."""


Text.add_representer(str, lambda dumper, value: dumper.represent_scalar("tag:yaml.org,2002:str", value, style="|" if "\n" in value else None))
Text.ignore_aliases = lambda self, data: True          # the server refuses a file with YAML anchors


def shown(id_: str, job: dict, lines=()) -> str:
    body = yaml.dump(job, Dumper=Text, sort_keys=False, width=10_000, allow_unicode=True, indent=2)
    return f"  {id_}:\n" + "".join(f"{line}\n" for line in lines) + "".join(f"    {line}\n" if line else "\n" for line in body.splitlines())


def made() -> str:
    jobs = taken()
    if len({id_ for id_, *_ in jobs}) != len(jobs):
        raise Unknown("two jobs with one id")
    first = {
        "name": "Which checks this needs", "runs-on": runner("lab-amd64"), "timeout-minutes": 5,
        "outputs": {id_: f"${{{{ steps.which.outputs.{id_} }}}}" for id_, _, paths, _ in jobs if paths is not None},
        "steps": [
            {"name": "Check out", "env": {**SEEN, "MAIN": "${{ github.event.repository.default_branch }}"}, "shell": "bash",
             "run": CHECKOUT.format(depth="--depth 200 ", more=' \\\n  "+refs/heads/$MAIN:refs/lab/main"')},
            {"name": "Compare it with where it left main", "id": "which", "env": {"LAB_MACHINES": "${{ vars.LAB_MACHINES }}"}, "shell": "bash", "run": "python3 .forgejo/which.py\n"},
            {"name": "Say on the commit what doesn't run here", "shell": "bash",
             "env": {**{k: SEEN[k] for k in ("TOKEN", "REPO", "SHA")}, "LEFT": "${{ steps.which.outputs.left }}", "LATER": "${{ steps.which.outputs.later }}",
                     "WHERE": "${{ steps.which.outputs.where }}", "RUN": "${{ github.server_url }}/${{ github.repository }}/actions/runs/${{ github.run_number }}"},
             "run": SAY},
        ]}
    first["steps"] = marked(first["name"], first["steps"])
    parts = [shown("which", first, [f"    # tested by what always runs: {json.dumps(ELSEWHERE)}"])]
    for id_, _, paths, job in jobs:
        job["steps"] = marked(job["name"] + ("" if paths is None else " (lab)"), job["steps"])      # with the one value of its matrix
        if paths is None:
            parts.append(shown(id_, job))
            continue
        name = job.pop("name")
        job = {"name": name, "needs": "which", "strategy": {"matrix": {"where": f"${{{{ fromJSON(needs.which.outputs.{id_}) }}}}"}}, **job}
        parts.append(shown(id_, job, [f"    # for: {json.dumps(paths)}"]))
    return HEAD + "\n".join(parts)


def main(args) -> int:
    try:
        want = made()
    except Unknown as error:
        print(f"::error::{error}", file=sys.stderr)
        return 1
    if args == ["write"]:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(want)
        return 0
    if args:
        print(__doc__, file=sys.stderr)
        return 2
    if not OUT.is_file() or OUT.read_text() != want:
        print(f"::error::{OUT.relative_to(REPO)} isn't what .github/workflows and the imports say. Run: python3 tools/ci/forge_checks.py write", file=sys.stderr)
        return 1
    print(f"{OUT.relative_to(REPO)} is current")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
