"""bromigos theme (stand-in): only `theme current`, the theme in force from fixtures'
theme.json. Its answer has the real CLI's shape (core/crates/bromigos/src/main.rs, theme_cmd,
ThemeVerb::Current: schema, name, set, default, dir); `dir` is the repository's copy of the
theme, which holds what the real materialised copy does (live/world.toml for a world). Any
other verb isn't pretended and fails. A render ($BROMIGOS_REAL) gets the real CLI for every verb."""
import json
import os
import re

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "..", ".."))
DEFAULT = "wick"    # theme::DEFAULT_THEME (core/crates/bromigos-core/src/theme.rs)
# theme::valid_name (theme.rs): a name the real CLI reads from the name file only if it fits;
# anything else counts as never set, and the default answers (theme::current).
VALID = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")


def run(args, js, F):
    real = os.environ.get("BROMIGOS_REAL")
    if real and os.access(real, os.X_OK):
        os.execv(real, [real, "theme", *args] + (["--json"] if js else []))
    if args != ["current"]:
        F.die(f"bromigos stand-in: theme {' '.join(args)} isn't pretended (only theme current)")
    doc = F.load("theme")
    named = doc.get("name") if doc.get("set") else None
    if not isinstance(named, str) or not VALID.fullmatch(named):
        named = None
    name = named or DEFAULT
    out = {"schema": 1, "name": name, "set": named is not None, "default": DEFAULT,
           "dir": os.path.join(REPO, "themes", name)}
    print(json.dumps(out) if js else name)
    return 0
