# The computer's doctor

`bromigos doctor` checks this computer and says what is wrong in plain words, each with its
fix. It looks at the disks, the services, updates, the network, sound, the graphics card and
the sign-ins. It needs no lab, no company and no account, and it works without a network.
Where a lab, ghost or a company is set up, their doctors' findings are
[in the same list](#the-other-doctors).

Looking changes nothing. `--fix` runs the few fixes that are safe to run by themselves.

The manual's [Check this computer](../manual/src/doctor.md) page is the user's side.

## Files

| File | What it does |
|---|---|
| `bin/bromigos-doctor` | The command |
| `lib/bromigos_doctor.py` | The checks, the findings, `--fix`, and both ways to print them |
| `lib/bromigos_doctor_sources.py` | The other doctors: how each is asked, and its answer in this list's form |
| `tests/doctor/` | Each failure and the healthy computer, on a stand-in machine, and the other doctors' answers |

## What it checks

| `--only` | What it looks at | Where the answer comes from |
|---|---|---|
| `disk` | Each real filesystem's free space | `bromigos alerts`' check, with its limits |
| `services` | Services that failed, the system's and your own | `bromigos alerts`' check |
| `updates` | A package change that didn't finish, a lock left behind, steps for your own settings that failed or didn't run, a restart that is due, and bromigOS Server's held update | pacman's log and lock, the [migrations](update.md)' record, `bromigos alerts`' checks |
| `held` | Packages that `IgnorePkg` or `IgnoreGroup` holds back | `pacman-conf` |
| `network` | A way out, a name server, and whether a name is found. On a lab's private network, also its names | `/proc/net`, `/etc/resolv.conf`, `getent`, and `bromigos lab network names`' check |
| `sound` | The sound server, the part that connects your speakers, and something to play on | the session's services, `pactl` |
| `graphics` | A graphics card without a driver | `/sys/bus/pci` |
| `sign-ins` | Sign-ins that ran out | a note, and `tailscale status` ([below](#sign-ins)) |
| `alerts` | The drives, the backups, the UPS and the rest of [the alerts](alerts.md) | the file the alerts' last pass wrote, because most of it needs root |

A check that doesn't apply, such as sound on a server, is left out. `checks` in the JSON says
so. A check that can't look gives a finding with the status `unknown`. It never hides the
others, and it never counts as fine.

With a network, the doctor looks up two names: `pkgs.bromigos.org`, and `archlinux.org` when
the first isn't found. It asks for nothing else.

### Sign-ins

The doctor never opens a sign-in. It reads two things that are already written down:

- `~/.local/state/bromigos/sign-ins.json`. `lib/bromigos_account.py` writes there how each
  sign-in stands: `signed-in`, or `ended` and since when. It holds no token and nobody's name.
- What `tailscale status` says about this computer's own sign-in.

With neither, the answer is `unknown`.

## The other doctors

| `--source` | Asked with | Asked when |
|---|---|---|
| `computer` | the checks above | always |
| `lab` | `bromigos lab doctor --json` | a homelab is connected |
| `ghost` | `ghost doctor --models --json`, which reads no key and asks no server | `~/.config/ghost-shift/ghost.json` exists |
| `fleet` | `bromigos shift doctor --json`, for the company it shows or `--company` | `~/.config/bromigos/ghosts.toml` names a store |

They are asked at the same time, each with a time limit: 60 seconds for the lab, 20 for ghost
and 30 for the fleet. Each uses its own sign-in, as it does when you run it yourself. The
doctor sees only the answer. `--source` picks whose findings to show, and can be given more
than once. `--only` asks for this computer's checks alone.

`sources` in the JSON says how each one went: `read`, `not set up` or `unavailable`, and `why`.
One that isn't set up adds nothing to the list. One that is set up and fails, takes too long or
answers in a form that can't be read adds one finding with the status `unknown`. It hides none
of the others.

What the other doctors don't say stays unknown. The lab's doctor doesn't tell since when or how
sure it is, so `since` is `null` and `confidence` is `unknown`.

Their words are somebody else's text. The doctor cuts them to length and takes out what could
steer a terminal. It shows their fixes and never runs them: `safe_to_automate` is always
`false` for them, whatever they say.

The shift doctor's findings are shown when its last run put them in the company's store, in
`last_run.findings`, each in the form below. Until it does, the list says that they can't be
told from here and links to its digest.

## A finding

`bromigos doctor --json` prints one document. Its `findings` all have this shape:

```json
{"id": "sound.server", "check": "sound", "source": "computer", "status": "fail",
 "what": "The sound server isn't running", "where": "pipewire.service",
 "since": 1793390340000, "confidence": "sure",
 "detail": "No program can play or record.",
 "fix": {"say": "Start the sound server again. What plays now stops for a moment.",
         "commands": ["systemctl --user restart pipewire.service wireplumber.service pipewire-pulse.service"]},
 "safe_to_automate": true,
 "proof": {"look": "pipewire.service runs", "helped": null}}
```

| Field | What it says |
|---|---|
| `status` | `fail`: it doesn't work. `warn`: look at it. `unknown`: it can't be told. `ok` |
| `since` | When it began, in milliseconds. `null` when that isn't known |
| `confidence` | `sure`, `likely`, or `unknown` for a finding that can't be told |
| `fix` | What to do, and the commands for it. `null` when it's `ok` |
| `safe_to_automate` | Whether `--fix` does it |
| `proof` | `look` says what shows that the fix helped. `helped` is `null` until `--fix` tried it and looked again. Then it's `true` or `false`, or still `null` when it couldn't look |

`source` is `computer`, `lab`, `ghost` or `fleet`. The `id` of another doctor's finding begins
with its source.

Around them: `schema` (1), `checked_at`, `sources`, `checks` (each check's `state`: `ran`, `skipped` or
`failed`, and `why`) and `summary` (how many findings have each status). After `--fix` there
are two more. `fixed` lists the commands it ran. `before` has the findings they were for.

The command's exit status is 0 when nothing is wrong, 1 when something is (`fail` or `warn`),
and 2 for a wrong option. An `unknown` alone doesn't count as wrong.

## What `--fix` may run

`SAFE` in `lib/bromigos_doctor.py` is the whole list:

- the sound server and its two parts, started again;
- the desktop portal, which opens file dialogs and shares the screen, started again.

Both only start a part of your own session again. They delete nothing, change no setting or
file, and ask for no password. `--fix` never runs a command from a finding's text, and it
never uses `sudo`. Everything else is yours to do: the finding has the commands.

After a fix, the doctor runs its checks again, up to four times a second apart. It says for
each finding whether the fix helped.

To add one, put its command in `SAFE` and name it in the finding with `action`. It must be
something a person can undo, in their own session.
