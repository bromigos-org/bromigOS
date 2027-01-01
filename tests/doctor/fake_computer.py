"""A stand-in computer for `bromigos doctor`'s tests: the alerts' one (tests/alerts/fake.py), with what the
doctor asks besides: the session's services, pactl, getent, nmcli, pacman-conf and tailscale. Nothing here
reads or changes the real machine."""
import importlib.util
import json
import shutil
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("alerts_fake", REPO / "tests/alerts/fake.py")
fake = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fake)
NOW, FakeMachine = fake.NOW, fake.FakeMachine

ROUTE = ("Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\tWindow\tIRTT\n"
         "eth0\t00000000\t010200C0\t0003\t0\t0\t100\t00000000\t0\t0\t0\n"
         "eth0\t000200C0\t00000000\t0001\t0\t0\t100\t00FFFFFF\t0\t0\t0\n")

# Each answers the calls the doctor and the alerts make, and no other: anything else is written to `unexpected` and ends
# with 64, and Computer.close() fails the test. Where the answers come from: systemctl(1) (`show` prints only what
# `--property=` asked for, an empty value for what isn't set; a unit that isn't there says LoadState=not-found and ends with
# 0; `status` of one ends with 4, and of one that doesn't run with 3; `restart` of one fails with 5, and the others named beside it are started all the
# same), pactl(1) `list short sinks` (tab-separated, the name second), getent(1) (2: not found), nmcli(1) `-t -f FIELD
# general`, pacman-conf(8) (one value a line, nothing when it isn't set), and tailscale's `status --json` and `debug prefs`.
REFUSE = '{ echo "$(basename "$0") $*" >> "$FAKE/unexpected"; echo "stand-in: not a call it knows: $*" >&2; exit 64; }\n'
ASKS = {
    "systemctl": r'''
echo "systemctl $*" >> "$FAKE/log"
all="$*"; u=""; [ "$1" = "--user" ] && { u=".user"; shift; }
[ -n "$u" ] && [ -f "$FAKE/no-session" ] && { echo "Failed to connect to user scope bus" >&2; exit 1; }
verb="$1"; shift
case "$verb" in
  list-units)
    case "$*" in
      "--state=failed --plain --no-legend --no-pager") cat "$FAKE/failed$u" ;;
      "--all --plain --no-legend --no-pager --type=service restic* bromigos-backup* bromigos-lab-backup*") ;;   # no backup is set up here
      *) refuse "$all" ;;
    esac ;;
  show)
    unit="$1"; shift
    [ "$1 $2" = "--no-pager --timestamp=unix" ] && [ $# -gt 2 ] || refuse "$all"
    shift 2
    for ask; do
      case "$ask" in --property=*) ;; *) refuse "$all" ;; esac
      case "${ask#--property=}" in
        LoadState|ActiveState|SubState|Result|Description|Transient|UnitFileState|ExecMainStatus|ExecMainExitTimestamp|\
        ActiveEnterTimestamp|InactiveEnterTimestamp|LastTriggerUSec) ;;
        *) refuse "$all" ;;
      esac
    done
    for ask; do
      name="${ask#--property=}"
      if [ -f "$FAKE/show/$unit" ]; then grep "^$name=" "$FAKE/show/$unit" || echo "$name="
      else case "$name" in LoadState) echo LoadState=not-found ;; ActiveState) echo ActiveState=inactive ;; *) echo "$name=" ;; esac; fi
    done ;;
  status) case "$*" in "$1 --no-pager -n 0 --lines=0") ;; *) refuse "$all" ;; esac
    grep -q '^LoadState=loaded' "$FAKE/show/$1" 2>/dev/null || grep -q "^$1 " "$FAKE/failed$u" || { echo "Unit $1 could not be found." >&2; exit 4; }
    echo "x $1"; grep -q '^ActiveState=active' "$FAKE/show/$1" 2>/dev/null || exit 3 ;;
  is-active)
    [ "$*" = systemd-resolved.service ] || refuse "$all"
    grep -q '^ActiveState=active' "$FAKE/show/$1" 2>/dev/null && { echo active; exit 0; }; echo inactive; exit 3 ;;
  restart)
    [ -f "$FAKE/restart-fails" ] && { echo "Job for $1 failed." >&2; exit 1; }
    code=0
    for unit; do
      grep -q '^LoadState=loaded' "$FAKE/show/$unit" 2>/dev/null || { echo "Failed to restart $unit: Unit $unit not found." >&2; code=5; continue; }
      [ -f "$FAKE/restart-does-nothing" ] && continue
      [ -f "$FAKE/stays-down/$unit" ] && continue
      left="$(grep -v "^$unit " "$FAKE/failed$u")"; printf '%s' "${left:+$left
}" > "$FAKE/failed$u"
      printf 'LoadState=loaded\nActiveState=active\n' > "$FAKE/show/$unit"
    done
    [ -f "$FAKE/sinks-after" ] && cat "$FAKE/sinks-after" > "$FAKE/sinks"
    exit $code ;;
  *) refuse "$all" ;;
esac
exit 0
''',
    "pactl": '[ "$*" = "list short sinks" ] || refuse "$@"\ncat "$FAKE/sinks"\n',
    "getent": '[ "$1" = ahosts ] && [ $# = 2 ] || refuse "$@"\necho "getent $*" >> "$FAKE/log"\n'
              'grep -q "^$2$" "$FAKE/names" || exit 2\necho "192.0.2.7 STREAM $2"\n',
    "nmcli": 'case "$*" in\n  "-t -f CONNECTIVITY general") cat "$FAKE/connectivity" ;;\n  "-t -f STATE general") cat "$FAKE/nm-state" ;;\n'
             '  *) refuse "$@" ;;\nesac\n',
    "pacman-conf": 'case "$*" in IgnorePkg|IgnoreGroup) ;; *) refuse "$@" ;; esac\ncat "$FAKE/conf-$1" 2>/dev/null\nexit 0\n',
    "tailscale": 'case "$*" in "status --json"|"status --json --peers=false") ;;\n'
                 '  "debug prefs") cat "$FAKE/tailscale-prefs.json" 2>/dev/null; exit $? ;;\n  *) refuse "$@" ;; esac\n'
                 '[ -f "$FAKE/tailscale.json" ] || exit 1\ncat "$FAKE/tailscale.json"\n',
}


class Computer(FakeMachine):
    """A healthy desktop. Each test breaks one thing."""

    def __init__(self, role="desktop"):
        super().__init__(role)
        for name, text in ASKS.items():
            (self.bin / name).write_text("#!/bin/sh\nrefuse() " + REFUSE + text)
            (self.bin / name).chmod(0o755)
        (self.tools / "grep").symlink_to(shutil.which("grep"))
        for unit in ("pipewire.service", "pipewire.socket", "pipewire-pulse.service", "pipewire-pulse.socket",
                     "wireplumber.service", "xdg-desktop-portal.service"):
            self.unit(unit)
        self.write("sinks", "47\talsa_output.pci-0000_00_1f.3.analog-stereo\tPipeWire\ts32le 2ch 48000Hz\tSUSPENDED\n")
        self.write("names", "pkgs.bromigos.org\narchlinux.org\n")
        self.write("nm-state", "connected\n")
        self.write("connectivity", "full\n")
        self.rootfile("/proc/net/route", ROUTE)
        self.rootfile("/etc/resolv.conf", "nameserver 192.0.2.1\n")
        self.rootfile("/etc/pacman.conf", "[options]\n")
        self.rootfile("/var/log/pacman.log", "[2026-10-29T10:00:00+0000] [ALPM] transaction started\n[2026-10-29T10:01:00+0000] [ALPM] transaction completed\n")
        self.rootfile("/proc/asound/cards", " 0 [PCH            ]: HDA-Intel - HDA Intel PCH\n")
        self.card("0000:01:00.0", "0x10de")
        self.rootfile("/proc/1/comm", "systemd\n")
        (self.root / "usr/share/bromigos/migrations").mkdir(parents=True)
        self.sign_ins({"bromigos": {"default": self.signed_in()}})
        self.run("system")                                 # the alerts' system pass, as its timer runs it
        (self.fake / "log").unlink(missing_ok=True)

    def close(self):
        unexpected = self.fake / "unexpected"
        said = unexpected.read_text() if unexpected.exists() else ""
        super().close()
        if said:
            raise AssertionError(f"calls no stand-in knows:\n{said}")

    def unit(self, name, state="active", load="loaded", **more):
        self.write(f"show/{name}", f"LoadState={load}\nActiveState={state}\n" + "".join(f"{k}={v}\n" for k, v in more.items()))

    def card(self, slot, vendor, driver="nvidia"):
        self.rootfile(f"/sys/bus/pci/devices/{slot}/class", "0x030000\n")
        self.rootfile(f"/sys/bus/pci/devices/{slot}/vendor", vendor + "\n")
        link = self.root / f"sys/bus/pci/devices/{slot}/driver"
        link.unlink(missing_ok=True)
        if driver:
            (self.root / f"sys/bus/pci/drivers/{driver}").mkdir(parents=True, exist_ok=True)
            link.symlink_to(f"../../../../bus/pci/drivers/{driver}")

    def signed_in(self, title="Bromigos", ago_h=1, **more):
        """A line of the note, as bromigos_account writes it."""
        return {"state": "signed-in", "at": self.now / 1000 - ago_h * 3600, "until": None, "title": title, **more}

    def sign_ins(self, notes):
        p = self.home / ".local/state/bromigos/sign-ins.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(notes))

    def log(self):
        p = self.fake / "log"
        return p.read_text().splitlines() if p.exists() else []

    def files(self):
        """Every file of the stand-in computer and the person's folder, with what it holds."""
        return {str(p): p.read_bytes() for top in (self.root, self.home) for p in top.rglob("*") if p.is_file()}
