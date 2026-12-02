#!/usr/bin/env bash
# Records core/crates/bromigos-core/tests/yazi_loader.toml again: yazi's verdict on each
# case in it, and on every world as theme/templates/yazi.toml.tpl renders it. Needs a
# built bromigos (cargo build -p bromigos, in core/) and a network for the first build of
# yazi-config. Run it from anywhere; it rewrites the file in place.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
rec="$repo/core/crates/bromigos-core/tests/yazi_loader.toml"
home=$(mktemp -d)
trap 'rm -rf "$home"' EXIT
flavors=()
for dir in "$repo"/themes/*/; do
    [ -f "$dir/colors.toml" ] || continue
    world=$(basename "$dir")
    env -i HOME="$home" XDG_RUNTIME_DIR="$home/run" BROMIGOS_SHARE_DIR="$repo" \
        BROMIGOS_LIB_BIN="$home/lib" PATH="$home/bin" \
        "$repo/core/target/debug/bromigos" theme set "$world" --no-reload >/dev/null
    cp "$home/.local/state/bromigos/theme/current/yazi.toml" "$home/$world.toml"
    flavors+=("$world=$home/$world.toml")
done
cargo run --quiet --release --manifest-path "$here/Cargo.toml" -- "$rec" "${flavors[@]}" >"$home/out"
mv "$home/out" "$rec"
