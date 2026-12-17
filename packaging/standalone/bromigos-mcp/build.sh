#!/usr/bin/env bash
# The standalone bromigos-mcp for the computer this runs on (README.md):
#
#   packaging/standalone/bromigos-mcp/build.sh OUT
#
# makes OUT/bromigos-mcp-<version>-<macos|linux>-<arch>.tar.gz, and OUT/install.sh with that version and the
# archive's sha256 in it. Needs uv; the Python and every package come at the versions and hashes locked here.
set -euo pipefail
out=${1:?usage: build.sh OUT}
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd); repo=$(cd "$here/../../.." && pwd)
mkdir -p "$out"; out=$(cd "$out" && pwd)
version=$(cat "$here/VERSION")
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "build.sh: VERSION is $version, not N.N.N" >&2; exit 2; }
case $(uname -s) in Darwin) os=macos ;; Linux) os=linux ;; *) echo "build.sh: macOS or Linux" >&2; exit 2 ;; esac
arch=$(uname -m); [[ $arch = aarch64 ]] && arch=arm64
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT

uv venv --quiet --managed-python --python 3.13 "$work/venv"
uv pip install --quiet --python "$work/venv/bin/python" --require-hashes --only-binary :all: -r "$here/requirements.txt"

mkdir "$work/src"
cp "$here/main.py" "$work/src/main.py"
cp "$repo/bin/bromigos-mcp" "$work/src/bromigos_mcp_program.py"
printf 'VERSION = "%s"\n' "$version" > "$work/src/bromigos_mcp_version.py"
# A folder, not one file: a one-file build unpacks itself again at every start.
(cd "$work" && "$work/venv/bin/pyinstaller" --log-level WARN --noconfirm --onedir --name bromigos-mcp \
  --paths "$work/src" --paths "$repo/lib" --copy-metadata mcp --copy-metadata opentelemetry-api \
  --exclude-module tkinter --distpath "$work/dist" --workpath "$work/build" --specpath "$work" "$work/src/main.py")
cp "$repo/LICENSE-MIT" "$repo/LICENSE-APACHE" "$work/dist/bromigos-mcp/"
"$work/venv/bin/python" "$here/licences.py" "$work/dist/bromigos-mcp/THIRD_PARTY_LICENCES.txt"
[[ $("$work/dist/bromigos-mcp/bromigos-mcp" --version) = "bromigos-mcp $version" ]] || { echo "build.sh: the build doesn't start" >&2; exit 1; }

name=bromigos-mcp-$version-$os-$arch.tar.gz
COPYFILE_DISABLE=1 tar -C "$work/dist" -czf "$out/$name" bromigos-mcp
if command -v sha256sum >/dev/null; then sum=$(sha256sum "$out/$name"); else sum=$(shasum -a 256 "$out/$name"); fi
sum=${sum%% *}
sed -e "s/@VERSION@/$version/g" -e "s/@SHA256@/$sum/g" "$here/install.sh.in" > "$out/install.sh"
chmod +x "$out/install.sh"
printf '%s  %s\n' "$sum" "$name"
