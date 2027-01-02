# Check this computer

When something feels wrong, ask the doctor:

```bash
bromigos doctor
```

It looks at your computer and tells you what is wrong in plain words, and how to fix it. It
changes nothing. It works without a network, and you don't need an account or a homelab.

## What it looks at

- **Disk space.** A disk that is almost full.
- **Services.** A part of the system that stopped.
- **Updates.** An update that stopped half-way, or a restart that an update is waiting for.
- **Packages held back.** Packages that somebody told the system not to update.
- **The network.** Whether you're connected, and whether web addresses are found.
- **Sound.** Whether the sound runs and has something to play on.
- **The graphics card.** Whether it has its driver.
- **Sign-ins.** One that ran out. The doctor never opens your keyring to look.
- **Drives and backups.** What your [alerts](alerts.md) found.

If you connected a homelab, ghost or a company, their findings are in the same list. Each one
says whose it is. When one of them can't be reached, the doctor says so and shows the rest.

## Read the answer

**PROBLEM** means something doesn't work. **LOOK** means it needs your attention, but works
for now. **UNKNOWN** means the doctor couldn't tell. Each one says:

- where it is, and since when, if that is known;
- how sure the doctor is;
- the fix, with the commands to copy;
- how you can see that it helped.

## Let it fix what is safe

```bash
bromigos doctor --fix
```

This starts the sound, or the part that opens file dialogs, again when one of them stopped.
Then it looks again and tells you whether it helped. It never deletes anything, never asks
for your password, and leaves everything else to you. What it finds in your homelab, in ghost
or in your company, it only shows.

## One check, or for a program

`bromigos doctor --only sound` runs one check. `--source computer` shows this computer alone,
and `--source lab` your homelab alone; `ghost` and `fleet` work the same way. `--json` prints the answer for a program to
read.
