#!/usr/bin/env bash
# Render the Mermaid diagrams in this folder to SVG, with the pinned Mermaid CLI and the
# DRIFTGLASS theme (mermaid.config.json). Headless Chrome: no window opens.
#
#   docs/diagrams/render.sh                 every NAME.mmd here, to NAME.svg beside it
#   docs/diagrams/render.sh OUTDIR          the same, into OUTDIR (CI: a syntax check)
#   docs/diagrams/render.sh OUTDIR A.mmd    only these
#
# Needs Node (npx). Without PUPPETEER_EXECUTABLE_PATH (an installed Chrome to use), it first
# makes sure the CLI's own headless Chrome is in Puppeteer's cache: a shared npm cache can
# hold the CLI without it. A diagram that does not parse fails the run.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
out=${1:-$here}
(($# > 0)) && shift
version=12.2.0
mkdir -p "$out"
if [[ -z ${PUPPETEER_EXECUTABLE_PATH:-} ]]; then
  npx -y -p "@mermaid-js/mermaid-cli@$version" puppeteer browsers install chrome-headless-shell >/dev/null
fi
files=("$@")
((${#files[@]})) || files=("$here"/*.mmd)
for f in "${files[@]}"; do
  name=$(basename "${f%.mmd}")
  echo "diagram: $name"
  npx -y "@mermaid-js/mermaid-cli@$version" -q \
    -c "$here/mermaid.config.json" -p "$here/puppeteer.json" \
    -b '#0b100d' --no-font-embed \
    -i "$f" -o "$out/$name.svg"
done
