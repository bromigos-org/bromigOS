#!/usr/bin/env bash
# Den TV in the den, as a short clip: the live layer drawn offscreen (EGL) with sample readings
# (OFF_DEMO=1, live/live/demo.py), the TV playing one of STATIC's bumps (mascot/bumps/static/).
#
#   tools/media/den-tv-clip.sh OUTDIR [BUMP] [SECONDS]
#
# Writes OUTDIR/den-tv.mp4 (2560x1440, 30 fps, silent). A throwaway home and config: no lab, no
# fills, no VECTOR, no sound, and nothing read from the machine drawing it. Needs a GPU with EGL
# and libmpv.
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
out=${1:?OUTDIR}; bump=${2:-late-night}; secs=${3:-8}
mkdir -p "$out"; out=$(cd "$out" && pwd)
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/home"
cat > "$tmp/live.toml" <<EOF
[cluster]
url = ""
token_file = ""
[fills]
url = ""
console = ""
endpoint = ""
[sounds]
enabled = false
[world]
ambient_sounds = false
dir = ""
[codec]
tts_url = ""
EOF
unset DISPLAY WAYLAND_DISPLAY HYPRLAND_INSTANCE_SIGNATURE
HOME=$tmp/home XDG_CONFIG_HOME=$tmp/home/.config XDG_CACHE_HOME=$tmp/home/.cache XDG_STATE_HOME=$tmp/home/.state \
  BROMIGOS_LIVE_CONFIG=$tmp/live.toml BROMIGOS_VECTOR=$tmp/none OFF_DEMO=1 \
  OFF_TV="$root/mascot/bumps/static/clips/$bump.mp4" OFF_TV_HINT=0 PYOPENGL_PLATFORM=egl EGL_PLATFORM=surfaceless \
  python3 "$root/live/tools/offscreen.py" bg "$out/den-tv.mp4" "$secs" 30
