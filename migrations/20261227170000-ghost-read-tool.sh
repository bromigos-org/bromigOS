# ghost's read-only helpers (Scout, Researcher and the like) may use VECTOR's `read` tool, which only
# reads (docs/coordinator-mcp.md, "The entry set"). `bromigos ghost setup coordinator` writes that list
# into ghost.json; this adds `read` to the list an older setup wrote, so nobody has to run it again.
# Only that exact list: one you changed, and everything else in the file, stays as it is. No questions.
set -u
f="${XDG_CONFIG_HOME:-$HOME/.config}/ghost-shift/ghost.json"
[ -f "$f" ] || { echo "ghost isn't set up here: nothing to do"; exit 0; }
python3 -I - "$f" <<'PY'
import json, os, sys, tempfile
path = os.path.realpath(sys.argv[1])        # a link to a dotfiles folder stays a link
try:
    with open(path, encoding="utf-8") as f:
        config = json.load(f)
    server = config["mcp"]["servers"]["bromigos"]
    old = server["readOnlyTools"]
except (OSError, ValueError, KeyError, TypeError) as e:
    print(f"VECTOR's tools aren't set up in ghost.json, or it can't be read ({type(e).__name__}): left as it is")
    sys.exit(0)
if old != ["flow", "search"]:
    print("ghost.json's list of read-only tools has `read` already, or is your own: left as it is")
    sys.exit(0)
server["readOnlyTools"] = ["flow", "read", "search"]
fd, new = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".ghost.json.")
try:
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(config, indent=2, ensure_ascii=False) + "\n")
    os.chmod(new, os.stat(path).st_mode & 0o777)
    os.replace(new, path)
except BaseException:
    if os.path.exists(new):
        os.unlink(new)
    raise
print("ghost's read-only helpers may use VECTOR's `read` tool now")
PY
