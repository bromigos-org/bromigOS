#!/usr/bin/env bash
# Three installer screens for a before-and-after review, drawn offscreen as render-gui.sh draws
# them (the fake back end on the recorded disks, a headless weston of its own): the desktop's
# Welcome, the desktop's Install step half way, and bromigOS Server's Welcome. With --rev, the
# installer is taken from that revision (git archive into a temporary folder) and drawn by
# this checkout's render_review.py, so both sides show the same screens. docs/iso.md, "Installing from it".
#
#   iso/test/installer/render-review.sh OUTDIR [--rev REV] [--size 1280x800] [--welcome-only]
#   --welcome-only draws just Desktop and Server Welcome with the medium's Settings sheet.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
top=$(cd "$here/../../.." && pwd)
out=${1:?OUTDIR}; shift
rev="" size=1280x800
selection=()
names=(desktop-welcome desktop-progress server-welcome)
while (($#)); do
    case $1 in
        --rev) rev=$2; shift 2 ;;
        --size) size=$2; shift 2 ;;
        --welcome-only) selection=(--welcome-only); names=(desktop-welcome server-welcome); shift ;;
        *) echo "?? $1" >&2; exit 2 ;;
    esac
done
mkdir -p "$out"; out=$(cd "$out" && pwd)
rt=$(mktemp -d /tmp/brr.XXXX); chmod 700 "$rt"
trap 'kill ${wpid:-} 2>/dev/null || true; rm -rf "$rt"' EXIT
src=$top
if [[ -n $rev ]]; then
    src=$rt/src; mkdir -p "$src"
    git -C "$top" archive "$rev" iso/profile/airootfs/usr/local lib desktop/lib desktop/settings desktop/art themes/wick/emblem homelab/lib | tar -x -C "$src"
fi
lib=$src/iso/profile/airootfs/usr/local/lib/bromigos-iso
# the medium's offline repository as both editions find it (a stand-in: the names only)
store=$rt/store; mkdir -p "$store/bromigos/x86_64"
for p in bromigos-1-1-x86_64 bromigos-desktop-1-1-x86_64 bromigos-core-1-1-x86_64 bromigos-lab-1-1-any; do
    : > "$store/bromigos/x86_64/$p.pkg.tar.zst"
done
# a bare weston gives GTK no font DPI, which squeezes the page (docs/iso.md): 96 dpi
mkdir -p "$rt/config/gtk-4.0"; printf '[Settings]\ngtk-xft-dpi=98304\n' >"$rt/config/gtk-4.0/settings.ini"
XDG_RUNTIME_DIR=$rt weston --backend=headless --renderer=pixman --shell=kiosk --width="${size%x*}" --height="${size#*x}" \
    --socket=wl-render --no-config --idle-time=0 >"$rt/weston.log" 2>&1 &
wpid=$!
for _ in $(seq 50); do [[ -S $rt/wl-render ]] && break; sleep 0.1; done
[[ -S $rt/wl-render ]] || { echo "render-review: weston didn't start" >&2; cat "$rt/weston.log" >&2; exit 1; }
env -u DISPLAY -u DBUS_SESSION_BUS_ADDRESS XDG_RUNTIME_DIR="$rt" XDG_CONFIG_HOME="$rt/config" WAYLAND_DISPLAY=wl-render \
    GDK_BACKEND=wayland GSK_RENDERER=cairo BROMIGOS_INSTALLER_PROBE="$here/fixtures/probe-windows-uefi.json" \
    BROMIGOS_EDITION_DIRS="$lib/../../share/bromigos-iso/editions" BROMIGOS_REDUCED_MOTION=1 BROMIGOS_ISO_REPO_DIR="$store" \
    BROMIGOS_NO_USB=1 BROMIGOS_HOMELAB_LIB="$src/homelab/lib" BROMIGOS_REVIEW_SRC="$src" PYTHONPATH="$lib:$src/lib:$src/desktop/lib" \
    timeout 300 python3 "$here/render_review.py" "$rt/drawn" --size "$size" "${selection[@]}"
# drawn into a fresh folder, so a picture left in OUTDIR by an earlier run can't pass for this one's
for n in "${names[@]}"; do
    [[ -s $rt/drawn/$n.png ]] || { echo "render-review: $n.png wasn't drawn" >&2; exit 1; }
done
for n in "${names[@]}"; do cp "$rt/drawn/$n.png" "$out/$n.png"; done
