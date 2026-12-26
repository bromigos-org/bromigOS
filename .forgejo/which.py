#!/usr/bin/env python3
"""Which of the checks in .forgejo/workflows/lab-checks.yml this change needs (docs/ci-runners.md, "On our own git server").

    python3 .forgejo/which.py             in the first job: writes each job's `runs` list to GITHUB_OUTPUT
    python3 .forgejo/which.py FILE...     here: which checks a change of these files starts

Each job there says in its first line what it tests (`# for:`). A job runs when the change touches one of those paths, or
when the job itself is another than before. Everything runs when this can't tell: a file no job and no list knows, no commit
to compare with, a git that doesn't answer, or a change to this script or to the first job. A job without the line always
runs. A job that needs a machine of its own (`lab-candidate-...`) runs on the commit that lands (candidate/...) and on no
other: a branch still being worked on has no such machine.

Standard library only: the runner has nothing else.
"""
import json
import os
import re
import subprocess
import sys

CHECKS, SELF, FIRST = ".forgejo/workflows/lab-checks.yml", ".forgejo/which.py", "which"
FOR, ELSEWHERE = "    # for: ", "    # tested by what always runs: "


class Unreadable(Exception):
    """Nothing here can be told from it: everything runs."""


def pattern(glob):
    """GitHub's path pattern as a regular expression: `*` stops at `/`, `**` doesn't. The two it has, and no other."""
    if re.search(r"[?+\[\]\\]", glob):
        raise Unreadable(f"the pattern {glob}")
    out = re.escape(glob).replace(r"\*\*/", "(?:.*/)?").replace(r"\*\*", ".*").replace(r"\*", "[^/]*")
    return re.compile(out)


def chosen(patterns, path):
    """The last pattern that matches decides, and `!` takes out."""
    hit = False
    for one in patterns:
        if pattern(one.removeprefix("!")).fullmatch(path):
            hit = not one.startswith("!")
    return hit


def jobs(text):
    """(what stands above the jobs, {job: its text})."""
    head, found, rest = text.partition("\njobs:\n")
    parts = re.split(r"(?m)^  ([a-z0-9][a-z0-9-]*):$", rest)
    if not found or len(parts) < 3:
        raise Unreadable(f"{CHECKS} has no jobs")
    return head, dict(zip(parts[1::2], (part.strip("\n") for part in parts[2::2])))


def listed(text, mark):
    line = next((line for line in text.splitlines() if line.startswith(mark)), None)
    return None if line is None else json.loads(line[len(mark):])


def machine(text):
    return "runs-on: lab-candidate-" in text


def choose(files, before, after, lands=True):
    """({job: whether it runs}, why). `before` and `after`: the file of checks on both sides; `lands`: is this a commit that would land?"""
    head, now = jobs(after)
    def answer(of, why):
        return {job: of(job) and (lands or not machine(text)) for job, text in now.items() if job != FIRST}, why
    try:
        if files is None:
            raise Unreadable("git can't say what it changes")
        if SELF in files:
            raise Unreadable(f"it changes {SELF}")
        old_head, old = jobs(before) if before else ("", {})
        if CHECKS in files and (head, now[FIRST]) != (old_head, old.get(FIRST)):
            raise Unreadable("it changes how the checks are chosen")
        wanted = {job: listed(text, FOR) for job, text in now.items() if job != FIRST}
        known = [*(listed(now[FIRST], ELSEWHERE) or []), CHECKS]
        strange = [f for f in files if not chosen(known, f) and not any(paths and chosen(paths, f) for paths in wanted.values())]
        if strange:
            raise Unreadable(f"no check says it tests {strange[0]}" + (f" (and {len(strange) - 1} more)" if strange[1:] else ""))
        return answer(lambda job: wanted[job] is None or any(chosen(wanted[job], f) for f in files) or (CHECKS in files and old.get(job) != now[job]),
                      f"{len(files)} file(s) changed")
    except (Unreadable, ValueError) as error:
        return answer(lambda job: True, f"all of them: {error}")


def git(*args):
    run = subprocess.run(["git", *args], capture_output=True, text=True)
    return run.stdout if run.returncode == 0 else None


def base(ref):
    """What the commit is compared with: where it left main, or None. Never the commit under it, though that may be a candidate
    too: several changes may stand on each other and land together, on the checks of the last one alone."""
    found = (git("merge-base", "HEAD", "refs/lab/main") or "").strip()
    if ref.startswith("refs/heads/candidate/") and found == (git("rev-parse", "HEAD") or "").strip():
        return None         # it is on main already, so there is nothing to compare: everything runs
    return found or None


def main(args):
    with open(CHECKS, encoding="utf-8") as handle:
        after = handle.read()
    if args:
        answer, why = choose(args, after, after)
        print(why, *(f"  {job}" for job, runs in answer.items() if runs), sep="\n")
        return 0
    ref = os.environ["GITHUB_REF"]
    lands, start = ref.startswith("refs/heads/candidate/"), base(ref)
    changed = git("diff", "--name-only", "--no-renames", "-z", start, "HEAD") if start else None
    answer, why = choose(None if changed is None else [f for f in changed.split("\0") if f], git("show", f"{start}:{CHECKS}") if start else None, after, lands)
    names = {job: re.search(r"(?m)^    name: (.+)$", text)[1].strip("\"'") for job, text in jobs(after)[1].items()}
    out = [names[job] for job, runs in answer.items() if not runs]
    print(why, "", "These run:", *(f"  {names[job]}" for job, runs in answer.items() if runs), "", "Left out:", *(f"  {name}" for name in out), sep="\n")
    if not lands:
        print("", "This branch isn't what lands: what needs a machine of its own runs then.", sep="\n")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as handle:
        handle.writelines(f"{job}={json.dumps(['lab'] if runs else [])}\n" for job, runs in answer.items())
        handle.write(f"left={len(out)}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
