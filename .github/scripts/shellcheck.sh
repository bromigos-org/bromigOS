#!/usr/bin/env bash
# One pinned ShellCheck on every runner (BROMI-1596): the release binary from the project's own
# GitHub release, checked against its sha256, never a Docker Hub image. On 2026-12-16 GitHub's
# runners began answering every Docker Hub pull "incorrect username or password", and
# `docker run koalaman/shellcheck` failed before it checked a line (image-pulls.yml).
#
#   .github/scripts/shellcheck.sh FILE...
set -euo pipefail
version=v0.12.0
sha256=28827970d4166f58329182a0593f506ea54b40e34f18414ff43392baff9dc754
dir="${RUNNER_TEMP:-${TMPDIR:-/tmp}}/shellcheck-$version"
if [[ ! -x $dir/shellcheck ]]; then
  mkdir -p "$dir"
  curl -fsSL --retry 3 -o "$dir/shellcheck.tar.xz" \
    "https://github.com/koalaman/shellcheck/releases/download/$version/shellcheck-$version.linux.x86_64.tar.xz"
  echo "$sha256  $dir/shellcheck.tar.xz" | sha256sum -c --quiet -
  tar -xJf "$dir/shellcheck.tar.xz" -C "$dir" --strip-components=1 "shellcheck-$version/shellcheck"
fi
"$dir/shellcheck" --version | sed -n 2p
exec "$dir/shellcheck" "$@"
