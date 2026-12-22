"""`bromigos business engine take`: a newer engine into a business's control repository, as a
pull request (docs/business.md, "Taking a newer engine").

Nothing here depends on a checkout someone happens to have. The engine is fetched at one
commit (the REF you name, resolved to its full commit first) into an empty directory, the
control repository is cloned fresh, and the engine's own `scripts/engine.py take` copies its
files in: which files are the engine's and which are the business's is the engine's to say,
not this command's. Then the settings: what the business's manifest renders for the control
repository (business.yml, policy.yml) that the clone's files lack is added, after the engine's
take and never before it, so the engine works on the same fresh clone it always has. A key
the file already has keeps its value, and the file keeps its comments and layout. Then a
branch, a commit, a push and a pull request, with your own `gh` login; the control
repository's CI runs the whole suite and the copy suite on it.

    take(control, engine, ref, check=False, settings=None) -> report
    with with_settings(files): take(...)   the same, the files from the manifest
    add_settings(text, rendered)           (new text, added paths, paths that differ)

A control repository with no commit yet (just made, empty: the personal space's, made by
`bromigos business setup control-repo`) has no branch to open a pull request against. Its first
take writes the manifest's business.yml and policy.yml first (the engine's take refuses a
directory without business.yml), then the engine's files, and pushes that one commit to the
default branch. Then it sets the repository variables the manifest renders (and `CI_RUNNER`,
the lane, so the copy's own CI runs there) and makes the `agents` environment, limited to the
default branch: the settings a control repository needs before its first run. A repository
that has commits is never pushed to directly, but for one whose every commit is a first take of
this command's (an unfinished first take, such as one whose checks failed): its rerun pushes the
next commit on top of them the same way, and sets the same variables, so the same command
finishes the setup. A pull request an older take opened meanwhile (engine/<commit>, "Engine: take
...") counts for nothing there: only the default branch's commits do. Once the rerun has
finished, it closes those, with a comment, and deletes their branches. Such a take (first, or the rerun of an unfinished one) also makes the
business's own folders the engine's loaders read (SEEDED: `schedules/`), empty, when the clone
has none, before the engine's take runs its checks; any other take runs on the fresh clone as it is.

`--to` names the engine's commit, never the control repository's branch: the take always lands
on the control repository's own default branch.

`switch_on` (`--switch-on`) is the last step of a space's setup: once the default branch carries
the engine (a first take just pushed, or nothing left to take), the kill switch `AGENTS_ENABLED`
goes on and one tick is started there and then, and it waits for that run and says how it ended,
with the step that leaves the status feed with the lab's broker. A take that opened a pull request
switches nothing on: the default branch doesn't carry that engine until it is merged.

`check` changes nothing: it says what would change. Every step that can be refused says who
refused it. Standard library, PyYAML (as the rest of business/ reads YAML) and the `gh` and
`git` commands only.
"""
import contextlib
import contextvars
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time

import yaml

from . import adopt as A, render_github, yamltext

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
    doc = _json(_run(["gh", "api", f"repos/{repo}"], run=run))
    base = doc.get("default_branch") if isinstance(doc, dict) else None
    # GitHub's own default branch, or nothing is taken: never one this command supposes.
    if not isinstance(base, str) or not base:
        raise A.ReadError("failed", f"GitHub did not say {repo}'s default branch; nothing was changed")
    return bool((doc.get("permissions") or {}).get("push")), base


def is_empty(repo, run=subprocess.run):
    """Whether the repository has no branch yet (made, never pushed to)."""
    return _run(["gh", "api", f"repos/{repo}/branches", "--jq", "length"], run=run).strip() == "0"


FIRST_TITLE = "Engine: the first take"
# The business's own folders every control repository has and the engine's loaders read
# (scripts/plan.py --check lists schedules/): made empty, with a .gitkeep, when missing.
SEEDED = ("schedules",)


def unfinished_first(repo, base, run=subprocess.run):
    """Whether every commit on `base` is one of this command's first takes (at most 19 of them):
    the setup never finished, so the next take still lands on `base` directly."""
    subjects = json.loads(_run(["gh", "api", f"repos/{repo}/commits?sha={base}&per_page=20", "--jq", "[.[].commit.message]"], run=run))
    return 0 < len(subjects) < 20 and all(isinstance(m, str) and m.startswith(FIRST_TITLE) for m in subjects)


OWN_PR_BRANCH = re.compile(r"engine/[0-9a-f]{12}")
OWN_PR_TITLE = "Engine: take "


def close_own_prs(control, base, head, run=subprocess.run):
    """The pull requests this command opened against `base` while the setup was unfinished
    (branch engine/<commit>, title "Engine: take ..."), closed with a comment and their branch
    deleted, now that `base` carries the engine itself: {"closed": [urls], "failed": [why]}.
    Nobody else's pull request is touched. Never fatal: the setup is done either way."""
    out = {"closed": [], "failed": []}
    try:
        prs = json.loads(_run(["gh", "pr", "list", "--repo", control, "--state", "open", "--base", base,
                               "--json", "number,headRefName,title,url", "--limit", "50"], run=run) or "[]")
    except (A.ReadError, ValueError) as e:
        out["failed"].append(f"its open pull requests can't be listed: {e}")
        return out
    for pr in prs:
        if not (isinstance(pr, dict) and OWN_PR_BRANCH.fullmatch(str(pr.get("headRefName")))
                and str(pr.get("title") or "").startswith(OWN_PR_TITLE)):
            continue
        try:
            _run(["gh", "pr", "close", str(pr["number"]), "--repo", control, "--delete-branch", "--comment",
                  f"Closed by `bromigos business engine take`: the setup is finished on {base} (head {head[:12]}), "
                  "which now carries the engine and the business's settings itself, so this pull request has nothing left to do."], run=run)
            out["closed"].append(pr.get("url") or f"#{pr['number']}")
        except A.ReadError as e:
            out["failed"].append(f"#{pr['number']}: {e}")
    return out


def seed(ctl):
    """The SEEDED folders the clone lacks, made with a .gitkeep: their names."""
    made = []
    for name in SEEDED:
        path = os.path.join(ctl, name)
        if os.path.lexists(path):
            continue
        os.makedirs(path)
        open(os.path.join(path, ".gitkeep"), "w").close()
        made.append(name + "/")
    return made


class EnvironmentRefused(Exception):
    """An environment exists with a rule the first take never gives: refused, with nothing changed."""


class NoEnvironments(Exception):
    """GitHub has no environments for this repository's plan (its list answers HTTP 404)."""


def _json(text):
    """GitHub's answer as JSON, or a ReadError: never taken for an empty answer."""
    try:
        return json.loads(text)
    except ValueError:
        raise A.ReadError("failed", "GitHub's answer is not JSON this reads") from None


def _environment_plans(control, base, run):
    """What each protected environment needs ({name: make|branch|ok}), read before anything is changed: every
    environment the repository has (all pages), each one's rule and typed branch policies. EnvironmentRefused for one
    in other letter case, or with any rule but the default branch as a branch; A.ReadError when GitHub has none to
    read (a plan without environments)."""
    names, first_total, rules = [], None, {}
    for page in range(1, 21):
        try:
            # GitHub's own answer, every field checked here (a jq projection would turn a malformed list into an empty one).
            answer = _json(_run(["gh", "api", f"repos/{control}/environments?per_page=100&page={page}"], run=run))
            listed = answer.get("environments") if isinstance(answer, dict) else None
            if not isinstance(listed, list) or any(not isinstance(e, dict) for e in listed):
                raise A.ReadError("failed", "GitHub's list of environments is not one this reads")
            total, found = answer.get("total_count"), [[e.get("name"), e.get("deployment_branch_policy")] for e in listed]
        except A.ReadError as e:
            # Only the first page's 404 says the plan has no environments; any other failure, here or after, refuses.
            if page == 1 and "HTTP 404" in str(e):
                raise NoEnvironments(str(e)) from None
            raise
        # The same total on every page, or the list changed while it was read: an entry could have moved past a page.
        if first_total is None:
            first_total = total
        elif total != first_total:
            raise A.ReadError("failed", "GitHub's list of environments changed while it was read")
        if not isinstance(total, int) or isinstance(total, bool) or total < 0:
            raise A.ReadError("failed", "GitHub did not say how many environments there are")
        if not isinstance(found, list) or any(not (isinstance(e, list) and len(e) == 2 and isinstance(e[0], str) and e[0]) for e in found):
            raise A.ReadError("failed", "GitHub listed an environment with no name")      # it could be one of ours
        names += [e[0] for e in found]
        rules.update({e[0]: e[1] for e in found})
        if len(set(names)) != len(names):
            # The same name twice (pages that overlap while the list changed): one could hide an environment.
            raise A.ReadError("failed", "GitHub listed an environment twice; its list changed while it was read")
        if len(names) >= total:
            break
        if len(found) < 100:
            raise A.ReadError("failed", f"GitHub listed {len(names)} of {total} environments")    # never one taken as missing
    else:
        raise A.ReadError("failed", "more environments than this reads")
    if len(names) != total:
        raise A.ReadError("failed", f"GitHub listed {len(names)} of {total} environments")
    plans = {}
    for name in ("agents", "agents-write"):
        if any(n.lower() == name and n != name for n in names):
            raise EnvironmentRefused(f"an environment named like {name} in other letter case exists; rename or remove it")
        if name not in names:
            plans[name] = "make"
            continue
        detail = _json(_run(["gh", "api", f"repos/{control}/environments/{name}"], run=run))
        if not (isinstance(detail, dict) and detail.get("name") == name):
            raise A.ReadError("failed", f"GitHub answered for another environment than {name}")
        rule = detail.get("deployment_branch_policy")
        if json.dumps(rule, sort_keys=True) != json.dumps(rules.get(name), sort_keys=True):      # exactly, 0 is no False
            raise A.ReadError("failed", f"GitHub's answers about the {name} environment disagree")
        answer = _json(_run(["gh", "api", f"repos/{control}/environments/{name}/deployment-branch-policies?per_page=100"], run=run))
        listed = answer.get("branch_policies") if isinstance(answer, dict) else None
        count = answer.get("total_count") if isinstance(answer, dict) else None
        have = ([{"name": p.get("name"), "type": p.get("type")} for p in listed]
                if isinstance(listed, list) and all(isinstance(p, dict) for p in listed) else None)
        if not isinstance(count, int) or isinstance(count, bool) or not isinstance(have, list) or count != len(have):
            have = have if isinstance(have, list) else []
            raise A.ReadError("failed", f"GitHub listed {len(have)} of the {name} environment's {count} branch rules")
        exact = (isinstance(rule, dict) and set(rule) == {"protected_branches", "custom_branch_policies"}
                 and rule["protected_branches"] is False and rule["custom_branch_policies"] is True)
        # Booleans, never 0 or 1 in their place; and the default branch once at most, as the one rule.
        if not exact or len(have) > 1 or any(p != {"name": base, "type": "branch"} for p in have):
            raise EnvironmentRefused(f"the {name} environment allows more than the branch {base}; set it to {base} alone in Settings")
        plans[name] = "ok" if have else "branch"
    return plans


def preflight(control, base, run=subprocess.run):
    """(plans, why, refused) of the first take's environments, read before anything of the repository is changed (its
    push, its variables): `refused` when one exists with a rule the take never gives, or GitHub would not say (then
    nothing is changed at all); `why` alone when the repository's plan has no environments (HTTP 404: the take goes
    on without them)."""
    try:
        return _environment_plans(control, base, run), None, False
    except EnvironmentRefused as e:
        return None, f"not made: {e}", True
    except NoEnvironments as e:
        # A plan without environments, or a login that cannot see them (GitHub answers 404 for both): the agents' App
        # secrets live in an environment, so the fleet cannot run here either way. Refused, with nothing changed.
        return None, f"not made: GitHub shows this repository no environments (its plan has none, or this login cannot see them): {e}", True
    except A.ReadError as e:
        return None, f"not made: the environments could not be read ({e})", True


def first_settings(control, base, variables, run=subprocess.run, checked=None):
    """The repository variables and the `agents` and `agents-write` environments (deployment branch:
    the default branch alone) of a control repository's first take. {"variables": [...], "environment": ok|why}.

    Both protected environments (fleetsetup.repositoryapi.ENVIRONMENTS): `agents`, and `agents-write` for the jobs that
    also write the fleet's records to its own store. Each is read first (`preflight`, or `checked`, its answer); one
    with any other rule is refused, and then nothing at all is changed, the variables neither."""
    plans, why, refused = checked if checked is not None else preflight(control, base, run)
    if refused:
        return {"variables": [], "environment": why, "environment_ok": False}
    env, ok = why or "made", True
    done = []
    for name in sorted(variables):
        _run(["gh", "variable", "set", name, "--body", str(variables[name]), "--repo", control], run=run)
        done.append(name)
    try:
        for name, plan in (plans or {}).items():
            if plan == "make":
                _run(["gh", "api", "-X", "PUT", f"repos/{control}/environments/{name}", "-F", "deployment_branch_policy[protected_branches]=false",
                      "-F", "deployment_branch_policy[custom_branch_policies]=true"], run=run)
            if plan in ("make", "branch"):
                _run(["gh", "api", "-X", "POST", f"repos/{control}/environments/{name}/deployment-branch-policies", "-f", f"name={base}",
                      "-f", "type=branch"], run=run)
    except A.ReadError as e:
        # Begun and not finished: the protection is incomplete, so the take is not done (never switched on).
        env, ok = f"not made: {e}", False
    if ok and plans:
        # Read again after the writes: each environment exactly the default branch, or the take is not done.
        try:
            after = _environment_plans(control, base, run)
            if any(plan != "ok" for plan in after.values()):
                env, ok = "not made: GitHub does not show the default branch as each environment's one rule", False
        except (EnvironmentRefused, NoEnvironments, A.ReadError) as e:
            env, ok = f"not made: {e}", False
    return {"variables": done, "environment": env, "environment_ok": ok}


TICK = ".github/workflows/tick.yml"
# The tick's step that leaves the status feed with the lab's broker (the engine's tick.yml): a
# warning there, never a failed run, so what it printed is read (mirrored()).
MIRROR_STEP = "Mirror the status feed into the lab"
# What its script (the engine's scripts/feed_mirror.py) prints, left or not.
MIRROR_LEFT = "was left with the account broker"
MIRROR_NOT = "the status feed was not mirrored into the lab:"


def _runs(control, base, run):
    doc = json.loads(_run(["gh", "api", f"repos/{control}/actions/workflows/tick.yml/runs?event=workflow_dispatch&branch={base}&per_page=10"], run=run))
    return [r for r in doc.get("workflow_runs") or [] if isinstance(r, dict) and isinstance(r.get("id"), int)]


def switch_refusal(control, base, run=subprocess.run):
    """Why the switch refuses (None when it would not), read before anything is changed: the names are ones the switch
    takes, the repository's default branch is `base` now, `base` carries the tick, and both protected environments
    exist with the default branch alone."""
    if not REPO.fullmatch(control or "") or not REF.fullmatch(base or ""):
        return "the control repository is OWNER/NAME and its branch a plain name"
    plans, why, refused = preflight(control, base, run)
    if refused or plans is None:
        return f"the protected environments are not ready ({why})"
    if any(plan != "ok" for plan in plans.values()):
        return f"the protected environments are not ready ({', '.join(f'{k}: {v}' for k, v in plans.items())})"
    doc = _json(_run(["gh", "api", f"repos/{control}"], run=run))
    current = doc.get("default_branch") if isinstance(doc, dict) else None
    if not isinstance(current, str) or current != base:        # GitHub's own value: a null is no branch named "null"
        return f"{control}'s default branch is {current if isinstance(current, str) else 'unknown'}, not {base}"
    try:
        sha = _run(["gh", "api", f"repos/{control}/contents/{TICK}?ref={base}", "--jq", ".sha"], run=run).strip()
    except A.ReadError:
        sha = ""
    if not re.fullmatch(r"[0-9a-f]{40}", sha):          # the file's own sha, or there is no tick to start
        return f"{control} has no {TICK} on {base}: nothing was switched on (take the engine first)"
    return None


def switch_on(control, base, run=subprocess.run, wait=900, sleep=time.sleep, clock=time.monotonic):
    """The kill switch on and one tick started on `base`: {"enabled", "run", "status", "conclusion",
    "mirror"}. `wait` seconds at most for the run (0: start it and return). Refused, with nothing
    changed, when `base` carries no tick."""
    if not REPO.fullmatch(control or "") or not REF.fullmatch(base or ""):
        raise A.ReadError("unreadable", "the control repository is OWNER/NAME and its branch a plain name")
    why = switch_refusal(control, base, run)
    if why:
        raise A.ReadError("refused", f"not switched on: {why}")
    before = {r["id"] for r in _runs(control, base, run)}
    _run(["gh", "variable", "set", "AGENTS_ENABLED", "--body", "true", "--repo", control], run=run)
    out = {"enabled": True, "run": None, "status": None, "conclusion": None, "mirror": None}
    try:
        _run(["gh", "workflow", "run", "tick.yml", "--repo", control, "--ref", base], run=run)
    except A.ReadError as e:
        # On all the same: GitHub's own schedule starts the tick within ten minutes.
        out["status"] = f"not started: {e}; its schedule starts it within ten minutes"
        return out
    end = clock() + max(0, wait)
    found = None
    while True:
        found = found or next((r for r in _runs(control, base, run) if r["id"] not in before), None)
        if found:
            found = json.loads(_run(["gh", "api", f"repos/{control}/actions/runs/{found['id']}"], run=run))
            out.update(run=found.get("html_url"), status=found.get("status"), conclusion=found.get("conclusion"))
        if (found and found.get("status") == "completed") or clock() >= end:
            break
        sleep(15)
    if found and found.get("status") == "completed":
        out["mirror"] = mirrored(control, found["id"], run)
    return out


def mirrored(control, run_id, run=subprocess.run):
    """Whether the tick's run left its feed with the broker: "success", or what stopped it. The
    step never fails a tick (continue-on-error, and its script exits 0 whatever happens), so its
    conclusion says nothing: its own words in the job's log do."""
    jobs = json.loads(_run(["gh", "api", f"repos/{control}/actions/runs/{run_id}/jobs?per_page=100"], run=run))
    for job in jobs.get("jobs") or []:
        step = next((s for s in job.get("steps") or [] if s.get("name") == MIRROR_STEP), None)
        if step is None:
            continue
        if step.get("conclusion") in ("skipped", None):
            return "not run (skipped: the tick's plan did not finish, or AGENT_BROKER_URL is unset)"
        try:
            log = _run(["gh", "api", f"repos/{control}/actions/jobs/{job['id']}/logs"], run=run)
        except A.ReadError as e:
            return f"unknown: its log can't be read ({e})"
        if MIRROR_LEFT in log:
            return "success"
        said = re.search(re.escape(MIRROR_NOT) + r"\s*(.*)", log)
        return "failure: " + (said.group(1).strip()[:300] if said else "the step said neither")
    return "not run"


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


_SETTINGS = contextvars.ContextVar("bromigos_engine_settings", default=None)


@contextlib.contextmanager
def with_settings(files):
    """Within this block, take() also adds `files` ({name: rendered text}, render_github's
    "files") to the control repository: what `bromigos business engine take` passes."""
    token = _SETTINGS.set(dict(files or {}))
    try:
        yield
    finally:
        _SETTINGS.reset(token)


def _last_line(node):
    """The 0-based index of the last line a node's text is on."""
    if isinstance(node, yaml.MappingNode) and node.value and not node.flow_style:
        return _last_line(node.value[-1][1])
    if isinstance(node, yaml.SequenceNode) and node.value and not node.flow_style:
        return _last_line(node.value[-1])
    end = node.end_mark
    return end.line if end.column > 0 else end.line - 1


def _filled(live, want):
    """`live` with every key of `want` it lacks added, at any depth; nothing it has changed."""
    if not (isinstance(live, dict) and isinstance(want, dict)):
        return live
    out = dict(live)
    for k, v in want.items():
        out[k] = _filled(live[k], v) if k in live else v
    return out


def _compare(live, want, path, missing, differs):
    """The paths `want` has and `live` lacks, at any depth, into `missing`; those whose values
    differ into `differs`. For a mapping written on one line, where nothing is added."""
    for k, v in want.items():
        here = path + (k,)
        if k not in live:
            missing.append(yamltext.path_text(here))
        elif isinstance(v, dict) and isinstance(live[k], dict):
            _compare(live[k], v, here, missing, differs)
        elif live[k] != v:
            differs.append(yamltext.path_text(here))


def _plan(node, live, want, path, inserts, added, differs, name):
    if node.flow_style or not node.value:
        missing = []
        _compare(live, want, path, missing, differs)
        if missing:
            raise A.ReadError("failed", f"{name}: {yamltext.path_text(path)} is written on one line, so "
                                        f"{', '.join(missing)} can't be added to it: add {'them' if len(missing) > 1 else 'it'} by hand")
        return
    nodes = {k.value: v for k, v in node.value}
    indent = node.value[0][0].start_mark.column
    anchor = node.value[0][0].start_mark.line - 1
    for k, v in want.items():
        here = path + (k,)
        if k in live:
            anchor = _last_line(nodes[k])
            if isinstance(v, dict) and isinstance(live[k], dict) and isinstance(nodes[k], yaml.MappingNode):
                _plan(nodes[k], live[k], v, here, inserts, added, differs, name)
            elif live[k] != v:
                differs.append(yamltext.path_text(here))
            continue
        notes = {(k,): render_github.NOTES[here]} if here in render_github.NOTES else None
        lines = [" " * indent + line for line in yamltext.dump({k: v}, notes=notes, subset=True).splitlines()]
        inserts.setdefault(anchor, []).extend(([""] if not path else []) + lines)
        added.append(yamltext.path_text(here))


def add_settings(text, rendered, name="business.yml"):
    """`text` (the control repository's file, or None) with what `rendered` (the manifest's
    render of it) has and it lacks added, at any depth, even a value the engine would assume:
    (new text, [added paths], [paths whose value differs, left as they are]). New text is None
    when nothing is missing. Lines already there stay as they were, comments too, in a file
    of comments only as well."""
    want, _ = yamltext.load(rendered)
    if text is None or not text.strip():
        return rendered, [yamltext.path_text((k,)) for k in want], []
    try:
        live, _ = yamltext.load(text)
        node = yaml.compose(text, Loader=yaml.SafeLoader)
    except yamltext.YamlError as e:
        raise A.ReadError("failed", f"the control repository's {name} isn't YAML this can read: {e}") from None
    if live is None:
        if node is not None:
            # An explicit null (`null`, `~`) is not a file of comments only: a mapping
            # appended to it would not be the file the business wrote.
            raise A.ReadError("failed", f"the control repository's {name} isn't a mapping")
        out = text.rstrip("\n") + "\n\n" + rendered
        try:
            got, _ = yamltext.load(out)
        except yamltext.YamlError as e:
            got = e
        if got != want:
            raise A.ReadError("failed", f"adding the settings to {name}, a file of comments only, would not give them: "
                                        "nothing was changed; add them by hand")
        return out, [yamltext.path_text((k,)) for k in want], []
    if not isinstance(live, dict) or not isinstance(node, yaml.MappingNode):
        raise A.ReadError("failed", f"the control repository's {name} isn't a mapping")
    inserts, added, differs = {}, [], []
    _plan(node, live, want, (), inserts, added, differs, name)
    if not added:
        return None, [], differs
    lines = text.splitlines()
    for anchor in sorted(inserts, reverse=True):
        lines[anchor + 1:anchor + 1] = inserts[anchor]
    out = "\n".join(lines) + "\n"
    try:
        got, _ = yamltext.load(out)
    except yamltext.YamlError as e:
        got = e
    if got != _filled(live, want):
        raise A.ReadError("failed", f"adding {', '.join(added)} to {name} would change more than it adds: "
                                    "nothing was changed; add them by hand")
    return out, added, differs


def _settings(ctl, files, write):
    """Each rendered file against the clone's: {name: {"add", "differs", "created"}}, written when `write`."""
    out = {}
    for name, rendered in sorted((files or {}).items()):
        path = os.path.join(ctl, name)
        if os.path.dirname(name) or os.path.islink(path) or (os.path.lexists(path) and not os.path.isfile(path)):
            raise A.ReadError("failed", f"the control repository's {name} is a link or not a plain file: "
                                        "nothing was changed; settings are only added to a plain file")
        text = open(path, encoding="utf-8").read() if os.path.isfile(path) else None
        new, added, differs = add_settings(text, rendered, name)
        out[name] = {"add": added, "differs": differs, "created": text is None}
        if new is not None and write:
            flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
            with os.fdopen(os.open(path, flags, 0o644), "w", encoding="utf-8") as f:
                f.write(new)
    return out


def _settings_text(added):
    """The pull request's paragraph on the settings: what was added, what differs and was kept."""
    out = ""
    for name, s in added.items():
        if s["created"] and s["add"]:
            out += f"`{name}` is new, rendered from the business's manifest.\n\n"
        elif s["add"]:
            out += f"Settings the business's manifest has and `{name}` lacked, added: {', '.join(s['add'])}.\n\n"
        if s["differs"]:
            out += (f"In `{name}`, left as they are though the manifest says otherwise: {', '.join(s['differs'])} "
                    "(`bromigos business render --diff` shows both).\n\n")
    return out


def take(control, engine, ref, check=False, run=subprocess.run, python=sys.executable, keep=None, settings=None, variables=None):
    """Take `engine` at `ref` into `control`: {"control", "engine", "commit", "as", "report",
    "settings", "pull_request"}, and for an empty repository "first" (the pushed commit, the
    variables set and the environment). `settings` ({name: rendered text}) defaults to
    with_settings()'s; `variables` ({NAME: value}) are set only on a first take."""
    files = settings if settings is not None else _SETTINGS.get()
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
        first = is_empty(control, run)
        resumed = not first and unfinished_first(control, base, run)
        if first:
            _run(["gh", "repo", "clone", control, ctl, "--", "--quiet"], run=run, timeout=600)
            _run(["git", "-C", ctl, "symbolic-ref", "HEAD", f"refs/heads/{base}"], run=run)
            if "business.yml" not in (files or {}):
                raise A.ReadError("failed", f"{control} is empty, and the manifest renders no business.yml to start it with")
            # The engine's take refuses a directory without business.yml: the manifest's settings go first.
            for name, text in sorted((files or {}).items()):
                with open(os.path.join(ctl, name), "w", encoding="utf-8") as handle:
                    handle.write(text)
        else:
            _run(["gh", "repo", "clone", control, ctl, "--", "--quiet", "--depth", "1", "--branch", base], run=run, timeout=600)
        # A first take's (or its rerun's) folders, before the engine's take, like its settings: the
        # engine's checks load them. Any other take runs on the fresh clone as it is.
        seeded = seed(ctl) if first or resumed else []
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
        added = _settings(ctl, files, write=not check)
        out = {"control": control, "engine": engine, "commit": sha, "as": login, "base": base, "report": report,
               "settings": added, "checks_ok": p.returncode == 0 and all(c.get("ok") for c in report.get("checks") or []), "pull_request": None,
               "seeded": seeded}
        if first or resumed:
            out["first"] = {"empty": first, "resumed": resumed, "variables": sorted(variables or {}), "pushed": None}
        changed = report.get("add") or report.get("change") or report.get("remove") or any(v["add"] for v in added.values()) or seeded
        if not check and resumed and changed and not _run(["git", "-C", ctl, "status", "--porcelain"], run=run).strip():
            changed = False     # the engine counted files, but the clone already had them all
        if check:
            if first or resumed:
                # What the take would find: its environments read (only read), so --check says a refusal before the take.
                checked = preflight(control, base, run)
                if checked[2]:
                    out["first"].update(environment=checked[1], environment_ok=False)
                    out["checks_ok"] = False
            return out
        if resumed and not changed:
            # Nothing to add, but the settings may be what the last run didn't get to: the environments read first, and a
            # refusal leaves everything, its pull requests too, as it was.
            checked = preflight(control, base, run)
            if checked[2]:
                out["first"].update(environment=checked[1], environment_ok=False)
                out["checks_ok"] = False
                return out
            out["first"].update(first_settings(control, base, variables or {}, run, checked))
            if not out["first"]["environment_ok"]:
                out["checks_ok"] = False
                return out
            head = _run(["git", "-C", ctl, "rev-parse", "HEAD"], run=run).strip()
            out["first"]["pull_requests"] = close_own_prs(control, base, head, run)
            return out
        if not changed:
            return out
        if first or resumed:
            # The environments read before the push: one with a rule the take never gives stops it here, with nothing
            # of the repository changed.
            checked = preflight(control, base, run)
            if checked[2]:
                out["first"].update(environment=checked[1], environment_ok=False)
                out["checks_ok"] = False        # never "done": nothing switched on
                return out
            # Nothing to open a pull request against (empty), or the setup isn't finished: the
            # commit goes to the default branch, on top of the first take's when there is one.
            title = f"{FIRST_TITLE}, {sha[:12]} from {engine}" + (", finished" if resumed else "")
            what = (f"into the empty {control}: the manifest's settings" if first else
                    f"again into {control}, whose setup had not finished: what it lacked")
            _run(["git", "-C", ctl, "add", "-A"], run=run)
            _run(["git", "-C", ctl, "-c", f"user.name={login}", "-c", f"user.email={login}@users.noreply.github.com",
                  "commit", "-q", "-m", title, "-m", f"`bromigos business engine take` {what}, then {engine} at {sha} "
                  "by its own `scripts/engine.py take`."], run=run)
            _run(["git", "-C", ctl, "push", "-q", "origin", f"HEAD:refs/heads/{base}"], run=run, timeout=600)
            head = _run(["git", "-C", ctl, "rev-parse", "HEAD"], run=run).strip()
            out["first"].update(pushed=head, **first_settings(control, base, variables or {}, run, checked))
            if not out["first"]["environment_ok"]:
                out["checks_ok"] = False        # the protection did not finish: not done, nothing closed
                return out
            if resumed:
                out["first"]["pull_requests"] = close_own_prs(control, base, head, run)
            return out
        branch = f"engine/{sha[:12]}"
        _run(["git", "-C", ctl, "switch", "-c", branch], run=run)
        _run(["git", "-C", ctl, "add", "-A"], run=run)
        n = len(report["add"]) + len(report["change"]) + len(report["remove"])
        title = f"Engine: take {sha[:12]} from {engine}"
        body = (f"`bromigos business engine take` fetched {engine} at {sha} and ran its `scripts/engine.py take` here: "
                f"{len(report['add'])} new, {len(report['change'])} changed, {len(report['remove'])} removed ({n} files); "
                f"was {report.get('was') or 'not recorded'}. The engine left the business's own files as they are: "
                f"{', '.join(report.get('kept') or [])}.\n\n" + _settings_text(added) + "In the copy: "
                + "; ".join(f"{c['check']}: {'ok' if c['ok'] else 'FAILED'}" for c in report.get("checks") or [])
                + (" (before the settings above were added)" if any(v["add"] for v in added.values()) else "")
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
