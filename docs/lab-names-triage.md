# Triage: the lab's names on a joined desktop

This note records what the code does when a bromigOS desktop joins the lab's private
network, and why the network's names might still not resolve there. It's a reading of
the code, not a test on a real desktop. It was last checked against the code on
2026-12-16, and `homelab/tests/test_lab_names_triage.py` checks that each `file:line` below
still lands on the code it describes. It's for whoever checks the report on a joined
desktop next. [lab-network.md](lab-network.md) is the full reference for the network.

A few terms first:

- **The lab's private network** is a Tailscale network that the lab runs itself, with
  Headscale as its control server.
- **The lab's names** are the names machines on that network get, such as
  `desk.lab.home.arpa`. Tailscale's own resolver answers them. Tailscale calls this
  MagicDNS.
- **The resolver** is the part of Linux that every program asks to look up a name.

## How joining handles the names

Four parts work together.

1. **The lab hands out names.** `bromigos lab network setup` writes Headscale's settings
   with names on and no DNS servers of its own: `magic_dns: true`,
   `override_local_dns: false`, no global name servers
   (`homelab/lib/bromigos_homelab/labnet.py#config`). The names end in `lab.home.arpa`
   unless setup is given `--dns-domain`.
2. **The machine takes them.** `bromigos lab network connect` runs `reach.join_now()`. It
   joins with `tailscale up … --accept-dns=true`
   (`homelab/lib/bromigos_homelab/reach.py#up_args`).
3. **The resolver is repaired after the join.** `join_now()` then calls
   `labnames.ensure` (`homelab/lib/bromigos_homelab/reach.py#join_now`). It turns on
   systemd-resolved, has NetworkManager hand DNS to it, points `/etc/resolv.conf` at it
   and restarts `tailscaled` (`homelab/lib/bromigos_homelab/labnames.py#steps`).
   Tailscale can add the lab's names beside the home network's only through
   systemd-resolved.
4. **The installer does it ahead of time.** When the installer's **Reach it from
   anywhere** answer is `lab-network` or `tailscale`, `reach.stage()` calls
   `labnames.stage` (`homelab/lib/bromigos_homelab/reach.py#stage`). The new system
   starts with systemd-resolved as its resolver.

`bromigos lab network names` checks all of this, and `--fix` repairs it
(`homelab/lib/bromigos_homelab/labnames.py#check`). Settings › Network shows the same
check as **Lab's names**, with **Fix**.

## Missing prerequisite

The lab's names resolve only when **systemd-resolved is the resolver** and
`/etc/resolv.conf` points at it. A desktop doesn't have that by default.

- The desktop installer sets up NetworkManager and doesn't turn on systemd-resolved
  (`iso/profile/airootfs/usr/local/share/bromigos-iso/archinstall.json#network_config` and
  `iso/profile/airootfs/usr/local/share/bromigos-iso/archinstall.json#services`).
  NetworkManager then writes a plain `/etc/resolv.conf`.
- The installer's default reach answer is `brodec`
  (`homelab/lib/bromigos_homelab/reach.py#CHOICES`). With it, `reach.stage()` writes none of
  the resolver files. Only `lab-network` and `tailscale` do.
- Nothing else in the repository turns on systemd-resolved for a desktop. A search of the
  code that ships (tests and docs left out) for `systemd-resolved` finds it only in
  `labnames.py`, `reach.py`, the Settings page that runs the repair, the lab's DNS filter
  in `localprovision.py`, and a comment in `mdnsnames.py` about which resolvers answer
  `.local` names.

So on a desktop installed with the default answers, the names resolve only after
`labnames.ensure` or `bromigos lab network names --fix` has run and finished. Tailscale
itself also isn't installed there: `join_now()` stops and asks for
`sudo pacman -S tailscale` (`homelab/lib/bromigos_homelab/reach.py#join_now`).

## Gaps in the code

Two ways to join leave the prerequisite unmet without saying so.

**The printed command skips the repair.** `bromigos lab network join` prints the join
code and, below it, "Or on any Linux machine with Tailscale's app:" followed by
`sudo tailscale up --login-server … --auth-key …`
(`homelab/lib/bromigos_homelab/labnet.py#join` and
`homelab/lib/bromigos_homelab/labnet.py#main`). A bromigOS desktop that joins with that
command never runs `labnames.ensure`. It stays on NetworkManager's plain resolver, and
nothing tells the person to run `bromigos lab network names --fix`.

**A repair that stops partway is reported as done.** `labnames.ensure` stops at the
first step that fails, for example a password prompt that was dismissed. It returns the
steps that did run and raises nothing
(`homelab/lib/bromigos_homelab/labnames.py#ensure`). `join_now()` reports the join as a
success and lists those steps after "Its names now resolve here:"
(`homelab/lib/bromigos_homelab/reach.py#join_now`). It never runs the check again.

A stand-in run shows this (`homelab/tests/test_lab_names_triage.py`). In it,
`tailscale up` works, systemd-resolved is off and the second repair step is
refused. `join_now()` returns `ok: true` and says:

```text
This machine is on your lab's network as 100.64.0.9. Its names now resolve here: turn on systemd-resolved.
```

But `/etc/resolv.conf` still doesn't point at systemd-resolved, so the names don't
resolve.

One more thing makes the report harder to act on. When `bromigos connect google` can't
look up the lab's sign-in name, it prints `PRIVATE_NAMES`
(`lib/bromigos_ghosts.py#PRIVATE_NAMES`, used at `bin/bromigos-connect#google` and
`bin/bromigos-connect#sign_in`). That message says to let Tailscale "set this computer's
name lookups". It doesn't name the one repair, `bromigos lab network names --fix`. The
lab doctor's message does (`homelab/lib/bromigos_homelab/ghostsdoctor.py#resolver_fix`).

## What a live check should look at

The live check, and the report's update, are a separate ticket. On the desktop from the
report, these answer which case it is:

```bash
bromigos lab network names           # which finding fails
readlink /etc/resolv.conf            # empty, or not systemd-resolved's stub: the prerequisite is missing
systemctl is-active systemd-resolved
tailscale debug prefs | grep CorpDNS # false: --accept-dns is off
```

If `names.resolver` fails, the desktop was joined without the repair, or the repair
stopped partway. `bromigos lab network names --fix` puts it right. If only a
`names.peer` finding fails and points at the router, the router answers the lab's
names. The same repair fixes that too.
