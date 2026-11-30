#!/usr/bin/env bash
# Run one package's check() from its PKGBUILD, as makepkg would after build(), without
# building it: package-checks.yml runs this on pull requests, so a check the package build
# runs fails on the PR that breaks it, not on main's packages run (v0.1.7-rc1's widgets
# check() broke there on a change to lib/ it never saw).
#
#   packaging/check.sh bromigos-widgets
#
# Only for a package whose check() needs nothing build() makes (package-checks.yml lists
# them). Runs as the calling user: makepkg never runs as root, and some tests rely on that.
set -euo pipefail
pkg=${1:?usage: packaging/check.sh <package>}
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
dir="$root/packaging/$pkg"
[[ -f $dir/PKGBUILD ]] || { echo "check.sh: no packaging/$pkg/PKGBUILD" >&2; exit 2; }
srcdir=$(mktemp -d)
trap 'rm -rf "$srcdir"' EXIT
cd "$dir"
(
  set +u
  startdir=$dir pkgdir=$srcdir/pkg
  # shellcheck disable=SC1091
  source ./PKGBUILD
  declare -F check >/dev/null || { echo "check.sh: $pkg has no check()" >&2; exit 2; }
  set -e
  echo "check.sh: $pkg: check()"
  check
)
echo "check.sh: $pkg: check() passed"
