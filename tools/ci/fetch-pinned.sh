#!/usr/bin/env bash
# A pinned file for a build or a test step: fetched with retries and backoff, checked
# against its SHA-256, and kept by that checksum where a cache folder is given, so a
# pinned source is downloaded once and a passing build never depends on one try at a
# remote server (2026-11-30: two runs failed on one download of the Geist release).
#
#   tools/ci/fetch-pinned.sh URL SHA256 OUT
#
# PINNED_CACHE (optional): a folder of files named by their SHA-256 (a CI cache
# restores it). A file found there is checked again before it is used; a wrong one
# is fetched afresh. The download is never used unless its checksum matches.
#
# LAB_STORE_URL (optional): the image store beside our own git server, set on its machines. It
# finds a file by that same checksum, so a check there needs nothing from the file's own
# server. What the store hasn't got comes from URL, and the last line says so.
set -euo pipefail
url=${1:?usage: fetch-pinned.sh URL SHA256 OUT} sum=${2:?sha256} out=${3:?out}
[[ $sum =~ ^[0-9a-f]{64}$ ]] || { echo "fetch-pinned: '$sum' is not a SHA-256" >&2; exit 2; }
cache=${PINNED_CACHE:-}
if [[ -n $cache && -f $cache/$sum ]] && echo "$sum  $cache/$sum" | sha256sum -c --quiet - 2>/dev/null; then
  cp "$cache/$sum" "$out"
  echo "fetch-pinned: $(basename "$out") from the cache"
  exit 0
fi
from=$url
if [[ -n ${LAB_STORE_URL:-} ]]; then
  if curl -fsSL --retry 2 --connect-timeout 10 --max-time 300 -o "$out.part" "${LAB_STORE_URL%/}/v2/engine/files/blobs/sha256:$sum" \
      && echo "$sum  $out.part" | sha256sum -c --quiet - 2>/dev/null; then
    from="the lab's store"
  else
    rm -f "$out.part"
    echo "fetch-pinned: the lab's store hasn't got $(basename "$url"): it comes from $url"
  fi
fi
# --retry-all-errors: any failure (a refused connection, a reset, any HTTP error,
# even a status no standard names) is tried again, six times, backing off.
[[ $from != "$url" ]] || curl -fsSL --retry 6 --retry-all-errors --retry-delay 5 --connect-timeout 30 --max-time 600 \
  -o "$out.part" "$url"
if ! echo "$sum  $out.part" | sha256sum -c --quiet -; then
  rm -f "$out.part"
  echo "fetch-pinned: $url is not the pinned file ($sum)" >&2
  exit 1
fi
mv "$out.part" "$out"
if [[ -n $cache ]]; then mkdir -p "$cache" && cp "$out" "$cache/$sum"; fi
echo "fetch-pinned: $(basename "$out") downloaded and checked, from $from"
