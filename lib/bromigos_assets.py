"""The company asset library (`bromigos assets`; docs/asset-library.md).

Every company's art and files in one bucket the fleet can find, on the lab's
object storage, in a bucket your lab makes for it:

    <bucket>/<company>/<source>/<path>     the files, as they were found
    <bucket>/<company>/index.jsonl         one line per file (INDEX_FIELDS)

A source is a folder on this computer that belongs to one company: the
workstation's Pictures/<company>, a website's public/ folder, an app's assets/.
`index` reads the sources and says what they hold; `sync` sends what the
bucket lacks (a new file, or one whose sha256 changed) and writes the merged
index. Nothing is ever deleted: a file gone from its folder keeps its object
and its index line, marked `"present": false`, and the bucket keeps every
version of every object.

Standard library only: S3 requests are signed with AWS Signature Version 4,
as the account broker signs its own (agents broker/broker.py sigv4_headers).
"""
from __future__ import annotations

import concurrent.futures
import hashlib
import hmac
import json
import os
import re
import struct
import subprocess
import sys
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "bromigos" / "assets.toml"
BUCKET = "bromigos-assets"
REGION = "us-east-1"
INDEX = "index.jsonl"
INDEX_FIELDS = ("key", "path", "kind", "size", "sha256", "width", "height", "company", "tags", "source", "public",
                "present", "modified", "synced")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")
# Never sent, whatever folder they sit in.
SKIP_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini"}
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv"}
SECRET_RE = re.compile(r"(^\.env($|\.)|secret|token|credential|\.pem$|\.key$|id_rsa|id_ed25519)", re.I)

KINDS = {
    "image": {"png", "jpg", "jpeg", "webp", "gif", "avif", "bmp", "tif", "tiff", "ico", "heic"},
    "vector": {"svg", "eps", "ai"},
    "video": {"mp4", "webm", "mov", "mkv", "avi"},
    "audio": {"wav", "mp3", "ogg", "opus", "flac", "m4a"},
    "model": {"glb", "gltf", "blend", "fbx", "obj", "usdz"},
    "font": {"ttf", "otf", "woff", "woff2"},
    "document": {"md", "txt", "pdf", "html", "htm", "ans", "rtf", "docx"},
    "data": {"json", "jsonl", "csv", "yaml", "yml", "toml", "xml"},
    "code": {"py", "js", "ts", "css", "sh", "rs"},
}
CONTENT_TYPES = {
    "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp", "gif": "image/gif",
    "avif": "image/avif", "svg": "image/svg+xml", "ico": "image/x-icon", "mp4": "video/mp4", "webm": "video/webm",
    "mov": "video/quicktime", "wav": "audio/wav", "mp3": "audio/mpeg", "ogg": "audio/ogg", "opus": "audio/opus",
    "glb": "model/gltf-binary", "gltf": "model/gltf+json", "json": "application/json", "jsonl": "application/x-ndjson",
    "md": "text/markdown; charset=utf-8", "txt": "text/plain; charset=utf-8", "html": "text/html; charset=utf-8",
    "csv": "text/csv; charset=utf-8", "pdf": "application/pdf", "woff2": "font/woff2", "ttf": "font/ttf",
}


class AssetsError(Exception):
    """Something the person can fix, said in plain words."""


@dataclass
class Source:
    company: str
    name: str
    path: Path
    public: bool = False
    tracked: bool = False   # a git checkout: only the files git tracks


@dataclass
class Settings:
    endpoint: str = ""
    bucket: str = BUCKET
    region: str = REGION
    vault_addr: str = ""
    vault_path: str = ""
    sources: list[Source] = field(default_factory=list)


def load_settings(path: Path = CONFIG) -> Settings:
    """The sources and the bucket from assets.toml (docs/asset-library.md)."""
    try:
        data = tomllib.loads(path.read_text())
    except FileNotFoundError:
        raise AssetsError(f"no settings at {path}: see `bromigos assets --help` for an example") from None
    except tomllib.TOMLDecodeError as error:
        raise AssetsError(f"{path}: {error}") from None
    known = {"endpoint", "bucket", "region", "vault_addr", "vault_path", "source"}
    if loose := set(data) - known:
        raise AssetsError(f"{path}: unknown setting {', '.join(sorted(loose))}")
    settings = Settings(**{k: str(v) for k, v in data.items() if k != "source"})
    for key in ("endpoint", "vault_addr", "vault_path"):
        if not getattr(settings, key):
            raise AssetsError(f"{path}: {key} is missing (your lab's object storage, its Vault, and where the sync's key is kept)")
    seen = set()
    for i, raw in enumerate(data.get("source", [])):
        where = f"{path}: source {i + 1}"
        if loose := set(raw) - {"company", "name", "path", "public", "tracked"}:
            raise AssetsError(f"{where}: unknown field {', '.join(sorted(loose))}")
        for key in ("company", "name"):
            if not NAME_RE.fullmatch(str(raw.get(key, ""))):
                raise AssetsError(f"{where}: {key} must be lower-case letters, digits and dashes")
        if not raw.get("path"):
            raise AssetsError(f"{where}: path is missing")
        if (raw["company"], raw["name"]) in seen:
            raise AssetsError(f"{where}: {raw['company']}/{raw['name']} is named twice")
        seen.add((raw["company"], raw["name"]))
        settings.sources.append(Source(raw["company"], raw["name"], Path(os.path.expanduser(str(raw["path"]))),
                                       bool(raw.get("public", False)), bool(raw.get("tracked", False))))
    if not settings.sources:
        raise AssetsError(f"{path}: no [[source]] to read")
    return settings


# ── Reading the folders ─────────────────────────────────────────────────────

def kind_of(name: str) -> str:
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    return next((k for k, exts in KINDS.items() if ext in exts), "other")


def image_size(path: Path) -> tuple[int, int] | None:
    """Width and height from the file's own header (PNG, JPEG, GIF, WebP, SVG),
    or None when it doesn't say."""
    try:
        with path.open("rb") as f:
            head = f.read(64 * 1024)
    except OSError:
        return None
    if head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
        return struct.unpack(">II", head[16:24])
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return struct.unpack("<HH", head[6:10])
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        chunk = head[12:16]
        if chunk == b"VP8X":
            return 1 + int.from_bytes(head[24:27], "little"), 1 + int.from_bytes(head[27:30], "little")
        if chunk == b"VP8 " and head[23:26] == b"\x9d\x01\x2a":
            w, h = struct.unpack("<HH", head[26:30])
            return w & 0x3FFF, h & 0x3FFF
        if chunk == b"VP8L" and head[20:21] == b"\x2f":
            bits = int.from_bytes(head[21:25], "little")
            return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
        return None
    if head[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(head):
            if head[i] != 0xFF:
                i += 1
                continue
            marker = head[i + 1]
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            length = int.from_bytes(head[i + 2:i + 4], "big")
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack(">HH", head[i + 5:i + 9])
                return w, h
            i += 2 + length
        return None
    if path.suffix.lower() == ".svg":
        text = head.decode("utf-8", "replace")
        tag = re.search(r"<svg\b[^>]*>", text, re.S)
        if not tag:
            return None
        attrs = dict(re.findall(r'\b(width|height|viewBox)\s*=\s*["\']([^"\']+)["\']', tag.group(0)))
        try:
            if "width" in attrs and "height" in attrs and not attrs["width"].endswith("%"):
                return round(float(re.sub(r"[a-z]+$", "", attrs["width"]))), round(float(re.sub(r"[a-z]+$", "", attrs["height"])))
            if "viewBox" in attrs:
                parts = [float(p) for p in re.split(r"[\s,]+", attrs["viewBox"].strip())]
                return round(parts[2]), round(parts[3])
        except (ValueError, IndexError):
            return None
    return None


def tags_of(relative: str, source: Source) -> list[str]:
    """Tags from the folders a file sits in: each folder's name and its words
    (`brodec-store-assets-v2` gives that, brodec, store, assets), the source's
    name and the company's."""
    tags = [source.company, source.name]
    for folder in relative.split("/")[:-1]:
        folder = folder.lower()
        tags.append(folder)
        tags += [w for w in re.split(r"[-_. ]+", folder) if len(w) > 1 and not re.fullmatch(r"v?\d+", w)]
    return list(dict.fromkeys(t for t in tags if t))


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def files_of(source: Source) -> list[str]:
    """The source's files, as paths relative to its folder, sorted. Links are
    not followed; hidden folders, caches and anything named like a key are
    left out (a key never goes into the library)."""
    if not source.path.is_dir():
        raise AssetsError(f"{source.company}/{source.name}: {source.path} is not a folder")
    if source.tracked:
        top = subprocess.run(["git", "-C", str(source.path), "ls-files", "-z", "--", "."], capture_output=True, text=True)
        if top.returncode:
            raise AssetsError(f"{source.company}/{source.name}: {source.path} is not in a git checkout ({top.stderr.strip()})")
        found = [p for p in top.stdout.split("\0") if p]
    else:
        found = []
        for root, dirs, names in os.walk(source.path):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
            for name in names:
                full = Path(root) / name
                if full.is_symlink() or not full.is_file():
                    continue
                found.append(full.relative_to(source.path).as_posix())
    keep = []
    for relative in found:
        name = relative.rsplit("/", 1)[-1]
        if name in SKIP_NAMES or name.startswith(".") or SECRET_RE.search(name):
            continue
        if (source.path / relative).is_symlink():
            continue
        keep.append(relative)
    return sorted(keep)


def entry_of(source: Source, relative: str) -> dict:
    full = source.path / relative
    stat = full.stat()
    kind = kind_of(relative)
    size = image_size(full) if kind in ("image", "vector") else None
    return {
        "key": f"{source.company}/{source.name}/{relative}",
        "path": relative,
        "kind": kind,
        "size": stat.st_size,
        "sha256": sha256_of(full),
        "width": size[0] if size else None,
        "height": size[1] if size else None,
        "company": source.company,
        "tags": tags_of(relative, source),
        "source": source.name,
        "public": source.public,
        "present": True,
        "modified": datetime.fromtimestamp(stat.st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "synced": None,
    }


def read_source(source: Source, workers: int = 4) -> list[dict]:
    names = files_of(source)
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(lambda r: entry_of(source, r), names))


# ── The bucket ──────────────────────────────────────────────────────────────

def sigv4_headers(method: str, url: str, region: str, access_key: str, secret_key: str, payload_sha256: str,
                  when: datetime, extra: dict | None = None) -> dict:
    """The headers of an S3 request signed with AWS Signature Version 4
    (path-style URL, no query string), as the account broker signs its own."""
    parts = urllib.parse.urlsplit(url)
    amz_date = when.strftime("%Y%m%dT%H%M%SZ")
    day = amz_date[:8]
    headers = {"host": parts.netloc, "x-amz-content-sha256": payload_sha256, "x-amz-date": amz_date}
    headers.update({k.lower(): v for k, v in (extra or {}).items()})
    names = sorted(headers)
    canonical = "\n".join([method, parts.path or "/", "", "".join(f"{n}:{' '.join(str(headers[n]).split())}\n" for n in names),
                           ";".join(names), payload_sha256])
    scope = f"{day}/{region}/s3/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", amz_date, scope, hashlib.sha256(canonical.encode()).hexdigest()])
    key = ("AWS4" + secret_key).encode()
    for part in (day, region, "s3", "aws4_request"):
        key = hmac.new(key, part.encode(), hashlib.sha256).digest()
    signature = hmac.new(key, to_sign.encode(), hashlib.sha256).hexdigest()
    headers["authorization"] = f"AWS4-HMAC-SHA256 Credential={access_key}/{scope}, SignedHeaders={';'.join(names)}, Signature={signature}"
    return headers


class Bucket:
    """Get and put on one bucket with one key. No delete: the sync's RustFS
    user may not delete, and this class has no way to ask."""

    def __init__(self, settings: Settings, access_key: str, secret_key: str, opener=urllib.request.urlopen):
        self.settings, self._access, self._secret, self._open = settings, access_key, secret_key, opener

    def _url(self, key: str) -> str:
        return f"{self.settings.endpoint.rstrip('/')}/{self.settings.bucket}/{urllib.parse.quote(key, safe='/-_.~')}"

    def _send(self, method: str, key: str, body: bytes | None, payload_sha256: str, extra: dict | None = None):
        url = self._url(key)
        headers = sigv4_headers(method, url, self.settings.region, self._access, self._secret, payload_sha256,
                                datetime.now(timezone.utc), extra)
        headers.pop("host")
        request = urllib.request.Request(url, data=body, method=method, headers=headers)
        try:
            with self._open(request, timeout=300) as answer:
                return answer.status, answer.read()
        except urllib.error.HTTPError as error:
            return error.code, error.read()
        except (urllib.error.URLError, OSError) as error:
            raise AssetsError(f"the lab's object storage ({self.settings.endpoint}) didn't answer: {error}") from None

    def get(self, key: str) -> bytes | None:
        status, raw = self._send("GET", key, None, hashlib.sha256(b"").hexdigest())
        if status == 404:
            return None
        if status != 200:
            raise AssetsError(f"reading {key}: the object storage said {status} {_s3_code(raw)}")
        return raw

    def put(self, key: str, body: bytes, sha256: str, content_type: str) -> None:
        status, raw = self._send("PUT", key, body, sha256, {"content-type": content_type})
        if status != 200:
            raise AssetsError(f"sending {key}: the object storage said {status} {_s3_code(raw)}")


def _s3_code(raw: bytes) -> str:
    found = re.search(rb"<Code>([^<]+)</Code>", raw or b"")
    return found.group(1).decode() if found else ""


def vault_token() -> str:
    """VAULT_TOKEN, else the token file: in a builder's session
    (BROMIGOS_BUILDER) the builders' own, never the owner's ~/.vault-token."""
    if token := os.environ.get("VAULT_TOKEN"):
        return token
    home = Path.home()
    path = home / ".config/bromigos/builders.vault-token" if os.environ.get("BROMIGOS_BUILDER") else home / ".vault-token"
    try:
        return path.read_text().strip()
    except OSError:
        raise AssetsError(f"no Vault token: set VAULT_TOKEN or sign in to Vault ({path})") from None


def sync_key(settings: Settings, opener=urllib.request.urlopen) -> tuple[str, str]:
    """The sync's RustFS key from Vault, read in this process and never shown."""
    addr = settings.vault_addr
    request = urllib.request.Request(f"{addr.rstrip('/')}/v1/secret/data/{settings.vault_path}",
                                     headers={"X-Vault-Token": vault_token()})
    try:
        with opener(request, timeout=30) as answer:
            data = json.load(answer)["data"]["data"]
    except urllib.error.HTTPError as error:
        if error.code in (403, 404):
            raise AssetsError(f"Vault has no sync key this token may read at {settings.vault_path} "
                              "(your lab's owner makes it: s3_access_key and s3_secret_key, the bucket's sync user)") from None
        raise AssetsError(f"Vault said {error.code} for {settings.vault_path}") from None
    except (urllib.error.URLError, OSError, ValueError, KeyError) as error:
        raise AssetsError(f"Vault ({addr}) didn't answer: {error}") from None
    access, secret = data.get("s3_access_key"), data.get("s3_secret_key")
    if not access or not secret:
        raise AssetsError(f"{settings.vault_path} lacks s3_access_key or s3_secret_key")
    return access, secret


# ── Index and sync ──────────────────────────────────────────────────────────

def parse_index(raw: bytes | None) -> dict[str, dict]:
    entries = {}
    for line in (raw or b"").decode("utf-8").splitlines():
        if line.strip():
            entry = json.loads(line)
            entries[entry["key"]] = entry
    return entries


def render_index(entries: dict[str, dict]) -> bytes:
    lines = [json.dumps({k: entries[key].get(k) for k in INDEX_FIELDS}, ensure_ascii=False, separators=(",", ":"))
             for key in sorted(entries)]
    return ("\n".join(lines) + "\n").encode("utf-8")


@dataclass
class Plan:
    company: str
    send: list[tuple[Source, dict]] = field(default_factory=list)
    same: int = 0
    gone: int = 0
    index: dict[str, dict] = field(default_factory=dict)


def plan_company(company: str, local: list[tuple[Source, list[dict]]], remote: dict[str, dict], now: str) -> Plan:
    """What one company's sync sends, and the index it writes: every remote
    line kept, a local file's line replacing its own, a line whose file is
    gone from a source read this time marked present: false."""
    plan = Plan(company, index={k: dict(v) for k, v in remote.items()})
    read_sources = {source.name for source, _ in local}
    seen = set()
    for source, entries in local:
        for entry in entries:
            seen.add(entry["key"])
            before = remote.get(entry["key"])
            if before and before.get("sha256") == entry["sha256"]:
                plan.same += 1
                plan.index[entry["key"]] = dict(entry, synced=before.get("synced"))
            else:
                plan.send.append((source, entry))
                plan.index[entry["key"]] = dict(entry, synced=now)
    for key, entry in plan.index.items():
        if key not in seen and entry.get("source") in read_sources and entry.get("present", True):
            entry["present"] = False
            plan.gone += 1
    return plan


def sync(settings: Settings, bucket: Bucket, check: bool = False, workers: int = 4, say=print) -> list[Plan]:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    by_company: dict[str, list[tuple[Source, list[dict]]]] = {}
    for source in settings.sources:
        by_company.setdefault(source.company, []).append((source, read_source(source, workers)))
    plans = []
    for company, local in by_company.items():
        remote = parse_index(bucket.get(f"{company}/{INDEX}"))
        plan = plan_company(company, local, remote, now)
        plans.append(plan)
        if check:
            continue
        def send(item):
            source, entry = item
            body = (source.path / entry["path"]).read_bytes()
            if hashlib.sha256(body).hexdigest() != entry["sha256"]:
                raise AssetsError(f"{entry['key']} changed while it was read; run the sync again")
            ext = entry["path"].rsplit(".", 1)[-1].lower() if "." in entry["path"] else ""
            bucket.put(entry["key"], body, entry["sha256"], CONTENT_TYPES.get(ext, "application/octet-stream"))
            return entry["key"]
        done = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            for _ in pool.map(send, plan.send):
                done += 1
                if done % 250 == 0:
                    say(f"{company}: sent {done} of {len(plan.send)}")
        index = render_index(plan.index)
        bucket.put(f"{company}/{INDEX}", index, hashlib.sha256(index).hexdigest(), CONTENT_TYPES["jsonl"])
    return plans


def summary(entries: list[dict]) -> dict:
    kinds: dict[str, int] = {}
    for e in entries:
        kinds[e["kind"]] = kinds.get(e["kind"], 0) + 1
    return {"files": len(entries), "bytes": sum(e["size"] for e in entries),
            "kinds": dict(sorted(kinds.items(), key=lambda kv: -kv[1]))}


def human_bytes(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1000 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1000
    return f"{n} B"


# ── A company's icon from the library ───────────────────────────────────────
# The store keeps one icon per company (agents docs/sessions.md, "The company's icon"): a PNG, WebP or JPEG of at most
# 256 KiB whose bytes are of that type. Screens draw the company's letter when there is none.
ICON_TYPES = {"png": "image/png", "webp": "image/webp", "jpg": "image/jpeg", "jpeg": "image/jpeg"}
MAX_ICON_BYTES = 256 * 1024


def icon_bytes_ok(kind: str, raw: bytes) -> bool:
    if kind == "image/webp":
        return raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"
    return raw.startswith(b"\x89PNG\r\n\x1a\n" if kind == "image/png" else b"\xff\xd8\xff")


def icon_from_library(company: str, path: str, bucket: Bucket) -> tuple[str, bytes]:
    """(content type, bytes) of <company>/<path> in the library, held to what the store takes."""
    path = path.strip().lstrip("/")
    if path.startswith(company + "/"):
        path = path[len(company) + 1:]
    if not path or ".." in path.split("/") or any(ord(ch) < 32 for ch in path):
        raise AssetsError("give the icon's path in the company's library, like: pictures/logo/mark-512.png")
    kind = ICON_TYPES.get(path.rsplit(".", 1)[-1].lower() if "." in path else "")
    if kind is None:
        raise AssetsError(f"{path}: an icon is a PNG, WebP or JPEG (an SVG or anything else isn't taken)")
    raw = bucket.get(f"{company}/{path}")
    if raw is None:
        raise AssetsError(f"the library has no {company}/{path}: `bromigos assets index --json` lists what each source holds")
    if len(raw) > MAX_ICON_BYTES:
        raise AssetsError(f"{path} is {human_bytes(len(raw))}: an icon is at most {MAX_ICON_BYTES // 1024} KiB (a 512 px PNG is plenty)")
    if not icon_bytes_ok(kind, raw):
        raise AssetsError(f"{path} isn't a {kind.split('/')[1].upper()} inside")
    return kind, raw


def set_icon(company: str, store, kind: str | None = None, raw: bytes | None = None) -> dict:
    """POST it to the company's store with your own sign-in (an owner's, `ghosts:answer`); no bytes takes it off."""
    import base64
    import bromigos_ghosts as G
    body = {"remove": True} if raw is None else {"content_type": kind, "data": base64.b64encode(raw).decode()}
    try:
        return store.send("POST", f"/v1/t/{urllib.parse.quote(company, safe='')}/icon", body)
    except G.NotFound:
        raise AssetsError(f"no company {company} that you can see, or its store keeps no icon yet") from None
    except G.SignedOut as error:
        raise AssetsError(str(error)) from None
    except G.Denied as error:
        if getattr(error, "reason", "") == "scope_missing":
            raise AssetsError("your sign-in can't set the company's icon yet. Run `bromigos login` again: it asks for ghosts:answer.") from None
        if getattr(error, "status", 0) == 403:
            raise AssetsError(f"only an owner of {company} sets its icon") from None
        raise AssetsError(str(error)) from None
    except G.Problem as error:
        raise AssetsError(f"the store said: {error}") from None


def lab_store():
    import bromigos_ghosts as G
    return G.Store(G.load_config()["url"])


USAGE = """usage: bromigos assets index [--config FILE] [--json]
       bromigos assets sync [--config FILE] [--check] [--json]
       bromigos assets icon COMPANY PATH [--config FILE] [--json]
       bromigos assets icon COMPANY --letters [--json]

The company asset library: every company's art and files in one bucket on the
lab's object storage, with an index the fleet searches (docs/asset-library.md).

  index    read the sources on this computer and say what they hold (files,
           size, kinds); --json prints the index lines instead. Sends nothing.
  sync     send what the bucket lacks (a new file, or one whose content
           changed) and write each company's index.jsonl. Never deletes: a
           file gone from its folder keeps its object, its line marked
           "present": false. --check says what it would send and sends nothing.

  icon     set COMPANY's icon from PATH in its library (like
           pictures/logo/mark-512.png): a PNG, WebP or JPEG of at most 256 KiB.
           It's read with the library's key and sent with your own sign-in,
           which must be an owner's. --letters takes the icon off, so screens
           draw the company's letter. The desktop's company settings do the same.

Settings: ~/.config/bromigos/assets.toml (--config another), for example

  endpoint = "https://s3.lab.example"         # your lab's object storage (S3)
  bucket = "bromigos-assets"
  vault_addr = "https://vault.lab.example"
  vault_path = "lab/assets/sync"              # s3_access_key, s3_secret_key

  [[source]]
  company = "bromigos"
  name = "pictures"
  path = "~/Pictures/bromigos"

  [[source]]
  company = "bromigos"
  name = "website"
  path = "~/github.com/bromigos-org/bromigos.org/public"
  public = true       # may be shown in public
  tracked = true      # a git checkout: only the files git tracks

The sync's key is read from Vault (vault_path, KV version 2 under secret/)
in this process and never shown. The token is VAULT_TOKEN, else ~/.vault-token.

Exit status: 0 done, 1 a failure (said in plain words), 2 a bad option."""


def icon_command(company: str, path: str | None, config: Path, as_json: bool, store=None, opener=urllib.request.urlopen) -> int:
    kind = raw = None
    if path is not None:
        settings = load_settings(config)
        access, secret = sync_key(settings, opener)
        kind, raw = icon_from_library(company, path, Bucket(settings, access, secret))
    res = set_icon(company, store if store is not None else lab_store(), kind, raw)
    if as_json:
        print(json.dumps({"company": company, "status": res.get("status"), "path": path, "content_type": kind,
                          "bytes": len(raw) if raw else 0, "etag": res.get("etag")}))
    elif raw is None:
        print(f"{company}: icon taken off; screens draw its letter.")
    else:
        print(f"{company}: icon set from {path} ({kind}, {human_bytes(len(raw))}). Screens pick it up the next time they look.")
    return 0


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help", "help"):
        print(USAGE)
        return 0 if args else 2
    command, rest = args[0], args[1:]
    config, as_json, check, letters, words = CONFIG, False, False, False, []
    i = 0
    while i < len(rest):
        if rest[i] == "--config" and i + 1 < len(rest):
            config = Path(os.path.expanduser(rest[i + 1]))
            i += 2
            continue
        if rest[i] == "--json":
            as_json = True
        elif rest[i] == "--check" and command == "sync":
            check = True
        elif rest[i] == "--letters" and command == "icon":
            letters = True
        elif command == "icon" and not rest[i].startswith("-") and len(words) < 2:
            words.append(rest[i])
        else:
            print(f"bromigos assets: unknown option {rest[i]}\n\n{USAGE}", file=sys.stderr)
            return 2
        i += 1
    if command not in ("index", "sync", "icon"):
        print(f"bromigos assets: unknown command {command}\n\n{USAGE}", file=sys.stderr)
        return 2
    if command == "icon" and (not words or not NAME_RE.fullmatch(words[0]) or (len(words) == 2) == letters):
        print(f"bromigos assets: icon takes a company and a path in its library, or a company and --letters\n\n{USAGE}", file=sys.stderr)
        return 2
    try:
        if command == "icon":
            return icon_command(words[0], None if letters else words[1], config, as_json)
        settings = load_settings(config)
        if command == "index":
            for source in settings.sources:
                entries = read_source(source)
                if as_json:
                    for e in entries:
                        print(json.dumps(e, ensure_ascii=False))
                else:
                    s = summary(entries)
                    kinds = ", ".join(f"{n} {k}" for k, n in s["kinds"].items())
                    print(f"{source.company}/{source.name}: {s['files']} files, {human_bytes(s['bytes'])} ({kinds})"
                          f"{', public' if source.public else ''}")
            return 0
        access, secret = sync_key(settings)
        plans = sync(settings, Bucket(settings, access, secret), check=check,
                     say=(lambda line: print(line, file=sys.stderr)) if as_json else print)
        for plan in plans:
            sent = sum(e["size"] for _, e in plan.send)
            if as_json:
                print(json.dumps({"company": plan.company, "send" if check else "sent": len(plan.send), "bytes": sent,
                                  "unchanged": plan.same, "gone": plan.gone, "index": len(plan.index)}))
            else:
                verb = "would send" if check else "sent"
                print(f"{plan.company}: {verb} {len(plan.send)} ({human_bytes(sent)}), {plan.same} unchanged, "
                      f"{plan.gone} gone from their folder (kept), index {len(plan.index)} lines")
        return 0
    except AssetsError as error:
        print(f"bromigos assets: {error}", file=sys.stderr)
        return 1
