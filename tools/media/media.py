#!/usr/bin/env python3
"""media: the pictures, clips and diagrams a repository shows, kept in step with what they show.

    tools/media/media.py list    [--json]
    tools/media/media.py status  [--json] [--only ID,...]       fresh, stale, missing, ... (exit 0)
    tools/media/media.py check   [--strict] [--json]             the manifest is whole; --strict: and nothing is stale
    tools/media/media.py run     [--only ID,...] [--stale] [--dry-run] [--keep DIR]
    tools/media/media.py lock    [--only ID,...] [--from-history]

`media.toml` (beside the repository's root) lists every asset: its id, the files it writes
(`out`), the job that makes it (a headless command or test, `[jobs.NAME]`), the file in the
job's output it takes (`pick`) and what is done to it (`post`), the source paths whose change
makes it stale (`sources`, globs), what it shows and where, its licence and whether it is
cleared for public and store use. An asset with no job is made by hand or generated; media
reports it but never makes it.

`media.lock.json` records, for each asset, a digest of its sources and its outputs as they were
when it was last made. `status` compares that with the sources now: a changed source makes the
asset stale; an output changed outside `media run` makes it "unverified". No history is needed
for that, so it works in a shallow clone and from GitHub's API alike (the agents' media-keeper
computes the same digest from the git tree; the algorithm is `sources_digest` below).

The digest: every tracked (or new, not ignored) file matching any of `sources`, as
"<path> <git blob sha1>\n" sorted by path, hashed with SHA-256. A source glob is a path
with `*` (within a folder), `**` (any depth) and `?`; a path ending in "/" means everything
under it.

Jobs run with a fresh output folder (`{out}`), the asset ids due (`{ids}`, comma separated)
and the repository root as the working folder. A job marked `heavy` takes the lock named by
MEDIA_HEAVY_LOCK when it is set (flock), and every job runs under `nice -n 19 ionice -c3`.
Nothing here opens a window: the jobs are the repository's own headless renderers and tests.

Standard library only, except Pillow for `post` steps.
"""
import argparse
import datetime as dt
import fnmatch
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

HOWS = {"render", "test", "vm", "site", "copy", "diagram", "clip", "hand", "generated"}
MADE_BY_HAND = {"hand", "generated"}
NEEDS_JOB = {"render", "test", "site", "diagram", "clip"}


def git(root, *args, check=True, inp=None):
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, input=inp)
    if check and r.returncode:
        raise SystemExit(f"media: git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout


def find_root():
    here = Path.cwd()
    for d in [here, *here.parents]:
        if (d / "media.toml").is_file():
            return d
    raise SystemExit("media: no media.toml here or above")


# ------------------------------------------------------------------ globs and digests
def glob_re(pattern: str) -> re.Pattern:
    if pattern.endswith("/"):
        pattern += "**"
    out, i = "", 0
    while i < len(pattern):
        c = pattern[i]
        if pattern.startswith("**/", i):
            out += "(?:.*/)?"
            i += 3
        elif pattern.startswith("**", i):
            out += ".*"
            i += 2
        elif c == "*":
            out += "[^/]*"
            i += 1
        elif c == "?":
            out += "[^/]"
            i += 1
        else:
            out += re.escape(c)
            i += 1
    return re.compile(out + r"\Z")


def match_any(path, regs):
    return any(r.match(path) for r in regs)


class Tree:
    """The repository's files and their blob ids: the working tree now, or a commit."""

    def __init__(self, root, commit=None):
        self.root = root
        self.commit = commit
        self.blobs = {}
        if commit:
            for line in git(root, "ls-tree", "-r", "--full-tree", commit).splitlines():
                meta, path = line.split("\t", 1)
                _, kind, sha = meta.split()
                if kind == "blob":
                    self.blobs[path] = sha
            return
        tracked = git(root, "ls-files", "-z").split("\0")
        others = git(root, "ls-files", "-z", "--others", "--exclude-standard").split("\0")
        paths = [p for p in tracked + others if p and (root / p).is_file()]
        if paths:
            shas = git(root, "hash-object", "--stdin-paths", inp="\n".join(paths) + "\n").split()
            self.blobs = dict(zip(paths, shas))

    def matching(self, patterns):
        regs = [glob_re(p) for p in patterns]
        return {p: s for p, s in self.blobs.items() if match_any(p, regs)}


def sources_digest(tree: Tree, patterns):
    files = tree.matching(patterns)
    h = hashlib.sha256()
    for p in sorted(files):
        h.update(f"{p} {files[p]}\n".encode())
    return h.hexdigest(), len(files)


# ------------------------------------------------------------------ the manifest
class Manifest:
    def __init__(self, root: Path):
        self.root = root
        self.path = root / "media.toml"
        self.data = tomllib.loads(self.path.read_text())
        self.defaults = {k: v for k, v in self.data.items() if not isinstance(v, (dict, list))}
        self.defaults.update(self.data.get("defaults", {}))
        self.jobs = self.data.get("jobs", {})
        self.assets = []
        for a in self.data.get("assets", []):
            a = {**{k: v for k, v in self.defaults.items() if k not in ("format", "repo")}, **a}
            if isinstance(a.get("out"), str):
                a["out"] = [a["out"]]
            a.setdefault("out", [])
            a.setdefault("make", a["id"])
            a.setdefault("sources", [])
            a.setdefault("post", [])
            self.assets.append(a)
        self.by_id = {a["id"]: a for a in self.assets}
        self.lock_path = root / "media.lock.json"
        self.lock = json.loads(self.lock_path.read_text()) if self.lock_path.is_file() else {}
        self.touched = set()

    def save_lock(self):
        # Merge into what is on disk now: another media run may have locked other assets meanwhile.
        disk = json.loads(self.lock_path.read_text()) if self.lock_path.is_file() else {}
        disk.update({k: self.lock[k] for k in self.touched})
        self.lock = {k: disk[k] for k in sorted(disk) if k in self.by_id}
        self.lock_path.write_text(json.dumps(self.lock, indent=1, sort_keys=True) + "\n")

    def selected(self, only):
        if not only:
            return self.assets
        ids = [x for x in only.split(",") if x]
        unknown = [i for i in ids if i not in self.by_id and not any(fnmatch.fnmatch(a["id"], i) for a in self.assets)]
        if unknown:
            raise SystemExit(f"media: no such asset: {', '.join(unknown)}")
        return [a for a in self.assets if any(a["id"] == i or fnmatch.fnmatch(a["id"], i) for i in ids)]


def problems(m: Manifest, tree: Tree):
    """What makes the manifest wrong, as (id, message)."""
    out = []
    seen_out = {}
    for a in m.assets:
        i = a["id"]
        if not re.fullmatch(r"[a-z0-9][a-z0-9._-]*", i):
            out.append((i, "an id is lower case letters, digits, '.', '_' and '-'"))
        how = a.get("how")
        if how not in HOWS:
            out.append((i, f"how is one of {', '.join(sorted(HOWS))}"))
        if not a.get("out"):
            out.append((i, "no out"))
        for o in a.get("out", []):
            if o in seen_out:
                out.append((i, f"{o} is also {seen_out[o]}'s"))
            seen_out[o] = i
        job = a.get("job")
        if job and job not in m.jobs:
            out.append((i, f"no job {job}"))
        if how in NEEDS_JOB and not job:
            out.append((i, f"how = {how} needs a job (or how = hand, generated, vm or copy)"))
        if job and not a.get("pick") and not a.get("in_place"):
            out.append((i, "a job's asset names the file it takes (pick), or says the job writes it in place (in_place)"))
        if not a.get("sources"):
            out.append((i, "no sources: what makes it stale?"))
        else:
            for s in a["sources"]:
                if not tree.matching([s]):
                    out.append((i, f"source {s} matches no file"))
        for k in ("shows", "licence"):
            if not a.get(k):
                out.append((i, f"no {k}"))
        if how == "generated" and not a.get("model"):
            out.append((i, "generated art names its model and the model's licence (model)"))
        if a.get("store") and not a.get("public"):
            out.append((i, "store = true needs public = true"))
    cov = m.data.get("coverage", {})
    regs = [glob_re(p) for p in cov.get("paths", [])]
    skip = [glob_re(p) for p in cov.get("except", [])]
    media_re = re.compile(r"\.(png|jpe?g|gif|webp|svg|mp4|webm|avif)$", re.I)
    for p in sorted(tree.blobs):
        if media_re.search(p) and match_any(p, regs) and not match_any(p, skip) and p not in seen_out:
            out.append(("(coverage)", f"{p} is shown but no asset makes it"))
    for i in m.lock:
        if i not in m.by_id:
            out.append((i, "in media.lock.json but not in media.toml"))
    return out


# ------------------------------------------------------------------ status
def outs_digest(tree: Tree, a):
    return {o: tree.blobs.get(o) for o in a["out"]}


def status_of(m: Manifest, tree: Tree, a, history=True):
    lk = m.lock.get(a["id"])
    outs = outs_digest(tree, a)
    row = {"id": a["id"], "how": a.get("how"), "out": a["out"], "job": a.get("job"),
           "public": bool(a.get("public")), "store": bool(a.get("store")),
           "self_start": bool(a.get("job")) and a.get("how") not in MADE_BY_HAND,
           "made": lk.get("made") if lk else None, "based_on": lk.get("commit") if lk else None}
    digest, n = sources_digest(tree, a["sources"])
    row["sources_files"] = n
    if any(v is None for v in outs.values()):
        row["state"] = "missing"
        row["why"] = "not in the repository: " + ", ".join(o for o, v in outs.items() if v is None)
        return row
    if not lk:
        row["state"] = "unlocked"
        row["why"] = "never made by media run nor locked (media lock)"
        return row
    if lk.get("outs") != outs:
        row["state"] = "unverified"
        row["why"] = "an output changed outside media run"
    elif lk.get("sources") == digest:
        row["state"] = "fresh"
        return row
    else:
        row["state"] = "stale"
        row["why"] = "a source changed after it was made"
    if history and lk.get("commit"):
        regs = [glob_re(p) for p in a["sources"]]
        r = subprocess.run(["git", "-C", str(m.root), "diff", "--name-only", lk["commit"], "--"],
                           capture_output=True, text=True)
        if r.returncode == 0:
            changed = [p for p in r.stdout.split() if match_any(p, regs)]
            row["changed"] = changed[:12]
            row["changed_count"] = len(changed)
    return row


def upstream_state(m, a, row, org):
    """An upstream source (another repository's path) changed after the asset was made: from the
    repositories checked out side by side under `org` (each read at origin's default branch)."""
    ups = a.get("upstream") or []
    if isinstance(ups, str):
        ups = [ups]
    made = row.get("made")
    if not ups or not made or not org:
        return
    newer = []
    for u in ups:
        repo, _, path = u.partition(":")
        d = Path(org) / repo
        if not (d / ".git").exists():
            continue
        ref = git(d, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD", check=False).strip() or "HEAD"
        when = git(d, "log", "-1", "--format=%cI %h", ref, "--", path.rstrip("/") or ".", check=False).strip()
        if when and dt.datetime.fromisoformat(when.split()[0]) > dt.datetime.fromisoformat(made.replace("Z", "+00:00")):
            newer.append(f"{repo}:{path} ({when.split()[1]})")
    if newer:
        row["upstream_changed"] = newer
        if row["state"] == "fresh":
            row["state"] = "stale"
            row["why"] = "an upstream source changed after it was made"


def cmd_status(m, args, strict=False):
    tree = Tree(m.root)
    rows = []
    for a in m.selected(args.only):
        row = status_of(m, tree, a)
        upstream_state(m, a, row, getattr(args, "org", None) or os.environ.get("MEDIA_ORG"))
        rows.append(row)
    if args.json:
        print(json.dumps({"repo": m.defaults.get("repo"), "assets": rows}, indent=1))
    else:
        order = {"missing": 0, "stale": 1, "unverified": 2, "unlocked": 3, "fresh": 4}
        for r in sorted(rows, key=lambda r: (order[r["state"]], r["id"])):
            tag = "" if r["self_start"] or r["state"] == "fresh" else " (by hand)"
            line = f"{r['state']:10s} {r['id']}{tag}"
            if r.get("upstream_changed"):
                line += "  <- upstream " + ", ".join(r["upstream_changed"][:2])
            elif r.get("changed"):
                line += f"  <- {', '.join(r['changed'][:3])}" + (f" +{r['changed_count'] - 3}" if r["changed_count"] > 3 else "")
            print(line)
        counts = {}
        for r in rows:
            counts[r["state"]] = counts.get(r["state"], 0) + 1
        print("media:", ", ".join(f"{v} {k}" for k, v in sorted(counts.items())))
    return rows


def cmd_check(m, args):
    tree = Tree(m.root)
    errs = problems(m, tree)
    rows = [status_of(m, tree, a, history=False) for a in m.assets]
    due = [r for r in rows if r["state"] in ("stale", "missing")]
    if args.json:
        print(json.dumps({"problems": errs, "due": due}, indent=1))
    for i, msg in errs:
        print(f"::error file=media.toml::{i}: {msg}" if os.environ.get("GITHUB_ACTIONS") else f"error {i}: {msg}")
    for r in due:
        msg = f"{r['id']} is {r['state']}: {r.get('why', '')}"
        print(f"::warning file=media.toml::{msg}" if os.environ.get("GITHUB_ACTIONS") else f"due   {msg}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as f:
            f.write(f"### media\n\n{len(m.assets)} assets, {len(errs)} problems, {len(due)} due for a re-shoot.\n\n")
            if due:
                f.write("| asset | state | how | remake |\n|---|---|---|---|\n")
                for r in due:
                    f.write(f"| `{r['id']}` | {r['state']} | {r['how']} | "
                            f"{'`media run --only ' + r['id'] + '`' if r['self_start'] else 'by hand'} |\n")
    if errs or (args.strict and due):
        return 1
    print(f"media: {len(m.assets)} assets, manifest whole; {len(due)} due for a re-shoot")
    return 0


# ------------------------------------------------------------------ making
def post_process(src: Path, dst: Path, steps):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if not steps and src.suffix.lower() == dst.suffix.lower():
        shutil.copyfile(src, dst)
        return
    from PIL import Image  # noqa: PLC0415

    im = Image.open(src)
    animated = getattr(im, "n_frames", 1) > 1
    quality = 82
    lossless = False
    for step in steps:
        op, *val = step.split()
        if op == "crop":
            x, y, w, h = map(int, val)
            im = im.crop((x, y, x + w, y + h))
        elif op == "width":
            w = int(val[0])
            if im.width != w:
                im = im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
        elif op == "max":
            w = int(val[0])
            if im.width > w:
                im = im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
        elif op == "quality":
            quality = int(val[0])
        elif op == "lossless":
            lossless = True
        elif op == "rgb":
            # no alpha channel: stores (Google Play) refuse a PNG with one
            im = im.convert("RGB")
        else:
            raise SystemExit(f"media: unknown post step {step!r}")
    if animated and not steps:
        shutil.copyfile(src, dst)
        return
    ext = dst.suffix.lower()
    if ext == ".webp":
        im.save(dst, "WEBP", quality=quality, lossless=lossless, method=6)
    elif ext in (".jpg", ".jpeg"):
        im.convert("RGB").save(dst, "JPEG", quality=quality, optimize=True, progressive=True)
    elif ext == ".png":
        im.save(dst, "PNG", optimize=True)
    else:
        raise SystemExit(f"media: can't write {dst.suffix} from {src.suffix}; make the job write it")


def same_picture(a: Path, b: Path, tol=1.0) -> bool:
    """Two pictures that look the same: equal size and a mean difference under tol (0-255)."""
    try:
        from PIL import Image, ImageChops, ImageStat  # noqa: PLC0415

        with Image.open(a) as x, Image.open(b) as y:
            if x.size != y.size or x.mode != y.mode or getattr(x, "n_frames", 1) != getattr(y, "n_frames", 1):
                return False
            if getattr(x, "n_frames", 1) > 1:
                return False
            d = ImageChops.difference(x.convert("RGB"), y.convert("RGB"))
            return sum(ImageStat.Stat(d).mean) / 3 < tol
    except Exception:
        return False


def place(src: Path, dst: Path, steps):
    """Write src to dst through the post steps, unless dst already shows the same picture: then
    dst keeps its bytes (no churn in the repository) and only the lock moves."""
    if not dst.exists():
        post_process(src, dst, steps)
        return "new"
    tmp = dst.with_name(f".media-new-{dst.name}")
    post_process(src, tmp, steps)
    if same_picture(tmp, dst):
        tmp.unlink()
        return "same"
    tmp.replace(dst)
    return "changed"


def run_job(m: Manifest, name, assets, dry, keep):
    job = m.jobs[name]
    work = Path(keep) / name if keep else Path(tempfile.mkdtemp(prefix=f"media-{name}."))
    work.mkdir(parents=True, exist_ok=True)
    ids = ",".join(dict.fromkeys(a["make"] for a in assets))
    cmd = (job["run"].replace("{out}", shlex.quote(str(work))).replace("{ids}", shlex.quote(ids))
           .replace("{root}", shlex.quote(str(m.root))))
    env = {**os.environ, **{k: str(v) for k, v in job.get("env", {}).items()}, "MEDIA_OUT": str(work), "MEDIA_IDS": ids}
    prefix = ["nice", "-n", "19", "ionice", "-c3"]
    lock = os.environ.get("MEDIA_HEAVY_LOCK")
    if job.get("heavy") and lock:
        prefix = ["flock", "-o", lock, *prefix]   # -o: the lock is not handed to the job's children
    print(f"media: {name}: {cmd}" + (f"  (heavy, lock {lock})" if job.get("heavy") and lock else ""), flush=True)
    if dry:
        return work, True
    r = subprocess.run([*prefix, "bash", "-c", cmd], cwd=m.root, env=env)
    if r.returncode:
        print(f"media: {name} failed ({r.returncode}); its assets keep what they had", file=sys.stderr)
        return work, False
    return work, True


def cmd_run(m, args):
    tree = Tree(m.root)
    chosen = m.selected(args.only)
    if args.stale:
        chosen = [a for a in chosen if status_of(m, tree, a, history=False)["state"] in ("stale", "missing", "unlocked")]
    makeable = [a for a in chosen if a.get("job")]
    skipped = [a["id"] for a in chosen if not a.get("job")]
    if skipped:
        print("media: made by hand, not run: " + ", ".join(skipped))
    by_job = {}
    for a in makeable:
        by_job.setdefault(a["job"], []).append(a)
    failed = []
    made = []
    for name, assets in by_job.items():
        work, ok = run_job(m, name, assets, args.dry_run, args.keep)
        if not ok:
            failed += [a["id"] for a in assets]
            continue
        if args.dry_run:
            continue
        for a in assets:
            if a.get("in_place"):
                missing = [o for o in a["out"] if not (m.root / o).is_file()]
                if missing:
                    print(f"media: {a['id']}: the job left no {', '.join(missing[:3])}", file=sys.stderr)
                    failed.append(a["id"])
                else:
                    made.append(a)
                continue
            src = work / a["pick"].replace("{id}", a["id"]).replace("{make}", a["make"])
            if not src.is_file():
                print(f"media: {a['id']}: the job wrote no {a['pick']}", file=sys.stderr)
                failed.append(a["id"])
                continue
            results = {place(src, m.root / o, a.get("post", [])) for o in a["out"]}
            print(f"media: {a['id']}: " + ("unchanged (kept the file)" if results == {"same"} else "made"))
            made.append(a)
        if not args.keep:
            shutil.rmtree(work, ignore_errors=True)
    if made:
        check = m.data.get("privacy", {}).get("run")
        files = [o for a in made for o in a["out"] if a.get("public")]
        if check and files:
            r = subprocess.run(["bash", "-c", check.replace("{files}", " ".join(shlex.quote(f) for f in files))], cwd=m.root)
            if r.returncode:
                raise SystemExit("media: the privacy check refused a picture; nothing was locked")
        lock_assets(m, Tree(m.root), made, "media run")
        m.save_lock()
    print(f"media: made {len(made)}" + (f", failed {len(failed)}: {', '.join(failed)}" if failed else ""))
    return 1 if failed else 0


def lock_assets(m, tree, assets, by, commit=None):
    head = commit or git(m.root, "rev-parse", "HEAD").strip()
    for a in assets:
        digest, n = sources_digest(tree, a["sources"])
        m.touched.add(a["id"])
        m.lock[a["id"]] = {"sources": digest, "files": n, "outs": outs_digest(tree, a), "commit": head,
                           "made": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ") if by == "media run" else
                           git(m.root, "log", "-1", "--format=%cI", head).strip(), "by": by}


def cmd_lock(m, args):
    chosen = m.selected(args.only)
    if not args.from_history:
        lock_assets(m, Tree(m.root), chosen, "locked by hand")
        m.save_lock()
        print(f"media: locked {len(chosen)} as they are now")
        return 0
    # Each asset as of the commit that last wrote its outputs: the sources then, the outputs then.
    trees = {}
    for a in chosen:
        commits = [git(m.root, "log", "-1", "--format=%H", "--", o).strip() for o in a["out"]]
        commits = [c for c in commits if c]
        if not commits:
            print(f"media: {a['id']}: no commit wrote it yet; left unlocked")
            continue
        # the newest of them
        newest = max(commits, key=lambda c: int(git(m.root, "log", "-1", "--format=%ct", c).strip()))
        if newest not in trees:
            trees[newest] = Tree(m.root, newest)
        lock_assets(m, trees[newest], [a], "history", commit=newest)
    m.save_lock()
    print(f"media: locked {len(chosen)} from history")
    return 0


def cmd_list(m, args):
    if args.json:
        print(json.dumps(m.assets, indent=1))
        return 0
    for a in m.assets:
        print(f"{a['id']:32s} {a.get('how', '?'):9s} {a.get('job') or '-':12s} {', '.join(a['out'])}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="media", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("list", "status", "check", "run", "lock"):
        p = sub.add_parser(name)
        p.add_argument("--json", action="store_true")
        p.add_argument("--only", default="")
        if name == "status":
            p.add_argument("--org", help="a folder with the other repositories checked out by name, for upstream sources")
        if name == "check":
            p.add_argument("--strict", action="store_true")
        if name == "run":
            p.add_argument("--stale", action="store_true")
            p.add_argument("--dry-run", action="store_true")
            p.add_argument("--keep", help="keep each job's output under this folder")
        if name == "lock":
            p.add_argument("--from-history", action="store_true")
    args = ap.parse_args(argv)
    m = Manifest(find_root())
    if args.cmd == "status":
        cmd_status(m, args)
        return 0
    return {"list": cmd_list, "check": cmd_check, "run": cmd_run, "lock": cmd_lock}[args.cmd](m, args)


if __name__ == "__main__":
    sys.exit(main())
