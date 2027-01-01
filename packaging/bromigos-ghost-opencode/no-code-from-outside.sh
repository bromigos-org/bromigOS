#!/usr/bin/env bash
# no-code-from-outside.sh OPENCODE: does this OpenCode run code it is handed by a setting, before its own?
#
# BRODEC trusts a process that started root's OpenCode (the PKGBUILD's mark). It can't see that process's
# environment, so BUN_OPTIONS, NODE_OPTIONS or a bunfig.toml in the folder would be a way to put code into ghost
# that BRODEC doesn't notice. OpenCode 2.4.5 reads none of them. The build stops here with the first one that does:
# then ghost has to take that setting out of the environment (its packages/keys/src/mark.js) before this package moves.
set -euo pipefail
opencode=$(realpath "$1")
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
cd "$work"
echo 'require("node:fs").writeFileSync(process.env.CAME_IN, "")' > in.js
echo 0 > nothing.js
export CAME_IN="$work/came-in"
came_in() { local r=1; [[ -e $CAME_IN ]] && r=0; rm -f "$CAME_IN"; return $r; }

# The test itself works: Bun, which is inside this program, does load such a file.
BUN_BE_BUN=1 BUN_OPTIONS="--preload $work/in.js" "$opencode" nothing.js >/dev/null
came_in || { echo "this check can't tell any more: Bun didn't load the file it was given" >&2; exit 1; }

found=0
try() {
  local what=$1; shift
  env "$@" "$opencode" --version >/dev/null 2>&1 || true
  env "$@" timeout 10 "$opencode" serve --port 0 >/dev/null 2>&1 </dev/null || true
  if came_in; then echo "OpenCode now runs code from $what" >&2; found=1; fi
}
try "BUN_OPTIONS" "BUN_OPTIONS=--preload $work/in.js"
try "NODE_OPTIONS (--require)" "NODE_OPTIONS=--require $work/in.js"
try "NODE_OPTIONS (--import)" "NODE_OPTIONS=--import $work/in.js"
echo "preload = [\"$work/in.js\"]" > bunfig.toml
try "a bunfig.toml in its folder" "LANG=C.UTF-8"
exit $found
