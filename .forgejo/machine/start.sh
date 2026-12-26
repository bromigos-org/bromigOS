#!/usr/bin/env bash
# Starts the system the job's next steps run in (in-server.sh), with this checkout in /home/runner/work and every Python in it
# writing down which of its files it opens (loaded.py). /lab is the same folder on the machine, in this job and in that system.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
docker build -q -t lab-server "$here" >/dev/null
docker run -d --name lab-server --privileged --cgroupns=private --tmpfs /run --tmpfs /run/lock \
  -v /var/lib/containers -v /lab:/lab -e container=docker lab-server >/dev/null
state=""
for _ in $(seq 60); do
  state=$(docker exec lab-server systemctl is-system-running 2>/dev/null || true)
  case $state in running | degraded) break ;; esac
  sleep 1
done
if [ "$state" != running ]; then
  docker exec lab-server systemctl --failed --no-legend --plain || true
  case $state in degraded) ;; *) echo "::error::the system for these tests didn't start: '$state'"; exit 1 ;; esac
fi
docker exec lab-server bash -euc '
  install -d -m1777 /lab/loaded /lab/step
  install -m0644 /lab/src/.forgejo/machine/loaded.py /usr/lib/python3/dist-packages/lab_loaded.py
  echo "import lab_loaded; lab_loaded.watch()" > /usr/lib/python3/dist-packages/lab_loaded.pth
  cp -r /lab/src /home/runner/work
  chown -R runner: /home/runner/work'
echo "a system with systemd $(docker exec lab-server systemctl --version | awk 'NR == 1 { print $2 }') runs: $state"
