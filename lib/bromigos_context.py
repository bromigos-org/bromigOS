"""bromigos_context: a person's context as one portable folder (`bromigos context`, docs/context.md).

The folder is an Agent Plugin (agent-plugins.org, specification 1.0.0), so other tools install it as
it is: `plugin.json` at the top, the person's Agent Skills (agentskills.io) under `skills/`. Beside
them, the person's own instructions as an `AGENTS.md` (agents.md), and their company's pages
(Dossiers) as Markdown under `org.bromigos/pages/`, the folder the plugin specification keeps for a
client's own additions:

    my-context/
      plugin.json                 $schema, name, version, description, extensions["org.bromigos"]
      AGENTS.md                   your own instructions (the first you have, as ghost reads them)
      skills/<name>/SKILL.md      each skill, with its scripts, references and assets
      org.bromigos/pages/*.md     a company's pages, each as text
      org.bromigos/memories.jsonl VECTOR's memories (with --memories), one JSON object a line
      memories.md                 the same memories for a person to read

Everything here reads and writes files on this computer; the store's reads and writes are the
command's (bin/bromigos-context). Secret-shaped text is masked in instructions and pages, and a skill
with secret-shaped text in it is left out.
"""
from __future__ import annotations

import datetime
import json
import os
import pathlib
import re
import shutil
import sqlite3
import sys
import zipfile

import bromigos_claude_export as X

SCHEMA = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
SCHEMAS = (SCHEMA, "https://agent-plugins.org/schemas/1.1.0/plugin.schema.json")
FORMAT = "bromigos.context/1"
EXT = "org.bromigos"
NAME_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
PLUGIN_NAME_RE = re.compile(r"[a-z0-9](?:[a-z0-9.-]{0,62}[a-z0-9])?")
MAX_FILE = 5 * 1024 * 1024
MAX_FILES = 2000
MAX_TOTAL = 64 * 1024 * 1024
MAX_DESCRIPTION = 1024
MEMORIES = f"{EXT}/memories.jsonl"
MEMORIES_MD = "memories.md"
MAX_MEMORY = 4000                 # characters of one memory a bundle carries
KIND_RE = re.compile(r"[a-z0-9_-]{1,32}")


class BundleError(ValueError):
    """A folder or zip that is not a context bundle this can read."""


def homes(environ=os.environ) -> dict:
    home = pathlib.Path(environ.get("HOME") or pathlib.Path.home())
    config = pathlib.Path(environ.get("XDG_CONFIG_HOME") or home / ".config")
    return {"home": home, "config": config,
            "codex": pathlib.Path(environ.get("CODEX_HOME") or home / ".codex"),
            "claude": pathlib.Path(environ.get("CLAUDE_CONFIG_DIR") or home / ".claude")}


def own_instructions(h: dict):
    """(tool, path) of the person's own instructions file, the first they have, or None."""
    for tool, path in (("opencode", h["config"] / "opencode" / "AGENTS.md"), ("codex", h["codex"] / "AGENTS.override.md"),
                       ("codex", h["codex"] / "AGENTS.md"), ("claude-code", h["claude"] / "CLAUDE.md"),
                       ("copilot", h["home"] / ".copilot" / "copilot-instructions.md"), ("gemini", h["home"] / ".gemini" / "GEMINI.md")):
        if path.is_file():
            return tool, path
    return None


def skill_roots(h: dict, extra=()) -> list:
    """The folders a person keeps skills in, the shared one first."""
    roots = [h["home"] / ".agents" / "skills", h["claude"] / "skills", h["home"] / ".copilot" / "skills",
             h["home"] / ".cursor" / "skills", h["home"] / ".gemini" / "skills", *map(pathlib.Path, extra)]
    return [r for r in roots if r.is_dir()]


def frontmatter(text: str) -> dict:
    """The top-level `key: value` pairs of a SKILL.md's frontmatter ({} when it has none)."""
    lines = text.lstrip("﻿").replace("\r\n", "\n").split("\n")
    if not lines or lines[0].strip() != "---":
        return {}
    out = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return out
        m = re.match(r"([A-Za-z0-9_-]+):\s*(.*)$", line)
        if m:
            value = m.group(2).strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            out[m.group(1)] = value
    return {}


def skill_problem(text: str, folder: str):
    """Why a skill can't travel (the Agent Skills rules a tool would refuse it for), or None."""
    data = frontmatter(text)
    name = data.get("name") or ""
    if not data:
        return "its SKILL.md has no frontmatter"
    if not NAME_RE.fullmatch(name) or len(name) > 64:
        return f"its name {name[:40]!r} is not 1 to 64 of a-z, 0-9 and single hyphens"
    if name != folder:
        return f"its name {name[:40]!r} is not its folder's name {folder[:40]!r}"
    if not data.get("description"):
        return "it has no description"
    if len(data.get("description", "")) > MAX_DESCRIPTION:
        return f"its description is over {MAX_DESCRIPTION} characters"
    return None


def skill_files(folder: pathlib.Path) -> list:
    """[(relative name, bytes)] of a skill folder: its own files, no links, no dot-files."""
    out, total = [], 0
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d != "node_modules"
                         and not (pathlib.Path(root) / d).is_symlink())
        for name in sorted(files):
            path = pathlib.Path(root) / name
            if name.startswith(".") or path.is_symlink() or not path.is_file():
                continue
            size = path.stat().st_size
            total += size
            if size > MAX_FILE or total > MAX_TOTAL or len(out) >= MAX_FILES:
                raise BundleError(f"{folder.name} is too large to carry (a file over {MAX_FILE >> 20} MiB, or too many files)")
            out.append((path.relative_to(folder).as_posix(), path.read_bytes()))
    return out


def gather_skills(roots) -> tuple:
    """({name: [(file, bytes)]}, [{skill, why}]): each skill once, the first root's copy; and what was left out."""
    kept, left = {}, []
    for root in roots:
        for folder in sorted(p for p in pathlib.Path(root).iterdir() if p.is_dir() and not p.name.startswith(".")):
            main = folder / "SKILL.md"
            if not main.is_file() or folder.name in kept:
                continue
            why = skill_problem(main.read_text("utf-8", "replace"), folder.name)
            files = []
            if not why:
                try:
                    files = skill_files(folder)
                except (BundleError, OSError) as e:
                    why = str(e)
            if not why and any(X.mask(data.decode("utf-8", "replace")) != data.decode("utf-8", "replace") for _, data in files):
                why = "it has something shaped like a secret (a key, a token or a password) in it"
            if why:
                left.append({"skill": folder.name, "why": why})
            else:
                kept[folder.name] = files
    return kept, left


def page_markdown(doc: dict) -> str:
    """One page (its live declaration and readings) as Markdown: notes and checklists as written, every other
    widget by its title and what it shows now."""
    page = doc.get("page") or {}
    lines = [f"# {page.get('title') or 'A page'}"]
    if page.get("about"):
        lines += ["", str(page["about"])]
    for w in doc.get("widgets") or []:
        options, reading = w.get("options") or {}, w.get("reading") or {}
        lines.append("")
        if w.get("title"):
            lines.append(f"## {w['title']}")
        if w.get("kind") == "note":
            lines.append(str(options.get("text") or ""))
        elif w.get("kind") == "checklist":
            lines += [f"- [{'x' if i.get('done') else ' '}] {i.get('text') or ''}" for i in options.get("items") or []]
        else:
            data = reading.get("data")
            shown = json.dumps(data, ensure_ascii=False, sort_keys=True) if data is not None else "no reading"
            lines.append(f"({w.get('kind')}, live in BRODEC; when exported: {shown[:2000]})")
    return X.mask("\n".join(lines).strip() + "\n")


def slug(title: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (title or "").lower()).strip("-")
    return (s or "page")[:60]


def build(out: pathlib.Path, *, name: str, instructions=None, skills=None, pages=(), memories=None, now=None) -> dict:
    """Write the bundle into the empty or new folder `out`; its plugin.json as a dict."""
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise BundleError(f"{out} is not empty")
    moment = (now or datetime.datetime.now(datetime.timezone.utc)).replace(microsecond=0)
    ext = {"format": FORMAT, "exported_at": moment.isoformat().replace("+00:00", "Z"), "skills": sorted(skills or {}), "pages": []}
    if instructions:
        tool, text = instructions
        (out / "AGENTS.md").write_text(X.mask(text), "utf-8")
        ext["instructions"] = {"file": "AGENTS.md", "from": tool}
    for skill, files in sorted((skills or {}).items()):
        for rel, data in files:
            target = out / "skills" / skill / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    used = set()
    for company, title, text in pages:
        base = slug(title)
        file = f"{base}.md" if base not in used else f"{base}-{len(used)}.md"
        used.add(base)
        target = out / EXT / "pages" / company / file
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, "utf-8")
        ext["pages"].append({"file": f"{EXT}/pages/{company}/{file}", "company": company, "title": title})
    if memories is not None:
        rows = [clean_memory(m) for m in memories]
        rows = [m for m in rows if m]
        (out / EXT).mkdir(parents=True, exist_ok=True)
        (out / MEMORIES).write_text("".join(json.dumps(m, ensure_ascii=False, sort_keys=True) + "\n" for m in rows), "utf-8")
        (out / MEMORIES_MD).write_text(memories_markdown(rows), "utf-8")
        ext["memories"] = {"file": MEMORIES, "readable": MEMORIES_MD, "count": len(rows)}
    manifest = {"$schema": SCHEMA, "name": name, "version": moment.strftime("%Y.%m.%d"),
                "description": "A person's instructions, Agent Skills, pages and memories, exported by bromigos context export.",
                "extensions": {EXT: ext}}
    (out / "plugin.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", "utf-8")
    return manifest


def zip_folder(folder: pathlib.Path, target: pathlib.Path) -> None:
    """The bundle folder as a zip with the folder at its top, as plugin and skill uploads take it."""
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(p for p in folder.rglob("*") if p.is_file()):
            z.write(path, (pathlib.Path(folder.name) / path.relative_to(folder)).as_posix())


def read_bundle(source: pathlib.Path) -> dict:
    """{manifest, files: {relative name: bytes}} from a bundle folder or zip (the folder inside, or its
    files at the top). Refuses names outside the bundle and bundles over the size limits."""
    files = {}
    if source.is_dir():
        for path in sorted(p for p in source.rglob("*") if p.is_file() and not p.is_symlink()):
            files[path.relative_to(source).as_posix()] = path
        if len(files) > MAX_FILES or sum(p.stat().st_size for p in files.values()) > MAX_TOTAL:
            raise BundleError("the bundle is larger than this reads")
        files = {k: v.read_bytes() for k, v in files.items()}
    else:
        try:
            z = zipfile.ZipFile(source)
        except (zipfile.BadZipFile, OSError) as e:
            raise BundleError(f"{source.name} is neither a folder nor a zip ({e})")
        with z:
            infos = [i for i in z.infolist() if not i.is_dir()]
            if len(infos) > MAX_FILES or sum(i.file_size for i in infos) > MAX_TOTAL:
                raise BundleError("the bundle is larger than this reads")
            for i in infos:
                parts = i.filename.split("/")
                if i.filename.startswith("/") or "\\" in i.filename or ".." in parts:
                    raise BundleError(f"the zip names a file outside its folder: {i.filename[:80]}")
                files[i.filename] = z.read(i)
        tops = {k.split("/")[0] for k in files}
        if "plugin.json" not in files and len(tops) == 1:
            top = tops.pop()
            files = {k[len(top) + 1:]: v for k, v in files.items() if k.startswith(top + "/")}
    if "plugin.json" not in files:
        raise BundleError("no plugin.json at the bundle's top: is it an Agent Plugin, or a context bundle?")
    try:
        manifest = json.loads(files["plugin.json"])
    except ValueError:
        raise BundleError("its plugin.json is not JSON")
    if not isinstance(manifest, dict) or manifest.get("$schema") not in SCHEMAS:
        raise BundleError("its plugin.json is not an Agent Plugins 1.0 or 1.1 manifest")
    if not PLUGIN_NAME_RE.fullmatch(str(manifest.get("name") or "")):
        raise BundleError("its plugin.json has no valid name")
    return {"manifest": manifest, "files": files}


def bundle_skills(bundle: dict) -> tuple:
    """({name: [(rel, bytes)]}, [{skill, why}]) of a read bundle's skills/ folder."""
    by = {}
    for name, data in bundle["files"].items():
        parts = name.split("/")
        if len(parts) >= 3 and parts[0] == "skills":
            by.setdefault(parts[1], []).append(("/".join(parts[2:]), data))
    kept, left = {}, []
    for skill, files in sorted(by.items()):
        main = dict(files).get("SKILL.md")
        why = "no SKILL.md" if main is None else skill_problem(main.decode("utf-8", "replace"), skill)
        if why:
            left.append({"skill": skill, "why": why})
        else:
            kept[skill] = files
    return kept, left


def bundle_pages(bundle: dict) -> list:
    """[{file, company, title, text}] the bundle's org.bromigos extension names."""
    ext = ((bundle["manifest"].get("extensions") or {}).get(EXT)) or {}
    out = []
    for row in ext.get("pages") or []:
        if isinstance(row, dict) and row.get("file") in bundle["files"]:
            out.append({"file": row["file"], "company": str(row.get("company") or ""), "title": str(row.get("title") or "A page")[:120],
                        "text": bundle["files"][row["file"]].decode("utf-8", "replace")})
    return out


def install_skill(base: pathlib.Path, skill: str, files, force=False) -> str:
    """Write one skill under base/skill: "added", "replaced" or "kept" (there already, no force)."""
    target = base / skill
    if target.exists() and not force:
        return "kept"
    was = target.exists()
    staging = base / f".{skill}.adding-{os.getpid()}"
    for rel, data in files:
        path = (staging / rel).resolve()
        if not str(path).startswith(str(staging.resolve()) + os.sep):
            raise BundleError(f"{skill}/{rel[:60]} would land outside the skill's folder")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        if rel.startswith("scripts/"):
            path.chmod(0o755)
    if was:
        shutil.rmtree(target)
    staging.rename(target)
    return "replaced" if was else "added"


# ------------------------------------------------------------------ memories
# VECTOR's long-term memory: this computer's store (~/.local/share/bromigos/vector-memory.sqlite,
# as `bromigos memory` reads it) and his space in the homelab's ECHOMANCER (homelab.toml's gnosis
# source with both tokens; its adapter, homelab/lib/bromigos_homelab/adapters/misc.py Gnosis, holds
# the scope: the source's tenant, space vector, user operator, private_user).

def clean_memory(m) -> dict | None:
    """{content, kind[, created]} of one memory as a bundle carries it (secrets masked), or None."""
    if not isinstance(m, dict) or not isinstance(m.get("content"), str):
        return None
    content = X.mask(" ".join(m["content"].split()))[:MAX_MEMORY]
    if not content:
        return None
    kind = m.get("kind") if isinstance(m.get("kind"), str) and KIND_RE.fullmatch(m.get("kind")) else "note"
    out = {"content": content, "kind": kind}
    if isinstance(m.get("created"), str) and len(m["created"]) <= 40:
        out["created"] = m["created"]
    return out


def memories_markdown(rows) -> str:
    lines = ["# Memories", "", f"VECTOR's memories, {len(rows)} of them, exported by bromigos context export."
             " `bromigos context import` files them again from org.bromigos/memories.jsonl.", ""]
    if not rows:
        lines.append("(none)")
    for kind in sorted({m["kind"] for m in rows}):
        lines += [f"## {kind}", ""] + [f"- {m['content']}" for m in rows if m["kind"] == kind] + [""]
    return "\n".join(lines).rstrip() + "\n"


def local_memories(h: dict) -> list:
    """[{content, kind, created}] of this computer's memory store, [] when it has none."""
    db = h["home"] / ".local" / "share" / "bromigos" / "vector-memory.sqlite"
    if not db.is_file():
        return []
    try:
        with sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=5) as conn:
            rows = conn.execute("SELECT content, kind, created FROM notes ORDER BY id").fetchall()
    except sqlite3.Error as e:
        raise BundleError(f"this computer's memory store can't be read ({e})")
    return [{"content": c, "kind": k or "note",
             **({"created": datetime.datetime.fromtimestamp(cr, datetime.timezone.utc).replace(microsecond=0)
                 .isoformat().replace("+00:00", "Z")} if isinstance(cr, (int, float)) else {})}
            for c, k, cr in rows if c]


def echomancer():
    """homelab.toml's gnosis source when VECTOR's memories live in ECHOMANCER (both tokens resolve),
    else None. bromigos-homelab installed, or this checkout's homelab/lib."""
    lib = pathlib.Path(__file__).resolve().parent.parent / "homelab" / "lib"
    if (lib / "bromigos_homelab").is_dir() and str(lib) not in sys.path:
        sys.path.append(str(lib))
    try:
        import bromigos_homelab as HL
        src = HL.source_of("gnosis")
    except Exception:
        return None
    return src if src is not None and hasattr(src, "vector_ready") and src.vector_ready() else None


def bundle_memories(bundle: dict) -> tuple:
    """([{content, kind}], skipped lines) of a read bundle's memories.jsonl ([] when it has none)."""
    data = bundle["files"].get(MEMORIES)
    if data is None:
        return [], 0
    rows, skipped, seen = [], 0, set()
    for line in data.decode("utf-8", "replace").splitlines():
        if not line.strip():
            continue
        try:
            m = clean_memory(json.loads(line))
        except ValueError:
            m = None
        if m is None:
            skipped += 1
        elif m["content"] not in seen:
            seen.add(m["content"])
            rows.append(m)
    return rows, skipped
