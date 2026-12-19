# bromigOS no longer sends the shift's notices itself: BRODEC is the one app for the shift
# (docs/shift.md, "Notices"). The old sender was the user service bromigos-shift-notices, and
# an update doesn't stop a running service. This stops it, closes the banners it left on the
# screen (they stayed until you closed them) and removes its own state file. No questions.
set -u
unit=bromigos-shift-notices.service
units="${BROMIGOS_USER_UNITS:-/usr/lib/systemd/user}"
[ ! -e "$units/$unit" ] || { echo "the old bromigos-desktop is still installed: after its update"; exit 75; }
if command -v systemctl >/dev/null 2>&1; then
    systemctl --user stop "$unit" >/dev/null 2>&1 || true
    systemctl --user reset-failed "$unit" >/dev/null 2>&1 || true
fi
f="${XDG_STATE_HOME:-$HOME/.local/state}/bromigos/shift-notices.json"
[ -f "$f" ] || { echo "no banners of the old sender's to close"; exit 0; }
python3 - "$f" <<'PY'
import json, os, re, subprocess, sys, time
path, bus = sys.argv[1], ["gdbus", "call", "--session", "--timeout", "5"]


def call(*argv):
    try:
        r = subprocess.run([*bus, *argv], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def notifier_since():
    """When the notification daemon started (None: none runs, or it can't be told)."""
    out = call("--dest", "org.freedesktop.DBus", "--object-path", "/org/freedesktop/DBus", "--method",
               "org.freedesktop.DBus.GetConnectionUnixProcessID", "org.freedesktop.Notifications")
    pid = re.search(r"uint32 (\d+)", out or "")
    if not pid:
        return None
    try:
        age = subprocess.run(["ps", "-o", "etimes=", "-p", pid.group(1)], capture_output=True, text=True, timeout=5).stdout
        return time.time() - int(age)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


try:
    ids = json.load(open(path)).get("ids") or {}
    ids = [int(i) for i in ids.values() if str(i).isdigit()]
except (OSError, ValueError, AttributeError):
    ids = []
# A daemon that started after the sender last wrote gave those numbers to other notifications: leave them.
since = notifier_since() if ids else None
closed = 0
if since is not None and since < os.stat(path).st_mtime:
    for i in ids:
        closed += call("--dest", "org.freedesktop.Notifications", "--object-path", "/org/freedesktop/Notifications",
                       "--method", "org.freedesktop.Notifications.CloseNotification", str(i)) is not None
os.remove(path)
print(f"the shift's old notices are off ({closed} banner{'' if closed == 1 else 's'} closed)")
PY
exit 0
