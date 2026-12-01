"""`bromigos business engine take`: a newer engine into a business's control repository, as a
pull request (docs/business.md, "Taking a newer engine").

Nothing here depends on a checkout someone happens to have. The engine is fetched at one
commit (the REF you name, resolved to its full commit first) into an empty directory, the
control repository is cloned fresh, and the engine's own `scripts/engine.py take` copies its
files in: which files are the engine's and which are the business's is the engine's to say,
not this command's. Then a branch, a commit, a push and a pull request, with your own `gh`
login; the control repository's CI runs the whole suite and the copy suite on it.

    take(control, engine, ref, check=False) -> report

`check` changes nothing: it says what would change. Every step that can be refused says who
refused it. Standard library and the `gh` and `git` commands only.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

from . import adopt as A

REPO = re.compile(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}")
REF = re.compile(r"[A-Za-z0-9_./-]{1,200}")
SHA = re.compile(r"[0-9a-f]{40}")


def _run(argv, cwd=None, timeout=300, run=subprocess.run):
    p = run(argv, cwd=cwd, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    if p.returncode != 0:
        raise A.ReadError("failed", f"{' '.join(argv[:3])}: {(p.stderr or p.stdout).strip()[:300]}")
    return p.stdout


def who(run=subprocess.run):
    """The gh login this acts as."""
    return _run(["gh", "api", "user", "--jq", ".login"], run=run).strip()


def may_push(repo, run=subprocess.run):
    doc = json.loads(_run(["gh", "api", f"repos/{repo}"], run=run))
    return bool((doc.get("permissions") or {}).get("push")), doc.get("default_branch") or "main"


def resolve(engine, ref, run=subprocess.run):
    """REF (a branch, a tag or a commit) as the engine's full commit."""
    sha = _run(["gh", "api", f"repos/{engine}/commits/{ref}", "--jq", ".sha"], run=run).strip()
    if not SHA.fullmatch(sha):
        raise A.ReadError("failed", f"{engine} has no commit {ref}")
    return sha


def fetch(engine, sha, into, run=subprocess.run):
    """The engine's files at `sha`, from GitHub's archive of that commit, into the empty directory
    `into`: the archive's one top directory dropped, nothing outside `into` written."""
    archive = os.path.join(os.path.dirname(into), "engine.tar.gz")
    with open(archive, "wb") as out:
        p = run(["gh", "api", f"repos/{engine}/tarball/{sha}"], stdout=out, stderr=subprocess.PIPE, timeout=600, stdin=subprocess.DEVNULL)
    if p.returncode != 0:
        raise A.ReadError("failed", f"gh api repos/{engine}/tarball: {(p.stderr or b'').decode(errors='replace').strip()[:300]}")
    os.makedirs(into, exist_ok=True)
    with tarfile.open(archive) as tar:
        members = []
        for m in tar.getmembers():
            parts = m.name.split("/", 1)
            if len(parts) < 2 or not parts[1]:
                continue
            m.name = parts[1]
            members.append(m)
        tar.extractall(into, members=members, filter="data")
    os.remove(archive)
    if not os.path.isfile(os.path.join(into, "scripts", "engine.py")):
        raise A.ReadError("failed", f"{engine} at {sha[:12]} has no scripts/engine.py: it is older than `engine take`")


def take(control, engine, ref, check=False, run=subprocess.run, python=sys.executable, keep=None):
    """Take `engine` at `ref` into `control`: {"control", "engine", "commit", "as", "report", "pull_request"}."""
    if not REPO.fullmatch(control or "") or not REPO.fullmatch(engine or ""):
        raise A.ReadError("unreadable", "the control repository and the engine are OWNER/NAME")
    if not REF.fullmatch(ref or "") or ".." in ref:
        raise A.ReadError("unreadable", "--to is a branch, a tag or a commit of the engine")
    login = who(run)
    push, base = may_push(control, run)
    if not push and not check:
        raise A.ReadError("denied", f"{login} may not push to {control}: nothing was changed (ask its owner, or use --check)")
    sha = resolve(engine, ref, run)
    area = tempfile.mkdtemp(prefix="bromigos-engine-take-")
    try:
        eng, ctl = os.path.join(area, "engine"), os.path.join(area, "control")
        fetch(engine, sha, eng, run)
        _run(["gh", "repo", "clone", control, ctl, "--", "--quiet", "--depth", "1", "--branch", base], run=run, timeout=600)
        argv = [python, "-I", os.path.join(eng, "scripts", "engine.py"), "take", "--into", ctl, "--commit", sha, "--engine", engine, "--json"]
        if check:
            argv.append("--check")
        p = run(argv, cwd=area, capture_output=True, text=True, timeout=900, stdin=subprocess.DEVNULL)
        try:
            report = json.loads(p.stdout)
        except ValueError:
            raise A.ReadError("failed", f"the engine's take said: {(p.stderr or p.stdout).strip()[:300]}") from None
        if "error" in report:
            raise A.ReadError("failed", f"the engine refused: {report['error']}")
        out = {"control": control, "engine": engine, "commit": sha, "as": login, "base": base, "report": report,
               "checks_ok": p.returncode == 0, "pull_request": None}
        changed = report.get("add") or report.get("change") or report.get("remove")
        if check or not changed:
            return out
        branch = f"engine/{sha[:12]}"
        _run(["git", "-C", ctl, "switch", "-c", branch], run=run)
        _run(["git", "-C", ctl, "add", "-A"], run=run)
        n = len(report["add"]) + len(report["change"]) + len(report["remove"])
        title = f"Engine: take {sha[:12]} from {engine}"
        body = (f"`bromigos business engine take` fetched {engine} at {sha} and ran its `scripts/engine.py take` here: "
                f"{len(report['add'])} new, {len(report['change'])} changed, {len(report['remove'])} removed ({n} files); "
                f"was {report.get('was') or 'not recorded'}. The business's own files are left as they are: "
                f"{', '.join(report.get('kept') or [])}.\n\nIn the copy: "
                + "; ".join(f"{c['check']}: {'ok' if c['ok'] else 'FAILED'}" for c in report.get("checks") or [])
                + ". This repository's CI runs the whole suite and the copy suite on this pull request.")
        _run(["git", "-C", ctl, "-c", f"user.name={login}", "-c", f"user.email={login}@users.noreply.github.com",
              "commit", "-q", "-m", title, "-m", body], run=run)
        _run(["git", "-C", ctl, "push", "-q", "-u", "origin", branch], run=run, timeout=600)
        url = _run(["gh", "pr", "create", "--repo", control, "--base", base, "--head", branch, "--title", title, "--body", body],
                   cwd=ctl, run=run).strip().splitlines()[-1]
        state = json.loads(_run(["gh", "pr", "view", url, "--repo", control, "--json", "state,headRefOid"], run=run))
        out.update(pull_request=url, pr_state=state.get("state"), pr_head=state.get("headRefOid"))
        return out
    finally:
        if keep is None:
            shutil.rmtree(area, ignore_errors=True)
