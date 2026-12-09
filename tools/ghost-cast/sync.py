#!/usr/bin/env python3
"""Bring the ghosts' cast into bromigOS: the agents repository's ghosts/cast.json (every ghost is its
job plus a short name, "Builder · Max"), copied to desktop/art/ghosts/cast.json, and the same data
written into lib/bromigos_ghostwords.py's CAST, LEGACY and KINDS (the lab console carries that file
alone, so it reads no JSON). tests/ghosts/test_cast.py fails when the two differ.

    tools/ghost-cast/sync.py PATH/TO/cast.json     copy it in (and legacy-callsigns.json beside it) and rewrite the block
    tools/ghost-cast/sync.py                       rewrite the block from the bundled copies

legacy-callsigns.json is the frozen table of the old roster's callsigns ({"callsigns": {"FANDROID":
"fandroid", "Governor Voss": "governor_voss", ...}}): old posts and notes still say "@FANDROID", and
every surface shows the new ghost instead (bromigos_ghostwords.unlegacy). Stored history is never changed.
"""
import json
import pathlib
import shutil
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
BUNDLED = REPO / "desktop" / "art" / "ghosts" / "cast.json"
CALLSIGNS = REPO / "desktop" / "art" / "ghosts" / "legacy-callsigns.json"
WORDS = REPO / "lib" / "bromigos_ghostwords.py"
START, END = "# The cast (docs/ghosts.md)", "ROSTER = {gid: "


def block(c, callsigns=None):
    out = ['# The cast (docs/ghosts.md): every ghost is its job plus one short, normal name, shown "Job · Name"',
           "# and called by its job (@builder). The same data as desktop/art/ghosts/cast.json (the agents",
           "# repository's ghosts/cast.json), written here by tools/ghost-cast/sync.py; tests/ghosts/test_cast.py",
           "# holds the two to each other.",
           f"CAST_VERSION = {c['cast_version']}",
           "# id -> (job, name, handle, icon, roles); icon is a Material Symbols name, shown until a portrait lands",
           "CAST = {"]
    for g in c["ghosts"]:
        out.append(f"    {g['id']!r}: ({g['job']!r}, {g['name']!r}, {g['handle']!r}, {g['icon']!r}, {tuple(g['roles'])!r}),")
    out.append("}")
    for name, key, note in (("LEGACY", "legacy", "An old lore callsign a record may still carry -> the new ghost of its old role."),
                            ("KINDS", "kinds", "A session's kind -> the ghost it wears when the record names none (a bug, logged).")):
        out.append(f"# {note}")
        out.append(f"{name} = {{")
        items = list(c.get(key, {}).items())
        for i in range(0, len(items), 4):
            out.append("    " + " ".join(f"{k!r}: {v!r}," for k, v in items[i:i + 4]))
        out.append("}")
    out.append("# The old roster's callsigns as old posts still write them -> the old id (frozen; LEGACY gives the new ghost).")
    out.append("LEGACY_CALLSIGNS = {")
    items = list((callsigns or {}).items())
    for i in range(0, len(items), 4):
        out.append("    " + " ".join(f"{k!r}: {v!r}," for k, v in items[i:i + 4]))
    out.append("}")
    out.append("# What each ghost does, in a line (`bromigos ghosts cast`).")
    out.append("LINES = {")
    for g in c["ghosts"]:
        out.append(f"    {g['id']!r}: {g['line']!r},")
    out.append("}")
    return "\n".join(out) + "\n"


def render(c, text, callsigns=None):
    a, b = text.index(START), text.index(END)
    return text[:a] + block(c, callsigns) + text[b:]


def callsigns():
    return json.loads(CALLSIGNS.read_text())["callsigns"] if CALLSIGNS.exists() else {}


def main(argv):
    if argv:
        shutil.copyfile(argv[0], BUNDLED)
        beside = pathlib.Path(argv[0]).with_name("legacy-callsigns.json")
        if beside.exists():
            shutil.copyfile(beside, CALLSIGNS)
    c = json.loads(BUNDLED.read_text())
    WORDS.write_text(render(c, WORDS.read_text(), callsigns()))
    print(f"cast {c['cast_version']}: {len(c['ghosts'])} ghosts into {WORDS.relative_to(REPO)}")


if __name__ == "__main__":
    main(sys.argv[1:])
