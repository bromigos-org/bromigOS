#!/usr/bin/env bash
# Publish one AUR package: its PKGBUILD (and any files it ships) with a fresh .SRCINFO, pushed to
# ssh://aur@aur.archlinux.org/<pkgname>.git. What KSXGitHub/github-actions-deploy-aur@v4.1.1 did,
# without its Docker action: that one builds its image FROM Docker Hub's archlinux:base, and since
# 2026-12-16 GitHub's runners can't pull from Docker Hub ("incorrect username or password";
# packaging/README.md, "Where CI's images come from"). This runs in Arch Linux's own image from
# GHCR instead.
#
#   AUR_SSH_PRIVATE_KEY=... packaging/ci/aur-publish.sh PKGNAME PKGBUILD [FILE...]
#   AUR_DRY_RUN=1 packaging/ci/aur-publish.sh ...    everything but the push (no key needed)
#
# On the runner it starts ghcr.io/archlinux/archlinux:base-devel with the checkout read-only and
# runs itself there, as an unprivileged user (makepkg refuses root). The key goes in through the
# environment, never a command line or the log. Nothing is pushed when the AUR already has the recipe.
set -euo pipefail
IMAGE=ghcr.io/archlinux/archlinux:base-devel
NAME=${AUR_COMMIT_NAME:-blackflame}
EMAIL=${AUR_COMMIT_EMAIL:-packages@bromigos.org}
MESSAGE=${AUR_COMMIT_MESSAGE:-Update PKGBUILD and .SRCINFO with GitHub Actions}

case ${1:-} in
  --in-container)
    shift
    [[ -e /.dockerenv || -e /run/.containerenv ]] || { echo "only in a disposable container" >&2; exit 1; }
    echo '::group::Tools'
    pacman -Syu --noconfirm --needed git openssh >/dev/null
    id builder >/dev/null 2>&1 || useradd -m builder
    echo '::endgroup::'
    exec runuser -u builder -- env HOME=/home/builder bash /work/packaging/ci/aur-publish.sh --as-builder "$@"
    ;;
  --as-builder)
    shift
    ;;
  *)
    (( $# >= 2 )) || { echo "usage: $0 PKGNAME PKGBUILD [FILE...]" >&2; exit 2; }
    [[ -n ${AUR_SSH_PRIVATE_KEY:-} || -n ${AUR_DRY_RUN:-} ]] || { echo "::error::AUR_SSH_PRIVATE_KEY is empty" >&2; exit 1; }
    [[ -f $2 ]] || { echo "::error::no PKGBUILD at $2" >&2; exit 1; }
    exec docker run --rm -v "$PWD:/work:ro" -w /work \
      -e AUR_SSH_PRIVATE_KEY -e AUR_DRY_RUN -e AUR_COMMIT_NAME="$NAME" -e AUR_COMMIT_EMAIL="$EMAIL" -e AUR_COMMIT_MESSAGE="$MESSAGE" \
      "$IMAGE" bash /work/packaging/ci/aur-publish.sh --in-container "$@"
    ;;
esac

pkgname=$1 pkgbuild=$2
shift 2

install -d -m 700 ~/.ssh
echo '::group::aur.archlinux.org in known_hosts'
ssh-keyscan -t rsa,ecdsa,ed25519 aur.archlinux.org >> ~/.ssh/known_hosts 2>/dev/null
ssh-keygen -lf ~/.ssh/known_hosts
echo '::endgroup::'
( umask 077; printf '%s\n' "${AUR_SSH_PRIVATE_KEY:-}" > ~/.ssh/aur )
unset AUR_SSH_PRIVATE_KEY
printf 'Host aur.archlinux.org\n  IdentityFile ~/.ssh/aur\n  User aur\n' > ~/.ssh/config
chmod 600 ~/.ssh/config
git config --global user.name "$NAME"
git config --global user.email "$EMAIL"

repo=$(mktemp -d)/repo
git clone -q "https://aur.archlinux.org/${pkgname}.git" "$repo"
cp -v "/work/$pkgbuild" "$repo/PKGBUILD"
for file in "$@"; do cp -Rv "/work/$file" "$repo/"; done
cd "$repo"
makepkg --printsrcinfo > .SRCINFO
# PKGBUILD and .SRCINFO alone, or everything when the package ships files (as the action did)
if (( $# == 0 )); then git add -f PKGBUILD .SRCINFO; else git add --all; fi
if git rev-parse -q --verify HEAD >/dev/null && git diff --cached --quiet HEAD; then
  echo "$pkgname: the AUR already has this recipe; nothing to push"
  exit 0
fi
git commit -q -m "$MESSAGE"
if [[ -n ${AUR_DRY_RUN:-} ]]; then
  git show --stat --format='%an <%ae>: %s' HEAD
  echo "$pkgname: dry run; not pushed"
  exit 0
fi
git remote add aur "ssh://aur@aur.archlinux.org/${pkgname}.git"
git push aur HEAD:master
echo "$pkgname: published to the AUR"
