#!/usr/bin/env bash
# Is the image's bromigos-core this checkout's? Exit 0 when it is, 1 (with why) when it isn't.
#
#   packaging/containers/bromigos-mcp/same-commit.sh VERSION
#
# VERSION is the image's bromigos-core version without its release, such as 0.1.8.r454.g8a202c94: its
# g<hash> is the last commit that changed the package's own paths (packaging/bromigos-core/PKGBUILD,
# pkgver()). This checkout's last such commit has to be that one, or test.sh from here would hold one
# commit's server to another commit's test. On 2026-12-18 at 02:50 UTC the publish run tested the
# release before bromigOS#646 with #646's test.sh, and failed on wording #646 had changed.
set -euo pipefail
version=${1:?usage: same-commit.sh VERSION}
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../../.." && pwd)
got=${version##*.g}
if ! [[ $got =~ ^[0-9a-f]{7,40}$ ]]; then
  echo "same-commit: \"$version\" names no commit (expected a version ending in .g<hash>)" >&2
  exit 1
fi
mapfile -t paths < <(cd "$repo/packaging/bromigos-core" && startdir=$PWD bash -c 'source ./PKGBUILD >/dev/null 2>&1; printf "%s\n" "${_paths[@]}"')
if [ ${#paths[@]} -eq 0 ] || [ -z "${paths[0]}" ]; then
  echo "same-commit: packaging/bromigos-core/PKGBUILD names no _paths" >&2
  exit 1
fi
want=$(git -C "$repo" log -1 --format=%H -- "${paths[@]}")
if [ "${want:0:${#got}}" != "$got" ]; then
  echo "same-commit: the image holds bromigos-core $version, built from $got; this checkout's package is ${want:0:8}." \
       "The test here would hold one commit's server to another commit's test. The run that publishing that package starts tests and publishes it." >&2
  exit 1
fi
echo "same-commit: the image holds this checkout's bromigos-core (${want:0:8})"
