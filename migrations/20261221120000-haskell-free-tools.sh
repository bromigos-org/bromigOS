# ShellCheck and pandoc without Haskell (packaging/README.md, shellcheck-bin and pandoc-bin):
# Arch builds `shellcheck` and `pandoc-cli` (which Zettlr needs) against its Haskell packages,
# ghc-libs and some two hundred haskell-*, and those change with almost every update. bromigOS
# now carries upstream's static builds, shellcheck-bin and pandoc-bin, which need none of them
# and provide the same commands (pandoc-bin provides pandoc-cli, so Zettlr is satisfied).
#
# 1. Where Arch's shellcheck or pandoc-cli is installed (the one built against ghc-libs), it
#    installs the static build in its place, in one pacman transaction: pacman removes the old
#    one as the new one's conflict (--ask=4 answers that question yes, --noconfirm the rest).
#    First it checks that the old one is the only package in conflict, so nothing else can go
#    that way; when another is, that swap is left out and it says so. A package that came in
#    as a dependency stays marked as one, so removing Zettlr later removes pandoc-bin too.
# 2. It removes the Haskell libraries nothing needs any more: the ones pacman lists as
#    orphans (pacman -Qdtq), and what only they needed. Only ghc-libs, haskell-* and
#    hslua-cli (pandoc-cli's helper) are removed; if removing them alone would break a package
#    that isn't one of them, nothing is removed. A Haskell package you installed yourself, or
#    one something else still needs (ghc, xmonad, git-annex, ...), stays.
#
# sudo asks on the terminal, like the update's other root steps. Not yet (the packages aren't
# in the synced repositories, sudo didn't run, pacman failed): exit 75, and the next update
# tries again. A machine without Haskell packages has nothing to do.
set -u
export LC_ALL=C
command -v pacman >/dev/null 2>&1 || { echo "no pacman here: nothing to do"; exit 0; }
later() { echo "$1: the next bromigos update tries again"; exit 75; }
marks=${XDG_STATE_HOME:-$HOME/.local/state}/bromigos/haskell-free-asdeps

# The Haskell libraries this removes when nothing needs them: by name.
libs() { grep -xE 'ghc-libs|haskell-.+|hslua-cli' || true; }
all=$(pacman -Qq) || later "couldn't list the installed packages"
field() {  # field NAME: that field's words in pacman -Qi/-Si output on stdin, one a line ("None" left out)
    awk -v f="$1" '
        index($0, f " ") == 1 && / : / { on = 1; sub(/^[^:]*: */, "") }
        on && /^[A-Z][A-Za-z ]* : / && index($0, f " ") != 1 { on = 0 }
        on { for (i = 1; i <= NF; i++) if ($i != "None") print $i }'
}

# A swap that stopped half-way: the dependency marks it still has to put back.
if [ -s "$marks" ]; then
    # shellcheck disable=SC2046 # one package name per word
    sudo pacman -D --asdeps $(cat "$marks") >/dev/null || later "couldn't mark $(tr '\n' ' ' < "$marks")as installed as dependencies"
    rm -f "$marks"
fi

if [ -z "$(printf '%s\n' "$all" | libs)" ] && ! printf '%s\n' "$all" | grep -qxE 'shellcheck|pandoc-cli'; then
    echo "no Haskell packages here: nothing to do"
    exit 0
fi

# 1. the swaps: Arch's package -> the static build
install=() deps=() names=()
for pair in shellcheck:shellcheck-bin pandoc-cli:pandoc-bin; do
    old=${pair%%:*} new=${pair#*:}
    printf '%s\n' "$all" | grep -qxF "$old" || continue
    pacman -Qi "$old" | field "Depends On" | sed 's/[<>=].*//' | grep -qxF ghc-libs || continue
    info=$(pacman -Si "$new" 2>/dev/null) || {
        echo "$new isn't in the synced repositories yet: the next bromigos update swaps $old for it"
        exit 75
    }
    # what pacman would remove: installed packages the new one conflicts with, and installed
    # packages that conflict with it (or with what it provides); only $old may be among them
    mine=$( { echo "$new"; printf '%s\n' "$info" | field Provides; } | sed 's/[<>=].*//')
    others=$( {
        for c in $(printf '%s\n' "$info" | field "Conflicts With" | sed 's/[<>=].*//'); do
            pacman -Qq "$c" 2>/dev/null
        done
        pacman -Qi | awk -v mine="$(printf '%s\n' "$mine" | tr '\n' ' ')" '
            BEGIN { n = split(mine, m, " "); for (i = 1; i <= n; i++) want[m[i]] = 1 }
            /^Name / { name = $3 }
            /^Conflicts With / { on = 1; sub(/^[^:]*: */, "") }
            on && /^[A-Z][A-Za-z ]* : / && !/^Conflicts With / { on = 0 }
            on { for (i = 1; i <= NF; i++) { c = $i; sub(/[<>=].*/, "", c); if (c in want) print name } }'
    } | sort -u | grep -vxF "$old" || true)
    if [ -n "$others" ]; then
        echo "left $old as it is: $new would also remove $(printf '%s' "$others" | tr '\n' ' ')(pacman -S $new does it, asking)"
        continue
    fi
    install+=("$new")
    names+=("$old -> $new")
    pacman -Qqd "$old" >/dev/null 2>&1 && deps+=("$new")
done
if [ "${#install[@]}" -gt 0 ]; then
    if [ "${#deps[@]}" -gt 0 ]; then
        mkdir -p "${marks%/*}" && printf '%s\n' "${deps[@]}" > "$marks"
    fi
    sudo pacman -S --noconfirm --ask=4 "${install[@]}" || {
        rm -f "$marks"
        later "couldn't install ${install[*]} (sudo or pacman said why above)"
    }
    if [ "${#deps[@]}" -gt 0 ]; then
        sudo pacman -D --asdeps "${deps[@]}" >/dev/null || later "couldn't mark ${deps[*]} as installed as dependencies"
        rm -f "$marks"
    fi
    echo "swapped for the static builds: ${names[*]}"
fi

# 2. the Haskell libraries nothing needs any more
err=$(mktemp) || later "couldn't make a temporary file"
trap 'rm -f "$err"' EXIT
orphans=$(pacman -Qdtq 2>"$err"); rc=$?
[ "$rc" -eq 0 ] || [ ! -s "$err" ] || later "couldn't list the orphaned packages ($(head -1 "$err"))"
orphans=$(printf '%s\n' "$orphans" | libs)
left() {
    n=$(pacman -Qq | libs | grep -c .)
    if [ "$n" -gt 0 ]; then
        echo "kept $n Haskell packages: something here still needs them (pacman -Qi ghc-libs says what)"
    fi
}
if [ -z "$orphans" ]; then
    left
    exit 0
fi
# shellcheck disable=SC2086 # one package name per word
cascade=$(pacman -Rsp --print-format '%n' $orphans 2>"$err") || later "couldn't work out what the orphaned Haskell packages need ($(head -1 "$err"))"
remove=$(printf '%s\n' "$cascade" | libs)
# shellcheck disable=SC2086
if ! pacman -Rp $remove >/dev/null 2>"$err"; then
    if grep -q 'could not satisfy dependencies\|breaks dependency' "$err"; then
        # a package that isn't one of them still needs one: leave them all, change nothing
        echo "left the orphaned Haskell packages as they are: removing them would break a package that isn't Haskell"
        echo "  see: pacman -Rsp $(printf '%s' "$orphans" | tr '\n' ' ')"
        exit 0
    fi
    later "couldn't check removing the orphaned Haskell packages ($(head -1 "$err"))"
fi
n=$(printf '%s\n' "$remove" | grep -c .)
# shellcheck disable=SC2086
sudo pacman -R --noconfirm $remove || later "couldn't remove the $n Haskell packages nothing needs (sudo or pacman said why above)"
echo "removed $n Haskell packages nothing needs any more"
left
exit 0
