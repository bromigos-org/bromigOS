#!/usr/bin/env python3
"""Read each public picture back with tesseract and refuse private words in it.

    tools/media/privacy_check.py FILE...

`media run` calls this on every public picture it made, before it locks them. A picture
fails on:

- a word or word pair whose SHA-256 (lower case) is in tools/media/private-words.sha256,
  so this repository never spells what it refuses (lab machine names, the owner's town);
- the repository's own private-word finder when it has one (bromigOS:
  tools/privacy/private_words.py, which also reads the private overlay in memory);
- an IPv4 address outside the documentation ranges, an e-mail address, or a home path.

A finding names the file and the reason, never the matched text. Animated files are read
on their first, middle and last frame. Exit 1 on any finding, 2 when tesseract is missing.
"""
import hashlib
import importlib.util
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
WORD = re.compile(r"[a-z0-9]+")
IP = re.compile(r"\b(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})\b")
EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")
HOME = re.compile(r"/home/[a-z_][a-z0-9_-]*|/Users/[A-Za-z]")
DOC_NETS = ("192.0.2.", "198.51.100.", "203.0.113.", "10.0.0.", "127.0.0.")


def hashes():
    f = HERE / "private-words.sha256"
    if not f.is_file():
        return {}
    out = {}
    for line in f.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            h, _, why = line.partition(" ")
            out[h] = why.strip() or "a private name"
    return out


def repo_finder():
    p = ROOT / "tools" / "privacy" / "private_words.py"
    if not p.is_file():
        return None
    spec = importlib.util.spec_from_file_location("private_words", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.Finder()


def frames(path: Path, tmp: Path):
    from PIL import Image  # noqa: PLC0415

    im = Image.open(path)
    n = getattr(im, "n_frames", 1)
    for k, i in enumerate(sorted({0, n // 2, n - 1})):
        im.seek(i)
        out = tmp / f"{path.stem}-{k}.png"
        im.convert("RGB").save(out)
        yield out


def ocr(png: Path) -> str:
    r = subprocess.run(["tesseract", str(png), "-", "--psm", "11"], capture_output=True, text=True)
    return r.stdout


def reasons(text: str, table, finder):
    found = set()
    words = WORD.findall(text.lower())
    for i, w in enumerate(words):
        for cand in (w, f"{w} {words[i + 1]}" if i + 1 < len(words) else None):
            if cand and (h := hashlib.sha256(cand.encode()).hexdigest()) in table:
                found.add(table[h])
    if finder:
        found.update(finder.reasons(text))
    for m in IP.finditer(text):
        ip = m.group(0)
        if all(int(x) <= 255 for x in m.groups()) and not ip.startswith(DOC_NETS):
            found.add("an IP address")
    if EMAIL.search(text):
        found.add("an e-mail address")
    if HOME.search(text):
        found.add("a home path")
    return sorted(found)


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    if not shutil.which("tesseract"):
        print("privacy_check: tesseract is missing; nothing was checked", file=sys.stderr)
        return 2
    table = hashes()
    finder = repo_finder()
    bad = 0
    with tempfile.TemporaryDirectory(prefix="media-privacy.") as t:
        for f in argv:
            p = Path(f)
            if p.suffix.lower() not in (".png", ".webp", ".jpg", ".jpeg", ".gif", ".avif"):
                continue
            text = "\n".join(ocr(fr) for fr in frames(p, Path(t)))
            why = reasons(text, table, finder)
            if why:
                bad += 1
                print(f"privacy_check: {f}: {', '.join(why)}")
    print(f"privacy_check: {len(argv)} pictures read, {bad} refused")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
