#!/usr/bin/env bash
# Run one command against a private headless weston, so a GTK or Wayland app draws where
# nobody sees it: no window on the desktop you're on, no screenshot of your screen.
#
#   tools/media/weston-run.sh [--size WxH] -- COMMAND [ARGS…]
#
# weston (headless backend, pixman, kiosk shell) gets a runtime directory and a home of its
# own; DISPLAY, WAYLAND_DISPLAY and HYPRLAND_INSTANCE_SIGNATURE are removed first, so the
# command can't reach a running desktop. GTK draws with cairo, without D-Bus or AT-SPI.
set -euo pipefail
size=1400x900
while (($#)); do
  case $1 in
    --size) size=$2; shift 2 ;;
    --) shift; break ;;
    *) break ;;
  esac
done
(($#)) || { echo "weston-run: no command" >&2; exit 2; }
unset DISPLAY WAYLAND_DISPLAY HYPRLAND_INSTANCE_SIGNATURE
tmp=$(mktemp -d)
mkdir -m 700 "$tmp/run"
trap 'kill "${wpid:-}" 2>/dev/null; wait "${wpid:-}" 2>/dev/null; rm -rf "$tmp"' EXIT
XDG_RUNTIME_DIR=$tmp/run HOME=$tmp weston --backend=headless --renderer=pixman --shell=kiosk \
  --width="${size%x*}" --height="${size#*x}" --socket=media --idle-time=0 >/dev/null 2>&1 &
wpid=$!
for _ in $(seq 100); do [[ -S $tmp/run/media ]] && break; sleep 0.05; done
[[ -S $tmp/run/media ]] || { echo "weston-run: weston did not start" >&2; exit 1; }
XDG_RUNTIME_DIR=$tmp/run WAYLAND_DISPLAY=media GDK_BACKEND=wayland GSK_RENDERER=cairo NO_AT_BRIDGE=1 \
  DBUS_SESSION_BUS_ADDRESS=disabled: XDG_STATE_HOME=$tmp XDG_CONFIG_HOME=$tmp "$@"
