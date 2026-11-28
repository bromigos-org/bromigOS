"""bromigos business: one manifest per company, and the files rendered from it (docs/business.md).

  bromigos business validate FILE [--json]
  bromigos business render FILE [--target github|lab|all] [--out DIR] [--lab-repo PATH] [--json]
  bromigos business render FILE --diff --control-repo OWNER/NAME --lab-repo PATH [--target …] [--json]
  bromigos business adopt ID --control-repo OWNER/NAME --lab-repo PATH [--out FILE] [--secrets MODE] [--json]

Everything here reads. Nothing writes to GitHub, the lab repository or the secret store;
`--out` writes local files only. Exit codes: 0 valid, rendered or equal; 1 invalid or
different; 2 something couldn't be read.
"""
import argparse
import json
import os
import re
import sys

from . import adopt as A, diff as D, manifest as M, render_github, render_lab, yamltext
from .. import fleet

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
        return _err("render --diff needs --lab-repo PATH (a checkout of the lab repository) for the lab half", args.json)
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
        return _err("adopt reads a live business: give --control-repo OWNER/NAME, --lab-repo PATH, or both", args.json)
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


# ------------------------------------------------------------------ parser
def parser():
    ap = argparse.ArgumentParser(prog="bromigos business", description=(__doc__ or "").split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", metavar="validate|render|adopt")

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
