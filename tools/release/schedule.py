#!/usr/bin/env python3
"""Scheduled releases (docs/release.md, "The schedule"): whether today's scheduled run cuts a
release candidate or promotes one to stable, and why not when it doesn't. The workflow
(.github/workflows/release-schedule.yml) asks this, then starts the same release-prepare
or release-promote anyone can start by hand, and posts the decision on the repository's
release schedule issue. ghost-package.yml asks it whether bromigos-ghost is behind
ghost's newest release, and moves the PKGBUILD when it is.

  schedule.py rc       [--vector DIR] [--event EVENT] [--now ISO]
  schedule.py stable   [--vector DIR] [--event EVENT] [--now ISO]
  schedule.py status   --kind rc|stable --due 0|1 --reason TEXT [--run-url URL] [--dry-run]
  schedule.py ghost-bump --pkgbuild FILE [--dry-run]

`rc` and `stable` print `due=1` or `due=0`, `reason=…` (and `rc=…` for stable), to stdout
and to $GITHUB_OUTPUT when it is set. A skip is not a failure: the exit is 0 either way.

The network: GitHub, through gh with GH_TOKEN (VECTOR_GH_TOKEN for bromigos-org/vector).
"""
import argparse
import base64
import datetime
import json
import os
import re
import subprocess
import sys
import urllib.request
import hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import release  # noqa: E402

REPO = "bromigos-org/bromigOS"
VECTOR = "bromigos-org/vector"
GHOST = "bromigos-org/ghost"
HOLD_HOURS = 48                 # a candidate is out this long before it may become stable
# From the morning's run to a published candidate (notes, the pull request's checks, the landing, the packages): one cut
# later than this before Friday's 48 hours begin would be too young on Friday, and would replace the one that isn't.
CUT_HOURS = 12
# Friday's stable run: 10:30 in California, summer and winter. GitHub's own cron counts in UTC
# (release-schedule.yml: 30 18 * * 5), so in summer it comes an hour later; the hold counts to the earlier one.
STABLE_WEEKDAY, STABLE_HOUR, STABLE_MINUTE = 4, 10, 30
STATUS_LABEL = "release-schedule"
BLOCKER_LABEL = "release-blocker"
STATUS_TITLE = "Release schedule: what goes out next, and why not"
RELEASE_SUBJECT = re.compile(r"^release: v\d+\.\d+\.\d+(?:-rc\d+)?\b")
RC_TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)-rc(\d+)$")


def utc(s):
    """An ISO time (GitHub's, with Z) as an aware datetime, or None."""
    if not s:
        return None
    return datetime.datetime.fromisoformat(str(s).replace("Z", "+00:00")).astimezone(datetime.timezone.utc)


def pacific(moment):
    try:
        from zoneinfo import ZoneInfo
        return moment.astimezone(ZoneInfo(release.TZ))
    except Exception:  # no tz database: eight hours back, near enough for a day's name
        return moment - datetime.timedelta(hours=8)


def say_time(moment):
    p = pacific(moment)
    zone = p.tzname() or "PT"
    return f"{p.strftime('%A')} {p.day} {p.strftime('%B')}, {p.strftime('%H:%M')} {zone}"


def next_stable_run(now):
    """The next Friday stable run at or after `now`, in UTC."""
    here = pacific(now)
    day = (here + datetime.timedelta(days=(STABLE_WEEKDAY - here.weekday()) % 7)).date()
    at = stable_run_on(day)
    return at if at >= now else stable_run_on(day + datetime.timedelta(days=7))


def stable_run_on(day):
    """The stable run's moment on that day in California, in UTC."""
    wall = datetime.datetime(day.year, day.month, day.day, STABLE_HOUR, STABLE_MINUTE)
    try:
        from zoneinfo import ZoneInfo
        return wall.replace(tzinfo=ZoneInfo(release.TZ)).astimezone(datetime.timezone.utc)
    except Exception:  # no tz database: as `pacific`
        return (wall + datetime.timedelta(hours=8)).replace(tzinfo=datetime.timezone.utc)


def hours(delta):
    return delta.total_seconds() / 3600


# ------------------------------------------------------------------ what main has

def newest_tag(repo_dir, ref="origin/main"):
    t = release.git(repo_dir, "describe", "--tags", "--abbrev=0", "--match", "v[0-9]*", ref, check=False)
    return t if release.ANY_TAG.match(t or "") else None


def unreleased(repo_dir, ref="origin/main"):
    """(the newest release tag on main, the merges on main since it): first-parent commits'
    subjects, the release commits themselves left out."""
    tag = newest_tag(repo_dir, ref)
    rng = f"{tag}..{ref}" if tag else ref
    out = release.git(repo_dir, "log", "--first-parent", "--format=%s", rng, check=False)
    return tag, [s for s in out.splitlines() if s.strip() and not RELEASE_SUBJECT.match(s)]


def all_tags(*repo_dirs):
    """Both repositories' release tags together: a cut tags VECTOR first, so one that stopped half
    way leaves a tag in VECTOR alone, and that release has started all the same."""
    return sorted({t for d in repo_dirs if d for t in release.tags(d)})


def rc_tags(repo_dir, tags=None):
    tags = release.tags(repo_dir) if tags is None else tags
    return sorted((t for t in tags if RC_TAG.match(t)), key=lambda t: tuple(int(x) for x in RC_TAG.match(t).groups()))


def gh_json(path, token=None):
    env = dict(os.environ, **({"GH_TOKEN": token} if token else {}))
    r = subprocess.run(["gh", "api", "-H", "Accept: application/vnd.github+json", path],
                       capture_output=True, text=True, env=env)
    if r.returncode != 0:  # what gh printed stays out: these words are posted publicly
        raise RuntimeError(f"GitHub {path.split('?')[0]}: gh exit {r.returncode}")
    return json.loads(r.stdout or "null")


CI_ROW = re.compile(r"^  (\S.*?)\s{2,}(\S+)\s+([0-9a-f]{7})\b")


def red_rows(stderr):
    """ci-green's table, the workflows that weren't green: "name conclusion at sha". Only these
    structured words are passed on: a job's log lines (its assertions, its errors) never are."""
    out = []
    for line in stderr.splitlines():
        m = CI_ROW.match(line)
        if m and m.group(2) not in release.GREEN:
            out.append(f"{m.group(1).strip()} {m.group(2)} at {m.group(3)}")
    return out


def ci_red(repo, token=None):
    """'' when main's CI is green (release.py ci-green, the release's own guard), else which
    workflows weren't. Its own log and summary stay out of ours: they quote job logs."""
    env = dict(os.environ, **({"GH_TOKEN": token} if token else {}))
    env.pop("GITHUB_STEP_SUMMARY", None)
    r = subprocess.run([sys.executable, os.path.join(HERE, "release.py"), "ci-green", "--repo", repo],
                       capture_output=True, text=True, env=env)
    if r.returncode == 0:
        return ""
    rows = red_rows(r.stderr)
    words = f"{repo}: " + ("; ".join(rows) if rows else "main's CI isn't green (the run of release-prepare by hand says which)")
    print(f"schedule: {words}", file=sys.stderr)
    return words[:600]


# ------------------------------------------------------------------ decisions (pure)

def rc_decision(now, event, merges, open_release_prs, running, red, hold):
    """(due, reason) for a release candidate today.
    merges: {repo name: (tag, [subjects])}; open_release_prs: [(number, branch)];
    running: [run name with its link]; red: [reason]; hold: None or the candidate Friday's
    stable run would promote, {"tag", "published", "friday"}."""
    if event == "schedule" and pacific(now).weekday() >= 5:
        return False, "it's the weekend in California: candidates are cut on weekdays"
    if open_release_prs:
        n, branch = open_release_prs[0]
        return False, (f"the release PR #{n} ({branch}) is still open: the next candidate waits until it lands "
                       "through the merge line or is closed")
    if running:
        return False, "a release is running now: " + "; ".join(running)
    waiting = {name: subs for name, (_, subs) in merges.items() if subs}
    if not waiting:
        since = ", ".join(f"{name} {tag or '(no tag)'}" for name, (tag, _) in merges.items())
        return False, f"nothing has merged since the last release ({since})"
    if red:
        return False, "main isn't green, and no release is cut from a red main: " + "; ".join(red)
    if hold and hold.get("unread"):
        return False, (f"holding {hold['tag']} for Friday's stable run ({say_time(hold['friday'])}): a check of it couldn't be "
                       "read today, so whether Friday can promote it isn't known, and a new candidate would replace it")
    if hold:
        return False, (f"holding {hold['tag']} for Friday's stable run ({say_time(hold['friday'])}): it has been out since "
                       f"{say_time(hold['published'])}, and a new candidate would replace it. What merged since goes into "
                       "the next candidate, after the promotion")
    counts = ", ".join(f"{len(s)} in {name}" for name, s in waiting.items())
    return True, f"{counts} merged since the last release, and main is green"


def promotable_by(rc, now):
    """The candidate's hold: {"tag", "published", "friday"} when a new one could no longer be out
    HOLD_HOURS by Friday's stable run (from Wednesday morning) and this candidate will have been out HOLD_HOURS by then; else None."""
    if not rc or rc.get("stable") or rc.get("withdrawn") or not rc.get("published") or rc.get("blockers") \
            or rc.get("rollback") or rc.get("commit_red"):
        return None
    friday = next_stable_run(now)
    if hours(friday - now) > HOLD_HOURS + CUT_HOURS or hours(friday - rc["published"]) < HOLD_HOURS:
        return None
    return {"tag": rc["tag"], "published": rc["published"], "friday": friday}


def stable_decision(now, event, rc):
    """(due, reason) for promoting the newest candidate. rc: {"tag", "stable" (its vX.Y.Z exists),
    "published" (its GitHub Release, or None), "withdrawn", "rollback" (words or ''),
    "commit_red" ([words]), "red" ([words]), "blockers" ([words])} or None."""
    if event == "schedule" and pacific(now).weekday() != 4:
        return False, "stable releases go out on Fridays"
    if rc and rc.get("running"):  # a promotion started now would wait behind it, unchecked by then
        return False, "a release is running now: " + "; ".join(rc["running"])
    if not rc:
        return False, "there is no release candidate"
    tag = rc["tag"]
    if rc.get("superseded"):
        return False, f"{rc['superseded']} is newer than {tag} and stable already: no newer candidate has been cut since"
    if rc.get("stable"):
        return False, f"{tag} is stable already: no newer candidate has been cut since"
    if not rc.get("published"):
        return False, f"{tag} has no GitHub Release: it was tagged but never published"
    if rc.get("withdrawn"):
        return False, f"{tag} was withdrawn ({rc.get('withdrawn_why') or 'its GitHub Release says so'})"
    out = hours(now - rc["published"])
    if out < HOLD_HOURS:
        return False, (f"{tag} has been out {out:.0f} hours (since {say_time(rc['published'])}); "
                       f"it needs {HOLD_HOURS} with no problems first")
    if rc.get("rollback"):
        return False, f"the rc channel was rolled back after {tag}: {rc['rollback']}"
    if rc.get("blockers"):
        return False, "open release blockers: " + "; ".join(rc["blockers"])
    if rc.get("commit_red"):
        return False, f"{tag}'s own commit has red CI: " + "; ".join(rc["commit_red"])
    if rc.get("iso_red"):
        return False, rc["iso_red"]
    if rc.get("red"):
        return False, "main isn't green: " + "; ".join(rc["red"])
    return True, f"{tag} has been out {out:.0f} hours with no rollback, no red CI and no open blocker"


# ------------------------------------------------------------------ what GitHub says

def open_release_prs():
    pulls = gh_json(f"repos/{REPO}/pulls?state=open&per_page=100") or []
    return [(p["number"], p["head"]["ref"]) for p in pulls
            if str(p.get("head", {}).get("ref", "")).startswith("release/v") and not p.get("draft")]


def running_releases():
    out = []
    for wf in ("release.yml", "release-prepare.yml", "release-promote.yml"):
        for status in ("in_progress", "queued"):
            runs = (gh_json(f"repos/{REPO}/actions/workflows/{wf}/runs?status={status}&per_page=5") or {}).get("workflow_runs", [])
            # not the run asking (release-promote's own recheck before it tags)
            out += [f"{r['name']} ({r['html_url']})" for r in runs if str(r.get("id")) != os.environ.get("GITHUB_RUN_ID", "")]
    return out


# A blocker may name its own end, on a line of its own in the issue's text: "Holds until: 2027-01-08 00:00 Pacific"
UNTIL_LINE = re.compile(r"^Holds until: (\d{4}-\d{2}-\d{2} \d{2}:\d{2}) Pacific$")
UNTIL_LIKE = re.compile(r"^\W*holds\s+until\b", re.I)
# whose text may end a hold: the repository is public, and an issue's author can edit it at any time
WORKS_HERE = {"OWNER", "MEMBER", "COLLABORATOR"}


def holds_until(issue):
    """(the end this blocker names or None, why a line that looks like one doesn't count or ''). Without
    exactly one line that reads as a time, from someone who works here, it holds until it is closed."""
    lines = [s.strip() for s in str(issue.get("body") or "").splitlines()]
    like = [s for s in lines if UNTIL_LIKE.match(s)]
    if not like:
        return None, ""
    if issue.get("author_association") not in WORKS_HERE:
        return None, 'its "Holds until" line isn\'t from someone who works on this repository'
    found = UNTIL_LINE.match(like[0])
    if len(like) > 1 or not found:
        return None, 'its "Holds until" line isn\'t one time like "Holds until: 2027-01-08 00:00 Pacific"'
    try:
        from zoneinfo import ZoneInfo
        end = datetime.datetime.strptime(found.group(1), "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo(release.TZ))
    except Exception:  # no such day, or no tz database: no end is guessed
        return None, 'its "Holds until" line names no time that could be worked out'
    return end.astimezone(datetime.timezone.utc), ""


def open_blockers(repo, token=None):
    items = gh_json(f"repos/{repo}/issues?state=open&labels={BLOCKER_LABEL}&per_page=100", token) or []
    return len(items), [i for i in items if "pull_request" not in i]


def blockers(vector_token=None, when=None, ended=None):
    """What holds a stable release at `when` (default: now). Those whose own end has passed by then
    don't; they are added to `ended`, when given, in words."""
    when = when or datetime.datetime.now(datetime.timezone.utc)
    out = []
    for repo, token in ((REPO, None), (VECTOR, vector_token)):
        try:
            total, items = open_blockers(repo, token)
            if total >= 100:  # a full page: what's past it can't be read here, so it holds
                out.append(f"{repo} has more open items labelled {BLOCKER_LABEL} than one read takes (100 or more)")
                continue
        except RuntimeError as e:
            out.append(f"{repo}'s blockers couldn't be read ({e})")
            continue
        # numbers only: an issue's title is its author's words, and these lines are posted publicly
        for i in items:
            until, why = holds_until(i)
            name = f"{repo}#{i['number']}"
            if until and until <= when:
                if ended is not None:
                    ended.append(f"{name} held until {say_time(until)}")
            else:
                note = f"until {say_time(until)}" if until else why
                out.append(name + (f" ({note})" if note else ""))
    return out


def rolled_back(tag, runs):
    """Words for the first run in `runs` (packages.yml, by hand) that published an older release's
    tag again: the rollback in docs/release.md, "Withdrawing it". The run API doesn't say which
    channel a run by hand published, so any successful one on an older tag counts: holding a
    promotion by mistake costs a week, promoting after a rollback costs the users."""
    mine = release.vtuple(tag)
    for r in runs:
        ref = r.get("head_branch") or ""
        # whatever its conclusion: a run can publish and still end red in a later job, or be cancelled after
        if r.get("conclusion") != "skipped" and release.ANY_TAG.match(ref) and ref != tag and release.vtuple(ref) <= mine:
            return f"packages.yml ran on {ref} again ({say_time(utc(r.get('updated_at') or r['created_at']))}, {r['html_url']})"
    return ""


def older_tags(tag, tags):
    """Every release older than `tag`, newest first: any of them published again is a rollback.
    One read each, in each repository; the deep check runs only for a promotion, or a hold."""
    mine = release.vtuple(tag)
    older = [t for t in tags if release.ANY_TAG.match(t) and t != tag and release.vtuple(t) <= mine]
    return sorted(older, key=lambda t: (release.vtuple(t), "-rc" not in t, t), reverse=True)


def rollback(tag, published, vector_token=None, tags=None, vector_tags=None):
    """rolled_back's words when packages.yml ran on one of older_tags in either repository after
    `tag` went out, by hand or a re-run of its tag's own run (read per tag, by when each run last
    moved), else ''. Unreadable counts as a rollback: the promotion waits rather than guess."""
    tags = release.tags(ROOT) if tags is None else tags
    # each repository's own tags: a cut that stopped half way can leave a tag in VECTOR alone
    for repo, token, mine in ((REPO, None, tags), (VECTOR, vector_token, tags if vector_tags is None else vector_tags)):
        for old in older_tags(tag, mine):
            try:
                got = gh_json(f"repos/{repo}/actions/workflows/packages.yml/runs?branch={old}&per_page=100", token) or {}
            except RuntimeError as e:
                return f"{repo}'s packages runs on {old} couldn't be read ({str(e)[:160]})"
            runs = [r for r in got.get("workflow_runs", []) if (utc(r.get("updated_at") or r.get("created_at")) or published) >= published]
            if (got.get("total_count") or 0) > len(got.get("workflow_runs", [])):
                return f"{repo} has more packages runs on {old} than one read takes ({got.get('total_count')})"
            words = rolled_back(tag, runs)
            if words:
                return f"in {repo}: {words}"
    return ""


def runs_red(runs, sha):
    """What keeps a commit's own CI from counting as green: each workflow's newest push run (on
    main, or on the candidate's tag: the release workflows left out) still running, or ended
    anything but green; no run at all. A run by hand or on a schedule may have other inputs,
    so it never stands for a push run."""
    newest = {}
    for r in runs:
        if r["name"] in release.IGNORED_WORKFLOWS or r.get("event", "push") != "push":
            continue
        k = (r["workflow_id"], r.get("head_branch"))
        if k not in newest or (r["created_at"], r.get("run_attempt") or 1) > (newest[k]["created_at"], newest[k].get("run_attempt") or 1):
            newest[k] = r
    if not newest:
        return [f"no CI run on {sha[:7]}"]
    out = []
    for r in newest.values():
        if r.get("status") != "completed":
            out.append(f"{r['name']} still running ({r['html_url']})")
        elif r.get("conclusion") not in release.GREEN:
            out.append(f"{r['name']} {r.get('conclusion')} ({r['html_url']})")
    return out


# The ISO workflow's runs that publish: the weekly edge ISO and one started by hand. A stable tag's ISO
# is built by the same job after the stable channel publishes, so a red one here means a stable release
# without its installer (2026-12-21: iso.yml had failed on every publishing run since 12-17, while its
# push and pull request runs, which publish nothing, stayed green).
ISO_PUBLISHING_EVENTS = ("schedule", "workflow_dispatch")


ISO_PUBLISH_STEP = "Sign and publish"
# A by-hand run with import_release_parts publishes a stable release's ISO from parts, through its own job
ISO_IMPORT_JOB, ISO_IMPORT_STEP = "Move a Release's ISO parts to the bucket", "Join, verify, publish, then remove the parts"


def published_steps(jobs):
    """For each medium's build job (`ISO (<medium>)`), its "Sign and publish" step's conclusion
    ('' when it has none): a build by hand with publish off skips them all."""
    out = []
    for job in jobs or []:
        if not str(job.get("name") or "").startswith("ISO ("):
            continue
        step = next((st for st in job.get("steps") or [] if st.get("name") == ISO_PUBLISH_STEP), None)
        # a step that started and has no conclusion is "started": it may have uploaded part of its medium
        out.append("" if step is None else str(step.get("conclusion") or ("started" if step.get("started_at") else "")))
    return out


def iso_media(root=None):
    """The media iso.yml builds, as its jobs are named: `ISO (<dir>)` for each iso/<dir>/profiledef.sh."""
    import glob
    return {f"ISO ({os.path.basename(os.path.dirname(p))})" for p in glob.glob(os.path.join(root or ROOT, "iso", "*", "profiledef.sh"))}


def iso_run_verdict(run, jobs, media=None):
    """("skip" | "clear" | "red") for one finished ISO run, from every attempt's jobs. skip: it
    published nothing in any attempt (cancelled before publishing, or a build by hand with publish
    off). clear: every medium's newest attempt published. red: anything else, a half-published run too."""
    imports = [str(st.get("conclusion") or ("started" if st.get("started_at") else "")) for j in jobs if j.get("name") == ISO_IMPORT_JOB
               for st in j.get("steps") or [] if st.get("name") == ISO_IMPORT_STEP]
    if any(c not in ("", "skipped", "success") for c in imports):
        return "red"  # an import that started and didn't finish may have left part of a release's ISO
    ever = published_steps(jobs)
    # only a by-hand run may publish nothing on purpose (publish off), or any run cancelled before it
    # published: a scheduled run always publishes, so one that finished without publishing is broken
    if all(c in ("", "skipped") for c in ever) and (run.get("conclusion") == "cancelled"
                                                     or (run.get("conclusion") == "success" and run.get("event") == "workflow_dispatch")):
        return "skip"
    newest: dict = {}
    for job in jobs:
        name = str(job.get("name") or "")
        if not name.startswith("ISO ("):
            continue
        attempt = int(job.get("run_attempt") or 1)
        if name not in newest or attempt > newest[name][0]:
            newest[name] = (attempt, job)
    if media is not None and set(newest) != set(media):
        return "red"  # a medium missing (a build of an older ref by hand), or one main doesn't make
    medium_steps = [published_steps([job])[0] for _, job in newest.values()]
    if run.get("conclusion") == "success" and medium_steps and all(c == "success" for c in medium_steps):
        return "clear"
    return "red"


def last_publish_at(jobs) -> str:
    """When this run last touched the package server: the latest start of any of its publish or
    import steps, over every attempt ('' when none ran)."""
    return max((str(st.get("started_at") or "") for j in jobs or [] for st in j.get("steps") or []
                if st.get("name") in (ISO_PUBLISH_STEP, ISO_IMPORT_STEP) and st.get("started_at")), default="")


def iso_red(runs, jobs_of, media=None):
    """Words when stable can't count on its ISO, else ''. Two runs must each have published every
    medium: the newest publishing run by when it was made, and the run that last touched the
    package server (any attempt's publish or import step, a re-run of an older one included); one
    still running holds; jobs_of(run) -> every attempt's jobs, or None when they couldn't all be
    read (which holds too)."""
    going = [r for r in runs if r.get("event") in ISO_PUBLISHING_EVENTS and r.get("head_branch") == "main" and r.get("status") != "completed"]
    if going:  # a publishing build (or its re-run) in progress: what it leaves isn't known yet
        return f"an ISO build that publishes is running now ({going[0].get('html_url')}): stable waits for its end"
    # a by-hand run that ended `skipped` did nothing; a scheduled one that did is a schedule that publishes nothing
    done = [r for r in runs if r.get("event") in ISO_PUBLISHING_EVENTS and r.get("status") == "completed"
            and r.get("head_branch") == "main" and not (r.get("conclusion") == "skipped" and r.get("event") == "workflow_dispatch")]
    jobs_by: dict = {}

    def jobs_for(run):
        if run["id"] not in jobs_by:
            jobs_by[run["id"]] = jobs_of(run)
        return jobs_by[run["id"]]

    def red_words(run):
        return (f"the newest ISO build that publishes ({run.get('event')}, {run.get('created_at')}) ended {run.get('conclusion')}, "
                f"not every medium published ({run.get('html_url')}): a stable release would come out without its ISO")

    # 1. the newest publishing run by when it was made
    newest = None
    for run in sorted(done, key=lambda r: (r.get("created_at") or "", r["id"]), reverse=True):
        jobs = jobs_for(run)
        if jobs is None:
            return f"the ISO run {run.get('html_url')}'s jobs couldn't all be read"
        v = iso_run_verdict(run, jobs, media)
        if v != "skip":
            newest = run
            if v != "clear":
                return red_words(run)
            break
    if newest is None:
        return "no ISO build that publishes has run on main lately: a stable release would come out without a tested installer"
    # 2. the run that last touched the package server: only a run whose latest attempt started after
    # the newest one was made can have, so only those are read
    since = newest.get("created_at") or ""
    last, last_at = newest, last_publish_at(jobs_for(newest))
    for run in done:
        if run is newest or (run.get("run_started_at") or run.get("created_at") or "") < since:
            continue
        jobs = jobs_for(run)
        if jobs is None:
            return f"the ISO run {run.get('html_url')}'s jobs couldn't all be read"
        at = last_publish_at(jobs)
        if at and at > last_at:
            last, last_at = run, at
    if last is not newest and iso_run_verdict(last, jobs_for(last), media) != "clear":
        return red_words(last)
    return ""


def commit_red(repo, sha, token=None):
    try:
        got = gh_json(f"repos/{repo}/actions/runs?head_sha={sha}&per_page=100", token) or {}
    except RuntimeError as e:
        return [f"{repo}'s runs on {sha[:7]} couldn't be read ({str(e)[:160]})"]
    if (got.get("total_count") or 0) > len(got.get("workflow_runs", [])):
        return [f"{repo} has more runs on {sha[:7]} than one read takes ({got.get('total_count')})"]
    return [f"{repo}: {w}" for w in runs_red(got.get("workflow_runs", []), sha)]


def vector_release(tag, token):
    """(words, published): words when VECTOR's GitHub Release of `tag` says withdrawn, is missing
    or can't be read (the promotion waits rather than guess), else '' and when it was published."""
    try:
        rel = gh_json(f"repos/{VECTOR}/releases/tags/{tag}", token)
    except RuntimeError as e:
        return f"VECTOR's {tag} GitHub Release couldn't be read ({str(e)[:160]})", None
    published = utc((rel or {}).get("published_at"))
    if not rel or rel.get("draft") or not published:
        return f"VECTOR's {tag} has no published GitHub Release", None
    if "withdrawn" in str(rel.get("name") or "").lower():
        return f"VECTOR's {tag} GitHub Release says so", None
    return "", published


def candidate(now, vector_dir=None, vector_token=None, deep=True, when=None):
    """The newest release candidate and what holds it back, or None. `when`: the moment its blockers
    are asked about, when that isn't now (Friday's stable run, for a hold in the week before it)."""
    tags = rc_tags(ROOT)
    if not tags:
        return None
    tag = tags[-1]
    version = tag.split("-rc")[0]
    both = all_tags(ROOT, vector_dir)
    rc = {"tag": tag, "stable": version in both, "published": None, "withdrawn": False}
    newer = [t for t in both if release.STABLE_TAG.match(t) and release.vtuple(t) > release.vtuple(tag)]
    if newer:  # a later stable release went out without it: it's abandoned, never promoted over that
        rc.update(stable=True, superseded=max(newer, key=release.vtuple))
    if rc["stable"]:
        return rc
    try:
        rel = gh_json(f"repos/{REPO}/releases/tags/{tag}")
    except RuntimeError:
        rel = None
        rc["read_error"] = f"bromigOS's {tag} GitHub Release couldn't be read"
    if rel and not rel.get("draft"):
        rc["published"] = utc(rel.get("published_at"))
        if "withdrawn" in str(rel.get("name") or "").lower():
            rc.update(withdrawn=True, withdrawn_why="its GitHub Release says so")
    if vector_dir and not rc["withdrawn"]:
        # a cut tags VECTOR first: one that stopped half way leaves VECTOR a newer candidate alone
        key = lambda t: tuple(int(x) for x in RC_TAG.match(t).groups())  # noqa: E731
        newer_v = [t for t in rc_tags(None, both) if key(t) > key(tag)]
        if newer_v:
            rc.update(withdrawn=True, withdrawn_why=f"VECTOR has a newer candidate, {newer_v[-1]}, that bromigOS doesn't: a cut stopped half way")
    if vector_token and rc["published"] and not rc["withdrawn"]:
        # VECTOR is promoted with it: its candidate counts too, and the 48 hours run from the later of the two
        why, vpublished = vector_release(tag, vector_token)
        if why:
            rc.update(withdrawn=True, withdrawn_why=why)
        else:
            rc["first_published"] = min(rc["published"], vpublished)  # rollbacks count from the earlier
            rc["published"] = max(rc["published"], vpublished)
    if deep and rc["published"]:
        try:
            iso_runs = []
            # by event (its many skipped runs after each package build fill any page), the newest 300 of
            # each: a re-run of a run older than those isn't seen (the weekly edge ISO makes 52 a year)
            for event in ISO_PUBLISHING_EVENTS:
                for page in (1, 2, 3):
                    got = (gh_json(f"repos/{REPO}/actions/workflows/iso.yml/runs?branch=main&event={event}&per_page=100&page={page}") or {})
                    iso_runs += got.get("workflow_runs", [])
                    if len(got.get("workflow_runs", [])) < 100:
                        break
            def jobs_of(run):
                jobs, total = [], None
                try:
                    for page in (1, 2, 3):
                        got = gh_json(f"repos/{REPO}/actions/runs/{run['id']}/jobs?filter=all&per_page=100&page={page}") or {}
                        total = got.get("total_count")
                        jobs += got.get("jobs") or []
                        if len(got.get("jobs") or []) < 100:
                            break
                except RuntimeError:
                    return None
                return jobs if isinstance(total, int) and len(jobs) == total else None  # every attempt's, or unread
            rc["iso_red"] = iso_red(iso_runs, jobs_of, iso_media())
        except RuntimeError as e:
            rc["iso_red"] = f"the ISO workflow's runs couldn't be read ({str(e)[:160]})"
        rc["rollback"] = rollback(tag, rc.get("first_published") or rc["published"], vector_token,
                                  vector_tags=sorted(set(release.tags(ROOT)) | set(release.tags(vector_dir))) if vector_dir else None)
        rc["commit_red"] = commit_red(REPO, release.git(ROOT, "rev-parse", f"{tag}^{{commit}}"))
        if vector_dir:  # VECTOR's candidate is promoted with it: its own commit's CI counts too
            vsha = release.git(vector_dir, "rev-parse", "-q", "--verify", f"refs/tags/{tag}^{{commit}}", check=False)
            rc["commit_red"] += commit_red(VECTOR, vsha, vector_token) if vsha else [f"{VECTOR} has no {tag}"]
    # the blockers last, after the long reads: one opened meanwhile is still seen
    rc["blockers"] = blockers(vector_token, when or now)
    return rc


# ------------------------------------------------------------------ commands

def emit(**kv):
    lines = [f"{k}={str(v).replace(chr(10), ' ')}" for k, v in kv.items()]
    print("\n".join(lines))
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a") as f:
            f.write("\n".join(lines) + "\n")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as f:
            f.write(f"### {'Due' if kv.get('due') == '1' else 'Skipped'}\n\n{kv.get('reason', '')}\n\n")


def now_of(a):
    return utc(a.now) if a.now else datetime.datetime.now(datetime.timezone.utc)


def next_version(repo_dir, vector_dir=None):
    """What the next candidate is of: the open candidate's version (one that isn't stable, newer
    than the last stable release), else the next patch after the newest stable release in
    either repository (release.py's `patch` counts from bromigOS's alone). A minor or major started by hand goes on
    as its own next candidate instead of falling back to a patch beside it."""
    both = all_tags(repo_dir, vector_dir)
    tags = rc_tags(None, both)
    stable = [t for t in both if release.STABLE_TAG.match(t)]
    last = max(stable, key=release.vtuple) if stable else None
    if tags:
        version = tags[-1].split("-rc")[0]
        if version not in stable and (not last or release.vtuple(version) > release.vtuple(last)):
            return version[1:]
    if last:  # the next patch after the newest stable release in either repository, written out
        a, b, c = release.vtuple(last)
        return f"{a}.{b}.{c + 1}"
    return "patch"


UNREAD = ("couldn't be read", "than one read takes")


def unreadable(rc):
    """Whether any of the candidate's checks failed to read GitHub, rather than said no."""
    if not rc:
        return False
    words = [rc.get("rollback") or "", rc.get("withdrawn_why") or "", rc.get("read_error") or "", rc.get("iso_red") or ""] + list(rc.get("commit_red") or []) + list(rc.get("blockers") or [])
    return any(u in w for w in words for u in UNREAD)


def hold_for(now, get):
    """The hold rc_decision gets: when a new candidate would be too young for Friday's stable run and one
    waits for it, promotable_by on the full checks (get(deep) -> the candidate); and when a check
    couldn't be read, a hold all the same (`unread`): a failed read says nothing about Friday."""
    rc = get(False)
    if not rc or rc.get("stable") or hours(next_stable_run(now) - now) > HOLD_HOURS + CUT_HOURS:
        return None
    if not unreadable(rc):
        if not promotable_by(rc, now):
            return None
        rc = get(True)
        if not unreadable(rc):
            return promotable_by(rc, now)
    return {"tag": rc["tag"], "published": rc.get("published"), "friday": next_stable_run(now), "unread": True}


def rc_cmd(a):
    now = now_of(a)
    vtoken = os.environ.get("VECTOR_GH_TOKEN") or None
    merges = {"bromigOS": unreleased(ROOT)}
    if a.vector:
        merges["VECTOR"] = unreleased(a.vector)
    for name, (tag, subs) in merges.items():
        print(f"schedule: {name}: {len(subs)} merged since {tag or '(no tag)'}", file=sys.stderr)
    red = []
    if any(s for _, s in merges.values()):
        red = [w for w in (ci_red(REPO), ci_red(VECTOR, vtoken) if a.vector else "") if w]
    # the deep checks (rollbacks, the candidate's CI) only when a hold is in question
    # a blocker that ends before Friday's run doesn't stop it: without the hold, today's candidate would,
    # too young for its 48 hours
    hold = hold_for(now, lambda deep: candidate(now, a.vector, vtoken, deep=deep, when=next_stable_run(now)))
    due, reason = rc_decision(now, a.event, merges, open_release_prs(), running_releases(), red, hold)
    emit(due="1" if due else "0", version=next_version(ROOT, a.vector) if due else "", reason=reason)


def refresh_last(rc, vector_token=None, vector_dir=None, when=None):
    """Read again, after the long reads and main's CI, what can change at any moment, the slowest
    first: a rollback since (every older tag), then whether either candidate release is still
    published and not withdrawn (and the later of their times), then the release blockers. The
    newest word before a tag."""
    tag = rc["tag"]
    if not rc.get("published") or rc.get("withdrawn"):
        # not promotable from the first reads (whose CI checks then never ran): nothing to bring back
        rc["blockers"] = blockers(vector_token, when)
        return rc
    rc["rollback"] = rollback(tag, rc.get("first_published") or rc["published"], vector_token,
                              vector_tags=all_tags(ROOT, vector_dir) if vector_dir else None)
    try:
        rel = gh_json(f"repos/{REPO}/releases/tags/{tag}")
    except RuntimeError:
        rel = None
        rc.update(withdrawn=True, withdrawn_why=f"bromigOS's {tag} GitHub Release couldn't be read")
    if rel is not None:
        published = utc(rel.get("published_at")) if not rel.get("draft") else None
        if not published:
            rc.update(published=None)
        elif "withdrawn" in str(rel.get("name") or "").lower():
            rc.update(withdrawn=True, withdrawn_why="its GitHub Release says so")
        else:
            rc["published"] = max(rc["published"], published)
    if vector_dir and rc.get("published") and not rc.get("withdrawn"):
        why, vpublished = vector_release(tag, vector_token)
        if why:
            rc.update(withdrawn=True, withdrawn_why=why)
        else:
            rc["published"] = max(rc["published"], vpublished)
    rc["ended"] = []
    rc["blockers"] = blockers(vector_token, when, rc["ended"])
    return rc


def stable_cmd(a):
    now = now_of(a)
    vtoken = os.environ.get("VECTOR_GH_TOKEN") or None
    rc = candidate(now, a.vector, vtoken)
    if rc and not rc.get("stable") and rc.get("published"):
        rc["red"] = [w for w in (ci_red(REPO), ci_red(VECTOR, vtoken) if a.vector else "") if w]
    if rc:
        rc["running"] = running_releases()
        if not rc.get("stable"):
            refresh_last(rc, vtoken, a.vector, now if a.now else None)
    due, reason = stable_decision(now, a.event, rc)
    if (rc or {}).get("ended"):
        reason += "; no longer holding: " + "; ".join(rc["ended"])
    emit(due="1" if due else "0", rc=(rc or {}).get("tag", ""), reason=reason)


SECTION = {"rc": ("Next release candidate", "Every weekday morning, when something merged since the last release "
                  "and main is green: release-prepare, then the release PR through the merge line."),
           "stable": ("Next stable release", "Friday mornings: the newest candidate, once it has been out 48 hours "
                      f"with no rollback, no red CI and no open issue labelled `{BLOCKER_LABEL}`.")}


def status_body(old, kind, line):
    """The status issue's text with `kind`'s section replaced by `line`."""
    if not old or "<!-- rc -->" not in old:
        old = ("The release schedule keeps this issue up to date with its latest decisions "
               "([docs/release.md](https://github.com/bromigos-org/bromigOS/blob/main/docs/release.md#the-schedule)). "
               f"Label an issue `{BLOCKER_LABEL}` to hold the next stable release.\n")
        for k, (title, when) in SECTION.items():
            old += f"\n## {title}\n\n{when}\n\n<!-- {k} -->\nNot run yet.\n<!-- /{k} -->\n"
    return re.sub(rf"<!-- {kind} -->.*?<!-- /{kind} -->", lambda _: f"<!-- {kind} -->\n{line}\n<!-- /{kind} -->", old, flags=re.S)


def status_line(kind, due, reason, run_url, now):
    what = {"rc": ("Cutting a candidate", "No candidate"), "stable": ("Promoting", "Not promoted")}[kind]
    head = what[0] if due else what[1]
    link = f" ([the run]({run_url}))" if run_url else ""
    return f"**{head}**, {say_time(now)}: {reason}.{link}"


def close_ended(now, dry):
    """Close this repository's blockers whose own end has passed, each read again here: an end moved
    since the decision counts. VECTOR's stay open (this run can't write there); they don't hold either."""
    try:
        _, items = open_blockers(REPO)
    except RuntimeError as e:
        print(f"::warning::the ended blockers couldn't be read, so none is closed ({e})")
        return
    for i in items:
        until, _ = holds_until(i)
        if not until or until > now:
            continue
        said = f"The end this issue names has passed ({say_time(until)}), so it no longer holds the stable release. Closed by the release schedule."
        if dry:
            print(f"would close #{i['number']}: {said}")
            continue
        r = subprocess.run(["gh", "issue", "close", str(i["number"]), "-R", REPO, "--comment", said], capture_output=True, text=True)
        # it doesn't hold any more, closed or not
        print(f"schedule: closed #{i['number']}: {said}" if r.returncode == 0 else f"::warning::#{i['number']} couldn't be closed (gh exit {r.returncode})")


def status_cmd(a):
    now = now_of(a)
    line = status_line(a.kind, a.due == "1", a.reason.rstrip("."), a.run_url, now)
    if a.dry_run or a.now:  # another day's clock never writes
        print(f"would post on the {STATUS_LABEL} issue: {line}")
        if a.kind == "stable":
            close_ended(now, dry=True)
        return
    def gh(*args):
        return release.run(["gh", *args, "-R", REPO]).strip()
    # the label that holds a stable release has to be there before someone needs it
    subprocess.run(["gh", "label", "create", BLOCKER_LABEL, "-R", REPO, "--color", "B60205",
                    "--description", "Holds the next stable release while it is open"], capture_output=True)
    subprocess.run(["gh", "label", "create", STATUS_LABEL, "-R", REPO, "--color", "0E8A16",
                    "--description", "The release schedule's decisions (one open issue)"], capture_output=True)
    number = gh("issue", "list", "--label", STATUS_LABEL, "--state", "open", "--json", "number", "-q", ".[0].number // empty")
    if number:
        old = gh("issue", "view", number, "--json", "body", "-q", ".body")
        body = status_body(old, a.kind, line)
        if body != old:
            release.run(["gh", "issue", "edit", number, "-R", REPO, "--body", body])
    else:
        number = gh("issue", "create", "--title", STATUS_TITLE, "--label", STATUS_LABEL,
                    "--body", status_body("", a.kind, line)).rsplit("/", 1)[-1]
    if a.kind == "stable":  # the week's one stable decision, where people watching it see it
        release.run(["gh", "issue", "comment", number, "-R", REPO, "--body", line])
    print(f"schedule: posted on #{number}: {line}")
    if a.kind == "stable":
        close_ended(now, dry=False)


# ------------------------------------------------------------------ bromigos-ghost

PKG_VER = re.compile(r"(?m)^pkgver=(\S+)$")
OPENCODE = re.compile(r"(?m)^_opencode=(\S+)$")


def bump_pkgbuild(text, version, commit, digest, date, opencode=None):
    """The PKGBUILD moved to ghost `version` at `commit`: _commit, pkgver, pkgrel 1, sha256sums, and the OpenCode it pins."""
    text = re.sub(r"(?m)^_commit=\S+(\s+#.*)?$", f"_commit={commit}   # v{version} ({date})", text, count=1)
    text = PKG_VER.sub(f"pkgver={version}", text, count=1)
    text = re.sub(r"(?m)^pkgrel=\S+$", "pkgrel=1", text, count=1)
    text = re.sub(r"(?m)^sha256sums=\('[0-9a-f]{64}'\)$", f"sha256sums=('{digest}')", text, count=1)
    if opencode:
        text = OPENCODE.sub(f"_opencode={opencode}", text, count=1)
    return text


def bump_opencode(text, version, program, licence):
    """bromigos-ghost-opencode's PKGBUILD moved to OpenCode `version`: pkgver, pkgrel 1, its two checksums."""
    text = PKG_VER.sub(f"pkgver={version}", text, count=1)
    text = re.sub(r"(?m)^pkgrel=\S+$", "pkgrel=1", text, count=1)
    return re.sub(r"(?m)^sha256sums=\('[0-9a-f]{64}'\n\s+'[0-9a-f]{64}'\)$",
                  f"sha256sums=('{program}'\n            '{licence}')", text, count=1)


def fetched(url):
    with urllib.request.urlopen(url, timeout=300) as r:  # noqa: S310 (fixed https URLs)
        return r.read()


def archive_sha256(commit):
    return hashlib.sha256(fetched(f"https://github.com/{GHOST}/archive/{commit}.tar.gz")).hexdigest()


def opencode_sha256(version):
    """The checksums of OpenCode's program, checked against npm's own, and of its licence."""
    name = "@opencode/cli-linux-x64"
    said = json.loads(fetched(f"https://registry.npmjs.org/{name}/{version}"))["dist"]["integrity"]
    program = fetched(f"https://registry.npmjs.org/{name}/-/cli-linux-x64-{version}.tgz")
    if said != "sha512-" + base64.b64encode(hashlib.sha512(program).digest()).decode():
        die(f"{name} {version} isn't the file npm says it is: not moving")
    licence = fetched(f"https://raw.githubusercontent.com/anomalyco/opencode/v{version}/LICENSE")
    return hashlib.sha256(program).hexdigest(), hashlib.sha256(licence).hexdigest()


def ghost_bump_cmd(a):
    with open(a.pkgbuild) as f:
        text = f.read()
    have = PKG_VER.search(text).group(1)
    rel = gh_json(f"repos/{GHOST}/releases/latest")
    tag = rel["tag_name"]
    m = re.fullmatch(r"v(\d+\.\d+\.\d+)", tag)
    if not m:
        emit(due="0", reason=f"ghost's newest release {tag} isn't a version")
        return
    version = m.group(1)
    if tuple(map(int, version.split("."))) <= tuple(map(int, have.split("."))):
        emit(due="0", version=version, reason=f"bromigos-ghost is at {have}, ghost's newest release is {tag}")
        return
    commit = gh_json(f"repos/{GHOST}/commits/{tag}")["sha"]
    first, second = archive_sha256(commit), archive_sha256(commit)  # GitHub's archives have changed under us before
    if first != second:
        die(f"the archive of {commit[:7]} gave two checksums ({first[:12]}, {second[:12]}): not moving")
    date = (utc(rel.get("published_at")) or datetime.datetime.now(datetime.timezone.utc)).date().isoformat()
    # ghost runs one OpenCode, which its own package brings: it moves in the same pull request when ghost's pin does
    pin = json.loads(fetched(f"https://raw.githubusercontent.com/{GHOST}/{commit}/contract/hosts.json"))["pin"]
    if not re.fullmatch(r"\d+\.\d+\.\d+", pin):
        die(f"ghost {tag} pins OpenCode {pin!r}, which isn't a version")
    new = bump_pkgbuild(text, version, commit, first, date, pin)
    if pin != OPENCODE.search(text).group(1):
        with open(a.opencode) as f:
            other = bump_opencode(f.read(), pin, *opencode_sha256(pin))
        if not a.dry_run:
            with open(a.opencode, "w") as f:
                f.write(other)
    if not a.dry_run:
        with open(a.pkgbuild, "w") as f:
            f.write(new)
    emit(due="1", version=version, commit=commit, tag=tag, url=rel.get("html_url", ""),
         reason=f"ghost {tag} is out; bromigos-ghost is at {have}")


def die(msg):
    print(f"schedule: {msg}", file=sys.stderr)
    sys.exit(1)


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("rc", "stable"):
        s = sub.add_parser(name)
        s.add_argument("--vector")
        s.add_argument("--event", default="workflow_dispatch")
        s.add_argument("--now")
    s = sub.add_parser("status")
    s.add_argument("--kind", required=True, choices=["rc", "stable"])
    s.add_argument("--due", required=True, choices=["0", "1"])
    s.add_argument("--reason", required=True)
    s.add_argument("--run-url", default="")
    s.add_argument("--now")
    s.add_argument("--dry-run", action="store_true")
    s = sub.add_parser("ghost-bump")
    s.add_argument("--pkgbuild", default=os.path.join(ROOT, "packaging/bromigos-ghost/PKGBUILD"))
    s.add_argument("--opencode", default=os.path.join(ROOT, "packaging/bromigos-ghost-opencode/PKGBUILD"))
    s.add_argument("--dry-run", action="store_true")
    a = p.parse_args()
    {"rc": rc_cmd, "stable": stable_cmd, "status": status_cmd, "ghost-bump": ghost_bump_cmd}[a.cmd](a)


if __name__ == "__main__":
    main()
