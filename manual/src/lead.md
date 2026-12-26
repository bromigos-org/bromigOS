# What VECTOR starts by himself

You can ask VECTOR for work in plain words, such as "fix the parser, it crashes on empty
input". The part of VECTOR that reads your request is the *lead*. It turns a request into a
ticket for your [ghosts](ghosts.md), the AI coding agents that work for your company.

The lead doesn't decide whether that ticket starts. A file in your company's control
repository decides, `policy.yml`. It sorts every request three ways:

- **It starts by itself.** A ghost picks it up at the fleet's next tick.
- **It asks you first.** The ticket is filed as a *proposal*. Nothing works on it until you
  say yes.
- **It's never the lead's.** Nothing is filed. VECTOR tells you it's yours.

This page lists each of those, how to pause or stop the lead, and every answer you can get
back. The lists are the engine's defaults, from
[Ghost Shift](https://github.com/bromigos-org/ghost-shift), the engine that runs your fleet.
Your company's own `policy.yml` can differ. [Read your own file](#for-power-users-the-file)
to be sure.

A few words used on this page:

- The *control repository* is the GitHub repository that holds your fleet's settings and
  workflows. See [Business manifests](business.md).
- The *tick* is the fleet's planner. It runs on a clock, every few minutes, reads
  `policy.yml` and decides what starts.
- The *start label* is `agent-ready`, on the ticket's GitHub issue. A ghost works only on a
  ticket that has it.

## How a request becomes work

1. **You tell VECTOR.** In your own private chat with him, or in the
   [Tell VECTOR something](command-center.md#tell-vector-something) box.
2. **The lead reads it twice.** Two different AI models read your words on their own. Each
   says what kind of work it is, which repository, which files and how big. If they disagree,
   the ticket can only be a proposal.
3. **The tick decides.** It checks the request against `policy.yml` and comes to one answer:
   start, propose or never.
4. **The ticket is filed.** The system files a GitHub issue that quotes your words and says
   which rule decided. Only a ticket that starts gets the start label.
5. **VECTOR tells you.** You get one line at once, and what the tick decided on your next
   message, such as "Started: Fix the parser on empty input (app#12)."

The lead can't skip a step. It runs no code, holds no key to your repositories and can't
change `policy.yml`, a repository variable or a label. A ticket it starts goes through the
same reviews, checks and merge rules as one you started by hand. It can't touch files outside
the ones written into the ticket.

### Whose words can start work

| Who said it | What it can do |
|---|---|
| You, in your own private chat with VECTOR | Start work, where `policy.yml` allows it |
| You, answering a question VECTOR asked you | Start work, where `policy.yml` allows it |
| You, in the Tell VECTOR box or with `bromigos ghosts direct` | Propose only, unless your `policy.yml` lists it |
| A member of your company who isn't an owner | Propose only. Always. |
| Anyone else, or text from an issue, a web page or an email | Propose only |

## What the lead starts by itself

These kinds of work start with no step of yours:

| Kind | What it means |
|---|---|
| `fix` | Fix a bug |
| `test` | Add or change tests |
| `docs` | Write or change documentation |
| `chore` | Small upkeep, such as tidying a config |
| `ci-fix` | Fix a broken check |
| `research` | Look something up and write down what was found |

A request of one of these kinds still starts only when all of this holds:

- The lead is switched on, and so are its self-starts. Out of the box both are off, so the
  lead only proposes until your company switches them on. See
  [Pause or stop the lead](#pause-or-stop-the-lead).
- Both readings agree on the kind and the repository.
- The words are yours. See [Whose words can start work](#whose-words-can-start-work).
- It names real files to change. "Every file" or "all Python files" doesn't count.
- It expects to change at most 400 lines.
- None of its files is a workflow under `.github/`, a `CODEOWNERS` file, a licence, an SQL
  file or a file your company marks as high-risk.
- The repository runs checks on its default branch.
- The limits aren't reached. That's 6 starts a day, 3 open at once and 1 per repository at
  once.

When one of these doesn't hold, the ticket is filed as a proposal instead.

The lead never files anything in a public repository. Its tickets quote your private chat,
and anyone can read a public repository's issues.

## What the lead always asks first

These kinds of work are always filed as proposals. They wait for a person's yes, even when
the request comes from you:

| Kind | What it means |
|---|---|
| `feature-large` | A large new feature |
| `deps-major` | Move a dependency to a new major version |
| `release` | Cut a release |
| `migration` | Migrate data or a schema |
| `delete` | Delete something |
| `ops` | Change systems that are running |
| `goal-change` | Change your company's goals, such as this quarter's objectives |
| `message-out` | Send a message outside the company |
| `new-repo` | Make a new repository |
| `follow-up` | A follow-up that came out of your answer to one of VECTOR's questions |

A kind that's on none of the three lists, such as a plain `feature` or a `refactor`, is
filed as a proposal too.

A scheduled job works the same way. Ask VECTOR to add, change, pause or resume one, and he
drafts the change as a pull request. It merges only when you answer yes on its card.

To say yes to a proposal, put the start label on its issue, or hand the ticket to a ghost
from your tracker. See [Hand work to ghosts from your
tracker](business.md#hand-work-to-ghosts-from-your-tracker).

## What the lead never does

These kinds of work are never the lead's. Nothing is filed, not even a proposal. VECTOR says
"That one is yours", and you do it yourself:

| Kind | What it means |
|---|---|
| `money` | Spend or move money |
| `secret` | Read, make or change a secret, such as a password or a key |
| `sign-in` | Sign in to an account, or change who may sign in |
| `live-arm` | Switch on anything that trades with real money |
| `other-company` | Work for a company other than this one |
| `kill-switch` | Turn the fleet's kill switch on or off |
| `policy-change` | Change `policy.yml` |
| `budget-change` | Change the budgets for what your ghosts may make |
| `outward-switch` | Change the switch that lets your ghosts send things outside |

The lead never files in a repository your ghosts don't work on, either.

## Pause or stop the lead

| You want to | Do this | What happens |
|---|---|---|
| Stop self-starts, keep proposals | Set `LEAD_AUTOSTART` to anything but `true` | Every ticket the lead asks for is filed as a proposal |
| Stop the whole fleet | Set `AGENTS_ENABLED` to `false` | No tick runs, so nothing is filed or started |
| Make the lead propose only, for good | Set `lead.enabled: false` in `policy.yml` | Every ticket is filed as a proposal |
| Stop one ghost's work | **Stop** on its session | It stops before its next step |
| Stop your ghosts making things | `bromigos ghosts acts stop` | Every *act*, a thing your ghosts make, is refused |

`LEAD_AUTOSTART` and `AGENTS_ENABLED` are variables of your control repository on GitHub. Set
them as a GitHub user who may change that repository's settings. The lead itself can't read
or change them.

To stop self-starts, put your organisation and control repository in place of
`<org>/<control-repo>`:

```bash
gh variable set LEAD_AUTOSTART -R <org>/<control-repo> --body false
```

To start them again, set it to `true`. Proposals your ghosts and scheduled jobs filed only
because it was off then start, each within the usual limits. Tickets the lead filed for you
keep waiting for your yes.

To stop the whole fleet, the kill switch:

```bash
gh variable set AGENTS_ENABLED -R <org>/<control-repo> --body false
```

Requests you send VECTOR while it's off wait in your lab for a day. After that they expire.
Set it to `true` to switch the fleet on again. To see whether it's on, see
[Is everything on](ghosts.md#is-everything-on).

`lead.enabled: false` in `policy.yml` does the same as `LEAD_AUTOSTART`, but it's a pull
request in your control repository. So does the date in `lead.review_by`. After that date,
the lead only proposes until someone moves the date on.

To stop one ghost, or pause it, see
[Take the wheel or stop it](steering.md#take-the-wheel-or-stop-it). To stop your ghosts
making things, see
[Run a job now, and stop making things](ghosts.md#run-a-job-now-and-stop-making-things).

## The decision list

### What the tick decides

The tick checks a request in this order and stops at the first answer that fits.

| Answer | When |
|---|---|
| Never: nothing is filed | A kind on the never list |
| Never | A repository your ghosts don't work on |
| Never | A public repository |
| Never | 3 tickets already filed from the same message |
| Never | It would be a proposal, and 20 were already filed in the last day |
| Propose: filed, waits for your yes | A kind on the always-ask list, or on no list |
| Propose | The two readings disagree |
| Propose | The words aren't yours, or are a member's |
| Propose | The lead is switched off, or its self-starts are |
| Propose | `lead.owner` isn't one of the people allowed to start work |
| Propose | The `lead.review_by` date has passed |
| Propose | A repository your company lists in `exclude_repos` |
| Propose | No real files named, or a high-risk one |
| Propose | Over 400 changed lines expected |
| Propose | The repository runs no checks |
| Propose | A limit on starts is reached |
| Propose | The ticket's text could hide something from a reader |
| Propose | `policy.yml` can't be read |
| Start: filed with the start label | None of the above |

### What VECTOR tells you

| Answer | What VECTOR says, roughly | What it means |
|---|---|---|
| `starting` | "Starting: …" | By what the lead can see, it starts by itself. The tick has the last word. |
| `proposing` | "I'm filing it as a proposal: …" | It's filed and waits for your yes. |
| `yours` | "That one is yours: …" | A kind the lead never does. Nothing is filed. |
| `noted` | "Noted, nothing to start." | Not a request for work, or no repository to put it in. |
| `dropped` | "I could not tie it to your exact words …" | The request didn't quote what you said. Nothing is filed. |
| `kept` | "I kept that, but nothing starts: …" | A model didn't answer or answered wrongly, or your lab didn't take it. Nothing starts. |
| `working` | "Got it; I'm still reading that one …" | It takes longer than a few seconds. You hear the rest next time. |
| `busy` | "I'm behind …" | The lead's queue is full. It's kept, and nothing is sent yet. |

On your next message VECTOR also says what the tick decided: "Started: …", "Filed as a
proposal: …" or "Never decided, so nothing was filed: …".

Two more answers aren't about new work. `coordinated` means VECTOR passed your note on to
ghosts that are already working. `answered` means he answered a question about your sales
pipeline from your company's own counts.

## For power users: the file

`policy.yml` sits at the root of your company's control repository. bromigOS renders it from
the `policy` block of your [business manifest](business.md), when that block isn't empty:

```bash
bromigos business render example-co.yaml --target github
```

These are the engine's defaults, as in Ghost Shift's own `policy.yml`. The comments are
ours:

```yaml
lead:
  enabled: false                # true: the lead may start work
  owner: example-owner          # whose words may start work
  review_by: "2027-02-27"       # after this date the lead only proposes
  public_repos: never           # nothing is filed in a public repository
start_alone:
  kinds: [fix, test, docs, chore, ci-fix, research]
  provenance: [owner_verified, request_answer_owner]
  exclude_repos: []             # repositories where the lead always asks
  max_changed_lines: 400
  need_checks: true             # only where the default branch runs checks
limits:
  starts_per_day: 6
  open_at_once: 3
  per_repo_at_once: 1
  per_intake: 3                 # tickets from one message
  proposals_per_day: 20
always_ask:
  kinds: [feature-large, deps-major, release, migration, delete, ops, goal-change, message-out, new-repo, follow-up]
never:
  kinds: [money, secret, sign-in, live-arm, other-company, kill-switch, policy-change, budget-change, outward-switch]
```

How it reads the file:

- The parser is strict. An unknown key, a kind on two lists or a value of the wrong type is
  an error. While the file has an error, every request is proposed.
- `provenance` says whose words may start work. `owner_verified` is your own turn in your
  private chat. `request_answer_owner` is your answer to one of VECTOR's questions. Add
  `owner_direction` to let the Tell VECTOR box start work too. `request_answer_member` is
  refused: a member's answer never starts work.
- Changing the file is a pull request, like every other setting. The lead can never make
  that change. It's the `policy-change` kind, on the never list.

Ghost Shift's [docs/lead.md](https://github.com/bromigos-org/ghost-shift/blob/main/docs/lead.md)
has the full detail: every key the file takes, the limits on tickets the ghosts file
themselves, and how to trace one start from your words to a merged change.
