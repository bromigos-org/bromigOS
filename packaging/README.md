# Packaging

bromigOS ships as pacman packages from its own signed repository, `[bromigos]`. Every
file it installs belongs to a package, so pacman handles updates, rollbacks and removal.
This folder holds the package recipes (PKGBUILDs) and the scripts that build, sign and
publish them.

## What's here

```text
packaging/
  keys/bromigos.asc        the repository's public signing key
  bromigos/                the meta-package: the whole desktop in one
  bromigos-keyring/        puts that key in pacman's keyring
  bromigos-core/           the bromigos command (core/), themes/, theme/, lib/, migrations/, bin/
  bromigos-desktop/        the desktop's default configs and their tools (desktop/)
  bromigos-bar-hover/      the bar's hover popups: a waybar module in C (desktop/waybar/hover/)
  bromigos-settings/       the login screen, boot splash, boot menu, GTK, icon and cursor themes (settings/)
  bromigos-live/           the live layer (live/)
  bromigos-widgets/        the desktop panels (widgets/)
  bromigos-lab/            the standalone console, adapters and provisioning (homelab/)
  bromigos-homelab/        optional desktop homelab plugins (homelab/)
  bromigos-lab-catalog/    the lab model catalog (homelab/share/lab/models.toml)
  bromigos-apps/           the app bundle's configs (apps/)
  bromigos-board/          the Lab board's server side, bromigOS Server's web page (board/)
  bromigos-manual/         the manual (manual/), built as HTML to read offline
  bromigos-board-web/      the Lab board's page (board/web/), built with Node into plain files
  herdr/, ttf-geist/, ttf-geist-mono/, mediamtx/, 1password/, paru/, xpadneo-dkms/
                           software Arch's repositories don't carry, built from upstream
                           sources pinned by checksum
  shellcheck-bin/, pandoc-bin/
                           upstream's static ShellCheck and pandoc, in place of Arch's
                           Haskell builds (below)
  oo7/                     the keyring, newer than Arch's own (below)
  bromigos-ghost/          ghost, the coding agent in your terminal, from bromigos-org/ghost (below)
  bromigos-ghost-opencode/ the OpenCode ghost runs (below)
  ci/publish.sh            build, sign, add to the database, upload, prune
  ci/prepare-container.sh  sets up the build container for publish.sh
  ci/brodec-desktop.sh     fetches and checks BRODEC's desktop app for publish.sh
  ci/brodec-machine.sh     the same for BRODEC's machine agent on its own (brodec-machine)
  ci/brodec-lab.sh         fetches and checks BRODEC's lab bridge, and packages it
  prebuilt/brodec-lab/     the lab bridge's package files and image (no build here)
  ci/brodec-faces.sh       fetches and checks BRODEC's watch faces, and uploads them
  dev-repo.sh              your own build as a local repository, for the dev channel
  setup-repo.sh            adds [bromigos] to a machine by hand (install.sh does this now)
```

`bromigos-vector`, which holds VECTOR, the desktop's AI assistant, is built the same way
in the `bromigos-org/vector` repository. It's published into the same `[bromigos]`
repository.

`brodec-desktop`, BRODEC's desktop app, is in `[bromigos]` too, but it isn't part of
bromigOS: nothing installs it unless you ask. See
[BRODEC's desktop app](#brodecs-desktop-app). The same goes for `brodec-lab`, BRODEC's
lab bridge: see [BRODEC's lab bridge](#brodecs-lab-bridge).

For users, the manual's [What gets installed](../manual/src/packages.md) page lists the
packages. That table is generated from these PKGBUILDs.

## The packages

| Package | Installs | Built from |
|---|---|---|
| `bromigos` | Only its licences. It depends on the whole desktop and lists the optional pieces. | — |
| `bromigos-mirrorlist` | `/etc/pacman.d/bromigos-mirrorlist`, with the stable server | The file beside its PKGBUILD |
| `bromigos-keyring` | The signing key in `/usr/share/pacman/keyrings/` | `keys/bromigos.asc` |
| `bromigos-core` | `/usr/bin/bromigos`, the themes, the theme templates, the shared Python libraries, the migrations and three pacman hooks | `core/`, `themes/`, `theme/`, `lib/`, `migrations/`, `bin/` |
| `bromigos-desktop` | The desktop's default configs in `/usr/share/bromigos/default/`, and the tools they call | `desktop/`, `peripherals/` |
| `bromigos-bar-hover` | `/usr/lib/bromigos/waybar/bromigos-hover.so`, the waybar module that opens a popup when the pointer rests on another module | `desktop/waybar/hover/` |
| `bromigos-settings` | The SDDM login theme, the Plymouth splash, the GRUB boot theme, and the GTK, icon and cursor themes | `settings/`, the Wick's emblem kit, the den |
| `bromigos-live` | The live layer in `/usr/lib/bromigos/live/`, `/usr/bin/bromigos-live` and its default config | `live/` |
| `bromigos-widgets` | The panels in `/usr/lib/bromigos/widgets/`, `/usr/bin/bromigos-widgets` and the default layout | `widgets/` |
| `bromigos-lab` | The standalone console, library, services, catalog fallback and provisioning | `homelab/` |
| `bromigos-homelab` | Desktop decks, panels, VECTOR plugin and launcher entries; depends on `bromigos-lab` | `homelab/` |
| `bromigos-lab-catalog` | The lab model catalog, `/usr/share/bromigos/homelab/lab/models.toml` | `homelab/share/lab/` |
| `bromigos-apps` | The app bundle's default configs and `bromigos apps setup` | `apps/` |
| `bromigos-board` | The Lab board's API, its sign-in, the reader that runs as root while a browser is connected, and the site Caddy imports ([docs/board.md](../docs/board.md)) | `board/` |
| `bromigos-manual` | The manual as HTML in `/usr/share/doc/bromigos/manual/`, which Settings opens | `manual/` |
| `bromigos-board-web` | The Lab board's page in `/usr/share/bromigos-board/web/`, a static export the server's Caddy serves (docs/board.md) | `board/web/` |
| `herdr`, `ttf-geist`, `ttf-geist-mono`, `mediamtx`, `1password`, `paru`, `xpadneo-dkms` | Upstream software, built here so no install needs an AUR helper (`1password` stays off the public mirror) | upstream sources, pinned by checksum |
| `shellcheck-bin`, `pandoc-bin` | ShellCheck and pandoc without Haskell: upstream's static releases, in place of Arch's `shellcheck` and `pandoc-cli` | upstream's release tarballs, pinned by checksum |
| `oo7` | The keyring that keeps sign-ins: the Secret Service and the PAM module that unlocks it at login | upstream's source at a pinned commit |
| `bromigos-ghost` | ghost, the coding agent in your terminal: `/usr/bin/ghost` and `/usr/lib/ghost-shift/harness/` | [bromigos-org/ghost](https://github.com/bromigos-org/ghost) at a pinned commit |
| `bromigos-ghost-opencode` | The OpenCode ghost runs: `/usr/lib/ghost-shift/opencode/` | upstream's release on npm, pinned by checksum |

Some packages need a closer look.

- **bromigos-keyring** installs `bromigos.gpg` and `bromigos-trusted`. Its install script
  runs `pacman-key --populate bromigos`, the way `archlinux-keyring` does. It skips this
  when pacman's keyring isn't set up yet, such as in a fresh chroot.
- **bromigos-core** installs the themes without their art pipeline files, which stay in
  the repository ([docs/art.md](../docs/art.md)). Its pacman hooks are
  `bromigos-update.hook`, which tells you to run `bromigos update` after bromigOS
  packages change, the pair that holds Hyprland's reloads during a transaction
  ([core/README.md](../core/README.md)), and `zz-bromigos-alerts.hook`, which runs the
  alerts' boot pass again after a kernel or a graphics driver changes
  ([docs/alerts.md](../docs/alerts.md#after-a-kernel-or-a-graphics-driver-changes)).
- **bromigos-desktop** installs `user/`, the thin files a user's `~/.config` starts from.
  It depends on the core, the live layer, the widgets and the apps the defaults run
  ([docs/desktop.md](../docs/desktop.md)).
- **paru** is the AUR helper. Its licence is GPL-3.0-or-later, installed in
  `/usr/share/licenses/paru/`.
  - `bromigos install` installs it unless told not to, and `bromigos update` updates AUR
    packages with it ([docs/aur.md](../docs/aur.md)).
  - It's the AUR's own recipe at the AUR's version, 2.1.0-2. So a paru someone built from
    the AUR stays in place.
  - It differs from the AUR's recipe in two ways. The alpm crates, which that recipe moves
    up with a bare `cargo update`, are pinned: alpm 4.0.4 and alpm-sys 4.0.5. And it
    depends on `base-devel`, which every AUR build needs.
  - It has no `provides`, `conflicts` or `replaces`, so paru-bin and paru-git are never
    swapped out.
- **xpadneo-dkms** is the driver for Xbox Wireless Controllers over Bluetooth. Nothing
  installs it but `bromigos peripheral enable xbox-controller`
  ([docs/peripherals.md](../docs/peripherals.md#the-xbox-controller-module)).
  - It's the AUR's recipe at the AUR's version, 0.10.5-1, so one built from the AUR stays
    in place.
  - It has no `check()`: the AUR's builds the module against the build machine's kernel,
    which CI's container doesn't have. The module was built against Linux 7.2 when the
    recipe was added.
  - Its licences are GPL-2.0-only (the module) and GPL-3.0-or-later (the rest), installed
    in `/usr/share/licenses/xpadneo-dkms/`.
- **shellcheck-bin** and **pandoc-bin** are ShellCheck and pandoc as upstream's own
  static releases. Arch builds `shellcheck` and `pandoc-cli` (which Zettlr depends on)
  against its Haskell packages, ghc-libs and some two hundred haskell-*, which change with
  almost every update; these two depend on nothing.
  - They're the AUR's recipes at the AUR's versions, 0.12.0-1 and 3.15-1, so ones built
    from the AUR stay in place. The differences: x86_64 only, SHA-256 checksums (the AUR's
    match the same files), a `check()` that runs the binary, `shellcheck=$pkgver` provided
    with its version, and the licence files in `/usr/share/licenses/`. pandoc's data files come from its tagged source, as the AUR's
    recipe does.
  - `pandoc-bin` provides `pandoc` and `pandoc-cli`, so Zettlr is satisfied; each
    conflicts with the package it stands in for.
  - The migration `20261221120000-haskell-free-tools` swaps them in on `bromigos update`
    where Arch's are installed, in one pacman transaction, after checking that the old one
    is the only package in conflict. Then it removes the Haskell libraries nothing needs any
    more (orphans, and what only they needed), and only those: ghc-libs, haskell-* and
    hslua-cli. A Haskell package you installed, or that something else still needs (ghc,
    xmonad, ...), stays.
  - Licences: GPL-3.0-only (ShellCheck) and GPL-2.0-or-later (pandoc), the unmodified
    upstream releases, linked from the recipes.
- **herdr** needs zig 0.16.0 exactly to build: its terminal library, libghostty-vt,
  refuses any other version. Arch's `zig` has moved on to 0.17.0, so the recipe downloads
  Zig's own 0.16.0 release from ziglang.org, pinned by checksum like the source, and
  builds with it. That zig stays in the build folder: it isn't a build dependency and
  never gets installed. Once a herdr release builds with Arch's zig, the recipe goes back
  to `makedepends=('zig')`.
- **oo7** is the keyring ([docs/bromigos-account.md](../docs/bromigos-account.md#the-keyring)).
  Arch has its own `oo7`, but its 0.6.0 can't unlock the keyring at a text console login.
  - It's built from upstream's source at a pinned commit after the 0.7.0 beta, which
    fixes the login unlock, with no patches. The last fix, which keeps a text console
    login from killing the helper that holds the password, began as a patch here and is
    upstream now.
  - Its version, `0.7.0beta.r<date>.<commit>`, sorts after Arch's 0.6.0 and before 0.7.0.
    `[bromigos]` comes after `[extra]` in pacman.conf, so pacman would take Arch's `oo7`
    by name. `bromigos-desktop` asks for `oo7>=0.7.0beta`, which only this one satisfies.
    Once it's installed, updates keep it, and pacman notes that it's newer than extra's.
    When Arch ships 0.7.0, Arch's takes over, and this recipe can go.
  - It conflicts with gnome-keyring, as Arch's does. It adds the D-Bus activation file
    Arch's 0.6 had, and leaves out the Python bindings.
- **bromigos-ghost** is ghost, the coding agent you run in your terminal
  ([bromigos-org/ghost](https://github.com/bromigos-org/ghost)).
  - It's its own package, not part of `bromigos-core`, because ghost is its own project with
    its own releases. `bromigos` depends on it, so an existing install gets it on its next
    update and a fresh install has it from the start.
  - It's built from upstream's source at a pinned commit, checked by its checksum. The files
    are exactly what ghost publishes to npm (`npm pack`, its `files` list), in
    `/usr/lib/ghost-shift/harness/`, with `/usr/bin/ghost` linked to its `bin/ghost.mjs`.
    `check()` runs ghost's own tests. It needs Node.js 22 or later, npm and libsecret.
  - `bromigos ghost setup` (bromigos-core) connects it to the lab's gateway
    ([manual](../manual/src/ghosts.md#ghost-the-coding-agent-you-drive)).
  - Moving the pin: the new commit in `_commit`, its version in `pkgver`, ghost's OpenCode
    (`contract/hosts.json`) in `_opencode`, then `updpkgsums`. `check()` fails when
    `_opencode` isn't what ghost pins.
- **bromigos-ghost-opencode** is the OpenCode a ghost session runs in, at the version ghost
  pins, in `/usr/lib/ghost-shift/opencode/bin/`. It's upstream's own program from npm,
  unchanged, MIT.
  - ghost runs this one whenever it's there, and then never fetches its own copy into
    `~/.local/share/ghost-shift/`; a copy from before stays unused.
  - It's what makes a ghost session show in BRODEC. The program behind ghost's control socket
    is OpenCode, and BRODEC answers only one that root installed under `/usr/lib/ghost-shift`.
    ghost closes its process to the person's other programs, so BRODEC can't read which file it
    runs. The package gives the file a mark instead: the system group `ghost-program`, without
    members, and the file is setgid to it. ghost keeps that group as its saved group alone, and
    the programs its jobs start don't get it.
  - The mark tells ghost from a program that only answers like it. It doesn't hold off a hostile
    program that already runs as the same person.
  - Nobody may be put into `ghost-program`: a member could give itself the mark.
  - `check()` runs `no-code-from-outside.sh`: it fails when a new OpenCode runs code that a
    setting of the person's (`BUN_OPTIONS`, `NODE_OPTIONS`, `bunfig.toml`) names.
  - `tests/ghost-setup/ghost_program.py` starts ghost from the installed packages and checks
    the same things about it.
  - About 130 MB to download and 270 MB installed. That's why it isn't inside
    `bromigos-ghost`, which moves with every ghost release; this moves only when ghost's pin does,
    in the same pull request.
- **mediamtx** is the media server a BRODEC lab can run for BROADCAST (live streams in,
  WebRTC and HLS out, recordings to the lab's storage). It's MediaMTX's own linux amd64
  release, MIT, checked against the `checksums.sha256` upstream publishes beside it; its
  `check()` runs it once. It installs only the program, upstream's reference config in
  `/usr/share/doc/mediamtx/` and its licence. Nothing starts it: `brodec-lab` ships the
  service that does, `brodec-lab-media.service`, opt-in (below).
- **bromigos-homelab** installs its library to `/usr/lib/bromigos/lib/bromigos_homelab/`
  and its decks, panels and VECTOR plugin to `/usr/lib/bromigos/homelab/`
  ([homelab/README.md](../homelab/README.md)).

Personal decks, shader layers and panels are plugins in the user's own folders. They
never go in these packages ([docs/plugins.md](../docs/plugins.md)).

## Building packages yourself

To build one package from this checkout:

```bash
cd packaging/bromigos-live
makepkg -f
git checkout -- PKGBUILD
```

`makepkg` rewrites the `pkgver=` line in the PKGBUILD. The last command undoes that, so
don't commit it.

To try your changes on your own machine, build every package into a local repository and
switch to the `dev` channel:

```bash
packaging/dev-repo.sh                # builds into ~/.local/share/bromigos/repo
bromigos channel dev                 # points pacman at it
bromigos update                      # installs your build
```

`dev-repo.sh DIR PACKAGE…` builds only the packages you name, into `DIR`. The local
repository is unsigned, because it's your own build. The published channels are signed
by CI.

## Adding a package

1. Make `packaging/<name>/PKGBUILD`. It builds from the checkout it lives in, so it has no
   `source=()` for our own code. Start it like this:

   ```bash
   _root="${startdir%/packaging/*}"      # the repository root
   _paths=(<folders this package is built from> packaging/<name>)
   ```

   Read from `$_root`. Write only under `$srcdir` and `$pkgdir`. For Rust, set
   `CARGO_TARGET_DIR="$srcdir/target"`.
2. Give it the `pkgver()` described under [Versions](#versions). Set
   `options=('!debug')` unless you want a `-debug` package published. Use
   `license=('MIT OR Apache-2.0')`, and install `LICENSE-MIT` and `LICENSE-APACHE` to
   `/usr/share/licenses/$pkgname/`.
3. Build it locally with `makepkg -f`, as above.
4. Push to `main`. CI builds it with the others and adds it to the same database.

Rust packages follow the Arch wiki's Rust package guidelines.

- Run `cargo fetch --locked` in `prepare()`.
- Use `--frozen` in `build()` and `check()`.
- Set `RUSTUP_TOOLCHAIN=stable`.
- Run `cargo test` in `check()`.
- Commit `core/Cargo.lock`.

## Versions

Each `pkgver()` computes the version from Git, counting only the commits that touch the
package's own paths (`_paths`):

```text
<base>.r<commits touching _paths>.g<newest such commit>     e.g. 0.1.2.r144.g1a2b3c4d
```

- The hash is always the commit's first 8 characters (`git log --format=%H | cut -c1-8`),
  never git's own abbreviation (`%h`), whose length depends on the machine: pacman sorts
  `r3.g6f8c6e3` above `r3.g6f8c6e3c`, so the same build made on two machines read as
  "local is newer" on every update. `tools/ci/test_pkgver_width.py` checks every
  `pkgver()`. `bromigos update` puts the repository's copy in place of an installed
  package that is the same build under the shorter name, once.

- Versions only go up. Before `publish.sh` adds anything to a channel, it runs
  `packaging/ci/versions-up.sh` on every package it is about to add: built, reused from
  another channel, or built elsewhere. The run stops, and nothing is published, if a
  package's version is either of these:
  - older than the channel's entry, by pacman's `vercmp`. pacman would never update to it.
  - the channel's commit under a hash of another length, such as `0.1.7.r33.g4d98cd9b`
    beside `0.1.7.r33.g4d98cd9`. pacman reads one of the two as a downgrade, either way
    round.

  Its tests are `tools/release/test_versions_up.py`.

- The count includes the commits made before this repository's history restarted at
  v0.1.2 (they're in `bromigos-org/bromigOS-archive`). Each PKGBUILD's `_archived` holds
  that package's number of them, so every version sorts above the ones published before
  the restart. Leave `_archived` as it is.

- `<base>` is the Cargo workspace version in `core/Cargo.toml`. Raising it there raises
  every package's version, even though the count goes on.
- The keyring's base is `0.0.0`. The third-party packages use their upstream versions.
- A commit that doesn't touch a package leaves its version alone, so CI doesn't publish
  it again.
- `pkgrel` stays `1`. Raise it only to republish the same source with a different
  PKGBUILD output, in the same commit as that change.

The count needs the whole history, so CI clones with `fetch-depth: 0`.

## Publishing

The workflow `.github/workflows/packages.yml` publishes the packages. It runs in these
cases:

- a push to `main` that touches the packaged folders, `install.sh`, the licences or the
  workflow itself;
- a version tag, `vX.Y.Z` or `vX.Y.Z-rcN`;
- by hand, with `gh workflow run packages`. The inputs are `rebuild`, `only` (some
  package folders), `channel`, `mirror_only`, `hosted` and `prefix`. The last two are for
  tests: see [When the public bucket is the primary](#when-the-public-bucket-is-the-primary).

Pull requests never run it. It runs `ci/publish.sh` in an Arch `base-devel`
container (`ghcr.io/archlinux/archlinux:base-devel`, see [Where CI's images come from](#where-cis-images-come-from)). The script does this:

1. It imports the signing key into a throwaway keyring, and checks that it's the key in
   `keys/bromigos.asc`.
2. It copies `install.sh` and the public key to the repository's root, so a fix to the
   installer goes out even when no package changed.
3. For each `packaging/*/PKGBUILD`, it runs `pkgver()`. If that exact file is already
   published, it skips the package. Otherwise it installs the build dependencies, builds
   the package with `makepkg`, which runs `check()`, and signs it with a detached `.sig`.
4. It takes the repository's lock and downloads the current database. Then it runs
   `repo-add --verify --sign` to add the new packages to `bromigos.db` and
   `bromigos.files`.
5. It uploads the packages first, then the database. That way the database never names a
   file that isn't there yet.
6. When `bromigos-lab-catalog` was built, it also uploads the catalog with its own
   signature to `lab/models.toml`. `bromigos lab models refresh` fetches it from there
   ([docs/lab-models.md](../docs/lab-models.md)).
7. It keeps the newest three versions of each package and deletes older ones.
8. It copies the channel to the public mirror, still under the lease. See
   [The public mirror](#the-public-mirror).

A run with nothing new uploads nothing, unless the public mirror is behind.

Only one publisher may change the database at a time. Within this repository, the
workflow's `concurrency` group runs one publish per channel at a time. VECTOR's
repository publishes into the same database with this same script, so steps 4 to 7 run
under a lease: a `.publish-lock` object in the storage bucket. A lease older than 20
minutes belongs to a dead run, and the next run takes it over.

### Channels

A *channel* is which builds a machine follows. The repository has four.
[docs/update.md](../docs/update.md) describes them for users, and `bromigos channel`
switches a machine.

| Channel | Published by | Path in the bucket |
|---|---|---|
| `edge` | every push to `main` | `<repo>/<arch>/`, the original layout |
| `rc` | a `vX.Y.Z-rcN` tag | `<repo>/rc/<arch>/` |
| `stable` | a `vX.Y.Z` tag | `<repo>/stable/<arch>/` |
| `dev` | nobody; `dev-repo.sh` builds a local one | `file://…/repo/<repo>/<arch>` |

`publish.sh` reads the channel from `PKGS_CHANNEL`. The workflow sets it from the tag, or
from the `channel` input of a run by hand. Each channel has its own database, lease and
pruning.

A tag publishes the very same files the push to `main` built, with the same `pkgver()`.
So `stable` is exactly what was tagged. Nothing is rebuilt differently.

To release, tag both repositories that publish, because `bromigos` depends on
`bromigos-vector`. Push `vX.Y.Z` here and in `bromigos-org/vector`. `install.sh` and the
ISO follow `stable` by default.

### The public mirror

Every channel is published to two buckets. The homelab's bucket is the primary: CI reads
the current database from it and writes there first. A Cloudflare R2 bucket,
`bromigos-pkgs`, gets a copy. It's private until bromigOS goes public, which is one
command ([docs/public.md](../docs/public.md)).

`publish.sh` copies the channel to the mirror at the end of every publish, while it still
holds the lease. The order keeps the mirror valid for a pacman that reads it at any
moment:

1. the new packages and their signatures, and the signed lab catalog;
2. the databases, each with its signature straight after it;
3. last, deletions of whatever the primary pruned.

The mirror leaves out `1password`, whose licence is proprietary: no file of it is copied,
and its databases are the primary's with it removed (`repo-remove`), signed again with the
same key. The lab's bucket keeps it; public users get it from the AUR. `.mirror-source` on
the mirror holds the MD5 of the primary database its own was made from.

Until step 2, the old database names only files the mirror still has. The databases, the
catalog, `install.sh` and the key are uploaded with `Cache-Control: no-cache`. Then a public
cache never serves an old database beside a new signature.

If the copy fails, the run fails, but the primary is already published. The next run sees
that the mirror differs (`rclone check`) and copies the channel again. To bring a channel's
mirror up to date without building anything, run the workflow by hand:

```bash
gh workflow run packages -R bromigos-org/bromigOS -f channel=rc -f mirror_only=true
```

`manual/publish.sh` copies the web manual to the mirror the same way.

Without the `PKGS_PUBLIC_*` secrets, `publish.sh` skips the mirror. A fork or a local run
then publishes to one bucket only.

### When the public bucket is the primary

Once the GitHub repositories are public, CI can't use the homelab's runners
([public.md](../docs/public.md#the-github-repositories)). GitHub's runners
can't reach the homelab's bucket. So there, the R2 bucket becomes the primary, and the
homelab's bucket becomes its copy.

The workflow picks the primary with `PKGS_PRIMARY`:

| Where the job runs | `PKGS_PRIMARY` | What `publish.sh` does |
|---|---|---|
| A runner that `CI_RUNNER_PACKAGES` names | `s3` | Publishes to the homelab's bucket, then copies to R2, as above |
| GitHub's runner (no variable, or the `hosted` input) | `public` | Publishes to R2 alone, with the same lease, pruning and order |

With R2 as the primary, `publish.sh` also does this:

- It uploads the databases, the lab catalog, `install.sh` and the key with
  `Cache-Control: no-cache`.
- It leaves a note, `bromigos/.primary`, in the bucket. It says that R2 is the primary.
- It doesn't build `1password`, which the public bucket never carries. The homelab's copy
  then has no `1password` either. Machines get it from the AUR instead.

The homelab copies R2 into its own bucket while that note is there, every few minutes. It
checks each database's signature, copies the packages, swaps the database in last, and
only then deletes what R2 dropped. Machines that use the homelab's address see the same
signed repository.

The homelab's bucket takes the primary back by itself. The first publish on a homelab
runner sees the note. It waits until the homelab's bucket has R2's database for every
channel, so nothing published meanwhile is lost. Then it deletes the note, and the homelab
stops copying.

`manual/publish.sh` and `tools/release/checksums.sh` follow `PKGS_PRIMARY` too.

To try GitHub's runner without touching the real channels, run the workflow with `hosted`
and a `prefix`. It publishes everything under that folder of R2, such as
`ci-test/bromigos/x86_64/`:

```bash
gh workflow run packages -R bromigos-org/bromigOS -f hosted=true -f prefix=ci-test
gh workflow run manual -R bromigos-org/bromigOS -f hosted=true -f prefix=ci-test
```

### BRODEC's desktop app

BRODEC is a separate Bromigos product, an end-to-end encrypted messenger. Its desktop app,
`brodec-desktop`, is published in `[bromigos]` so any bromigOS machine can add it:

```bash
sudo pacman -S brodec-desktop
```

It's optional. No bromigOS package depends on it, and a system update only updates it once
it's installed.

BRODEC's source is in its own private repository, so this repository never builds it.
The work is split so the signing key stays here:

1. BRODEC's CI builds the package on every change to its desktop app or engine. It runs
   the package's tests, then stages the package, unsigned, as the only file of a commit at
   the git ref `refs/brodec-desktop/package` in BRODEC's repository. The commit's message
   names the file, the commit it was built from and the file's SHA-256.
2. The workflow `.github/workflows/brodec-desktop.yml` looks for a new staged package every
   20 minutes. It reads the ref with a deploy key that can only read BRODEC's repository.
   A run that finds nothing new stops after a few seconds.
3. `ci/brodec-desktop.sh fetch` checks the package before anything is signed:
   - the commit holds that one file, and its SHA-256 matches;
   - the commit it was built from is on BRODEC's `main` branch;
   - that commit no longer has `desktop/brodec_desktop/`, BRODEC's old Python desktop app,
     and the package doesn't carry it either. Until BRODEC's Rust app replaces it, nothing
     is published;
   - the package is `brodec-desktop` for `x86_64`, and its version names that commit.
4. `ci/publish.sh` signs the package and adds it to the `edge`, `rc` and `stable`
   channels, one after the other. It runs with `PKGS_PREBUILT` set, so it builds nothing
   from `packaging/`. It takes each channel's lease like any other publish, so it never
   races this repository's or VECTOR's.

With `PKGS_PREBUILT`, `publish.sh` also does this:

- It publishes only while the public bucket is the primary, with `bromigos/.primary`
  there. It never writes that note itself.
- It leaves `install.sh` and the key alone.

BRODEC's version is `<version>.r<commits on BRODEC's main>.g<commit>`. It doesn't follow
bromigOS's release tags, so each new build goes to all three channels at once.

To publish the staged package again, even where a channel already has it, run:

```bash
gh workflow run brodec-desktop -R bromigos-org/bromigOS -f rebuild=true
```

### BRODEC's machine agent

`brodec-machine` is BRODEC's machine agent without the desktop app: pairing with BRODEC on the
phone, machine jobs, the remote terminal and machine controls (BRODEC's docs/MACHINE_JOBS.md,
"What a machine needs"). It has no GTK, so a Field Kit stick and bromigOS Server can carry it.
It takes the same path as `brodec-desktop`:

- BRODEC's CI stages it at `refs/brodec-machine/package`, one file per ref.
- `.github/workflows/brodec-machine.yml` looks for it every 20 minutes.
- `ci/brodec-machine.sh` runs `ci/brodec-desktop.sh` with `BRODEC_PACKAGE=brodec-machine`: the
  same checks, for a package named `brodec-machine`.
- `ci/publish.sh` signs it and adds it to each channel.

The order keeps every machine installable:

1. BRODEC splits its PKGBUILD into `brodec-desktop` and `brodec-machine`, and stages
   `brodec-machine` first.
2. This repository publishes it (this workflow).
3. `brodec-desktop` drops the agent's files and depends on `brodec-machine`.
4. The Field Kit stick takes it: `iso/fieldkit/packages.toml` lists it with `if_available`, so a
   medium built before it's published leaves it out. `bromigos-server` lists it in `optdepends`
   until it's published, then in `depends`.
5. Field Kit's capability file (`fieldkit/lib/bromigos_fieldkit/machine_link.py`) turns on
   machine controls (restart and shut down; update on Server) and the phone's own shells.

### BRODEC's lab bridge

`brodec-lab` is BRODEC's lab bridge. It runs in someone's own lab, reads the lab's
monitoring and reports to its owner's BRODEC account, end to end encrypted. It only reads.
It is published three ways, all from one binary:

| What | Where | For |
|---|---|---|
| The image | `ghcr.io/bromigos-org/brodec-lab:<version>` and `:latest`, signed with cosign | Docker, Podman, Kubernetes |
| The Helm chart | `oci://ghcr.io/bromigos-org/charts/brodec-lab`, from `homelab/charts/brodec-lab/` | Kubernetes |
| The package | `brodec-lab` in `[bromigos]`, every channel | a bromigOS machine |

The package is opt-in like `brodec-desktop`: nothing depends on it. It installs a system
service, `brodec-lab.service`, which isn't enabled. Its files are in
`prebuilt/brodec-lab/`, a folder `publish.sh` doesn't build on its normal run.

It also installs `brodec-lab-media.service`, the lab's media server for BROADCAST, which
isn't enabled either and needs the `mediamtx` package (an optional dependency). It runs
MediaMTX as the `brodec-lab` user with `/etc/brodec-lab/mediamtx.yml`: the control API and
MediaMTX's questions to the bridge stay on loopback, and a TURN relay's secret, if any, goes
in root's `/etc/brodec-lab/media.env`, never in the config. The `BRODEC_STREAM_*` lines in
`brodec-lab.env` turn the bridge's side on. Streams are encrypted on the way, but not end
to end like BRODEC's messages; the chart's README, "Media server (BROADCAST)", has the rest.

The bridge's source is in BRODEC's private repository, so this repository never compiles it:

1. BRODEC's CI builds the bridge on every change to its engine and runs the bridge's unit
   tests. It stages a tarball as the only file of a commit at the git ref
   `refs/brodec-lab/build` in BRODEC's repository. The tarball holds the binary, a README and
   a VERSION file. The commit's message names the file, the commit it was built from, the
   version and the file's SHA-256.
2. The workflow `.github/workflows/brodec-lab.yml` looks for a new staged build every
   20 minutes, with the same read-only deploy key as `brodec-desktop.yml`. It asks what isn't
   published yet: the image tag, the chart version, and each channel's database.
3. `ci/brodec-lab.sh fetch` checks the tarball before anything is published:
   - the commit holds that one file, and its SHA-256 matches;
   - the commit it was built from is on BRODEC's `main` branch, and the version names it;
   - the tarball holds exactly `brodec-lab`, `README` and `VERSION`, and `brodec-lab` is an
     x86-64 Linux program.
4. Then, in parallel:
   - the image job builds `prebuilt/brodec-lab/Dockerfile` around the binary (Debian, user
     10001, nothing compiled), pushes it and signs it with cosign's keyless signing;
   - the package job runs `ci/brodec-lab.sh package`, which makes the pacman package with
     makepkg, and `ci/publish.sh` signs it and adds it to each channel, as for
     `brodec-desktop`.
5. Once the image is pushed, the chart job packages the chart and pushes it, signed too.

**Versions.** The bridge's version is `<version>.r<commits on BRODEC's main>.g<commit>`,
and only goes up. The chart's version is its own `major.minor` from `Chart.yaml` with the
bridge's build number as the patch, such as `0.1.512`, and its `appVersion` is the bridge's
version. So every new bridge is a new chart. To publish a change to the chart itself, bump
the minor in `Chart.yaml`: a chart version that is already published is never replaced.

**The image and chart are public.** GitHub makes a new package private. Once, after the
first publish, an organisation owner opens each package's settings on GitHub
(`brodec-lab`, and `charts/brodec-lab`) and changes its visibility to public.

To publish the staged build again, image, chart and package, run:

```bash
gh workflow run brodec-lab -R bromigos-org/bromigOS -f rebuild=true
```

The chart's tests run on every pull request that touches it:

```bash
python3 homelab/charts/brodec-lab/tests/test_chart.py
```

### BRODEC's watch faces

THE CUFF is BRODEC's watch face. On Wear OS 6 the BRODEC watch app installs it itself with
Watch Face Push, downloading it only when its wearer picks it, from
`https://pkgs.bromigos.org/brodec/faces/`:

| Path | What |
|---|---|
| `brodec/faces/latest.json` | the faces manifest the watch reads: each face's id, name, package, version, APK path, size, SHA-256 and Google's validation token |
| `brodec/faces/<version>/<face>.apk` | the face (`org.bromigos.brodec.watchfacepush.<face>`) |
| `brodec/faces/<version>/<face>.token` | its validation token |

The face is built and signed in BRODEC's private repository, so nothing is built or signed
here:

1. On a release tag, BRODEC's CI builds the face, runs Google's Watch Face Push validator on
   it, signs it with the faces' own key and stages `latest.json` and each face's APK and
   token as the only content of a commit at `refs/brodec-faces/build` in BRODEC's
   repository. The commit's message names the version, the versionCode, the commit it was
   built from and `latest.json`'s SHA-256.
2. `.github/workflows/brodec-faces.yml` (started by BRODEC's CI, with a cron as the
   fallback) reads that ref with the same read-only deploy key and publishes it when
   `latest.json`'s versionCode is newer than the published one.
3. `ci/brodec-faces.sh fetch` checks it first: `latest.json`'s SHA-256; every face is
   BRODEC's Watch Face Push package and has the version the commit names; each APK has the
   size and SHA-256 `latest.json` gives and holds nothing but `AndroidManifest.xml`,
   `resources.arsc`, `res/` and `META-INF/` (a watch face without code); each token matches;
   the commit holds nothing else; it was built from a commit on BRODEC's `main`.
4. `ci/brodec-faces.sh publish` uploads the APKs and tokens (cached for a year: a version's
   files never change), then `latest.json` (no-cache), so the manifest never names an APK
   that isn't there yet. Older versions stay; nothing points at them.

Pull requests run `ci/test-brodec-faces.sh`, which checks the script against a stand-in
repository, and never publish.

### What CI needs

These repository secrets hold the publishing credentials. Their values live in the
deployment's secret store, never in this repository.

| Secret | What |
|---|---|
| `PKGS_S3_ENDPOINT` | The S3 endpoint of the storage bucket |
| `PKGS_S3_BUCKET` | The bucket. Packages go to `<bucket>/bromigos/x86_64/`. |
| `PKGS_S3_ACCESS_KEY_ID`, `PKGS_S3_SECRET_ACCESS_KEY` | A key that can write that bucket only |
| `PKGS_GPG_PRIVATE_KEY`, `PKGS_GPG_PASSPHRASE` | The signing key matching `keys/bromigos.asc` |
| `PKGS_PUBLIC_ENDPOINT` | The public mirror's S3 endpoint, `https://<account>.r2.cloudflarestorage.com` |
| `PKGS_PUBLIC_BUCKET` | The public mirror's bucket, `bromigos-pkgs` |
| `PKGS_PUBLIC_ACCESS_KEY_ID`, `PKGS_PUBLIC_SECRET_ACCESS_KEY` | The S3 key of an R2 API token that may read and write that bucket only. The fallback until `PKGS_OIDC_URL` is set; then it's revoked ([Short-lived publish credentials](../docs/public.md#short-lived-publish-credentials)) |
| `PKGS_OIDC_URL` (a variable) | The publish-credentials exchange. Set, each publishing job trades its GitHub OIDC token there for R2 credentials that expire within hours, and needs no stored key |
| `BRODEC_DEPLOY_KEY` | An SSH private key whose public half is a read-only deploy key on BRODEC's repository. Only `brodec-desktop.yml` and `brodec-lab.yml` use it. Without it, those workflows do nothing |

The secrets are only ever environment variables. `publish.sh` never prints them and never
passes them as arguments. It keeps the key in a temporary `GNUPGHOME` that it deletes on
exit.

The repository variable `CI_RUNNER_PACKAGES` names a self-hosted runner that can reach
the homelab's bucket. Without it, the job runs on GitHub's hosted runner and publishes to
R2 alone ([When the public bucket is the primary](#when-the-public-bucket-is-the-primary)).
A public repository never sets it.

A fork's pull request must never reach a self-hosted runner. So only pushes to `main`,
version tags and manual runs use the runners that `CI_RUNNER_PACKAGES` and
`CI_RUNNER_SMOKE` name. Every pull request's jobs run on GitHub's hosted runners, in the
same Arch container, and get no secrets. A workflow that a pull request starts must keep
that rule: its `runs-on` falls back to `ubuntu-latest` when `github.event_name` is
`pull_request`.

The test and check jobs use one more variable, `CI_RUNNER`, which names a paid hosted runner
(`blacksmith-4vcpu-ubuntu-2404`), so they don't wait in the queue for GitHub's free
runners. A fork's pull request never reaches it either: those jobs read

```yaml
runs-on: ${{ (github.event.repository.private || !startsWith(vars.CI_RUNNER, 'homelab-')) && (github.event_name != 'pull_request' || github.event.pull_request.head.repo.full_name == github.repository) && vars.CI_RUNNER || 'ubuntu-latest' }}
```

so only pushes, manual and scheduled runs, and pull requests from a branch of this
repository use it. And a public repository never asks for a homelab runner, whatever the
variable says: a `homelab-` label in `CI_RUNNER` falls back to GitHub's runner there, and
every other `CI_RUNNER_*` variable counts only while the repository is private. The
homelab's runner group doesn't take public repositories, so a job that asked for one
waited in the queue until GitHub dropped it (2026-12-11: `CI_RUNNER` named
`homelab-amd64-ci-general` after the repository went public, BROMI-325). Without the variable, every job runs on GitHub's runner again. Jobs that
publish, sign or release stay on GitHub's runner. A paid runner reports itself as
self-hosted (`runner.environment`), so a step that only runs on `github-hosted`, like the
ISO build's KVM and tools setup in `iso.yml`, is skipped there.

### Where CI's images come from

No job pulls from Docker Hub. On 2026-12-16 GitHub's runners began answering every Docker Hub
pull with "unauthorized: incorrect username or password" (then "too many failed login
attempts"), and every job whose container was `archlinux:base` failed before its first step.
No workflow passed Docker Hub credentials: the ones Docker Hub refused were the runner's own,
and nothing in this repository could mend them. So:

| Image | From |
|---|---|
| Arch Linux (`base`, `base-devel`, `latest`) | `ghcr.io/archlinux/archlinux:<tag>`, published daily by the Arch Linux project |
| Docker's official images (Ubuntu, Debian, Fedora) | `public.ecr.aws/docker/library/<name>:<tag>`, Amazon's mirror, the same digests |
| ShellCheck | its release binary, checked against a pinned sha256 (`.github/scripts/shellcheck.sh`) |
| Publishing to the AUR | `packaging/ci/aur-publish.sh` in the Arch image above, not a Docker action built `FROM archlinux:base` (`AUR_DRY_RUN=1` does everything but the push) |

All of them pull with no login. `image-pulls.yml` holds every workflow, CI script and
Containerfile to that (`.github/scripts/image_pulls.py lint`), pulls each image on GitHub's
runner and on the paid one, and says by name which image failed and what the registry
answered. It runs on a change to any of them and every three hours on `main`, where
`main-watch.yml` opens its `main-broken` issue when it fails. Its summary also says whether
Docker Hub still refuses the runner and which registries the runner's Docker config holds
credentials for (names only).

### Build times

One job builds every package whose files changed. Each `pkgver()` counts only its own
paths, and a file already in the bucket isn't rebuilt. Typical times on a self-hosted
runner:

| Step | Time |
|---|---|
| Container and Git | about 15 s |
| Checkout with full history | about 4 s |
| `bromigos-core`, a release build plus `cargo test` | 198 s cold, 95 s when one crate changed, 10 s unchanged |
| All the architecture-independent (`any`) packages | about 70 s in total |

On a self-hosted runner, the workflow mounts the runner's shared cache at `/ci-cache`.
`ci/prepare-container.sh` points cargo's registry (`CARGO_HOME`) and bromigos-core's
target folder (`BROMIGOS_CARGO_TARGET_DIR`, read by its PKGBUILD) there, so a rebuild
compiles only what changed. It clears the target folder when it grows past 6 GiB.
Elsewhere, builds start clean.

The `any` packages aren't built on arm64 runners, on purpose. They take about 70 s in
all. An Arch Linux ARM container would be pulled fresh on every job, and handing the
packages to a publish job adds transfers, so there's no gain. It's worth another look if
those builds grow. Their `.pyc` files would also need the same Python minor version on
both architectures.

## Using the repository

The package repository is public, at `https://pkgs.bromigos.org`. On a new machine, `install.sh` adds the
repository and its key ([docs/install.md](../docs/install.md)).

To add it by hand instead, run this once per machine, as root, from a checkout of this
repository:

```bash
sudo packaging/setup-repo.sh --dry-run <server>   # shows what it would change
sudo packaging/setup-repo.sh <server>
sudo pacman -S bromigos-core
```

`<server>` is the repository's base URL, and the script appends `/$repo/$arch`. You can
also set `BROMIGOS_REPO_URL`. There's no default. The script does this:

1. It checks that the server answers with a database.
2. It checks the key's fingerprint against the one written in the script, then trusts it
   with `pacman-key --add` and `--lsign-key`.
3. It writes this section to `/etc/pacman.conf`, after saving a backup to
   `/etc/pacman.conf.bromigos.bak`:

   ```ini
   [bromigos]
   SigLevel = Required DatabaseOptional
   Server = <server>/$repo/$arch
   ```

4. It runs `pacman -Sy` and installs `bromigos-keyring`.

It's safe to run again. Each step checks first and changes only what differs.

## Rotating the signing key

1. Generate the new key.
2. Publish a `bromigos-keyring` that carries both keys, with both fingerprints in
   `bromigos-trusted`.
3. Wait for it to reach every machine.
4. Switch CI's secrets to the new key.
5. Drop the old key from the keyring, and list it in a `bromigos-revoked` file.

## Publishing the AUR bootstrap packages

The `packages` workflow publishes `bromigos-keyring` and `bromigos-mirrorlist`
to the AUR after the signed repository and the Arch container check pass.
The AUR account is `blackflame`. The maintainer credit stays
`bromigOS <packages@bromigos.org>`, with a contributor credit for that account.

`packaging/ci/prepare-aur-bootstrap.py` copies each repo package's version to its
AUR recipe and pins the source to an immutable packaging tag with a checksum.
The AUR keyring installs the same public key and trust file as the repo package.
The container check verifies that the packages leave `pacman.conf` alone and
that pacman accepts the signed repository and a signed core package.

Source tags use the existing `RELEASE_TOKEN` when configured, as the release
workflow does. For a classic token, retain its existing scopes and enable
`workflow` to tag an older workflow snapshot. Existing verified source tags are
reused without moving them. Without it,
GitHub can reject tag creation when that snapshot differs from the current branch.
The AUR push uses `AUR_SSH_PRIVATE_KEY`. To configure the same key on bromigOS:

```bash
gh secret set AUR_SSH_PRIVATE_KEY -R bromigos-org/bromigOS < ~/.ssh/aur-bromigos-ci
```

The public key belongs in the AUR account's profile. The private key is never
printed. Missing secrets skip AUR publishing. The install steps live in the
manual's [AUR route](../manual/src/install.md#start-from-the-aur).

## Standalone lab releases

The AUR recipe template is `aur/bromigos-lab/PKGBUILD.in`. A release job renders its
version, immutable source tag and checksum. The signed-repository recipe and the AUR
recipe call the same `install-lab.sh`, so their file ownership agrees.
See [the lab package release gate](../docs/lab-package.md).
