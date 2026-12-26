#!/usr/bin/env bash
# versions-up.sh DB NAME VERSION [NAME VERSION...]: may each package go into the channel whose
# pacman database is DB? packaging/ci/publish.sh asks, under the lease, before repo-add.
#
# A package is refused (exit 1, a line on stderr for each) when its VERSION (pkgver-pkgrel, as
# in .PKGINFO) is:
#   - the same commit as the database's entry under a hash of another length:
#     0.1.7.r33.g4d98cd9b-1 beside 0.1.7.r33.g4d98cd9-1. pacman sorts the shorter one higher,
#     so whoever has one of the two never takes the other (bromigOS#842; packaging/README.md,
#     Versions). Either way round: every pkgver() cuts the hash to 8.
#   - older than the database's entry by pacman's own vercmp. pacman would never update an
#     installed copy to it: versions only go up.
# The same version, a newer one and a package the database doesn't have yet pass (exit 0).
# DB may be missing (a channel's first publish): everything passes. Exit 2: wrong arguments, or
# no vercmp when a version must be compared (never read as a refusal or a pass).
set -euo pipefail

if (( $# < 3 || $# % 2 == 0 )); then
  echo "usage: versions-up.sh DB NAME VERSION [NAME VERSION...]" >&2
  exit 2
fi
db=$1
shift
[[ -f $db ]] || exit 0

# name<TAB>version for every entry of the database (repo-add's <name>-<version>/desc files)
entries=$(tar -xzOf "$db" --wildcards '*/desc' \
  | awk '/^%NAME%$/ { getline; n = $0 } /^%VERSION%$/ { getline; print n "\t" $0 }')

# same_commit_other_width NEW HAVE: both end in .r<count>.g<hash>-<pkgrel> with the same text
# before the hash and hashes of different lengths, one the start of the other.
same_commit_other_width() {
  local re='^(.*\.r[0-9]+\.g)([0-9a-f]+)-([^-]+)$' a b
  [[ $1 =~ $re ]] || return 1
  local head=${BASH_REMATCH[1]} new=${BASH_REMATCH[2]}
  [[ $2 =~ $re ]] || return 1
  [[ ${BASH_REMATCH[1]} == "$head" ]] || return 1
  a=$new b=${BASH_REMATCH[2]}
  (( ${#a} != ${#b} )) || return 1
  [[ $a == "$b"* || $b == "$a"* ]]
}

refused=0
while (( $# )); do
  name=$1 ver=$2
  shift 2
  have=$(awk -F'\t' -v n="$name" '$1 == n { print $2; exit }' <<<"$entries")
  [[ -n $have ]] || continue
  if same_commit_other_width "$ver" "$have"; then
    echo "versions-up: $name $ver is the same commit as the channel's $have under a hash of another length: refused (pacman would treat one as a downgrade; every pkgver() cuts the hash to 8, packaging/README.md, Versions)" >&2
    refused=1
  elif ! command -v vercmp >/dev/null; then
    echo "versions-up: no vercmp (pacman) to compare $name $ver with the channel's $have" >&2
    exit 2
  elif (( $(vercmp "$ver" "$have") < 0 )); then
    echo "versions-up: $name $ver is older than the channel's $have: refused (versions only go up)" >&2
    refused=1
  fi
done
exit "$refused"
