#!/usr/bin/env bash
# What GitHub's machines bring and ours don't, for the checks without a container of their own: brings.sh [package ...]
# Ordinary runners there have the first five already. An empty machine has Debian with Node, git, curl and Python 3 alone.
set -euo pipefail
missing=()
for one in sudo jq zstd python3-venv "$@"; do
  [ "$(dpkg-query -W -f '${Status}' "$one" 2>/dev/null || true)" = "install ok installed" ] || missing+=("$one")
done
if [ ${#missing[@]} -gt 0 ]; then
  apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends "${missing[@]}" >/dev/null
fi
# As on GitHub's machines: Debian's own is older and finds fault with what this one lets pass.
if ! command -v shellcheck >/dev/null; then
  echo "this machine's image has no shellcheck"
  at=$(mktemp -d)
  "$(dirname "$0")/../../tools/ci/fetch-pinned.sh" https://github.com/koalaman/shellcheck/releases/download/v0.11.0/shellcheck-v0.11.0.linux.x86_64.tar.gz \
    b7af85e41cc99489dcc21d66c6d5f3685138f06d34651e6d34b42ec6d54fe6f6 "$at/shellcheck.tar.gz"
  tar -xzf "$at/shellcheck.tar.gz" -C /usr/local/bin --strip-components=1 shellcheck-v0.11.0/shellcheck
  rm -r "$at"
fi
echo "brought: ${missing[*]:-nothing}"
