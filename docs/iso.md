# The bromigOS ISO

The ISO is a live and install medium. Boot it, and the full bromigOS desktop is there
before anything is installed. Run `bromigos-iso-install` from it to put bromigOS on a
disk, encrypted by default, with snapshots in the boot menu. Every package an install
needs is on the medium, so installing needs no network.

This page explains how the ISO is built, what's on it, what the installer does and how to
test it. For users, the manual's [Install](../manual/src/install.md) page and the
[Download page](https://bromigos.org/download) cover it. Every release has two ISOs, the
desktop medium (this page; about 3.2 GB) and Field Kit (about 1.7 GB), each built, checked,
tested, signed and published by CI as one file at `https://pkgs.bromigos.org/iso/<version>/`
([A release's ISO](#a-releases-iso)). Both start with Secure Boot on, and so does the system
they install ([secureboot.md](secureboot.md)). The same build makes Field Kit with
`--edition fieldkit` ([fieldkit.md](fieldkit.md)).

![The ISO's boot menu: the title BROMIGOS // RELAY MEDIUM over the den at night, the
burn-in emblem, a countdown, and the entries Start bromigOS (try it first), Install
bromigOS, Install bromigOS Server, Field Kit (repair, lab and tools), Start with basic
graphics and More options](images/iso-menu.webp)

## How it's made

The ISO is archiso's `releng` profile, which the official Arch Linux medium is built
from, with bromigOS laid over it. `iso/profile/` is an overlay that `iso/build.sh` copies
over releng. So the boot loaders, the rescue tools and the drivers are Arch's own, and
they follow archiso's releases.

```text
iso/
  build.sh                  builds the ISO in a privileged archlinux container (Docker)
  build-in-container.sh     the build itself: the offline repository, the profile, mkarchiso
  check-medium.sh           unpacks a built ISO and checks what it carries (a release's)
  test.sh                   boots the medium and the installed system in QEMU, headless
  ci-test.sh                CI's tests of a built medium, in a container with KVM
  publish.sh                signs an ISO and publishes it to the bucket; latest.json; what's kept
  release-notes.py          puts a release's ISO on its GitHub Release's text
  secureboot/               shim, and GRUB and the kernel signed (secureboot.md)
  test/live-checks.sh       what the live desktop, and the installed system, must have
  test/screen-wait.py       waits for a boot menu on the VM's screen and saves it
  test/medium-privacy.py    the privacy guard over an unpacked medium
  syslinux-theme.py         the BIOS menu's picture and font
  profile/
    profiledef.sh           the medium's name, boot modes, squashfs options, kernel parameters
    grub/                   the UEFI boot menu: grub.cfg and loopback.cfg
    syslinux/               the BIOS boot menu: archiso_head.cfg, archiso_sys-linux.cfg, archiso_tail.cfg
    packages.x86_64         releng's package list, plus bromigOS and what its desktop expects
    airootfs/               files laid over the live system (below)
```

The important files in `airootfs/`:

| File | What it does |
|---|---|
| `etc/pacman.conf` | Puts the offline repository first and Arch's mirrors after it |
| `etc/sddm.conf.d/live.conf` | Signs the live user in automatically |
| `etc/mkinitcpio.conf.d/archiso.conf` | releng's initramfs hooks, plus `plymouth` |
| `root/customize_airootfs.sh` | Runs in the image at build time: creates the live user, seeds its configs, sets the splash theme. It also gets the image ready to be copied by an install (`copyroot.py prep-begin` and `prep-finish`) |
| `usr/local/bin/bromigos-iso-install` | The installer |
| `usr/local/bin/bromigos-iso-autostart` | Starts the live session, and opens the installer when booted from "Install bromigOS" |
| `usr/local/lib/bromigos-iso/answers.py` | Writes archinstall's config and credentials from the installer's answers |
| `usr/local/lib/bromigos-iso/hardware.py` | Adds this machine's driver packages and services to that config |
| `usr/local/lib/bromigos-iso/archinstall_copy.py` | archinstall's plugin: copies the live system onto the disk at archinstall's first package step |
| `usr/local/lib/bromigos-iso/bromigos_installer/copyroot.py` | The copy: getting the image ready at build time, copying it, removing the live system's own pieces, and checking the result with `pacman -Qk` |
| `usr/local/share/bromigos-iso/archinstall.json` | The archinstall config the installer starts from |
| `usr/local/share/bromigos-iso/live-answers.toml` | The live user's first-run answers |

## What's on it

### The boot menus

GRUB on UEFI and syslinux on BIOS both show bromigOS's boot theme, with the same entries:
Start bromigOS (try it first), Install bromigOS, Install bromigOS Server, Field Kit (repair,
lab and tools: the same system without the desktop,
[fieldkit.md](fieldkit.md#the-full-isos-entry)), Start with basic graphics (if the screen
stays black), and More options › (the text installer, the memory test, the system on this
computer's disk, the screen reader, the firmware and power), and on UEFI a help page.
[boot.md](boot.md#the-isos-menu) describes each one.

### The live desktop

The user `live` has no password and can use sudo without one, as on any live medium.
SDDM signs it in at boot, into Hyprland with bromigOS's defaults. Its configs are seeded
at build time, the way `bromigos install` seeds them on a new machine ([install.md](install.md)).

- The theme is the Wick, bromigOS's default.
- VECTOR, the desktop's AI assistant, is installed with no brain configured. He says so
  when asked. Once there's a network or a local Ollama, `bromigos setup vector` gives him
  one.
- His voice isn't installed, because it's a large download. `bromigos-holo setup voice`
  installs it.

### The splash and login screen

The boot splash is Plymouth with the Bromigos theme, from `bromigos-settings`
(`/usr/share/plymouth/themes/bromigos`). It shows the lock screen's ring turning around
the flame, and a line that fills as the system boots. The passphrase prompt uses the same
look. The live boot and the installed system both use it. The login screen is
`bromigos-settings`' SDDM theme.

### The offline repository

An install copies the live system onto the disk ([How installing
works](#how-installing-works)). So `/var/lib/bromigos/repo/`, the offline repository (the
store), only holds the packages the live system doesn't have:

- On the desktop medium: NVIDIA's driver and the other GPU packages `bromigos hw` can
  choose, the kernel's headers, the compiler (`base-devel`), the Secure Boot tools, and
  the PipeWire and boot pieces archinstall adds.
- On Field Kit: what bromigOS Server adds (the LTS kernel, the server's packages and
  roles) ([fieldkit.md](fieldkit.md)). NVIDIA's driver isn't there: on an NVIDIA machine
  the Server install downloads it, or with no network it waits for the first update with
  one ([server.md](server.md#the-kernel)). Its `linux-firmware` is the split parts but
  NVIDIA's (`linux-firmware-nvidia`), which an NVIDIA machine gets the same way.
- On both: the few packages whose files the image lacks. mkarchiso empties `/boot`, so
  the microcode and Memtest86+ are there to install again. On Field Kit, `bromigos-core`
  is there too, because its image leaves out the worlds' videos. Also `pacman-mirrorlist`,
  whose stock list the installed system gets.

Its package databases still list every package: Arch's `core` and `extra` (everything on
the medium and everything an install adds, with all their dependencies, in pacman's
`$repo/os/$arch` layout) and `bromigos` (every bromigOS package from the channel the
medium was built from). A package the live system has is listed without its file. pacman
resolves an install the same way as before, and finds those packages installed already.

The live system's `pacman.conf` lists this repository before Arch's mirrors. The
installer's archinstall config points at it, so an install reads only the medium.
Packages are verified as always (`SigLevel = Required`). bromigOS's key is trusted at
boot by archiso's `pacman-init.service`, which fills every keyring on the system,
including `bromigos-keyring`'s.

`pacman-init` runs once the clock is set, after `time-sync.target`. archiso's
`systemd-time-wait-sync` holds that target until a time server answers, and with no
network it would hold it forever, so the keyring would stay empty and archinstall would
stop with "required key missing from keyring". The medium's drop-in
(`etc/systemd/system/systemd-time-wait-sync.service.d/bromigos-iso.conf`) lets it wait 30
seconds at most. The installer starts `pacman-init` before archinstall, so it waits for
the keyring if it isn't ready yet.

### Arch's live tools

archinstall, arch-install-scripts, and the rescue tools and drivers releng ships are all
there (`packages.x86_64`).

### What the systems leave out

A few files no bromigOS system reads are left out of the medium and of every installed
system alike. pacman's `NoExtract` lists them in the live system's `/etc/pacman.conf`. The
build reads the same lines for the image (`iso/build-in-container.sh`, step 4), and an
install keeps them in its own `pacman.conf`. pacman skips them on every update too, and
`pacman -Qk` doesn't count them as missing:

| Left out | What stays |
|---|---|
| Other packages' docs in `/usr/share/doc` | bromigOS's own docs and the manual (`/usr/share/doc/bromigos*`) |
| GTK's API docs (`/usr/share/gtk-doc`) | |
| Hyprland's default wallpapers | bromigOS turns them off |

They're about 77 MB packed. To have a package's docs, remove its line from
`/etc/pacman.conf` and install the package again (`sudo pacman -S PACKAGE`).

Everything else an installed system needs is in the image whole, because an install
copies it:

- Other languages' messages, translated man pages and Qt's translations. The installer
  offers 35 languages, and the new system has the one picked, with its translations
  (about 79 MB packed).
- C headers, static libraries and GObject's `.gir` files. An installed system builds
  things: `base-devel`, DKMS modules, the AUR (about 52 MB packed).

Field Kit's image also leaves out the worlds' video loops, clips, actors and sounds (its
own `NoExtract` line, in the build only). An install of bromigOS Server puts them back
from `bromigos-core`, which Field Kit's store keeps for that.

Until 2026-11-01 the image left out languages, headers and static libraries as well
(about 240 MB packed), because an install got every package whole from the store.

## Installing from it

There are three ways in, and they all lead to the same installer:

- **"Install bromigOS"** in the boot menu starts the live desktop with the graphical
  installer open, full screen.
- **"Install bromigOS with the text installer"** (under More options) and **"Install
  bromigOS Server"** in the boot menu start no desktop. The text installer
  opens on the screen, and on the serial console when the kernel's console is on one. It's
  also used by itself when "Install bromigOS" finds no graphics.
- **On the live desktop**, the welcome card's **Install bromigOS**, the desktop's INSTALL
  panel, or "Install bromigOS" in the app launcher. `sudo bromigos-iso-install` in a
  terminal opens the text installer. The card and the graphical installer are never open
  together: the card goes when the installer opens, and a card drawn late (a slow computer)
  doesn't open over an installer that's already there. A window that opens would take the
  installer out of full screen. Each asks the session's bus for the other
  (`org.bromigos.InstallerWelcome`, `org.bromigos.Installer`).

The graphical installer (GTK 4 and libadwaita, in the Settings window's style) and the text
installer (Textual) show the same steps, with the same words and the same checks. Both
follow [DRIFTGLASS](DRIFTGLASS.md): GLOW panels and steps, the emblem as the one FLARE on
the first step, and no motion when motion is reduced. The graphical installer has the Ghost
UI's rounded shapes and sans type ([Shape and type](DRIFTGLASS.md#shape-and-type)), from the
same tokens as the desktop's welcome (`bromigos-welcome`); bromigOS Server's steps keep the
square DRIFTGLASS look. `look.py` imports the Ghost UI module (`bromigos_ghostui`, from
bromigos-desktop) only when it builds that sheet: the live welcome card and bromigOS Server
never need it, and without it the desktop steps fall back to the square look. The tests are
`test/installer/test_gui_style.py` (the sheet as text), `test_gui_scope.py` (what it leaves
alone) and `test_gui_cascade.py` (the sheets in the window's order, drawn in a headless
weston, in normal and high contrast: rounded corners read from the pixels, and text colours as GTK
computed them). It skips only where weston isn't installed. A bare compositor gives GTK no font DPI, which
squeezes the page in pictures from `render-gui.sh`; give it one with `XDG_CONFIG_HOME`
pointing at a `gtk-4.0/settings.ini` that sets `gtk-xft-dpi=98304`. Every control has a hover hint,
and in the text installer the hint line at the bottom says what the focused control does.
Nothing on any disk changes until **Install** is pressed on the summary.

The **Before you start** step (`common.checks`; the plain prompts print the same lines)
asks the medium's `bromigos-iso-secureboot check` ([secureboot.md](secureboot.md)): exit 1
means Secure Boot is on, and its words become a warning (its first paragraph the title, the
second what it means, its link in what to do). Exit 0, a BIOS start, or a medium without
the reader: nothing is shown. The warning never stops the install.

### The steps

1. **How would you like to be guided?** Before anything else: VECTOR's voice guide (off
   until turned on, with **Play a sample**), a screen reader, larger text, high contrast,
   reduced motion, and the language for the new system. Each takes effect at once, and the
   new system starts the same way ([How you're guided](#how-youre-guided)).
2. **Welcome.** The time zone, and whether there's a
   network. The install doesn't need one: everything is on the USB stick. **Connect to
   Wi-Fi…** is there for the one case that downloads (below).
3. **Before you start**, shown only when there's something to say: running on battery,
   less than 4 GB of memory, a disk whose own health check says it's failing, a graphics
   card bromigOS can't drive well, and whether the machine started the UEFI or the BIOS
   way. Each says what to do. None of them stops the install, except that installing onto a
   failing disk needs **Install on it anyway** on the next step.
4. **What kind of computer is this?** **bromigOS (desktop)**, the default, or **bromigOS
   Server**: no desktop, for servers and lab machines ([Editions](#editions)).
5. **Keyboard.** The layout changes at once, so the box under it tries it.
6. **Where to install.** Every disk, with its size, model and what's on it: Windows, another
   system, files, or empty. The USB stick bromigOS started from is shown but can't be
   chosen. For the chosen disk:
   - **Install alongside Windows** (or the system found) keeps it and its files. If the
     disk has 20 GB or more free, bromigOS goes there. Otherwise the installer makes room
     by shrinking Windows' partition, and a slider sets the split. Windows keeps what it
     uses now plus 10 GB to grow; bromigOS gets at least 20 GB. When it can't be offered,
     the step says why and what to do ([Beside Windows](#beside-windows)).
   - **Erase the whole disk** deletes everything on it and says what will be lost.
7. **BitLocker**, only when Windows on the chosen disk is locked with BitLocker: how to
   save the recovery key, and **I've saved the BitLocker recovery key** before going on.
   Changing how the computer starts can make Windows ask for that key once.
8. **About you.** Your name, user name, password (twice, with a strength hint) and the
   computer's name. The user name and computer name are suggested from your name.
9. **Encryption.** On by default. Your password unlocks the disk, or it gets a passphrase of
   its own ([iso-encryption.md](iso-encryption.md)).
10. **bromigOS Server's own steps**, in place of About you, Encryption and Remote access:
   Role and Keys (right after the edition), then Network, Access, Reach, Storage,
   Encryption, Updates and Run after Where ([bromigOS Server's steps](#bromigos-servers-steps)).
11. **Summary.** Every choice in plain words, and what the disk loses. A desktop's also says ghost,
    the coding agent, is included (`common.GHOST_WORDS`; the `bromigos` package depends on
    `bromigos-ghost`). The button says
    **Erase disk and install** when the disk is erased.
12. **Installing.** A progress bar and one plain status line (Making room, Encrypting the
    disk, Copying bromigOS onto the disk with a package count, Installing the boot menu,
    Setting up the desktop, Finishing). **Details** shows every line of the install.
13. **Done.** What happens next (take out the stick, the passphrase, the boot menu) and
    **Restart now**. If the install stopped, the screen says where and what to do, and
    **Save a problem report** puts the logs, a hardware summary and the answers (without
    passwords) on a USB drive, and says where it went.

With the speech boot entry (**Install with the screen reader (speech)**: `accessibility=on
bromigos.install=text bromigos.voice=off systemd.unit=multi-user.target`), the medium starts
straight into the text installer on the first console. Releng's `livecd-talk` starts
`espeakup` for that boot, and the installer asks the same questions one at a time as plain
lines (`bromigos-iso-install --plain`), which speakup reads in order. Its first questions
are the guidance step's: keep the screen reader in the new system, reduce motion, high
contrast. The voice guide is off for that boot, so speakup is the only voice. The graphical
installer gives every control an accessible name and description for Orca, works with the
keyboard alone (Tab, the arrows, Enter, Esc to go back), and follows high contrast.

### How you're guided

The first step's choices take effect at once and are kept for the new system:

| Choice | Graphical installer | Text installer | The new system |
|---|---|---|---|
| VECTOR's voice guide | `bromigos_guide.Guide("gui")`, PipeWire | `Guide("console")`, PipeWire or `aplay` | `~/.local/state/bromigos/voice-guide.json` |
| Screen reader | Orca (`orca --replace`, `gsettings … screen-reader-enabled`), as the live user | `systemctl start espeakup.service`, as root | Orca on a desktop; `espeakup.service` enabled on a server |
| Larger text | `gtk-xft-dpi` × 1.25 | The console's `setfont ter-v32n` (a terminal window or SSH: its own setting, said plainly) | `text-scaling-factor 1.25` (the desktop tour); `FONT=ter-v32n` in `/etc/vconsole.conf` |
| High contrast | DRIFTGLASS's high-contrast colours | A white-on-black theme | `bromigos setup --contrast high` |
| Reduce motion | `BROMIGOS_REDUCED_MOTION`: every animation still | No animation | `bromigos setup --motion reduced` |

`common.backend_answers` puts them in the answers' `guidance` (`voice_guide` and
`accessibility`); `bromigos-iso-install` writes them as the new user's
`~/.local/state/bromigos/voice-guide.json` and `accessibility.json`, and `answers.py` adds
the packages (`orca`, `espeakup`, `terminus-font`). Orca is on the medium for this
(`packages.x86_64`). The welcome tours read both files when they start
([manual: the welcome tour](../manual/src/welcome-tour.md#how-youre-guided)).

### VECTOR's voice

Both installers speak each step's line from VECTOR, from clips recorded at build time:
the [voice guide](voice-guide.md). Their captions are the catalogue's words
(`bromigos_guide.line`), so the caption and the clip always match. The live session keeps
its mute and on or off in `~/.local/state/bromigos/voice-guide.json`, and the install
writes the same to the new user. Each step's line plays once when the step opens; Esc and
Back stop it, and going back doesn't read the step again. The bottom bar (graphical) and
the hint line (text) show the voice's state beside Ctrl+Alt+V. `--fake` and `--render`
never make a sound. On the console it plays through `aplay`, with `ffmpeg` (on the medium for it)
decoding the Opus. It stays quiet while Orca or speakup talks, and on a serial console.
It's off until it's turned on: on the first step, with Ctrl+Alt+V, or with
`bromigos.voice=on` on the kernel line (`bromigos.voice=off` turns it off for that boot).

### What it does

The installers write their answers to a file only root can read and run
`bromigos-iso-install --answers FILE`. That script prints `::stage PERCENT words` lines for
the progress bar and one `::error words` line if it stops. Everything else it prints is the
**Details**. Then:

1. **Making room** (alongside, when it shrinks): `disks.py shrink` checks the partition again
   (not BitLocker, not hibernated, clean), shrinks the file system with `ntfsresize` (or
   `resize2fs` for ext4), then the partition with `sfdisk`, and checks the file system
   reads whole. Windows checks its drive once at its next start; that's normal.
2. **The hardware.** It runs `bromigos hw detect --json` on the live system, whose `/sys`
   is the real machine's ([hardware.md](hardware.md)). `hardware.py` adds that plan's
   packages and services to archinstall's config, so they come from the medium too. For
   example: NVIDIA's open modules for a Turing-or-newer GPU, Intel's or AMD's video
   decoding, a hybrid laptop's `nvidia-prime`, and a laptop's `brightnessctl` and
   `power-profiles-daemon`. The live session itself runs on Mesa, or nouveau on NVIDIA.
3. **archinstall** builds the Arch system, silently, from the config `answers.py` wrote.
   The layout is below. At its first package step, its plugin copies the live system
   onto the disk ([How installing works](#how-installing-works)); archinstall then adds
   what the store has and the copy doesn't. Its output goes through `progress.py`, which
   turns the copy's percentage, pacman's "(n/N) installing" lines and archinstall's own
   steps into the progress bar. Then the live system's own packages are removed.
   `--menu` (with `--config`) opens archinstall's menu instead, filled in with all of it.
   Beside another system, `/boot` is set back to a plain Linux partition (archinstall's
   boot flag made it an ESP's type on GPT) and `GRUB_DISABLE_OS_PROBER=false` goes in
   `/etc/default/grub`, so every `grub-mkconfig` lists the other systems; the menu then
   waits 10 seconds.
4. **snapper's configuration for `/home`.** The installer creates it, because archinstall
   4.5 can't on this layout. It reads a config file's subvolume names as plain strings,
   so it never finds `@` on `/`.
5. **pacman for updates.** `/etc/pacman.conf` gets Arch's geo mirror plus the stock list,
   and a `[bromigos]` section at the repository the medium was built from, on its
   channel. If the repository has its own CA, the certificate goes into the system's
   trust store. The medium's offline copy isn't carried over.
6. **bromigOS in the new system** (the desktop). In the new system's chroot, as your user, it runs
   `bromigos install --yes --no-services --no-setup`. That seeds the thin configs, sets
   the desktop settings and the theme, and writes the hardware's system files, such as
   NVIDIA's early KMS. Then `bromigos setup --monitors auto --theme wick --vector none
   --voice off --create none` gives the first-run answers a fresh install can give. You
   can change all of them later with `bromigos setup`. The keyboard chosen goes to the
   desktop too (`bromigos setup input --set kb_layout …`), and your name to the account.
   bromigOS Server instead runs its edition's `user_commands` as you and starts to the
   text console (`multi-user.target`).
7. **The splash and the snapshots.** It adds the `plymouth` hook after `udev` and before
   `encrypt`, which asks for the passphrase through Plymouth. It adds `splash quiet` to
   GRUB's kernel line and runs `grub-mkconfig`. Then it runs
   `bromigos rollback setup --yes` as your user, the same command as on any machine
   ([update.md](update.md#how-setup-creates-snappers-configuration)). That creates
   snapper's `root` configuration, lets `wheel` list it, and adds the overlay hook that
   lets a snapshot boot from GRUB's menu.
8. **SSH and a server's protection.** With `--ssh-key FILE` the key is authorised for your
   user and sshd is enabled, for a headless install. The installers' SSH answer enables
   sshd too, adds the keys chosen, and, unless a password login was chosen, allows keys
   only. For bromigOS Server, when its `bromigos-server` package is installed, the
   installer writes `/etc/bromigos/server.toml` (`[ssh] password`, `[updates] auto`) and
   runs `bromigos-server setup`, which owns the firewall and the updates. Without that
   package, the installer writes an nftables firewall (replies, ping, and SSH when it's on)
   and enables the edition's update timer if the system has one. When the medium carries
   `bromigos-boot` and `bromigos-fieldkit`, they're installed, and
   `bromigos-fieldkit-boot sync --menu` puts Field Kit on `/boot` with its GRUB and firmware
   entries (Field Kit's own docs); `/boot` is 2 GiB so it fits.
9. **Loose ends.** `pacman -Qk` checks that every package's files are on the new system.
   A package missing some is installed again from the store, if the store has it; the log
   names any still missing. The sync databases are dated 1970, so the first `pacman -Sy` fetches
   them afresh. The medium's copies are newer than the servers', so pacman would keep them
   and check the server's signature against the wrong file ("signature is invalid").
   The answers, without the password and passphrase, are kept in
   `/var/log/bromigos/install-answers.toml`, an [answer file](#answer-files) that repeats
   the install. Then it runs `sync`, so everything is on disk before a reboot.
10. **Reboot,** unless you gave `--no-reboot` (the installers always do, and restart from
    their last step). Type the disk's passphrase at the splash, then sign in.

### How installing works

Before archinstall erases a disk, `archinstall_prepare.py` checks its final disk
choices, including edits in archinstall's menu. `bromigos_installer/erase.py` releases
unused LVM volumes only when every physical volume in their group is on that disk.
It refuses mounted volumes, active swap, groups spanning disks, and unknown holders.
It also protects the live medium and checks that the kernel can reread the partition
table before any wipe. A refusal leaves the disk contents unchanged. Close whatever
is using the disk and release it before trying again. Alongside installs and
reinstalls do not release LVM groups.

Erasing the old partitions makes udev read each one again. If the kernel is still
reading one when the new partition table is written, the plugin waits for udev and
makes the partitions again, up to three times. Any other partitioning error stops the
install as before.

The live system is the system the medium installs, so the installer copies it onto the
disk, as Fedora, Ubuntu, Pop!_OS and EndeavourOS do. The store adds only what the live
system lacks. Nothing needs the network.

archinstall still lays out the disk, the encryption, GRUB, the users, the locale and
`fstab`. bromigOS loads `archinstall_prepare.py`, which delegates copying to
`archinstall_copy.py` when installing from the medium. At archinstall's first
package step, the plugin runs `copyroot.py`'s copy onto the new system's mounts:

1. **The image as built.** `rsync` copies archiso's squashfs (`/run/archiso/airootfs`),
   not the running system, so nothing the live session changed comes along. Owners,
   permissions, hard links, ACLs and file capabilities are kept. Nothing already on the
   new system is replaced: archinstall's first files, and a reinstall's kept `/home`.
   The store, `/boot`, the homes and `/etc` aren't copied.
2. **`/etc` as the packages left it.** At build time, before the image's customize
   script made the live user and the live session's settings, the build saved `/etc`
   (`copy/etc.tar`), without the pacman keyring and the machine ID. The new system's
   `/etc` comes from that.
3. **The medium's own pieces go.** The build listed every file the profile lays over the
   image: releng's live hooks, the autologin, the installer, archiso's initramfs hooks.
   Those files are removed. Where one replaced a package's file (`pacman.conf`,
   `resolv.conf`), the package's own copy goes back, as does `os-release` without the
   medium's name.
4. **A fresh system's identity.** root's shell is bash again, with no password until
   archinstall sets the one chosen. The system users keep the image's IDs, which own its
   files. The new system gets a machine ID and a pacman keyring of its own.
5. **What the image lacks.** Each kernel goes on `/boot`, as its package's hook does. The
   packages whose files the image doesn't have (the microcode on `/boot`, say) are
   installed again from the store.

Then archinstall installs its package list with `pacstrap --needed`: what the copy brought
is skipped, and the rest (on the desktop medium NVIDIA's driver and the headers; on Field
Kit bromigOS Server's packages) comes from the store. After archinstall, `copyroot.py prune` marks the packages archinstall was
asked for (the plugin records each list), and `--with`'s, as installed explicitly. Every
other package goes, with whatever only it needed: the rescue tools, archiso's hooks,
archinstall. That leaves the same packages an install from packages had. archinstall then
makes the initramfs, the boot loader, `fstab`, the users, the host name and the locale,
as before. At the end, `pacman -Qk` must find every package's files.

Field Kit installs bromigOS Server, not its own live system, the same way. The copy
brings the packages they share (the kernel, the firmware, the lab, the console, most of
the tools). The store adds Server's own (the LTS kernel first, its server packages and
roles), and the prune takes Field Kit's repair tools away. An install of bromigOS Server
from the desktop medium copies the desktop and then removes it, so it takes longer.

An install from the internet (an edition the medium doesn't carry, `--online`) doesn't
copy anything: archinstall installs every package from the mirrors, as before.

The media are smaller for it. The store used to hold a second copy of every package the
live system has. Measured on CI's builds of the same packages (2026-11-01):

| | Before | Copying the live system |
|---|---:|---:|
| The desktop medium | 5,013,557,248 bytes (5.0 GB) | 3,166,011,392 bytes (3.2 GB) |
| Its store | 2.4 GB | 499 MiB (0.52 GB) |
| Field Kit | 3,272,540,160 bytes (3.3 GB) | 2,343,387,136 bytes (2.3 GB) |
| Its store | 1.9 GB | 943 MiB (0.99 GB) |

Field Kit then left NVIDIA's driver out of its store (also 2026-11-01, before 0.1.4): 1,713,520,640
bytes (1.7 GB), its store 339 MiB (0.36 GB) in 50 package files.

An installed system's disk is about 2 GB smaller too: pacman's cache no longer holds every
package it was installed from.

### The disk layout

| Part | What archinstall makes |
|---|---|
| Partition table | GPT on UEFI, MBR on BIOS. archinstall 4.5 chooses by the firmware it runs on. On BIOS, GRUB's core image goes in the gap after the MBR. |
| `/boot` | 2 GiB, FAT32, unencrypted. It's the EFI system partition on UEFI. Beside another system: 2 GiB, ext4, in the free space, with the disk's own EFI system partition at `/boot/efi` |
| The rest | btrfs, on LUKS2 unless `--no-encrypt` |
| btrfs subvolumes | `@` for `/`, `@home`, `@log`, `@pkg` and `@.snapshots`; and the data an update's rollback must never touch: `@containers` (`/var/lib/containers`), `@k3s` (`/var/lib/rancher`), `@kubelet` (`/var/lib/kubelet`, each pod's volumes), `@srv` (`/srv`) and `@bromigos-state` (`/var/lib/bromigos/server`, the update history) |
| Boot loader | GRUB, which boots BIOS and UEFI alike and lists the snapshots |
| Kernel | `linux`. bromigOS Server: `linux-lts` first in the boot menu, `linux` beside it (`GRUB_TOP_LEVEL`, `GRUB_DISABLE_SUBMENU`) |

archinstall also installs NetworkManager, PipeWire, zram swap, the bromigOS packages,
snapper, snap-pac, grub-btrfs, inotify-tools and Plymouth. It enables SDDM, Bluetooth,
NetworkManager, snapper's timers and `grub-btrfsd`. There's no desktop profile, because
bromigOS is the desktop.

### Beside Windows

`disks.py probe` reads every disk (as root: `lsblk`, `sfdisk --json`, `blkid`, `os-prober`,
`smartctl`, and for NTFS `ntfscat`, `ntfsls` and `ntfsresize --info`) and decides, per
disk, whether **Install alongside** can be offered:

| On the disk | What it does |
|---|---|
| 20 GB or more unallocated | bromigOS goes in the largest free stretch; nothing is resized |
| An NTFS (or ext4) partition with room to spare | It's shrunk to what it uses plus 10 GB for Windows (5 GB for another system); the slider picks the split, bromigOS at least 20 GB |
| BitLocker on Windows' partition | Never resized. The step says how to turn BitLocker off, or to shrink C: in Windows' Disk Management, which leaves free space bromigOS can use. Free space beside a BitLocker drive is used, after the BitLocker step |
| Windows paused (Fast Startup or hibernation: `hiberfil.sys` says HIBR) | Not resized. The step says how to turn Fast Startup off and shut down fully |
| A file system that wants a check (dirty) | Not resized. Windows' own check first |
| UEFI machine, MBR disk (or BIOS machine, GPT disk) | Not offered: the two couldn't share a boot menu. The step says which boot-menu entry to start the stick from |
| BIOS machine, MBR disk with three or more partitions | Not offered: MBR holds four, and bromigOS needs two |
| No EFI system partition, or one with under 16 MB free | Not offered, with what to do |

On UEFI, GRUB goes in its own folder on the shared EFI system partition (`EFI/GRUB`) with a
firmware boot entry first in the boot order (`removable: false` in archinstall's
`bootloader_config`): Windows' own files, the fallback `EFI/BOOT/BOOTX64.EFI` among them,
are left alone. On BIOS, GRUB goes in the MBR, as for any second system there; os-prober's
entry chainloads Windows' boot sector.

### Reinstalling

`mode = "reinstall"` (**Reinstall bromigOS and keep my files**) is `reinstall.py`'s, around
archinstall's pre-mounted layout:

1. `prepare` unlocks the root, snapshots `@` read-only as `@old-root-DATE`, moves
   `@.snapshots` to `@old-snapshots-DATE`, makes a fresh `@` and `@.snapshots`, moves the
   old kernels aside on `/boot` (`.bromigos-old-kernels/`), and mounts it all at `/mnt`.
   From the snapshot on, `/run/bromigos-iso/reinstall.json` says what it did.
2. archinstall installs into `/mnt` with no boot loader of its own (`--skip-boot`, which
   lets its configuration say `No bootloader`).
3. `finish` brings back the old system's people (user IDs, groups, passwords) and
   `/home`'s snapper configuration; `boot` sets up the disk's unlocking and GRUB; `tidy`
   removes the old kernels' copy.

If anything stops it between 1 and the end of 3, `bromigos-iso-install` runs `undo`: `@`
is made again from `@old-root-DATE` (the restored `fstab` names it by `subvol=`, since its
ID changed), the old snapshots and kernels go back, and the error says the old system is
back. The installed system starts as it did before.

### Editions

**bromigOS (desktop)** installs `archinstall.json`'s packages and sets up the desktop.
**bromigOS Server** has no desktop. Its packages come from its edition file: the
`bromigos-server` package's `/usr/share/bromigos/fieldkit/edition.json` (from Field Kit's
`iso/fieldkit/packages.toml`), else `/usr/share/bromigos/editions/*.json`, else the
medium's stand-in, `/usr/local/share/bromigos-iso/editions/server.json`. The installer
reads `id` (or `name`), `title`, `summary`, `packages`, `services`, `default_target`,
`user_commands`, `skip_desktop_install` (or `desktop: false`), `meta` (a meta package that
replaces `packages` when it's on the medium) and `check_packages`. The boot, disk and
snapshot packages (`answers.py`'s `REQUIRED`) are always added.

A server's first sign-in, at its console or over SSH, opens its welcome tour
(`bromigos welcome-console`, bromigos-core's; Textual in DRIFTGLASS): the network and its
address, SSH (on or off, keys only, a key pasted in), joining the lab
(`bromigos setup homelab --find`), and what's on the server. The installer leaves
`~/.local/state/bromigos/welcome-pending`; `/etc/profile.d/bromigos-welcome.sh` opens the tour
while it's there. The desktop's own tour is `bromigos welcome`.

Each edition installs offline when its packages are in the medium's offline repository:
the full ISO carries both, the small Field Kit stick carries Server. Only the desktop chosen
on the Field Kit stick downloads: the step says how much, offers Wi-Fi, and with no network
explains it and suggests Server or the full stick. `answers.py --online` points archinstall
at Arch's mirrors and `bromigos-iso-install` puts the repositories first in the live
system's `pacman.conf`.

### bromigOS Server's steps

After **What kind of computer is this?** → bromigOS Server, `server.py` splices the
server's own steps into `common.steps_for`'s list: **Role** after the edition, then
**Network**, **Access**, **Storage**, **Encryption** (`unlock`), **Updates** and
**Services** after Where, and no About you, Encryption or Remote access. The graphical
installer's pages are `server_gui.py` (a mixin of `gui.Window`), the text installer's
`server_tui.py` (a mixin of `tui.Installer`), and both read the same model, checks and
words from `server.py`. The plain questions (`plain.py`) ask the same through
`server.plain_steps`.

| Step | What it asks | What it checks |
|---|---|---|
| Role | Lab node, Storage, Home services, Game server, Just a server: hologram cards from the presets file | one is picked |
| Network | the port (wired and connected first; Wi-Fi only is said plainly), DHCP or a fixed address, the server's name, Wake-on-LAN (wired ports whose card supports it), VLAN and bonding under Advanced; the address it will have, big | the address, the prefix (or a netmask), the gateway inside the subnet, each name server, the hostname, the VLAN, a bond of two or more, as you type |
| Access | the admin (`admin` by default) and password; SSH keys only (default), keys or the password (with a warning), or none; keys from the stick's `fieldkit/` folder, pasted, or from `https://github.com/USER.keys` with their fingerprints, used only once confirmed; the `lab` account's key on a Lab node; WireGuard and Tailscale (installed, off unless chosen) | a key for keys only; GitHub's keys confirmed |
| Storage | the other disks (what each loses), one copy or two (RAID1), the shares on a Storage server | RAID1 needs two or more |
| Encryption | the security chip (TPM 2.0, read from `/sys/class/tpm`) unlocking the disk; without one, a passphrase after each restart or no encryption | one is picked |
| Updates | by itself, download and ask, or off; the window (3 to 5 AM by default); notices to the phone | the window's form |
| Services | the role's toggles and extras (Cockpit off, ghost the coding agent off), the apps, a Game server's Pelican panel and image cache | the panel's address |

Since then the server path has grown (`server.py`'s `STEPS`): **Role** takes several roles at
once (Lab node, Storage, Home services, Game server, Media; Just a server alone), merging
their presets, with `[[combos]]` notes from `presets.toml` checked against the hardware;
**Keys** (`secrets`, right after the roles) asks where keys and passwords go; **Reach**
(after Access) asks how the server is reached from anywhere; and **Run** (`services`) is
"What should this server run?". Each step has one live picture beside its controls, or above
them on a narrow screen: `bromigos_glass.py`'s `NetworkMap`, `AccessMap`, `PoolMap`,
`UnlockHolo`, `UpdateDial`, `VaultHolo`, `BudgetHolo`, `Constellation` and `ServerDeck`, and
`bromigos_textual.py`'s `net_map`, `key_cards`, `drives`, `dial`, `pipeline`, `vault` and
`budget`, with plain-character fallbacks for the Linux console.

| Step | What it reads and writes |
|---|---|
| Keys | `bromigos_homelab.secretstore` (bromigos-lab's; `secretstore_stub.py` stands in without it): the lab's Vault (address, then OIDC, AppRole or a one-time wrapped token, never a root token; the policy preview and the server's path; a test), a new OpenBao (the `vault` item; it means a new lab), this server encrypted (systemd-creds, TPM2, a recovery bundle), or sops + age. The choice goes in `/etc/bromigos/secrets.toml` (no values) |
| Reach | `bromigos_homelab.reach` (docs/lab-network.md, "For the installer"): `reach.CHOICES`, `decode()` and `check_wireguard()` before Install, the choice's packages; `bromigos-iso-install` runs `python3 -m bromigos_homelab.reach stage --root /mnt` after the copy. The desktop installer asks it too, before its summary |
| Run | `bromigos_homelab.provcatalog` (bromigos-lab's: `groups`, `resolve`, `conflicts`, `budget`, `recommend(roles, hw, lab)`, `suggest_models`, `fits_item`) over `/usr/share/bromigos/lab/provision-catalogue.toml`, and `localprovision.detect()` for the hardware, with the disk number the disk the apps' data goes to (`provision.app_disk_gb`: the chosen data disks, half of them with two copies, else the system disk; never every disk added up); `provision.py` keeps the same rules for a medium without it. The lab choice (new, join with the pairing, a join bundle or the connection file, none), the catalogue by group with the roles' picks and what they need added, each item's `[item.setup]` as a guided form (show_if, choices with their notes and links, a live `--check`, Bitwarden import beside secret fields), the model, the budget meter |

Secrets never leave memory except into the store: `server_apply.py` stages the typed ones
root-only in `/var/lib/bromigos/secrets/staged.json`, and `bromigos-server-secrets.service`
puts them in the store at the first start (`bromigos lab secrets set ITEM/FIELD`, and
`generate` for the items' own) and shreds the file. The answer file names each one as a
reference, `{secret = "local:gluetun/password"}` (or `vault:`, `sops:`), under
`[server.settings.ITEM]`; a plain value there is refused.

At the first sign-in the Server tour's **Run** step shows the engine's plan
(`bromigos lab provision --local --from-answers /var/log/bromigos/install-answers.toml --plan
--json`) and applies it on **Apply** (`--apply --json`, following `::stage`, `::item`,
`::note` and `::error`). The apply runs as a job (`bromigos activity run`,
[activity.md](activity.md)): it has a unit of its own, so it finishes even when the tour is
closed, and `bromigos activity` shows its items as steps. Someone who isn't root types their
password first. Done and the tour's last page say where the keys live and how to recover
them.

**Ready to install** shows the server's rows (Roles, Server name, Network, Admin, Sign-in,
Remote access, Data disks, Disk encryption, Updates, Services, Lab, Runs, Keys and
passwords, Reach, Kernel) and the Server briefing: a strip of the steps' pictures in
miniature, then `ssh ADMIN@ADDRESS`, big, and its QR (`ssh://ADMIN@ADDRESS`).

**The presets file.** The roles, the service toggles, the apps and every package list are
data: `/usr/share/bromigos/server/presets.toml` (the `bromigos-server` package's, when it
ships one), else the medium's `/usr/local/share/bromigos-iso/server/presets.toml`, or
`BROMIGOS_SERVER_PRESETS`. The manual's [Setting up bromigOS
Server](../manual/src/server-setup.md#the-presets-file) lists its keys.

**What the install does with it.** `common.backend_answers` adds `server.plan()` as the
answers' `server` part: every package, unit, firewall rule set, health check, sysctl and
choice, resolved. `answers.py` gives archinstall `linux-lts` and `linux` and the plan's
packages the medium carries (all of them online), and swaps `podman-docker` for Docker's
engine on a Game server joined to a lab. After archinstall and `bromigos rollback setup`,
`bromigos-iso-install` runs `server_apply.py` ("Setting up the server"), which:

- installs what the medium lacked from Arch's mirrors when it can reach them, else lists
  it in `/etc/bromigos/server/pending-packages` for `bromigos-server-pending.service`;
- writes `/etc/bromigos/server.toml` (bromigos-server's keys and the installer's
  `[roles]`, `[network]`, `[storage]`, `[unlock]`, `[services]`, `[apps]`, `[kernel]`,
  `[remote]`, `[lab]`, `[games]`, `[packages]`);
- writes the NetworkManager profile (DHCP or fixed, Wake-on-LAN, a VLAN or a bond);
- sets sshd's limits (keys only, `MaxAuthTries 3`, `LoginGraceTime 30`, `AllowGroups wheel
  bromigos-ssh`), locks root, and on a Lab node only makes the `lab` account (its key,
  passwordless sudo);
- opens the role's rule sets: bromigos-server's by name, and the ones it doesn't carry in
  `/etc/bromigos/server/nftables.d/50-installer.nft`; without the package, its own table in
  `/etc/nftables.conf`;
- writes the sysctl list, journald's limits and AppArmor on the kernel line; puts
  `linux-lts` first in GRUB;
- makes the data disks btrfs (`mkfs.btrfs -d raid1 -m raid1` for two copies) at
  `/srv/data`, with `shares`, `apps`, `media` and `backups` subvolumes, a monthly scrub,
  hourly snapshots and the SMB and NFS shares on a Storage server;
- mounts the data disks' `apps` subvolume at `/srv/apps` with a second `fstab` line, so
  the apps keep their data on the data disks, and sets the mount point to take no files
  while they're away (`chattr +i`). It does the same for `media` at `/srv/media` (the
  media library) and `backups` at `/srv/backups` (the backups other machines keep here).
  Without data disks, each is a folder on the system disk
  ([server.md](server.md#where-the-apps-keep-their-data));
- enables the role's units the system has (the rest wait in `pending-units`), and leaves
  Tailscale and WireGuard off unless chosen;
- moves the update timer into the window (`bromigos-server-update.timer.d/10-window.conf`)
  or turns it off;
- writes the role's health checks to `/etc/bromigos/server/health.d/`;
- announces `_bromigos-lab._tcp` over mDNS (Find my lab);
- with the security chip: systemd's initramfs (`sd-encrypt`, `rd.luks.options=tpm2-device=auto`),
  no snapshot entries in GRUB (Field Kit rolls back instead), and
  `bromigos-server-tpm-enroll.service`, which enrols the chip at the first start with a
  one-time key in LUKS slot 31 and wipes it.

The Server tour (`bromigos welcome-console`) reads `server.toml` to show the role, the
network and the update facts on its Network, What's here and Done steps.

### Boot parameters

The installers read these from the kernel line, so a boot menu entry can go straight to one
(the menus' direct install entries are Field Kit's and the release's; `iso/test.sh param`
tests each):

| Parameters | What opens |
|---|---|
| `bromigos.install` (or `bromigos.edition=desktop` with it) | The graphical installer on the live desktop, the desktop preselected. On a medium with no login screen (the Field Kit stick), the text installer |
| `bromigos.install bromigos.edition=server` | The text installer on the console, bromigOS Server preselected. The edition step still shows, so it can be changed |
| `bromigos.install bromigos.text`, or `bromigos.install=text` | The text installer, whichever edition |
| `bromigos.answers=PATH` | The [answer file](#answer-files) to use: the install runs by itself after a 10-second countdown with **Cancel** |
| `accessibility=on` | The text installer asks its questions one at a time, for the screen reader (the speech entry adds `bromigos.install=text bromigos.voice=off systemd.unit=multi-user.target`) |
| `bromigos.voice=on` | VECTOR's voice guide on from the start, for that boot ([VECTOR's voice](#vectors-voice)) |
| `bromigos.voice=off` | VECTOR's voice guide off for that boot |

When the text installer is asked for on a medium with a desktop, the login screen steps
aside for that boot (`systemctl mask --runtime display-manager.service`), so it has the
console. The desktop edition chosen on the small Field Kit stick downloads what isn't on it
([Editions](#editions)).

### Answer files

An answer file installs with no questions. The installer looks for one at
`bromigos.answers=PATH` on the kernel line (a file, or a path on the stick), else at
`bromigos/install.toml` or `fieldkit/install.toml` on a USB partition. It shows a
10-second countdown with **Cancel** first (`countdown = 0` skips it). Every install keeps its
own answers, without secrets, in `/var/log/bromigos/install-answers.toml`: add the password
and it's an answer file.

```toml
[install]
edition = "desktop"          # or "server"
locale = "en_US"
timezone = "America/Los_Angeles"
keyboard = "us"              # an id from bromigos_installer/common.py's KEYBOARDS
disk = "/dev/nvme0n1"
mode = "alongside"           # or "erase"
bromigos_bytes = 68719476736 # alongside, when it shrinks: bromigOS's share
full_name = "Alex Rivera"
user = "alex"
hostname = "alex-pc"
password = "…"               # never written back out
encrypt = true
separate_passphrase = false
passphrase = "…"             # with separate_passphrase
ssh = false                  # Server: ssh, ssh_password, ssh_keys = ["ssh-ed25519 …"],
firewall = true              # firewall, auto_updates
auto_updates = true
countdown = 10
```

Three keys keep one file to one machine and one disk, for an install nobody watches:

- `disk_model` names the disk by its model instead of `disk`'s path (they go alone). It's a
  pattern: `*` and `?` as in a shell, letter case ignored. The installer installs only when
  exactly one disk matches. A path like `/dev/nvme0n1` can name a different disk on the next
  boot; a model can't.
- `cpu_model` installs only on a computer whose processor matches, the same way. A word with
  no `*` matches anywhere in the name, so `"9955HX"` matches "AMD Ryzen 9 9955HX 16-Core
  Processor" (`/proc/cpuinfo`'s `model name`).
- `advanced = { fs = "btrfs", kernel = "linux-lts", zram = false }` is the Advanced box:
  the file system (`btrfs` or `ext4`), the kernel (`linux`, `linux-lts` or `linux-zen`)
  and whether there's compressed swap in memory (zram).

When an answer file's install is done, the installer restarts the computer by itself
after `common.AUTO_RESTART_SECONDS` (10), with **Stay here** to stop it; `restart = false`
in the file waits on the last page instead.

`common.auto_check` checks the computer, then resolves the disk, before the countdown. When
either doesn't match, nothing changes and the installer asks its questions instead, saying
why. The kept answers keep `disk_model`, not the path it found.

bromigOS Server's steps go in a `[server]` table (in the flat YAML form, `server.KEY:`
lines): `role`, `interface`, `method`, `address`, `prefix`, `gateway`, `dns`,
`wake_on_lan`, `vlan`, `bond`, `ssh_mode`, `github` (fetched during the countdown) or
`github_keys`, `lab_key`, `tailscale`, `wireguard`, `data_disks`, `data_layout`, `unlock`,
`update_mode`, `update_window`, `notify_phone`, `services`, `services_off`, `apps`,
`pelican_url`, `registry_mirror`. `server.from_answer_file` checks them the way the steps
do. The medium carries an example per role in
`/usr/local/share/bromigos-iso/server/examples/`; the manual's [Setting up bromigOS
Server](../manual/src/server-setup.md#answer-files) shows them.

The same keys work as flat YAML (`install.yaml`, `key: value` per line).
`common.read_answer_file` checks it and says, in plain words, what's wrong.

### Installer options

| Option | What it does |
|---|---|
| `--answers FILE` | The installers' answers (JSON): what the graphical and text installers run |
| `--text`, `--plain` | The text installer, or its plain questions (a screen reader's) |
| `--menu` | With `--config`: opens archinstall's menu, filled in, before it installs |
| `--repo URL` | The repository the installed system updates from. The default is the medium's. |
| `--channel NAME` | `stable`, `rc` or `edge`. The default is the medium's. |
| `--ca FILE` | That repository's CA certificate, if it has its own |
| `--with PKG` | An optional package, such as `herdr`. Repeat it for more. |
| `--ssh-key FILE` | Authorises this public key for the new user and enables sshd |
| `--no-reboot` | Stays on the live system when it's done |
| `--dry-run` | Says what it would do |

### Unattended installs

```bash
sudo bromigos-iso-install --config <config.json> --creds <creds.json>
```

These are archinstall's own config and credentials files. `answers.py` writes them, and
the test harness uses it:

```bash
python3 /usr/local/lib/bromigos-iso/answers.py --disk /dev/sda --user <name> \
    --password <password> --out <dir>
```

It also takes `--no-encrypt`, `--passphrase`, `--hostname`, `--keymap`, `--timezone`,
`--locale`, `--firmware uefi|bios`, `--ssh`, `--root-gib N`, `--alongside [--esp DEV]`,
`--edition FILE`, `--online`, and `--answers FILE` (the installers' JSON).

Encryption follows the config. With `disk_encryption` in the config and
`encryption_password` in the credentials, the root is LUKS. Without them, it's plain
btrfs. So an unattended install is always explicit about it.

### Why archinstall

archinstall already handles disks, LUKS, btrfs, boot loaders, locales and users well,
and it's maintained alongside Arch. `bromigos install` already does everything bromigOS
needs. So the medium only joins the two, and asks its questions in plain words. Its code
is `/usr/local/lib/bromigos-iso/bromigos_installer/`: `common.py` (the steps, words and
checks both installers share), `disks.py` (the disks and making room), `backend.py` (running
the install), `gui.py` (and `look.py`, its Ghost UI stylesheet), `tui.py`, `plain.py`,
`welcome.py` (the live desktop's card), `copyroot.py` (the copy) and `progress.py`. archinstall has no copy of its own; its plugin
hook for package steps (`on_pacstrap`) is where `archinstall_copy.py` copies the live
system, so the rest of archinstall's install runs as it always has. The text installer's DRIFTGLASS look is bromigos-core's
`lib/bromigos_textual.py` (the theme's palette in truecolour, a 16-colour mapping on a bare
console, and the Emitter, Sweep and Reading widgets).
archinstall's own menu offers encryption only inside its own disk flow, and a silent run
from a filled-in config keeps the install to what was answered.

## Building it

`mkarchiso` runs as root in a chroot, so the build runs in a privileged `archlinux`
container. Nothing is installed on the machine that runs it. You need Docker.

```bash
iso/build.sh --repo <repo> [--channel stable|rc|edge] [--ca <ca.pem>]
```

`<repo>` is the package repository's base URL, which must be reachable from the build
machine. The medium remembers it as the installed system's repository, unless
`--medium-repo` names another.

| Option | What it does |
|---|---|
| `--medium-repo URL` | The repository the medium names for the installed system, when it isn't the one the build downloads from: a build that reads a private copy of the channels, say, for a medium that names the public repository. `--ca` then stays in the build and isn't put on the medium. |
| `--version V` | The medium's version, in its file name (`bromigos-V-x86_64.iso`). The default is the build's date. |
| `--channel NAME` | Which channel's packages go on the medium, and which channel the installed system follows. The default is `stable`. |
| `--ca FILE` | The repository's CA certificate, if it has its own. It goes on the medium too, unless `--medium-repo` names another repository. |
| `--hosts "IP NAME"` | The repository host's address, when DNS doesn't give it |
| `--out DIR` | Where the ISO goes. The default is `~/.cache/bromigos-iso`; on a workstation, give a directory on a disk with room (about 20 GB). |
| `--profile DIR` | Another profile, a directory of `iso/` with its own `profiledef.sh`, such as the Field Kit's. The default is `profile`, the desktop medium. |
| `--secureboot-key FILE`, `--secureboot-cert FILE` | Signs the medium for Secure Boot with this key ([secureboot.md](secureboot.md)). Without them, the medium starts only with Secure Boot off. |
| `--test-key FILE` | Makes a test build (below) |
| `--keep-work` | Keeps mkarchiso's work directory, to look inside the image |
| `--edition E` | `desktop` (the default) or `fieldkit`: Field Kit, to fix any computer, run your lab and install a server ([fieldkit.md](fieldkit.md#building-it)) |
| `--local-repo DIR` | A dev build: this checkout's own packages (`packaging/dev-repo.sh`'s, unsigned) in place of `[bromigos]`'s. For tests only; `check-medium.sh` refuses it (unless `--dev-build`: a pull request's medium, above) |

The result is `<out>/bromigos-<version>-x86_64.iso` and its `.sha256`, owned by whoever
ran the build. Package downloads are cached in `<out>/cache`, so a rebuild downloads only
what changed.

What the build does, in the container:

1. Installs archiso, and trusts the repository: its CA, and its key, which must match
   `packaging/keys/bromigos.asc`.
2. Copies releng and lays `iso/profile/` over it. releng's systemd-boot entries are
   removed, because `uefi.grub` replaces them.
3. Renders the boot menus' pictures and fonts into the profile, with
   `settings/grub/build-grub-theme.py --medium` and `iso/syslinux-theme.py`.
4. Resolves every package it needs against an empty root, so every dependency is
   included, down to glibc. That's `packages.x86_64`, plus what an install adds:
   `archinstall.json`'s packages, what archinstall installs by itself, and every package
   `bromigos hw` can plan for any GPU. The last list sits after a `# bromigos hw:` comment
   in `packages.x86_64`, and a test keeps it in step with `hw.rs`.
5. Downloads and verifies them all, lays them out as the offline repository with
   `repo-add`, and points the build's `pacman.conf` at it. It lists the profile's own
   files (`copy/overlay.txt`), for an install to remove again.
6. With a Secure Boot key: fetches shim and checks it against its pins, and makes a copy
   of `mkarchiso` that signs the kernel and puts shim, the signed GRUB and the
   certificate on the medium ([secureboot.md](secureboot.md#the-medium)).
7. Runs `mkarchiso`. Its customize script saves `/etc` first (`copyroot.py prep-begin`).
   At its end, `copyroot.py prep-finish` has fontconfig list every font again, and stops
   the build if a package's fonts aren't in the list. With the build's fixed date,
   fontconfig 2.19.0 and later leave out fonts that came after a folder's first listing.
   The log says whether the list was short. Then it sorts the profile's files into those to remove
   and those to put back from their package, and keeps the packages whose files the image
   lacks. Then it deletes from the store every package file the image has installed. The
   databases keep their entries. The build log ends with the sizes: the squashfs, the
   store inside it, and the medium.

The squashfs is compressed with zstd at level 19 in 1 MiB blocks, not releng's xz. Field
Kit uses the same settings. The offline store (a sixth of the desktop image, nearly half
of Field Kit's) is already zstd, so no setting shrinks it. On v0.1.3's live system, without
the offline repository:

| Setting | Live system packed | Build time (16 threads) | Unpacking `/usr/lib` (2.7 GiB, one thread) |
|---|---:|---:|---:|
| zstd level 6 (until 2026-10-31) | 2,476 MB | 18 s | 2.8 s |
| zstd level 19 | 2,332 MB | 201 s | 3.2 s |
| xz, x86 filter (releng's) | 2,224 MB | 353 s | 18.7 s |

zstd unpacks nearly as fast at level 19 as at level 6, so level 19 costs mostly build
time. xz packs about 5% smaller again, but unpacks about six times slower, which slows the
live boot and every program's first start.

**A test build** (`--test-key FILE`) lets that SSH key sign in as the live user, adds a
serial console, and labels the medium `BROMIGOS_TEST`. Build a medium for people without
it. sshd runs on every medium, as on Arch's own, but nobody can sign in over it: `live`
and `root` have empty passwords, which sshd refuses, and only a test build has a key.

### What CI checks

`.github/workflows/iso-check.yml` checks the profile on every change to it:

- shellcheck on the scripts;
- the files `profiledef.sh` names;
- archinstall parsing the config, including GRUB, the snapshot packages and `grub-btrfsd`;
- `answers.py`'s layouts (BIOS encrypted and UEFI plain) parsing as archinstall's
  `DiskLayoutConfiguration`;
- `hardware.py` merging a hardware plan into a config;
- the voice guide: every line has a clip that says its words, and the player's choices
  (`tests/voice-guide`, `tools/voice/make-clips.py --check`);
- the package list resolving against Arch's repositories, and bromigOS's when the runner
  has `ISO_REPO_URL` and `ISO_REPO_CA`.

`iso-check` doesn't build the image. `.github/workflows/iso.yml` does, for every release,
every week and by hand ([A release's ISO](#a-releases-iso)).

## A release's ISO

Every stable release gets its ISO from CI, with nobody at a workstation:
`.github/workflows/iso.yml`. It's an ordinary build with three differences: it carries
the `stable` channel, it names the public repository, and it has no test key.

### Where it finds packages

- **Installing** reads only the medium: the live system it copies, and the offline
  repository for the rest. It works with no network.
- **Updating** the installed system reads the repository the medium names
  (`/etc/bromigos-iso/repo.url`). For a release that's the public repository,
  `https://pkgs.bromigos.org`, as `install.sh`'s `PUBLIC_REPO` ([public.md](public.md)).
  The build downloads from the same address, so it needs no CA and no private access.

The first v0.1.2 ISO, published on 2026-10-09 before the repository went public, named
the bucket's r2.dev address instead. It was replaced on 2026-10-10. Machines installed
from it move to `pkgs.bromigos.org` on an update, through a migration
([public.md](public.md#the-r2dev-address)).

### What CI does with it

The workflow starts when `packages.yml` has published a `vX.Y.Z` tag's stable channel
(`release-promote` pushes the tag; [release.md](release.md)), so the ISO takes the
release's packages. For each profile under `iso/` (a directory with a `profiledef.sh`:
the desktop medium, and the Field Kit once it's there), side by side:

1. **Build** from the tag, from the public repository, with `iso/build.sh`, signed for
   Secure Boot with bromigOS's key.
2. **Check what's on it** with `iso/check-medium.sh` (below).
3. **Test it** with `iso/ci-test.sh`, in an archlinux container with KVM. The desktop
   medium: UEFI with the network, an encrypted install, the installed system, its first
   update and rollback (to the other channel, with one package made a version behind first,
   so the update changes something even on a release's day, when edge is the release);
   then BIOS with no network and a plain install. Then the medium
   once more with Secure Boot on, an install from it that starts with Secure Boot on (its
   key enrolled in MokManager, a kernel update, a Unified Kernel Image), and one beside a
   stand-in Windows ([secureboot.md](secureboot.md#testing-it)). A profile with no installer boots to its menu on UEFI and
   BIOS, then runs its own `ci-test.sh` if it has one.

   The desktop medium's chains of steps are **lanes**: the UEFI install, the BIOS install,
   the text installer entry, Secure Boot's medium and install, and its install beside
   Windows. Each has its own VM, directory, ports and log, and needs nothing of another's;
   the install beside Windows starts from the firmware variables the Secure Boot lane saves
   after its first start, and waits for those. So they run side by side, as many as the
   runner holds: its available memory less 1.5 GiB, divided by a VM's 6144 MiB, and half its
   CPUs at most. That is two on GitHub's hosted runner (4 CPUs, 16 GB); a bigger runner
   takes more, all five with about 32 GiB available and 10 CPUs. Each lane's output is kept in `lane-NAME.log` and printed in the same
   order as before once all are done, with a line as each starts and ends and each lane's
   seconds at the end. `--jobs N` (or `BROMIGOS_ISOTEST_JOBS`) sets the number; `--jobs 1`
   runs them one after another, each step's output as it comes, as every run did until
   2026-11-09 (40 of a release's 57 minutes). A runner in a container with a memory limit
   sees its machine's memory, not its own: give it `BROMIGOS_ISOTEST_JOBS`, or its memory in
   `BROMIGOS_ISOTEST_AVAIL_MIB`. Off a CI runner the number is what the shared test-VM budget
   takes (`test/vm/vm-keeper.py`: 8 GiB and 4 CPUs together, so one VM of the default size),
   whatever was asked for. The lanes' own test is `iso/test/test_ci_lanes.py`, with a
   stand-in for `iso/test.sh`: no VM.
4. **Sign it** with the package signing key (a detached, armoured `.sig`), and check the
   signature against `packaging/keys/bromigos.asc` alone.
5. **Publish it**: the ISO as one file, its `.sha256`, `.sig` and `.json`, into the
   version's folder of the public bucket. Then it downloads it back from
   `https://pkgs.bromigos.org`, as anyone would, and checks the checksum.
6. **Point at it**: `iso/latest.json` names the ISOs of the newest version that has the
   desktop medium, the versions past
   the newest three are removed, and the GitHub Release's `ISO:` line gets the links, sizes
   and checksums (`iso/release-notes.py`). The Download page reads `latest.json` and
   follows it within the hour.

The tests' screenshots and output are the run's artifact, `iso-tests-<profile>`. Nothing
is published unless every step before it passed.

Steps 1 to 5 run once per profile, each on its own; step 6 (the `finish` job) runs once,
after them. When one build fails, the other still publishes its ISO, and `finish` still
runs if the desktop medium is published whole (its `.json`, and the ISO downloaded again
with that checksum): Field Kit failing moves `latest.json` and the Release's `ISO:` line to
the new version with the desktop's ISO alone. The desktop's failing leaves `latest.json`
on the version before: `iso/publish.sh pointers` points it at the newest version that has
the desktop medium, so no later run moves it to a version with Field Kit alone, and
retention never removes the version it names. The run is still marked failed; re-running its failed jobs (`gh run rerun RUN --failed`)
builds the missing ISO and runs `finish` again, which lists both.

**On every push to main** that changes `iso/`, `server/`, `board/`, `homelab/` or this
workflow, it does the same as for a pull request (below), from that commit, measured against
main before the push, and publishes nothing. Those folders are what the media's VM checks
test, so a merge that breaks one is seen the day it lands. Before this, main ran the ISO only
for a release, and a check that #140 broke went unseen until #142 touched `iso/`. A change to
the docs alone doesn't start it. When pushes come in a row, the newest one's run goes on and
the older ones stop.

**On a pull request** that changes `iso/` or this workflow, it builds, checks and tests the
same way and publishes nothing. Its medium has the **edge** channel's packages (main's, which
the pull request goes into), and before the build `iso/ci-local-packages.sh` builds, from the
pull request itself, every package that edge doesn't have yet or that the pull request
changes. Those go in as a local repository (`iso/build.sh --local-repo`), ahead of edge's;
a package that doesn't build there falls back to edge's, if edge has it. So a pull request
that adds a package and puts it on a medium is tested with it, instead of failing because
the channel doesn't have it yet. Such a medium is a dev build, and `check-medium.sh
--dev-build` says so instead of failing; every other check still runs. Its tests
(`ci-test.sh --dev-build`) are the same but for the installed system's first update and
rollback: no channel is sure to be newer than a pull request's packages. A build by hand that
publishes nothing does the same with its channel. A published medium never does: it only
carries the channel's signed packages.

It runs on GitHub's hosted runner: the repository is public, so it costs nothing, and the
runner has Docker, KVM and, once the job clears its unused toolchains, the ~30 GB the
build and a test VM need at once. `CI_RUNNER_ISO` can name another runner; it must be one
that only this workflow can use, because a public repository's pull requests must never
reach a homelab runner ([public.md](public.md)).

**By hand** (Actions, iso, Run workflow):

| Input | What it does |
|---|---|
| `channel` | `stable`, a release's ISO; or `edge`, the edge channel's |
| `tag` | The release, for `stable`. Empty: the newest |
| `ref` | Build from this ref's `iso/` instead of the tag's: a fix made after the release, as v0.1.2's was. The packages are still the channel's |
| `publish` | Off: build, check and test only. Only a run on main publishes; a branch is built by a run on that branch, with this off |
| `tests` | Off only to publish again a medium already tested |
| `import_release_parts` | Moves an ISO attached to a GitHub Release in parts (v0.1.2's) into the bucket, verified, and removes the parts |

```bash
gh workflow run iso -R bromigos-org/bromigOS -f channel=stable -f tag=v0.1.3 -f ref=main
gh workflow run iso -R bromigos-org/bromigOS --ref <branch> -f channel=edge -f publish=false -f ref=<branch>
```

**Edge** is built every Monday from main, from the edge channel, and kept alone: each one
replaces the last. **Pull requests** that change the pipeline build, check and test it, and
publish nothing.

### Where the ISO lives

In the public bucket, `bromigos-pkgs`, beside the packages
([public.md](public.md)). R2 charges nothing for downloads, and takes the 3.2 GB ISO as one
object, which GitHub's Releases (2 GiB a file) couldn't.

```text
https://pkgs.bromigos.org/iso/
  latest.json                                  the index.json of the newest stable version with the desktop
  0.1.4/
    bromigos-0.1.4-x86_64.iso                  the desktop medium (live and installer)
    bromigos-0.1.4-x86_64.iso.sha256 .sig .json
    bromigos-fieldkit-0.1.4-x86_64.iso         Field Kit (+ .sha256 .sig .json); 0.1.3 and older have none
    index.json                                 every ISO of the version
  edge/
    latest.json
    2026.11.02/bromigos-2026.11.02-x86_64.iso  the newest edge build only (and its Field Kit)
```

Each ISO's `.json`, and the `isos` of `index.json` and `latest.json`, give its `edition`
(`bromigos`, `bromigos-fieldkit`), `file`, `version`, `tag`, `size`, `sha256`, `url`,
`sha256_url`, `sig_url`, `secure_boot`, `secure_boot_installed` (its installer sets the
installed system up for Secure Boot: the stick carries `SECURE_BOOT.txt`) and when it was
built and published.

**What's kept:** the newest three stable versions, and the newest edge build. Older
releases' ISOs are removed from the bucket when a fourth is published. At about 5.5 GB a version (the
desktop medium and Field Kit) that's under 20 GB, well under a dollar a month of R2 storage. To keep a version longer, copy it
elsewhere first, or give `iso/publish.sh pointers --keep N`.

### Checking what's on it

`iso/check-medium.sh` unpacks the ISO (the squashfs in an unprivileged container, as
you) and checks:

- the repository the medium names and its channel;
- no CA, no test key, no `authorized_keys`, no serial console, no `BROMIGOS_TEST` label;
- no package with a proprietary licence in the offline repository, or installed in the
  live system an install copies (its pacman database), except Bromigos Inc's own BRODEC
  packages (`brodec-machine`, which Field Kit carries, and `brodec-desktop`): ours to give,
  and published in the public repository. Anyone else's (`1password`) never is;
- the copy's manifest and `/etc` baseline are there;
- the privacy guard (`iso/test/medium-privacy.py`), with the repository's own rules.
  Every text file and file name is checked for the lab's own names (the private
  overlay, `PRIVACY_PATTERNS`, the hashed internal words). bromigOS's files also get
  the whole guard: private addresses, internal host names, MAC addresses and token
  shapes. Arch's packages hit a few everyday words; the report shows those apart;
- the pictures bromigOS puts on it, listed for you to look at: no likeness
  ([ASSETS.md](ASSETS.md)).

```bash
iso/check-medium.sh <iso> --keep <dir>
```

The repository it must name is `install.sh`'s `PUBLIC_REPO` (`--repo` gives another).
A finding in bromigOS's files is fixed where it comes from, then the ISO is built
again. A finding in a package that's already published (a release's, which can't change)
and judged harmless goes in `iso/test/privacy-accepted.txt`, exactly as the guard prints
it, with why. Its path names the package's version, so it never covers a later build.

### Making one by hand

The same steps, on a workstation with Docker and KVM, if CI can't:

```bash
git worktree add ../bromigos-v0.1.3 v0.1.3
../bromigos-v0.1.3/iso/build.sh --repo https://pkgs.bromigos.org \
    --medium-repo https://pkgs.bromigos.org --channel stable --version 0.1.3 \
    --out <dir> [--secureboot-key <key> --secureboot-cert <cert>]
iso/check-medium.sh <dir>/bromigos-0.1.3-x86_64.iso --keep <dir>/check
iso/ci-test.sh <dir>/bromigos-0.1.3-x86_64.iso --out <dir>/tests [--secureboot-cert <cert> [--secureboot-package <pkg>]]
iso/publish.sh sign <dir>/bromigos-0.1.3-x86_64.iso
iso/publish.sh upload <dir>/bromigos-0.1.3-x86_64.iso --channel stable --tag v0.1.3
iso/publish.sh pointers --channel stable --out <dir>/index
iso/release-notes.py --tag v0.1.3 --index <dir>/index/0.1.3/index.json
```

`publish.sh` records in the ISO's `.json` the commit the medium was built from: the tag's,
when the checkout has the tag, or `--commit SHA`; a `--commit` that isn't the tag's is refused.
It reads the bucket's and the signing key's secrets from the environment (its header lists them); the Secure Boot key is in the deployment's secret store
([secureboot.md](secureboot.md#the-key)).

### Downloading it

The [Download page](https://bromigos.org/download) has the newest one, with the steps to
put it on a USB stick from Windows, macOS or Linux and to start a PC from it. The newest
release, from a terminal, and checking it (`https://pkgs.bromigos.org/iso/latest.json` names
the newest images; a given release is at
`https://pkgs.bromigos.org/iso/<version>/bromigos-<version>-x86_64.iso`):

```bash
url=$(curl -fsSL https://pkgs.bromigos.org/iso/latest.json | jq -r '.isos[] | select(.edition == "bromigos") | .url')
curl -fLO "$url" -fLO "$url.sha256" -fLO "$url.sig"
iso=${url##*/}
sha256sum -c "$iso.sha256"
gpg --import bromigos.asc        # packaging/keys/bromigos.asc
gpg --verify "$iso.sig" "$iso"
```

If balenaEtcher refuses the image with "requestMetadata is not a function", that's a bug in
Etcher ([etcher#4150](https://github.com/balena-io/etcher/issues/4150)), not the download:
use Rufus in DD Image mode on Windows, and `dd`, GNOME Disks or Ventoy on macOS or Linux
([the manual's steps](../manual/src/install.md#3-make-the-usb-stick)).

The key's fingerprint is `393E 7D54 F7DE 58FE 75B9 7214 947C 9D61 93D3 DD8B`
([public.md](public.md#the-signing-key)).

## Testing it

For a visual review, run `tools/screenshots/install-pictures.sh pictures --review --size 1600x1000`.
It draws six PNGs in `pictures`: guidance, computer kind and disk choice for Desktop,
then role, network and the last step for Server. It asks for dark mode at 96 DPI.
Leave out `--size` for 1280×800. It needs Weston, the Python bindings for GTK 4
and libadwaita, and an icon theme with SVG support (Adwaita and librsvg). If the theme
lacks the Larger text icon, the installer uses its zoom-in icon. The command needs no
built ISO or Field Kit and never installs pictures in the manual.

To see the graphical installer without booting a medium, draw its steps in a headless
Weston session. These commands use recorded disks and never change them:

```bash
iso/test/installer/render-gui.sh pictures/desktop
BROMIGOS_INSTALLER_RENDER_ONLY=server- iso/test/installer/render-gui.sh pictures/server --probe iso/test/installer/fixtures/probe-server.json
```

`BROMIGOS_INSTALLER_RENDER_ONLY` selects steps by name prefix. An unmatched prefix or
a missing picture fails the run. The renderer checks the whole selection before replacing
the pictures. In a reused folder, take only the `rendered gui-STEP.png` lines from a
successful run as the list of new pictures. Other files stay in place.

**Compare the two installer styles.** Run this example twice, once from the root of
each checkout: `9b2bbf72^` (just before the rounded Ghost UI) and `main`. It prints
the revision and a fresh folder for each set. Compare these eight pictures per set.
Leave out the extra variants that the `done` and `server-role` prefixes draw.

| Step | Desktop (`probe-windows-uefi.json`) | Server (`probe-server.json`) |
|---|---|---|
| Welcome | `gui-welcome.png` | `gui-welcome.png` with Server selected |
| Settings | `gui-keyboard.png` | `gui-server-role.png` |
| Progress | `gui-install.png` | `gui-server-install.png` |
| Finish | `gui-done.png` | `gui-server-done.png` |

Use the same Geist and Geist Mono fonts in both checkouts. The example sets dark mode
and 96 DPI. For the emblem on Welcome, use the Plymouth theme from `bromigos-settings`.
Without its ring and flame, the installer draws a circle.

Welcome comes **before** the edition choice. The Server disk sample alone won't select
Server. For that picture only, a temporary copy of the script runs the installer with
a sample Server boot option. It changes neither the boot menu nor the checkout.

```bash
(
set -eu
unset DISPLAY WAYLAND_DISPLAY
inst=iso/test/installer
rev=$(git rev-parse --short HEAD)
pics=$(mktemp -d "${TMPDIR:-/tmp}/installer-$rev.XXXXXXXX")
echo "Pictures: $pics"
export XDG_CONFIG_HOME="$pics/config" ADW_DEBUG_COLOR_SCHEME=prefer-dark
mkdir -p "$XDG_CONFIG_HOME/gtk-4.0"
printf '[Settings]\ngtk-xft-dpi=98304\n' >"$XDG_CONFIG_HOME/gtk-4.0/settings.ini"
for step in welcome keyboard install 'done'; do
    BROMIGOS_INSTALLER_RENDER_ONLY=$step "$inst/render-gui.sh" "$pics/desktop" --size 1600x1000
done
probe=$inst/fixtures/probe-server.json
for step in server-role server-install server-done; do
    BROMIGOS_INSTALLER_RENDER_ONLY=$step "$inst/render-gui.sh" "$pics/server" --size 1600x1000 --probe "$probe"
done
sed -e 's|^here=.*|here=iso/test/installer|' -e 's|python3 -m bromigos_installer.gui|python3 -|' \
    "$inst/render-gui.sh" >"$pics/welcome.sh"
BROMIGOS_INSTALLER_RENDER_ONLY=welcome bash "$pics/welcome.sh" "$pics/server" \
    --size 1600x1000 --probe "$probe" <<'PY'
from unittest.mock import patch
from bromigos_installer import common, gui
with patch.object(common, "cmdline", autospec=True, return_value=["bromigos.edition=server"]):
    assert common.defaults()["edition"] == "server"
    raise SystemExit(gui.main())
PY
for image in "$pics"/desktop/gui-{welcome,keyboard,install,done}.png \
             "$pics"/server/gui-{welcome,server-role,server-install,server-done}.png; do
    [[ -s $image ]] || { echo "Missing picture: $image" >&2; exit 1; }
done
)
```

Check the Server Welcome step list for **Role** and **Keys**. On the medium, the
Server boot entry opens the text installer, not this graphical preview.

Compare the selected step, the settings rows and **Restart now**. On `main` the desktop
uses rounded corners and sentence case for page headings. Server keeps square
controls and upper-case headings. In the Server role diagram, `main` puts the full
labels below the icons. Compare the progress rings at 41% on the desktop and 57% on
Server. The desktop's 52% is for the copy step alone.

`iso/test.sh` boots a medium in QEMU, headless. It saves screenshots through QEMU's
monitor into `~/.cache/bromigos-isotest/shots/` and never opens a window. The VM has
6 GB of memory, 4 CPUs, virtio-vga with Mesa's software renderer, a USB tablet so it can
click, and a 40 GB disk.

The VM stops when the session that started it ends, as the fresh-machine test's does
([install.md](install.md#the-fresh-machine-test)). `BROMIGOS_VM_OWNER=none` keeps it
running until `down`. Its keeper logs to `~/.cache/bromigos-isotest/keeper.log`.

```bash
iso/test.sh boot --iso ~/.cache/bromigos-iso/bromigos-*.iso --firmware uefi
iso/test.sh install --repo <repo> --ca <ca.pem>
iso/test.sh boot-disk --firmware uefi
iso/test.sh menu --firmware uefi install
iso/test.sh grub <name> down,down,ret
iso/test.sh destroy
```

| Command | What it does |
|---|---|
| `boot` | Boots the medium (`--firmware uefi` or `bios`), waits for the live desktop over SSH, takes a screenshot and runs `test/live-checks.sh` |
| `install` | Installs onto the VM's disk, unattended, over SSH. Encrypted by default; `--no-encrypt` for plain btrfs. |
| `boot-disk` | Boots the installed system, types the passphrase and signs in, takes screenshots, and runs the installed-system checks. Then it runs the first update and rolls it back. |
| `menu ENTRY` | Saves the medium's boot menu, then boots one entry and checks it |
| `grub NAME [KEYS]` | Boots the installed disk to its GRUB menu, presses KEYS, and saves the screen as `shots/grub-NAME.png` |
| `up` | From that menu, boots the default entry, types the passphrase and waits for SSH |
| `shot NAME`, `ssh [cmd…]`, `down`, `destroy` | A screenshot, a command in the VM, power off, or delete the VM |

More about each:

- **`menu ENTRY`** waits for the boot menu with `test/screen-wait.py`, which watches the
  VM's screen until a selection bar shows. ENTRY is `live`, `install`, `safe`, `text`,
  `speech`, `memtest`, or `disk` (after an install, the installed system's GRUB); the last
  four are behind the menu's "More options", which the test opens first. Each check's
  result goes in `menu-ENTRY-FIRMWARE.out`. `BROMIGOS_ISOTEST_VGA` picks the display
  device; the default is `virtio-vga`.
- **`menu text`** also looks at the console: the text installer must be on tty1's screen
  (`screen-wait.py --green`: its frame and words in the console's green), and Ctrl+N must
  change the top line's step. That it's running isn't enough. On 0.1.4 and 0.1.5 it ran
  with its screen in the journal (the unit's `StandardError=journal`; Textual draws on
  standard error) and tty1 stayed black. CI runs `menu text` on every desktop medium, on
  UEFI. `test/installer/test_text_console.py` checks the unit and the console script
  without a VM: an installer that stops with an error leaves its words on the screen,
  with Enter (again), S (a shell), R (restart) and P (off).
- **`boot`** works with any medium. A test build has the harness's key. Any other medium
  gets it from a cloud-init seed (`DIR/seed.iso`, a second CD labelled `CIDATA`), which
  releng's cloud-init reads as on Arch's own medium. So a release's medium is tested as
  it was built.
- **`boot`'s live checks** cover Hyprland, the bar, the panels (widgets), the live layer,
  SDDM, the theme, the splash theme, the offline repository, pacman resolving `bromigos`
  from it, bromigOS's key being trusted, and the installer.
- **`gui-type`** drives the graphical installer on the live desktop as a person does: QMP
  moves the VM's tablet pointer and presses its keys. It clicks Continue up to About you,
  clicks each field and types into it, goes from one to the next with Tab, and checks what
  the window holds through `test/installer/guiwatch.py` (the installer's own code, watched
  from inside). Nothing is installed. `gui-install` fills the fields with `set_text()`, so
  it passed on 0.1.4 and 0.1.5, where no field took typing: a focus grab that never
  stopped took the focus back to Continue. It also checks the welcome card: the one that
  was open goes when the installer opens, one started late closes by itself, and the
  installer stays full screen. `test/installer/test_card_and_installer.py` checks the same
  with no VM, on a session bus and a headless weston of its own. CI runs `gui-type` on
  every desktop medium.
- **`install`** has the medium's own `answers.py` write the files for `/dev/vda`. The
  test user is `tester`, with the password `tester`, sshd and the test key. The
  passphrase is the password. After installing, it records what the new system got while
  it's still mounted (`install-state.out`). Then it unmounts, closes the LUKS mapping and
  powers the VM off. Killing QEMU instead once lost the last minute's writes.
- **`boot-disk`** types the passphrase through QMP (skipped for a plain install), clicks
  the account at the login screen and types the password. Over SSH, it runs the live
  checks in their installed-system mode, plus `test/vm/checks.sh` from the fresh-machine
  test ([install.md](install.md#the-fresh-machine-test)). Those include the copy's: `pacman
  -Qk` finds every package's files, and nothing of the live system's own is left (the live
  user, the autologin, the installer, the store, archiso's hooks and packages, releng's
  live services); the machine ID and pacman keyring are the system's own, and root's
  account is a fresh system's.
- **The first update** goes to the other channel (`--update-channel NAME`), because a
  transaction is what makes snapshots, and the medium's own channel may have nothing
  newer. From a `stable` medium it runs `bromigos update --channel edge`. From an `edge`
  medium it runs `--channel stable` after `sudo pacman -Sy`. That tests a move to an older
  channel, which once failed with "signature is invalid". Then `live-checks.sh updated`
  checks the channel, the snapshot pair, the snapshots in `grub-btrfs.cfg`, the update
  recorded for `--rollback`, and a clean `bromigos update --check`. With `--update-repo
  URL`, the update reads that copy of the channels instead of the system's own repository
  (and trusts `--ca`): for a medium whose repository can't be reached from the test, such
  as a private one. The checks before it still see the system as installed.
- **`BROMIGOS_ISOTEST_OFFLINE=1`** starts the VM with no network (QEMU's `restrict=on`):
  only the harness's SSH reaches it. With it, `boot` and `install` test the medium the way
  it's meant to install, with no time server and no mirrors.

The installed-system checks include: btrfs with the subvolumes, with LUKS under it (or
none for `--no-encrypt`); snapper's `root` and `home` with `wheel` allowed; snap-pac's
hooks; grub-btrfs and its daemon; `splash` in `grub.cfg`; the plymouth and overlay hooks;
`bromigos rollback status` saying GRUB lists the snapshots with nothing left to set up;
`/boot` unreadable to the user; and one `[bromigos]` section at a channel.

The harness gives the test user sudo without a password for the checks, in
`/etc/sudoers.d/99-isotest`. A normal installed system asks.

To fake a laptop or another machine, `BROMIGOS_ISOTEST_QEMU` adds QEMU arguments, such as
`-smbios file=…` from `test/vm/smbios-chassis.py` ([hardware.md](hardware.md)).

bromigOS Server's steps have their own tests and runs:

- `iso/test/installer/test_server.py`: the presets come from the data file (a role added
  to it shows up), every check (address, prefix, gateway, DNS, hostname, VLAN), GitHub's
  keys from a stub HTTP server on the machine (never the network) with their fingerprints,
  keys only by default, RAID1 needing two disks, each role's plan, the window and mode in
  `server.toml`, every example answer file, `answers.py`'s configuration, `server_apply.py`'s
  files in a stand-in root (`--dry-run`), every new step driven by keys and drawn at
  120×35 and 80×24, and the graphical steps drawn offscreen (`render-gui.sh` with
  `BROMIGOS_INSTALLER_RENDER_ONLY=server-` and `fixtures/probe-server.json`).
- `iso/test.sh tui-install|gui-install --edition server --server PLAN.json` answers the
  server steps from PLAN (`fixtures/server/*.json`), and `iso/test.sh answer-install FILE`
  installs an answer file by itself (`autodrive.py`: the countdown, then the install).
- `iso/test/server-checks.sh ROLE [key=value…]` checks the installed server: the role, the
  window and mode, the LTS kernel running with `linux` beside it, sshguard, AppArmor,
  WireGuard and Tailscale off, mDNS, smartd and the scrub, journald, the sysctls, sshd's
  limits, root locked, the firewall, the health checks, a fixed address and Wake-on-LAN,
  the lab account only on a Lab node, `/srv/data`'s RAID1 and shares, and Docker's engine
  only on a Game server joined to a lab.
- `iso/test/server-data-checks.sh [disks=N raid1=1 app=ID passwords=1 move=1]` checks
  where the installed server keeps its apps' data. With data disks, `/srv/apps`,
  `/srv/media` and `/srv/backups` must each be on `/srv/data`'s filesystem and not the
  system disk's, and the disk number in the engine's plan must be the data disks' free
  space. With `passwords=1` the engine installs Vaultwarden from Arch's packages, and the
  real service must run with its vault in `/srv/apps/passwords`. With `app=ID`, the lab's engine
  installs that app (`bromigos lab provision --local --select ID --apply`) and the app's
  own folder must be there too. The checks compare the filesystems' IDs
  (`findmnt -o UUID`), never a path's name: btrfs gives every subvolume, and both disks of
  a RAID1, the same ID. With the data disks' `apps` subvolume unmounted, `/srv/apps` must
  take no files. With `move=1` the checks then put the server back as the installer left
  one before November 2026 (the app's data on the system disk, the pool's `apps`
  subvolume empty, no `/srv/apps` line in `fstab`; the media library and the backups
  folder on the system disk, with no `media` subvolume; the vault in
  `/var/lib/vaultwarden`), and `bromigos lab app-data move` must leave each on the data
  disks with a file it had before, the old copy kept by name, one `fstab` line and the
  app running, Vaultwarden on the same keys
  ([server.md](server.md#where-the-apps-keep-their-data)). Field Kit's CI test runs it on
  a Server installed from the stick with two data disks
  ([fieldkit.md](fieldkit.md#testing-it)).

Extra disks and a second network port come through `BROMIGOS_ISOTEST_QEMU`, with explicit
PCI addresses after the harness's own (so the system disk stays `/dev/vda` and the second
port is `enp0s18`); a second, small VM on a QEMU socket network reaches the server's fixed
address there.

To run a second VM beside another, give it its own directory, SSH port and display with
`BROMIGOS_ISOTEST_DIR`, `BROMIGOS_ISOTEST_PORT` and `BROMIGOS_ISOTEST_VNC`.
`BROMIGOS_ISOTEST_MEM` sets its memory in MiB, 6144 by default. `BROMIGOS_ISOTEST_OVMF_CODE`
gives another UEFI firmware: `ci-test.sh`'s Secure Boot test uses OVMF's Secure Boot build.

## Test runs

Newest first. Until 2026-10-30 all runs were on a workstation with KVM; since then CI runs
them on GitHub's hosted runner (`iso.yml`).

### 2026-10-30, 11:40 to 16:20 Pacific: the graphical and text installers

The installers of [#27](https://github.com/bromigos-org/bromigOS/pull/27) and their fixes
since, on the workstation's KVM: an ISO built from #27's branch (5.3 GB, 13:52), each run
with the installer copied in from the checkout. The VMs had 2 CPUs and 4 GB, so that two
fit the shared test-VM budget. The stand-in Windows is `iso/test/fake-windows.sh`: an
NTFS partition with 256 MB of files, an EFI system partition with a Microsoft boot stub,
and a recovery partition.

| Scenario | Install | Installed system | Beside Windows |
|---|---|---|---|
| UEFI, graphical, alongside Windows, encrypted (1280×800) | installed | 75 passed, 2 failed (VM) | 7/7 |
| UEFI, graphical, alongside Windows, encrypted (1920×1080) | installed | not run (the sign-in's clicks are for 1280×800) | 7/7 |
| BIOS, text, alongside Windows, plain | installed | GRUB lists Windows 11; desktop checks lost to a slow first session | files unchanged |
| UEFI, text, erase, encrypted | installed | 90 passed, 3 failed (VM) | |
| BIOS, graphical, erase, encrypted (1280×800) | installed | 91 passed, 2 failed (VM) | |
| BIOS, graphical, erase, plain | installed | 89 passed, 3 failed (VM) | |
| UEFI, text, reinstall keeping files, encrypted | installed | 79 passed, 1 skipped | |
| UEFI, a hibernated Windows | refused, in plain words | | |

- **Beside Windows, 7 checks:** Windows' files unchanged (SHA-256), its NTFS consistent
  after the resize, GRUB lists bromigOS and Windows Boot Manager, the EFI system
  partition's files unchanged, GRUB in its own folder with a firmware entry first, one
  EFI system partition.
- **(VM):** the wallpaper check (swaybg, which the live layer replaces on a VM) and the theme
  switcher's preview (no 3D; main now SKIPs it there).
- **Reinstall:** a file in the home folder kept unchanged, the user's ID 1000 kept, the old
  system kept as `@old-root-…`. The first runs found that archinstall 4.5 wants
  `--skip-boot` for "No bootloader" ([#34](https://github.com/bromigos-org/bromigOS/pull/34)). A
  reinstall stopped that way put the old system back, which then passed 77 of 77.
- **Boot parameters**, typed into each firmware's boot menu editor: BIOS
  `bromigos.edition=server` and `bromigos.text`, all passed; UEFI `bromigos.edition=server`,
  `bromigos.text`, `bromigos.edition=desktop`, 12 of 12 once the test typed on the linux line.
- **The menu's Install bromigOS (text mode)**, on BIOS and UEFI: the text installer on tty1
  and on the serial console, no login screen.
- **The welcome tour** on the reinstalled desktop, each step opened in the session:
  pictures of all of them, and it opens by itself when the installer left it pending. With
  the network up it starts at Your screens; VECTOR's "This computer" isn't offered with no
  graphics card; Pair your phone offers to install BRODEC's helper.
- **An answer file** (`bromigos/install.toml` on a second USB stick: bromigOS Server,
  encrypted, SSH with a key) and `bromigos.edition=server`, with no network: the countdown,
  then the install by itself, in about 3 minutes. The installed server's 12 checks passed.
  One of them only after a fix to the test: OpenSSH 10's `sshd -T` capitalises its keywords
  (`PasswordAuthentication no`), and the check compared them in lower case.

### 2026-10-30, 13:14 to 13:40 Pacific: the first ISO built and tested by CI

`iso.yml` on its pull request, on GitHub's hosted runner (4 CPUs, 16 GB, KVM): the stable
channel at v0.1.3 with main's `iso/`, signed for Secure Boot with a throwaway key. 5.0 GB
(5,333,149,696 bytes; 1,007 packages, a 2.4 GB offline repository). The build took
5 min 53 s with a cold cache, `check-medium.sh` 3 min 41 s, the tests 16 min.

| | Live | Install | Installed system | First update and rollback |
|---|---|---|---|---|
| UEFI, encrypted (LUKS2) | 16/16 | passed | all passed, 1 skipped | passed |
| BIOS, `--no-encrypt`, with no network for the live session and the install | 16/16 | passed | all passed, 1 skipped | passed |
| Secure Boot on, Microsoft's keys only: MokManager, the key enrolled from the medium | 16/16 | | | |

- The skipped check is the theme switcher's preview: the nested desktop it draws can't
  start on a VM display with no 3D (QEMU's virtio-vga), with Hyprland 0.57 and Mesa 26.2.
  It reproduced the same way on the workstation. On a VM it's now a SKIP with that reason.
- The guard's one finding in bromigOS's files, Docker's default bridge address in the
  widgets' demo data, is accepted for v0.1.3's package and fixed at the source.
- With Secure Boot on, the menu was GRUB's plain one: lockdown loaded no font. Media
  built since carry the fonts inside GRUB ([secureboot.md](secureboot.md#the-medium)). The
  firmware said Secure Boot was on, and the key was in the MOK list.

### 2026-10-10, 00:48 to 01:01 Pacific: v0.1.2's ISO, naming pkgs.bromigos.org

The ISO now on the v0.1.2 Release, which replaced the first one below. It was built from
the public repository, `https://pkgs.bromigos.org`, which it names. The packages are the
same v0.1.2 ones, without `1password`, which the public repository leaves out. 4.3 GB,
with `iso/` from main. The build took 6 min 21 s with a cold cache.

| | Live | Install time | Installed system | First update and rollback |
|---|---|---|---|---|
| UEFI, encrypted (LUKS2) | 16/16 | 3 min 17 s | 76/76 | 7/7 |
| BIOS, `--no-encrypt`, with no network for the live session and the install | 16/16 | 2 min 36 s | 75/75 | 7/7 |

- The installed systems named `https://pkgs.bromigos.org/$repo/stable/$arch`, and the
  first update read from it, with no `--update-repo`.
- `iso/check-medium.sh` passed every check but the guard, which found the same five lines
  in the same packages as the first ISO's run (below).
- **The migration, on a machine installed from the first ISO.** That system, as installed,
  named the r2.dev address on `stable`. `bromigos channel edge` kept the address, and
  `bromigos update` brought `bromigos-core` 0.1.2.r158.g2a3b405, which has the migration.
  The update ran `20261010080000-public-repo-address`, and the `Server` line became
  `https://pkgs.bromigos.org/$repo/$arch`. `/etc/pacman.conf.bromigos-r2dev` held the old
  file, one line different. The next `bromigos update` synced from `pkgs.bromigos.org`
  and had nothing to do ([public.md](public.md#the-r2dev-address)).

### 2026-10-09, 19:02 to 19:46 Pacific: v0.1.2's first ISO

The first release's medium, replaced on 2026-10-10 (above): the `stable` channel at
v0.1.2 (`bromigos-core` 0.1.2.r143.g07924b0, `bromigos-vector` 0.1.2.r58.g172967c),
naming the bucket's r2.dev address, with no test key. 4.3 GB (4,321,310,720 bytes), with 827
packages in the offline repository (2.0 GB). The build took 3 min 35 s with the cache
warm. Its `iso/` is main's: the tag's, plus the keyring fix below. The packages are the
tag's.

| | Live | Install time | Installed system | First update and rollback |
|---|---|---|---|---|
| UEFI, encrypted (LUKS2) | 16/16 | 2 min 21 s | 76/76 | 7/7 |
| BIOS, `--no-encrypt`, with no network for the live session and the install | 16/16 | 1 min 52 s | 75/75 | 7/7 |

- The harness gave the medium its key through cloud-init. The installed systems named the
  r2.dev address, on `stable`. Before go-live that address wasn't public yet, so the first
  update read the homelab's copy (`--update-repo`), moved to edge, and was rolled back.
- `iso/check-medium.sh`: the public address, `stable`, no CA, no keys, no serial console,
  and no proprietary package (`1password` isn't on it). The guard found nothing in the
  live system's own files. In bromigOS's packages it found an example MAC address in
  `bromigos bluetooth`'s help, and in the three manual pages made from it, and an address
  in a test of VECTOR's guard. Both are made up, and both have since changed on main. The
  lab's name appears only as the lore's public place. In Arch's packages it found 18
  everyday words in word lists and hardware databases. The pictures were the den with the
  chair empty, the worlds' art and the emblems: no likeness.

What it found and fixed:

- **An install with no network failed**: archinstall stopped with "keyring is not
  writable" and "required key missing from keyring". archiso's `pacman-init` waits for
  `time-sync.target`, which waits for a time server, so with no network the live
  system's keyring stayed empty. Every earlier run had a network, so it never showed. The
  medium now waits 30 seconds at most, and the installer waits for the keyring
  ([The offline repository](#the-offline-repository)). The ISO was built again with the
  fix and every test run again; the table is the second build's.
- The live check of bromigOS's key ran before `pacman-init`, when the VM's clock synced
  80 s after boot. The check now waits for it.
- The harness's cloud-init seed needed its own port on q35's AHCI controller.

### 2026-10-09, 11:15 to 12:05 Pacific: rolling back from a booted snapshot

The installed disk from the 2026-10-08 BIOS run (plain btrfs, GRUB, `/boot` on its own
FAT partition), under a fresh overlay disk, with 3 GB of memory. This tree's `bromigos`
was copied into the user's home, so the snapshots couldn't roll it back.

- **A normal update, then its snapshot.** `bromigos update --channel edge` changed 20
  packages inside snap-pac's pair 3..4. In the boot menu, **Roll back to a snapshot**
  booted snapshot 3. `/` was grub-btrfs-overlayfs's overlay, and the kernel line ended
  `rootflags=…,subvol=@.snapshots/3/snapshot`. snapper couldn't open `/` there ("IO
  Error (subvolume is not a btrfs subvolume)"), so `snapper rollback` failed too.
- **Made the root.** `bromigos rollback status` said the boot was snapshot 3.
  `bromigos update --rollback` listed the update it undoes and its commands, asked, then
  renamed `@` to `@.before-rollback-20261009-183530` and made a writable copy of
  snapshot 3 as `@`. After a normal boot, `/` was the new `@` (subvolume 271),
  `bromigos-core` was back at r73, the update's new packages were gone, and no unit had
  failed. The update was marked rolled back.
- **pacman's lock.** The next `bromigos update` failed with "unable to lock database".
  snap-pac takes its pre snapshot while pacman runs, so the snapshot holds
  `/var/lib/pacman/db.lck`. The rollback now removes it from the new root. After the
  kernel run below, snapshot 7 still held the lock, the new root didn't, and
  `pacman -Sy` ran.
- **In place, afterwards.** On the new root, `bromigos update --rollback --yes` undid the
  older pair 1..2 as before.
- **A kernel change.** `pacman -U` of linux 7.2.8 over 7.2.9 made pair 7..8. Snapshot 7
  booted with `/boot`'s 7.2.8, found no `vfat` module for it in the snapshot, failed
  `boot.mount` and stopped in emergency mode. From root's shell, `su - tester` and
  `bromigos update --rollback` loaded `vfat`, `nls_cp437` and `nls_ascii` from the
  replaced root, mounted `/boot`, copied 7.2.9's kernel there and rebuilt the initramfs.
  The next normal boot ran 7.2.9, with `/boot` mounted and no failed units.
- After a second rollback, the boot menu listed the first one's replaced root too. That
  root was made by a rollback, so it's a snapshot. Deleting it, as the rollback says,
  takes it off the list.

### 2026-10-09, 11:15 to 11:45 Pacific: the boot menu's names

A UEFI test build on the `edge` channel, 4.0 GiB, with bromigos-settings
0.1.0.r51.g68ab3b0. It was installed encrypted (LUKS2), and GRUB named the entries
"bromigOS Linux" from the first boot.

| | Live | Installed system | First update and rollback |
|---|---|---|---|
| UEFI, encrypted (LUKS2) | 16/16 | 76/76 | 7/7 |

[boot.md](boot.md#test-runs) has the naming checks, and the same change on a machine
installed before it.

### 2026-10-09, 03:55 to 06:30 Pacific: the boot menus

Test builds on the `edge` channel, 4.0 GiB, rebuilt as the runs found problems. Each
firmware ran `menu` for every entry, then `boot`, `install`, `boot-disk` (with the first
update and its rollback), then the boot theme checks on the installed system.

| | UEFI, encrypted (LUKS2) | BIOS, `--no-encrypt` |
|---|---|---|
| The medium's menu | GRUB with the theme, 1280x800 | vesamenu, 1024x768, Geist Mono |
| Boot entries | All pass (19 checks) | All pass (20 checks) |
| Live, installed, update and rollback | 16/16, 75/75, 7/7 | 16/16, 74/74, 7/7 |
| The boot theme | 18/18 | 18/18 |
| GRUB's mode as installed | 1280x800 (`auto`) | 1024x768 (VBE's `auto` was 640x480) |
| GRUB forced to | 1024x768, 1920x1080 | 1024x768, 800x600 |

The boot theme checks covered: on after the install; the block and its backup; `grub.cfg`
loading the theme; the theme and fonts in `/boot`; the update's pair described
"bromigos update"; `theme set mire` then `bromigos update`; the theme-set hook waiting
for the next update without a sudo password; then off and on again.

What it found and fixed:

- Memtest86+ on UEFI: mkarchiso 91 didn't copy memtest86+-efi 8's binary.
- Boot from disk on UEFI: archinstall installs GRUB on the removable path with no firmware
  entry, the firmware may not connect the disk, and a chainloaded GRUB loses its prefix.
  The medium's GRUB now connects the disks and reads the installed `grub.cfg`.
- VBE's `auto` gave 640x480 on BIOS.
- A VM killed right after `bromigos boot theme on` came back with an older `grub.cfg`.
  The helper now syncs.
- The selected entry's icon on the selection bar, and a snapshot's two kernel entries
  (one per microcode) looking the same.

On BIOS, "safe graphics" comes up on the text console, because there's no framebuffer
without KMS there. SSH still works.

### 2026-10-08, 22:57 to 23:08 Pacific: the v0.1.1 candidate

A 3.9 GiB test build on `edge`, the candidate for stable v0.1.1 (`bromigos-core`
r82.gdb950b8, `bromigos-vector` r28.gafc7592). The offline repository held 810 packages,
1.6 GiB.

| | Live | Install time | Installed system | First update and rollback |
|---|---|---|---|---|
| UEFI, encrypted (LUKS2) | 16/16 | 2 min 44 s | 72/72 | 7/7 |
| BIOS, `--no-encrypt` | 16/16 | 1 min 52 s | 71/71 | 7/7 |

- The installer set up rollback with `bromigos rollback setup --yes` in the chroot. It
  recognised the chroot and ran snapper with `--no-dbus`.
- On the installed systems, `bromigos rollback status` said GRUB lists the snapshots,
  even with `/boot` unreadable to the user.
- The first update moved to an older channel (`--channel stable` after `pacman -Sy` on
  `edge`). The old database was dropped, 7 packages went back inside snap-pac's pair, and
  there was no "signature is invalid". `bromigos update --rollback --yes` put `/` back.

The same candidate passed the fresh-machine test too ([install.md](install.md#test-runs)).

### 2026-10-08, 21:31 to 21:44 Pacific: stable v0.1.0

A 3.9 GiB test build on `stable`. The build took 3 minutes with the package cache warm.

| | Live | Install time | Installed system | First update and rollback |
|---|---|---|---|---|
| UEFI, encrypted (LUKS2) | 16/16 | 2 min 15 s | 57/57 | 6/6 |
| BIOS, `--no-encrypt` | 16/16 | 1 min 14 s | 56/56 | 6/6 |

The installed systems booted GRUB, then the Plymouth passphrase prompt (when encrypted),
then the login screen. The first update to `edge` changed 7 packages inside snap-pac's
pair, and `bromigos update --rollback --yes` put them back.

What it found and fixed in the installer and the harness:

- archinstall 4.5 doesn't create snapper's configurations from a config file, and its
  BIOS installs use MBR.
- Writes were lost when the VM was killed. The installer now runs `sync`, and the harness
  unmounts and powers off.
- The medium's sync databases broke the first `pacman -Sy`.
- The user couldn't list snapper's snapshots, so updates weren't recorded. Fixed with
  `ALLOW_GROUPS=wheel`.

What it found outside `iso/`, fixed in the next run:

- `bromigos rollback status` and `bromigos update` said "unknown boot loader", because
  archinstall mounts `/boot` with mode 0700.
- `bromigos update --channel` to an older channel failed with "signature is invalid". A
  switch now drops the old database.
- `bromigos rollback setup` couldn't run in a chroot.
