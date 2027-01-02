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

ASKS = {
    "systemctl": r'''#!/bin/sh
echo "systemctl $*" >> "$FAKE/log"
u=""; [ "$1" = "--user" ] && { u=".user"; shift; }
[ -n "$u" ] && [ -f "$FAKE/no-session" ] && { echo "Failed to connect to user scope bus" >&2; exit 1; }
case "$1" in
  list-units) case "$*" in *--state=failed*) cat "$FAKE/failed$u" ;; esac ;;
  show) cat "$FAKE/show/$2" 2>/dev/null ;;
  restart)
    [ -f "$FAKE/restart-fails" ] && { echo "Job failed." >&2; exit 1; }
    [ -f "$FAKE/restart-does-nothing" ] && exit 0
    shift; : > "$FAKE/failed$u"
    for unit; do printf 'LoadState=loaded\nActiveState=active\n' > "$FAKE/show/$unit"; done ;;
esac
exit 0
''',
    "pactl": '#!/bin/sh\ncat "$FAKE/sinks"\n',
    "getent": '#!/bin/sh\necho "getent $*" >> "$FAKE/log"\ngrep -q "^$2$" "$FAKE/names" || exit 2\necho "192.0.2.7 STREAM $2"\n',
    "nmcli": '#!/bin/sh\ncase "$*" in *CONNECTIVITY*) cat "$FAKE/connectivity" ;; *STATE*) cat "$FAKE/nm-state" ;; esac\n',
    "pacman-conf": '#!/bin/sh\ncat "$FAKE/conf-$1" 2>/dev/null\nexit 0\n',
    "tailscale": '#!/bin/sh\n[ -f "$FAKE/tailscale.json" ] || exit 1\ncat "$FAKE/tailscale.json"\n',
}


class Computer(FakeMachine):
    """A healthy desktop. Each test breaks one thing."""

    def __init__(self, role="desktop"):
        super().__init__(role)
        for name, text in ASKS.items():
            (self.bin / name).write_text(text)
            (self.bin / name).chmod(0o755)
        (self.tools / "grep").symlink_to(shutil.which("grep"))
        for unit in ("pipewire.service", "pipewire.socket", "wireplumber.service"):
            self.unit(unit)
        self.write("sinks", "47\talsa_output.pci-0000_00_1f.3.analog-stereo\tPipeWire\ts32le 2ch 48000Hz\tSUSPENDED\n")
        self.write("names", "pkgs.bromigos.org\narchlinux.org\n")
        self.write("nm-state", "connected\n")
        self.write("connectivity", "full\n")
        self.rootfile("/proc/net/route", ROUTE)
        self.rootfile("/etc/resolv.conf", "nameserver 192.0.2.1\n")
        self.rootfile("/etc/pacman.conf", "[options]\n")
        self.rootfile("/proc/asound/cards", " 0 [PCH            ]: HDA-Intel - HDA Intel PCH\n")
        self.card("0000:01:00.0", "0x10de")
        self.sign_ins({"bromigos": {"default": {"state": "signed-in", "at": None, "title": "Bromigos"}}})
        self.run("system")                                 # the alerts' system pass, as its timer runs it
        (self.fake / "log").unlink(missing_ok=True)

    def unit(self, name, state="active", load="loaded", **more):
        self.write(f"show/{name}", f"LoadState={load}\nActiveState={state}\n" + "".join(f"{k}={v}\n" for k, v in more.items()))

    def card(self, slot, vendor, driver="nvidia"):
        self.rootfile(f"/sys/bus/pci/devices/{slot}/class", "0x030000\n")
        self.rootfile(f"/sys/bus/pci/devices/{slot}/vendor", vendor + "\n")
        link = self.root / f"sys/bus/pci/devices/{slot}/driver"
        link.unlink(missing_ok=True)
        if driver:
            link.symlink_to(f"../../../../bus/pci/drivers/{driver}")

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
