#!/usr/bin/env bash
# One version tag, made and published (tools/release/cut.sh and promote.sh, never in a dry run):
#
#   tools/release/tag.sh CHECKOUT OWNER/NAME TAG COMMIT MESSAGE
#
# On GitHub the job's own token pushes it. On our own git server no job may push a `v*` tag,
# because each one publishes packages. With RELEASE_TAG_BROKER set the tag is asked for
# instead, with this job's identity token (ask_tag.py; docs/release.md, "Tags on our own git
# server"). A refusal ends the release: it is never followed by a push.
set -euo pipefail
dir=$1 repo=$2 tag=$3 commit=$4 message=$5
if [[ -n ${RELEASE_TAG_BROKER:-} ]]; then
  exec python3 "$(dirname "${BASH_SOURCE[0]}")/ask_tag.py" "$repo" "$tag" "$commit"
fi
git -C "$dir" tag -a "$tag" -m "$message" "$commit"
git -C "$dir" push -q origin "refs/tags/$tag"
