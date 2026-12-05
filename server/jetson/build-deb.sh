#!/usr/bin/env bash
# Build bromigOS Server's Jetson package on a machine with dpkg-deb. No host changes.
set -euo pipefail
if (($# != 2)); then
  echo 'Usage: bash server/jetson/build-deb.sh VERSION OUTPUT_DIRECTORY' >&2
  exit 2
fi
version=$1
[[ $version =~ ^[0-9][0-9a-zA-Z.+~-]*$ ]] || { echo 'Invalid Debian package version' >&2; exit 2; }
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
mkdir -p -- "$2"
out=$(cd -- "$2" && pwd)
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
install -d "$stage/DEBIAN" "$stage/usr/bin" "$stage/usr/lib/bromigos/server/jetson" \
  "$stage/etc/bromigos" "$stage/lib/systemd/system" "$stage/usr/share/doc/bromigos-server"
install -m755 "$here/bromigos" "$stage/usr/bin/bromigos"
install -m644 "$here"/*.py "$stage/usr/lib/bromigos/server/jetson/"
install -m600 "$here/jetson-workload.json" "$stage/etc/bromigos/jetson-workload.json"
install -m644 "$here/bromigos-server-workload.service" "$stage/lib/systemd/system/"
install -m644 "$here/../../LICENSE-MIT" "$here/../../LICENSE-APACHE" "$stage/usr/share/doc/bromigos-server/"
install -m644 "$here/../../manual/src/server-jetson.md" "$stage/usr/share/doc/bromigos-server/jetson.md"
cat > "$stage/DEBIAN/control" <<EOF
Package: bromigos-server
Version: $version
Architecture: arm64
Maintainer: Bromigos <packages@bromigos.org>
Depends: python3 (>= 3.6), systemd
Section: admin
Priority: optional
Description: bromigOS Server for Jetson TX2
 Experimental headless profile for JetPack 4.6.6. Preserves the vendor
 kernel, bootloader and GPU stack. Manages a local NVIDIA Docker workload.
EOF
printf '%s\n' /etc/bromigos/jetson-workload.json > "$stage/DEBIAN/conffiles"
{
  printf '%s\n' '#!/usr/bin/python3 -I'
  cat "$here/host.py"
  printf '%s\n' 'import sys' 'try:' '    require_supported(detect())' \
    'except (UnsupportedHost, OSError) as error:' '    sys.exit("bromigos-server: {}".format(error))'
} > "$stage/DEBIAN/preinst"
install -m755 "$here/postinst" "$stage/DEBIAN/postinst"
install -m755 "$here/prerm" "$stage/DEBIAN/prerm"
install -m755 "$here/postrm" "$stage/DEBIAN/postrm"
chmod 755 "$stage/DEBIAN/preinst"
filename_version=${version//\~/-}
dpkg-deb --root-owner-group -Zxz --build "$stage" "$out/bromigos-server_${filename_version}_arm64.deb"
