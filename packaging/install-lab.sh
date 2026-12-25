#!/usr/bin/env bash
# Shared by the signed-repository and pinned AUR recipes. No host configuration changes.
set -euo pipefail
root=${1:?source tree}
dest=${2:?package directory}
[[ $dest != / ]] || exit 2
lib="$dest/usr/lib/bromigos/lib/bromigos_homelab"
install -Dm0644 -t "$lib/" "$root"/homelab/lib/bromigos_homelab/*.py
# the faces and words every ghost surface shares: bromigos-core has it as bromigos_ghostwords;
# the lab console keeps its own copy so the SHIFT tab needs no bromigos-core
install -Dm0644 "$root/lib/bromigos_ghostwords.py" "$lib/ghostwords.py"
# pages in the browser with nothing from the browser in the terminal (bromigos_homelab/opener.py):
# bromigos-core has it as bromigos_browser; the lab console keeps its own copy
install -Dm0644 "$root/lib/bromigos_browser.py" "$lib/browser.py"
install -Dm0644 -t "$lib/adapters/" "$root"/homelab/lib/bromigos_homelab/adapters/*.py
# bromigos business: the manifest's code and its JSON Schema, which the loader reads
install -Dm0644 -t "$lib/business/" "$root"/homelab/lib/bromigos_homelab/business/*.py \
  "$root/homelab/lib/bromigos_homelab/business/manifest.schema.json"
install -Dm0755 -t "$dest/usr/lib/bromigos/bin/" "$root"/homelab/bin/bromigos-{lab,homelab,setup-homelab,media,hw-salvage,business,fleet,owner-steps}
install -Dm0644 -t "$lib/fleetsetup/" "$root"/homelab/lib/bromigos_homelab/fleetsetup/*.py
install -d "$dest/usr/bin"
ln -s ../lib/bromigos/bin/bromigos-lab "$dest/usr/bin/bromigos-lab"
ln -s ../lib/bromigos/bin/bromigos-fleet "$dest/usr/bin/bromigos-fleet"
install -Dm0644 -t "$dest/usr/lib/systemd/user/" "$root"/homelab/systemd/*
install -Dm0644 "$root/homelab/share/provision-catalogue.toml" "$dest/usr/share/bromigos/lab/provision-catalogue.toml"
# the salvage scan's list of parts known to cause trouble (docs/salvage.md)
install -Dm0644 "$root/homelab/share/known-trouble-parts.toml" "$dest/usr/share/bromigos/lab/known-trouble-parts.toml"
for tpl in "$root"/homelab/share/quadlet/*/; do
  name=${tpl%/}; name=${name##*/}
  install -Dm0644 -t "$dest/usr/share/bromigos/lab/quadlet/$name/" "$tpl"*
done
install -Dm0644 "$root/homelab/share/quadlet/README" "$dest/usr/share/bromigos/lab/quadlet/README"
for file in "$root"/homelab/share/lab/*.toml; do
  [[ ${file##*/} == models.toml ]] || install -Dm0644 -t "$dest/usr/share/bromigos/homelab/lab/" "$file"
done
# A separate fallback lets the desktop's independently updated catalog keep priority.
install -Dm0644 "$root/homelab/share/lab/models.toml" "$dest/usr/share/bromigos-lab/models.toml"
key_home=$(mktemp -d)
trap 'rm -rf "$key_home"' EXIT
GNUPGHOME="$key_home" gpg --batch --yes --dearmor --output "$dest/usr/share/bromigos-lab/bromigos.gpg" "$root/packaging/keys/bromigos.asc"
chmod 0644 "$dest/usr/share/bromigos-lab/bromigos.gpg"
install -Dm0644 "$root/homelab/share/homelab.toml" "$dest/usr/share/bromigos/default/homelab.toml"
cp -r "$root/homelab/share/fleet-runtime" "$dest/usr/share/bromigos/homelab/"
install -Dm0644 -t "$dest/usr/share/doc/bromigos-lab/" "$root"/docs/{homelab,lab,lab-connectors,lab-models,lab-provision,lab-infrastructure,lab-network,lab-secrets,salvage,business}.md
install -Dm0644 -t "$dest/usr/share/licenses/bromigos-lab/" "$root"/LICENSE-{MIT,APACHE}
# the connector catalogue's rows are derived from StarNet's (MIT): its notice goes with them
install -Dm0644 -t "$dest/usr/share/licenses/bromigos-lab/" "$root/homelab/share/lab/LICENSE-starnet"
python -m compileall -q -o 0 -o 1 -s "$dest" -p / "$lib"
