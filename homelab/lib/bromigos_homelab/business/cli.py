"""bromigos business: one manifest per company, and the files rendered from it (docs/business.md).

  bromigos business validate FILE [--json]
  bromigos business render FILE [--target github|lab|all] [--out DIR] [--lab-repo PATH] [--json]
  bromigos business render FILE --diff --control-repo OWNER/NAME [--lab-repo PATH] [--target …] [--json]
  bromigos business adopt ID [--control-repo OWNER/NAME] [--lab-repo PATH] [--out FILE] [--secrets MODE] [--json]
  bromigos business provision tickets FILE [--lab-repo PATH --write | [--lab-repo PATH] --pr [--branch NAME]] [--out DIR] [--json]
  bromigos business engine take FILE --to REF [--engine OWNER/NAME] [--control-repo OWNER/NAME] [--switch-on [--wait S]] [--check] [--json]

Everything here reads, except `provision` and `engine take`. `engine take` opens a pull request
in the control repository with your gh login (the engine fetched at REF, the control repository
cloned fresh; `--check` only says what would change). `provision` which writes the lab repository's files: into a
checkout you name (`--write`), or as a branch and a pull request there (`--pr`). Where a command
needs the lab repository and --lab-repo isn't given, it uses bromigos's own copy, fetched newest
from GitHub into ~/.cache/bromigos/repos/homelab (your own checkouts are never touched). Nothing is
ever applied to a cluster, and nothing writes the secret store; `--out` writes local files only. Exit codes: 0 valid, rendered or equal; 1 invalid or
different; 2 something couldn't be read.
"""
import argparse
import json
import os
import re
import subprocess
import sys

from . import adopt as A, diff as D, engine as E, manifest as M, provision as P, render_github, render_lab, yamltext
from . import setup as SETUP, initializer as INIT, discovery as DISCOVERY
from .. import fleet, managedrepos

__all__ = ["main"]

COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")


def _c(text, code):
    return f"\033[{code}m{text}\033[0m" if COLOR else text


def _dump(doc):
    print(json.dumps(doc, indent=1, default=str))


def _err(msg, as_json):
    if as_json:
        _dump({"ok": False, "error": msg})
    else:
        print(f"bromigos business: {msg}", file=sys.stderr)
    return 2


def _load(path, as_json):
    """(manifest, None) or (None, exit code) after saying what's wrong."""
    try:
        return M.load(path), None
    except M.ManifestError as e:
        if as_json:
            _dump({"ok": False, "file": path, "problems": [p.as_dict() for p in e.problems]})
        else:
            print(f"{path}: not a valid business manifest", file=sys.stderr)
            for p in e.problems:
                print(f"  {_c('✖', '31')} {p.text()}", file=sys.stderr)
        return None, 1


def _targets(t):
    return ("github", "lab") if t == "all" else (t,)


def _site(args):
    if getattr(args, "lab_repo", None):
        if not os.path.isdir(args.lab_repo):
            raise A.ReadError("failed", f"{args.lab_repo} isn't a directory: give the lab repository's checkout")
        return render_lab.read_site(args.lab_repo)
    return render_lab.LabSite()


def _lab_repo(args):
    """--lab-repo PATH as given; else bromigos's own copy of the lab repository, fetched newest
    from GitHub (managedrepos: ~/.cache/bromigos/repos/homelab; $BROMIGOS_HOMELAB_REPO and
    the overlay's repos.homelab say which). None, and why, when there is none to be had."""
    if args.lab_repo:
        return None
    try:
        args.lab_repo = managedrepos.get("homelab", env="BROMIGOS_HOMELAB_REPO",
                                         say=lambda line: print(line, file=sys.stderr))
        return None
    except managedrepos.RepoError as e:
        return f"{e} (or give --lab-repo PATH)"


# ------------------------------------------------------------------ validate
def cmd_validate(args):
    doc, code = _load(args.file, args.json)
    if code is not None:
        return code
    if args.json:
        _dump({"ok": True, "file": args.file, "id": doc["id"], "form": doc["engine"]["form"],
               "lab": (doc.get("lab") or {}).get("profile")})
    else:
        lab = (doc.get("lab") or {}).get("profile") or "no lab"
        print(f"{_c('●', '32')} {args.file}: {doc['name']} ({doc['id']}), engine {doc['engine']['form']}, {lab}")
    return 0


# ------------------------------------------------------------------ render
def _render_all(doc, site, targets):
    out = {}
    if "github" in targets:
        out["github"] = render_github.render(doc, site)
    if "lab" in targets:
        r = render_lab.render(doc, site)
        if r.get("broker_entry") is not None:
            r["broker_snippet"] = render_lab.broker_snippet(doc, r["broker_entry"])
        out["lab"] = r
    return out


def _write(path, text):
    if os.path.islink(path):
        raise OSError(f"{path} is a symbolic link: refusing to write through it")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def _out_files(doc, rendered):
    """{relative path under --out: text}."""
    files = {}
    gh = rendered.get("github")
    if gh and not gh.get("skipped"):
        for name, text in gh["files"].items():
            files[f"github/{name}"] = text
        files["github/repository.json"] = json.dumps(
            {"variables": gh["variables"], "environments": gh["environments"], "unmanaged": gh["unmanaged"]},
            indent=1) + "\n"
    lab = rendered.get("lab")
    if lab and not lab.get("skipped"):
        for path, text in lab["files"].items():
            files[f"lab/{path}"] = text
        if lab.get("broker_snippet"):
            files[f"lab/{os.path.dirname(lab['paths']['broker'])}/businesses-{doc['id']}.yaml"] = lab["broker_snippet"]
    return files


def cmd_render(args):
    if args.diff:
        return cmd_diff(args)
    doc, code = _load(args.file, args.json)
    if code is not None:
        return code
    try:
        site = _site(args)
        rendered = _render_all(doc, site, _targets(args.target))
        files = _out_files(doc, rendered)
    except A.ReadError as e:
        return _err(str(e), args.json)
    except yamltext.RenderError as e:
        return _err(f"can't render: {e}", args.json)
    if args.out:
        try:
            for rel, text in files.items():
                _write(os.path.join(args.out, rel), text)
        except OSError as e:
            return _err(str(e), args.json)
    if args.json:
        _dump({"ok": True, "id": doc["id"], "site": site.as_dict(), "targets": rendered,
               **({"written": sorted(os.path.join(args.out, r) for r in files)} if args.out else {})})
        return 0
    for target, r in rendered.items():
        if r.get("skipped"):
            print(_c(f"# {target}: {r['skipped']}", "2"))
    if args.out:
        for rel in sorted(files):
            print(os.path.join(args.out, rel))
        return 0
    for rel, text in files.items():
        print(_c(f"==> {rel} <==", "1"))
        print(text, end="" if text.endswith("\n") else "\n")
    return 0


# ------------------------------------------------------------------ diff
def cmd_diff(args):
    doc, code = _load(args.file, args.json)
    if code is not None:
        return code
    targets = _targets(args.target)
    if "github" in targets and doc["engine"]["form"] == "engine" and not args.control_repo:
        return _err("render --diff needs --control-repo OWNER/NAME for the GitHub half", args.json)
    if "lab" in targets and doc.get("lab") and not args.lab_repo:
        why = _lab_repo(args)
        if why:
            return _err(f"render --diff's lab half needs the lab repository: {why}", args.json)
    try:
        live = A.read_live(doc["id"], args.control_repo if "github" in targets and doc["engine"]["form"] == "engine" else None,
                           args.lab_repo if "lab" in targets else None, installations=False)
        items = D.compare(doc, live, targets)
    except (A.ReadError, ValueError) as e:
        return _err(str(e), args.json)
    except yamltext.RenderError as e:
        return _err(f"can't render: {e}", args.json)
    same = D.equal(items)
    if args.json:
        _dump({"ok": True, "equal": same, "id": doc["id"], "items": [i.as_dict() for i in items]})
        return 0 if same else 1
    for i in items:
        mark = _c("●", "32") if i.equal else _c("✖", "31")
        print(f"{mark} {i.target}: {i.name}" + (_c(f"  ({i.note})", "2") if i.note else ""))
        if i.diff:
            for line in i.diff.splitlines():
                code_ = "32" if line.startswith("+") and not line.startswith("+++") else \
                    "31" if line.startswith("-") and not line.startswith("---") else "2"
                print("    " + _c(line, code_))
    print("Nothing would change." if same else "Rendering would change what's live (+ rendered, - live).")
    return 0 if same else 1


# ------------------------------------------------------------------ adopt
def cmd_adopt(args):
    if not args.control_repo and not args.lab_repo:
        why = _lab_repo(args)
        if why:
            return _err(f"adopt reads a live business from the lab repository: {why}; or give --control-repo OWNER/NAME", args.json)
    if not re.match(M.SCHEMA["properties"]["id"]["pattern"], args.id):
        return _err(f"{args.id!r} isn't a business id: lower-case letters, digits and dashes, starting with a letter", args.json)
    try:
        live = A.read_live(args.id, args.control_repo, args.lab_repo)
        manifest, notes = A.adopt(args.id, live)
    except A.ReadError as e:
        return _err(str(e), args.json)
    secrets = A.check_secrets(A.secret_refs(manifest, live), args.secrets)
    for s in secrets:
        if s.get("checked") and s.get("exists") is False:
            notes.append(f"{s['what']}: nothing at {s['ref']} in the secret store")
    problems = M.check(manifest)
    text = A.dump_manifest(manifest, notes)
    if args.out:
        try:
            _write(args.out, text)
        except OSError as e:
            return _err(str(e), args.json)
    if args.json:
        _dump({"ok": True, "id": args.id, "manifest": manifest, "notes": notes, "secrets": secrets,
               "problems": [p.as_dict() for p in problems], **({"written": args.out} if args.out else {})})
        return 0
    if args.out:
        print(f"{_c('●', '32')} wrote {args.out}")
    else:
        print(text, end="", flush=True)
    err = sys.stderr if not args.out else sys.stdout
    for s in secrets:
        state = ("there, version " + str(s.get("version"))) if s.get("exists") else \
            "missing" if s.get("checked") else f"not checked: {s.get('reason')}"
        print(f"  secret {s['what']}: {s['ref']}: {state}", file=err)
    for p in problems:
        print(f"  {_c('▲', '33')} still to fill in: {p.text()}", file=err)
    print(f"  {len(notes)} note(s) at the top of the manifest. Next: bromigos business render "
          f"{args.out or 'FILE'} --diff …", file=err)
    return 0


# ------------------------------------------------------------------ provision
def _git(root, *args):
    p = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    if p.returncode != 0:
        raise A.ReadError("failed", f"git {' '.join(args[:2])} in {root}: {(p.stderr or p.stdout).strip()[:300]}")
    return p.stdout.strip()


def _pull_request(root, branch, doc, paths):
    """A branch with the change, pushed, and a pull request for it (gh, in the checkout). The
    checkout must be clean: nothing of anyone else's goes into the commit."""
    if _git(root, "status", "--porcelain"):
        raise A.ReadError("failed", f"{root} has uncommitted changes: commit or stash them, then run this again")
    _git(root, "switch", "-c", branch)
    return branch


def _finish_pr(root, branch, doc, paths):
    _git(root, "add", "--", *paths)
    _git(root, "commit", "-m", f"{doc['id']}: provision its tickets (bromigos business provision tickets)",
         "-m", "Rendered from the business manifest's tickets section: the tracker's bot member, its projects "
               "and their labels. Change the manifest and run it again, not these lines.")
    _git(root, "push", "-u", "origin", branch)
    p = subprocess.run(["gh", "pr", "create", "--head", branch, "--title", f"{doc['name']}: provision its tickets",
                        "--body", "Rendered by `bromigos business provision tickets` from the business manifest "
                                  f"`{doc['id']}` (schema bromigos.business/v1): the Plane chart's `{P.BLOCK_KEY}` block. "
                                  "Merging it is what applies it: the lab's GitOps syncs the chart, and the chart's Job "
                                  "makes the bot member, its memberships and the labels."],
                       cwd=root, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    if p.returncode != 0:
        raise A.ReadError("failed", f"gh pr create: {(p.stderr or p.stdout).strip()[:300]} (the branch {branch} is pushed)")
    return p.stdout.strip().splitlines()[-1] if p.stdout.strip() else ""


def cmd_provision(args):
    doc, code = _load(args.file, args.json)
    if code is not None:
        return code
    if args.write and not args.lab_repo:
        return _err("--write changes a checkout you name: give --lab-repo PATH (or --pr: a pull request "
                    "from bromigos's own up-to-date copy of the lab repository)", args.json)
    if args.pr and not args.lab_repo:
        why = _lab_repo(args)
        if why:
            return _err(f"--pr changes the lab repository: {why}", args.json)
    try:
        site = _site(args)
        r = P.render(doc, site)
    except A.ReadError as e:
        return _err(str(e), args.json)
    except yamltext.RenderError as e:
        return _err(f"can't render: {e}", args.json)
    written, pr = [], None
    try:
        if args.out:
            for rel, text in r["files"].items():
                _write(os.path.join(args.out, "lab", rel), text)
                written.append(os.path.join(args.out, "lab", rel))
        if (args.write or args.pr) and r["blocks"]:
            branch = args.branch or f"business-{doc['id']}-tickets"
            if args.pr:
                _pull_request(args.lab_repo, branch, doc, list(r["blocks"]))
            for rel, (key, block) in r["blocks"].items():
                path = os.path.join(args.lab_repo, rel)
                if not os.path.isfile(path):
                    raise A.ReadError("failed", f"{rel} isn't in {args.lab_repo}: this lab has no Plane chart there")
                with open(path, encoding="utf-8") as f:
                    before = f.read()
                _write(path, P.replace_block(before, key, block))
                written.append(path)
            if args.pr:
                pr = _finish_pr(args.lab_repo, branch, doc, list(r["blocks"]))
    except (A.ReadError, OSError, subprocess.TimeoutExpired) as e:
        return _err(str(e), args.json)
    if args.json:
        _dump({"ok": True, "id": doc["id"], "files": r["files"], "blocks": {k: v[1] for k, v in r["blocks"].items()},
               "notes": r["notes"], "written": written, **({"pull_request": pr} if args.pr else {})})
        return 0
    if not (args.out or args.write or args.pr):
        for rel, (key, block) in r["blocks"].items():
            print(_c(f"==> {rel}: the `{key}` block <==", "1"))
            print(block, end="")
    for path in written:
        print(f"{_c('●', '32')} wrote {path}")
    if pr is not None:
        print(f"{_c('●', '32')} pull request: {pr or '(gh gave no address)'}")
    for note in r["notes"]:
        print(_c(f"  {note}", "2"))
    return 0


MANIFESTS = "business/manifests"     # a business's manifest in the lab repository: business/manifests/<id>.yaml


def _manifest_path(args):
    """FILE as given; or, for a bare company id that isn't a file here, its manifest in the lab
    repository (bromigos's own copy, fetched newest: `bromigos business engine take personal`)."""
    if os.path.exists(args.file) or not re.fullmatch(r"[a-z][a-z0-9-]{0,30}", args.file):
        return args.file, None
    why = _lab_repo(args)
    if why:
        return None, f"{args.file} is no file here, and the lab repository can't be read for its manifest: {why}"
    path = os.path.join(args.lab_repo, MANIFESTS, f"{args.file}.yaml")
    if not os.path.isfile(path):
        return None, f"{args.file} is no file here, and the lab repository has no {MANIFESTS}/{args.file}.yaml"
    return path, None


def cmd_engine(args):
    path, why = _manifest_path(args)
    if why:
        return _err(why, args.json)
    args.file = path
    doc, code = _load(args.file, args.json)
    if code is not None:
        return code
    eng = doc.get("engine") or {}
    if eng.get("form") == "external":
        return _err(f"{doc['id']} runs an engine of its own (engine.form: external): there is nothing of ours to take", args.json)
    engine = args.engine or eng.get("source")
    if not engine:
        return _err("which engine? Give --engine OWNER/NAME, or set engine.source in the manifest", args.json)
    gh = doc["github"]
    control = args.control_repo or f"{gh['org']}/{gh['control_repo']['name']}"
    if not args.json:
        print(_c(f"{doc['name']}: taking {engine} at {args.to} into {control}" + (" (check only: nothing changes)" if args.check else ""), "1"))
    try:
        rendered = render_github.render(doc)
        variables = dict(rendered["variables"])
        if variables.get("AGENT_LANE"):
            variables["CI_RUNNER"] = variables["AGENT_LANE"]     # the copy's own CI, on its lane (a first take only)
        with E.with_settings(rendered["files"]):
            out = E.take(control, engine, args.to, check=args.check, variables=variables)
    except (A.ReadError, OSError, subprocess.TimeoutExpired, yamltext.RenderError) as e:
        return _err(str(e), args.json)
    rep = out["report"]
    switched, why_not = _switch(args, control, out)
    if args.json:
        done = bool(out["checks_ok"] and _switch_ok(args, switched))
        _dump(dict({"ok": done, "id": doc["id"], "switched_on": switched, "not_switched_on": why_not}, **out))
        return 0 if out["checks_ok"] and _switch_ok(args, switched) else 1
    n = len(rep["add"]) + len(rep["change"]) + len(rep["remove"])
    print(f"  as {out['as']}; engine commit {out['commit']} (was {rep.get('was') or 'not recorded'})")
    print(f"  {'would take' if args.check else 'took'} {n} file{'s' if n != 1 else ''}: {len(rep['add'])} new, "
          f"{len(rep['change'])} changed, {len(rep['remove'])} removed; {rep.get('unchanged', 0)} already the same")
    for c in rep.get("checks") or []:
        print(f"  {_c('●', '32') if c['ok'] else _c('✕', '31')} {c['check']}" + ("" if c["ok"] else f": {c['said'].splitlines()[-1] if c['said'] else ''}"))
    settings = out.get("settings") or {}
    for name, s in settings.items():
        if s["add"]:
            what = "the whole file, from the manifest" if s["created"] else ", ".join(s["add"])
            print(f"  {'would add' if args.check else 'added'} to {name}: {what}")
        if s["differs"]:
            print(_c(f"  kept in {name}, though the manifest says otherwise: {', '.join(s['differs'])}", "2"))
    if out.get("seeded"):
        print(f"  {'would make' if args.check else 'made'}, empty: {', '.join(out['seeded'])} (the engine's checks read it)")
    first = out.get("first")
    where = f"{out['base']}, its default branch (--to {args.to} names the engine's commit)"
    if first and first.get("environment_ok") is False:
        # Refused, or not finished: nothing switched on, nothing closed; say why first.
        print(_c(f"✕ {control}'s protected environments: {first.get('environment')}", "31"))
    if first and first.get("pushed"):
        if first.get("resumed"):
            print(f"{_c('●', '32')} {control}'s setup had not finished: the next commit is on {where} (head {first['pushed'][:12]})")
        else:
            print(f"{_c('●', '32')} {control} was empty: the first commit is on {where} (head {first['pushed'][:12]})")
        print(f"  variables set: {', '.join(first['variables']) or 'none'}; the agents and agents-write environments: {first['environment']}")
        _say_closed(first)
        if not switched:
            print("  Its kill switch AGENTS_ENABLED is left off: nothing runs by itself until you switch it on "
                  "(this command again with --switch-on).")
    elif first and first.get("resumed") and not args.check and first.get("environment_ok") is not False:
        print(f"{_c('●', '32')} {control}'s setup had not finished, and its {out['base']} already carries this engine; "
              f"variables set: {', '.join(first.get('variables') or []) or 'none'}; the agents and agents-write environments: {first.get('environment')}")
        _say_closed(first)
    elif first and first.get("environment_ok") is False:
        pass                            # refused: the reason is said above, and nothing was pushed or set
    elif first and first.get("resumed"):
        print(f"  {control}'s setup had not finished: this take finishes it, with anything it still lacks going onto {out['base']}, "
              f"and sets {', '.join(first['variables']) or 'no variables'} and the agents and agents-write environments")
    elif first:
        print(f"  {control} is empty: the first take pushes one commit to {out['base']} and sets "
              f"{', '.join(first['variables']) or 'no variables'} and the agents and agents-write environments")
    if out["pull_request"]:
        print(f"{_c('●', '32')} pull request ({out.get('pr_state', '?').lower()}, head {str(out.get('pr_head') or '')[:12]}): {out['pull_request']}")
        print("  Its CI runs the whole suite and the copy suite: look at its checks before merging.")
    elif (not args.check and not n and not out.get("seeded") and not any(s["add"] for s in settings.values())
          and not (first and first.get("environment_ok") is False)):
        print(f"{_c('●', '32')} nothing to take: {control} already carries this engine and its settings")
    if switched:
        _say_switched(control, switched)
    elif args.switch_on and not args.check:
        print(_c(f"  not switched on: {why_not}", "33"))
    elif args.switch_on and out["checks_ok"]:
        print(f"  --switch-on would then set AGENTS_ENABLED=true on {control} and start one tick on {out['base']}")
    elif args.switch_on and why_not:
        print(_c(f"  would not switch on: {why_not}", "33"))
    return 0 if out["checks_ok"] and _switch_ok(args, switched) else 1


def _switch_ok(args, switched):
    """Not asked for, or on, and the tick it started (when it finished within the wait) ran and
    left its feed with the broker."""
    if not args.switch_on or args.check:
        return True
    if not switched:
        return False
    return switched["status"] != "completed" or (switched["conclusion"] == "success" and switched["mirror"] == "success")


def _switch(args, control, out):
    """(the switch's report, None) or (None, why it was not switched on)."""
    if not args.switch_on:
        return None, None
    if args.check:
        # What the switch would find, read only: --check never promises a switch the run would refuse.
        if not out["checks_ok"]:
            return None, None
        would_change = bool(out.get("changed"))      # the take's own answer: what it would push or open a pull request for
        first = out.get("first") or {}
        if would_change and not first:
            why = "the take would open a pull request; the default branch carries the engine only once it is merged"
        elif not out.get("changed_known", True):
            why = ("a dry run of an unfinished setup cannot tell whether its take pushes the tick; "
                   "run it without --check to finish it and switch on")
        else:
            try:
                why = E.switch_refusal(control, out["base"], would_make=bool(first),
                                       would_push=bool(first) and bool(first.get("empty") or would_change))
            except (A.ReadError, OSError, subprocess.TimeoutExpired) as e:
                why = f"the switch could not be checked: {e}"
        if why:
            out["checks_ok"] = False
            return None, why
        return None, None
    if not out["checks_ok"]:
        return None, "the engine's checks in the copy failed"
    if out["pull_request"]:
        return None, "the default branch carries that engine only once its pull request is merged; merge it, then run this again"
    try:
        return E.switch_on(control, out["base"], wait=args.wait), None
    except (A.ReadError, OSError, subprocess.TimeoutExpired) as e:
        return None, str(e)


def _say_closed(first):
    prs = first.get("pull_requests") or {}
    for url in prs.get("closed") or []:
        print(f"  closed this command's own pull request, which the finished setup replaces: {url}")
    for why in prs.get("failed") or []:
        print(_c(f"  a pull request of this command's left open: {why}", "33"))


def _say_switched(control, s):
    print(f"{_c('●', '32')} AGENTS_ENABLED is on in {control}")
    if not s["run"]:
        print(f"  the tick: {s['status'] or 'started; its run did not show within the wait'}")
        return
    print(f"  the tick: {s['status']}{', ' + s['conclusion'] if s['conclusion'] else ''}: {s['run']}")
    if s["mirror"] is not None:
        good = s["mirror"] == "success"
        print(f"  {_c('●', '32') if good else _c('✕', '31')} its status feed left with the lab's broker: {s['mirror']}")


# ------------------------------------------------------------------ parser
def parser():
    ap = argparse.ArgumentParser(prog="bromigos business", description=(__doc__ or "").split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", metavar="init|discover|validate|render|adopt|provision|engine|setup")
    INIT.add_parser(sub)
    DISCOVERY.register(sub)

    v = sub.add_parser("validate", help="check a manifest: every problem, with its path and line")
    v.add_argument("file", metavar="FILE")
    v.add_argument("--json", action="store_true")
    v.set_defaults(func=cmd_validate)

    r = sub.add_parser("render", help="the files a manifest makes, or (--diff) how they differ from what's live")
    r.add_argument("file", metavar="FILE")
    r.add_argument("--target", choices=("github", "lab", "all"), default="all")
    r.add_argument("--out", metavar="DIR", help="write the files under DIR (github/…, lab/…) instead of printing them")
    r.add_argument("--diff", action="store_true", help="compare with the live control repository and lab repository")
    r.add_argument("--control-repo", metavar="OWNER/NAME", help="the live control repository, read with your gh login")
    r.add_argument("--lab-repo", metavar="PATH", help="a checkout of the lab repository (also gives its conventions)")
    r.add_argument("--json", action="store_true")
    r.set_defaults(func=cmd_render)

    a = sub.add_parser("adopt", help="read a business set up by hand and write its manifest")
    a.add_argument("id", metavar="ID")
    a.add_argument("--control-repo", metavar="OWNER/NAME", help="its control repository, read with your gh login")
    a.add_argument("--lab-repo", metavar="PATH", help="a checkout of the lab repository")
    a.add_argument("--out", metavar="FILE", help="write the manifest here (default: print it)")
    a.add_argument("--secrets", choices=("auto", "cli", "store", "off"), default="auto",
                   help="how to look up the secret store's metadata (never values): auto, cli (the vault command), "
                        "store (this machine's Vault connection) or off")
    a.add_argument("--json", action="store_true")
    a.set_defaults(func=cmd_adopt)

    pv = sub.add_parser("provision", help="what a business needs in its lab, as files or a pull request (never applied)")
    what = pv.add_subparsers(dest="what", metavar="tickets")
    t = what.add_parser("tickets", help="the lab's Plane: the bot member, its projects and their labels")
    t.add_argument("file", metavar="FILE")
    t.add_argument("--lab-repo", metavar="PATH", help="a checkout of the lab repository (its conventions; --write/--pr change it)")
    t.add_argument("--out", metavar="DIR", help="write the rendered values under DIR/lab/ instead of printing them")
    mode = t.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="edit the values file in the --lab-repo checkout (commit it yourself)")
    mode.add_argument("--pr", action="store_true", help="a branch in the --lab-repo checkout, a commit, a push, and a pull request (gh)")
    t.add_argument("--branch", metavar="NAME", help="the branch for --pr (default business-<id>-tickets)")
    t.add_argument("--json", action="store_true")
    t.set_defaults(func=cmd_provision)

    en = sub.add_parser("engine", help="the fleet's engine in the control repository")
    ew = en.add_subparsers(dest="what", metavar="take")
    tk = ew.add_parser("take", help="a newer engine into the control repository, with the settings it lacks, as a pull request")
    tk.add_argument("file", metavar="FILE", help="the manifest, or a company id whose manifest is in the lab repository "
                    "(business/manifests/ID.yaml)")
    tk.add_argument("--lab-repo", metavar="PATH", help="with a company id: the lab repository's checkout (default: bromigos's own copy)")
    tk.add_argument("--to", required=True, metavar="REF", help="the engine's branch, tag or commit (resolved to its commit first)")
    tk.add_argument("--engine", metavar="OWNER/NAME", help="the engine's repository (default: the manifest's engine.source)")
    tk.add_argument("--control-repo", metavar="OWNER/NAME", help="default: the manifest's github.org and control_repo")
    tk.add_argument("--switch-on", action="store_true", help="then, once the default branch carries the engine, set the kill "
                    "switch AGENTS_ENABLED to true and start one tick, and say how it ended")
    tk.add_argument("--wait", type=int, default=900, metavar="SECONDS", help="with --switch-on: how long to wait for that tick (default 900; 0: don't)")
    tk.add_argument("--check", action="store_true", help="say what would change; change nothing")
    tk.add_argument("--json", action="store_true")
    tk.set_defaults(func=cmd_engine)

    SETUP.add_parser(sub, _load)
    return ap


def main(argv=None):
    args = parser().parse_args(argv)
    if not getattr(args, "func", None):
        parser().print_help()
        return 2
    try:
        return args.func(args)
    except fleet.ReadError as e:          # pragma: no cover - each command catches its own
        return _err(str(e), getattr(args, "json", False))
    except KeyboardInterrupt:
        return 130
