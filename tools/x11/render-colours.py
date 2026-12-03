#!/usr/bin/env python3
"""The X11 session's colours for a theme, as `bromigos theme set` renders them
(theme/templates/i3.conf.tpl), without a built bromigos: for the smoke test of the
session (.github/workflows/x11-session.yml), which has no Rust build.

    python3 tools/x11/render-colours.py THEME_DIR > i3.conf

Only what the i3 template uses: top-level roles, with a role naming another resolved.
"""
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def roles(theme_dir):
    with open(Path(theme_dir) / "colors.toml", "rb") as f:
        doc = tomllib.load(f)
    flat = {k: v for k, v in doc.items() if isinstance(v, str)}
    for _ in range(8):                          # a role may name another role
        flat = {k: flat.get(v, v) if not v.startswith("#") else v for k, v in flat.items()}
    return flat


def render(theme_dir):
    r = roles(theme_dir)
    name = Path(theme_dir).name
    text = (ROOT / "theme" / "templates" / "i3.conf.tpl").read_text()
    out = []
    for line in text.splitlines():
        if line.lstrip().startswith("{%"):
            continue
        line = line.replace("{{ theme }}", name).replace("{{ meta.name }}", name)
        line = re.sub(r"\{\{\s*(\w+)\s*\}\}", lambda m: r[m.group(1)], line)
        out.append(line)
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    sys.stdout.write(render(sys.argv[1] if len(sys.argv) > 1 else ROOT / "themes" / "wick"))
