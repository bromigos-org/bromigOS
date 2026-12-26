#!/usr/bin/env bash
# A step of the job, inside the system start.sh started: as GitHub's machine runs it, an ordinary user with sudo, `bash -e`.
# in-server.sh SCRIPT, from the folder of /lab/src the step names.
set -euo pipefail
case $PWD in /lab/src | /lab/src/*) ;; *) echo "::error::$PWD isn't in the checkout"; exit 1 ;; esac
install -m0644 "$1" /lab/step/run.sh
: > /lab/step/env; : > /lab/step/output
chmod 0666 /lab/step/env /lab/step/output
give=()
while IFS= read -r -d '' one; do
  case ${one%%=*} in
    PATH | HOME | HOSTNAME | PWD | OLDPWD | SHLVL | _ | USER | LOGNAME | TERM | TOKEN | GITHUB_TOKEN | GITEA_TOKEN | FORGEJO_TOKEN | GITHUB_ENV | GITHUB_OUTPUT | GITHUB_WORKSPACE | RUNNER_TEMP) ;;
    DOCKER_* | PYTHON_* | ACTIONS_* | *[!A-Za-z0-9_]*) ;;
    *) give+=(-e "${one%%=*}") ;;
  esac
done < <(env -0)
code=0
docker exec -u runner -w "/home/runner/work${PWD#/lab/src}" "${give[@]}" -e USER=runner -e CI=true -e RUNNER_TEMP=/tmp \
  -e GITHUB_WORKSPACE=/home/runner/work -e GITHUB_ENV=/lab/step/env -e GITHUB_OUTPUT=/lab/step/output \
  lab-server bash -c 'umask 022; exec bash -e /lab/step/run.sh' || code=$?
cat /lab/step/env >> "$GITHUB_ENV"
cat /lab/step/output >> "$GITHUB_OUTPUT"
exit "$code"
