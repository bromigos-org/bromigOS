# ShellCheck and pandoc without Haskell (packaging/README.md, shellcheck-bin and pandoc-bin):
# Arch builds `shellcheck` and `pandoc-cli` (which Zettlr needs) against its Haskell packages,
# ghc-libs and some two hundred haskell-*, and those change with almost every update. bromigOS
# now carries upstream's static builds, shellcheck-bin and pandoc-bin, which need none of them
# and provide the same commands (pandoc-bin provides pandoc-cli, so Zettlr is satisfied).
#
# 1. Where Arch's shellcheck or pandoc-cli is installed, it installs the static build in its
#    place, in one pacman transaction (pacman removes the old one as the new one's conflict;
#    --ask=4 answers that one question yes, --noconfirm the rest). A package that came in as
#    a dependency stays marked as one, so removing Zettlr later removes pandoc-bin too.
# 2. It removes the Haskell packages nothing needs any more: the ones pacman lists as
#    orphans (pacman -Qdtq), and what only they needed, keeping only Haskell packages (ghc-libs
#    and the packages that depend on it). Nothing else is removed: a Haskell package you
#    installed yourself, or one something else still needs (ghc, xmonad, git-annex, ...),
#    stays, and so does anything that isn't Haskell.
#
# sudo asks on the terminal, like the update's other root steps. Not yet (the packages aren't
# in the synced repositories, sudo didn't run, pacman was busy): exit 75, and the next update
# tries again. A machine without Haskell packages has nothing to do.
set -u
export LC_ALL=C
command -v pacman >/dev/null 2>&1 || { echo "no pacman here: nothing to do"; exit 0; }

# The Haskell packages installed: ghc-libs and every package that depends on it directly.
haskell() {
    pacman -Qi ghc-libs 2>/dev/null | awk '
        /^Name / { print $3 }
        /^Required By / { on = 1; sub(/^Required By *: */, "") }
        on && /^[A-Z][A-Za-z ]* : / && !/^Required By / { on = 0 }
        on { for (i = 1; i <= NF; i++) if ($i != "None") print $i }'
}

hs=$(haskell)
if [ -z "$hs" ]; then
    echo "no Haskell packages here: nothing to do"
    exit 0
fi
is_haskell() { printf '%s\n' "$hs" | grep -qxF "$1"; }

# 1. the swaps: Arch's package -> the static build
install=() deps=() names=()
for pair in shellcheck:shellcheck-bin pandoc-cli:pandoc-bin; do
    old=${pair%%:*} new=${pair#*:}
    is_haskell "$old" || continue
    if ! pacman -Si "$new" >/dev/null 2>&1; then
        echo "$new isn't in the synced repositories yet: the next bromigos update swaps $old for it"
        exit 75
    fi
    install+=("$new")
    names+=("$old -> $new")
    pacman -Qqd "$old" >/dev/null 2>&1 && deps+=("$new")
done
if [ "${#install[@]}" -gt 0 ]; then
    if ! sudo pacman -S --noconfirm --ask=4 "${install[@]}"; then
        echo "couldn't install ${install[*]} (sudo or pacman said why above): the next bromigos update tries again"
        exit 75
    fi
    if [ "${#deps[@]}" -gt 0 ]; then
        sudo pacman -D --asdeps "${deps[@]}" >/dev/null || true
    fi
    echo "swapped for the static builds: ${names[*]}"
    hs=$(haskell)
fi

# 2. the Haskell packages nothing needs any more
orphans=$(pacman -Qdtq 2>/dev/null | grep -xF -f <(printf '%s\n' "$hs") || true)
if [ -z "$orphans" ]; then
    left=$(printf '%s\n' "$hs" | grep -c . || true)
    if [ "$left" -gt 0 ]; then
        echo "kept $left Haskell packages: something here still needs them (pacman -Qi ghc-libs says what)"
    else
        echo "no Haskell packages left"
    fi
    exit 0
fi
# shellcheck disable=SC2086 # one package name per word
remove=$(pacman -Rsp --print-format '%n' $orphans 2>/dev/null | grep -xF -f <(printf '%s\n' "$hs") || true)
[ -n "$remove" ] || remove=$orphans
# shellcheck disable=SC2086
if ! pacman -Rp $remove >/dev/null 2>&1; then
    # a package that isn't Haskell still needs one of them: leave them all, change nothing
    echo "left the orphaned Haskell packages as they are: removing them would break a package that isn't Haskell"
    echo "  see: pacman -Rsp $(printf '%s' "$orphans" | tr '\n' ' ')"
    exit 0
fi
n=$(printf '%s\n' "$remove" | grep -c .)
# shellcheck disable=SC2086
if ! sudo pacman -R --noconfirm $remove; then
    echo "couldn't remove the $n Haskell packages nothing needs (sudo or pacman said why above): the next bromigos update tries again"
    exit 75
fi
echo "removed $n Haskell packages nothing needs any more"
left=$(haskell | grep -c . || true)
if [ "$left" -gt 0 ]; then
    echo "kept $left Haskell packages: something here still needs them (pacman -Qi ghc-libs says what)"
fi
exit 0
