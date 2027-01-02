# Your ghosts

A *ghost* is an AI coding agent that works for you. It picks up an issue, writes the
change in a *shell* (the sandbox it works in), and opens a pull request. VECTOR hands out
the work in *shifts*. `bromigos ghosts` shows what your ghosts are doing, in one list, and
what happened to each piece of work.

Each piece of work is a *session*. A session keeps one record from your request to the
merge: the issue, the pull request, every attempt, the reviews, and a numbered log of
events. Sessions live in your lab's *session store*, a small service in your homelab. The
same command also shows two kinds of work that never leave your computers: BRODEC machine
jobs and Claude Code sessions.

A ghost can also ask you to decide something, such as which address an email goes out
from. That's a *request*, with a short id like `Q-41`. `bromigos ghosts` never starts,
stops or changes your ghosts' work. The only things it writes are yours: your answer to a
request, how far you've read, your own coding sessions, your notes and your proof editions. The lab console's [Shift tab](lab.md#the-shift) shows the
same sessions in a dashboard.

## Set it up

The session store's address is yours. bromigOS doesn't ship one. Put it in
`~/.config/bromigos/ghosts.toml`:

```toml
url = "https://sessions.example.org"
```

Put your own lab's address in place of `sessions.example.org`. If you belong to more than
one company in the store, you can choose the one shown by default:

```toml
company = "example-co"
```

Then sign in to your Bromigos account, if you haven't yet:

```bash
bromigos login
```

The store lets you see a company's sessions only if your account is a member of it.

## See what they're doing

```bash
bromigos ghosts
```

It opens on the **Command Center**: every company you belong to at once, in four parts.

```text
Command Center · all companies: Example Co, Other Co
4 things need you.

Needs you (4)
  !! [Example Co] Q-41   Which track goes under the demo video?      due in 21 h
       Direction · Security · Kai · GS-13
       bromigos ghosts answer Q-41 --choice house --company example-co
  !  [Other Co]   Q-7    Add the job Stale tickets?                due in 2 days
       mon 09:00 Los Angeles · reads the tracker · digest only · Plan tokens

Going on now (2)
     [Other Co]   GS-31  Fix the checkout redirect                        22 min
       Checks running · Builder · Max

Coming up today (3)
  12:20  [Example Co] Shift doctor · Analyst · Nate · every :20 (12 more today)
  16:00  [Other Co]   Weekly recap · Analyst · Nate
  This week (jobs a day, * today)
  Sat 28* █5  Sun 29 ▂1  Mon 30 ▃2  Tue 1  0  Wed 2 ▂1  Thu 3  0  Fri 4 ▂1

Done since you last looked (3)
  ✓  [Example Co] GS-12  merged   Fix the theme switcher's preview on w… 2 h ago
```

- **Needs you** comes first: questions your ghosts asked, a job VECTOR drafted for you to
  approve, scheduled jobs that failed, stuck work and proposals, most urgent first. A
  question shows the exact command that answers it.
- **Going on now**: what's running, who has it and for how long.
- **Coming up today**, and the week from today: each day's date and how many scheduled jobs
  it has (`*` is today).
- **Done since you last looked**: merges, digests and findings you haven't read yet.
  `bromigos ghosts seen GS-12` clears one on every device.

The square brackets are the company. To see one company only, add `--company example-co`;
it narrows the view but every company is always one flag away. The plain list of sessions
is still there:

```bash
bromigos ghosts list
```

```text
example-co: 3 sessions
  GS-13  Add a dark mode switch to the settings page                   4 min ago
         Writing the change · fleet task · ghost wren
```

`GS-13` is the session's short name. The second line says what is happening now, in the
same words as [the lab console's Tasks](lab.md#tasks-from-your-coding-agents), and which
ghost has it. `--all` lists every session, not only the newest 50.

### The calendar

```bash
bromigos ghosts calendar            # the 7 days from today
bromigos ghosts calendar --day      # today
bromigos ghosts calendar --month    # this month as a grid
```

Every company's scheduled jobs: when each runs next, what ran (filed, failed or missed),
and deadlines such as a question that expires. Times are your computer's.

### The crew

```bash
bromigos ghosts crew
```

Each company's ghosts: their role, the jobs they own, this week's work, how often their
work lands (merged pull requests, or job runs that filed), what they cost to run (plan
tokens, a free local model, or a metered frontier model), and the tickets on each one's
plate in the company's tracker.

### The cast

```bash
bromigos ghosts cast            # every ghost: its job, its name, how to call it, what it does
bromigos ghosts cast --json
```

Each ghost is its job plus a short name, such as Builder · Max, and you call it by its job
(`@builder`). The newest is Artist · Iris, who makes the 3D models, technical art and Blender
renders behind the pictures and clips bromigOS ships. Until her portrait is drawn, her job icon
(a brush) and her letters show where a portrait would.

| Ghost | Call it | What it does |
|---|---|---|
| Lead · VECTOR | `@lead` | Runs the shift: talks with you, sizes the work and hands it out. |
| Builder · Max | `@builder` | Builds one ticket at a time in its own worktree and opens the pull request. |
| Reviewer · Ruth | `@reviewer` | Reads every pull request a second time and names what is wrong. |
| Gatekeeper · Grant | `@gatekeeper` | The gate review: nothing merges until it passes here. |
| Tester · Tess | `@tester` | Runs the checks for real and writes the missing tests. |
| Scout · Skye | `@scout` | Looks around our code and the outside world and reports what it found. |
| Researcher · Ian | `@researcher` | Reads outside docs and projects and brings back linked answers. |
| Writer · Paige | `@writer` | Writes the docs, the manual, the site and the briefs. |
| Analyst · Nate | `@analyst` | Reads the numbers: cost, headroom, what worked and what to keep. |
| Triage · Tom | `@triage` | Sorts, sizes and tidies new and stale tickets. |
| Planner · Owen | `@planner` | Turns a goal into a plan with a clear done contract. |
| Plan Reviewer · Lena | `@plan-reviewer` | Checks a plan and blocks it only on a real gap. |
| Architect · Hugo | `@architect` | Settles the hard design calls before anyone builds. |
| Risk Reviewer · Zoe | `@risk-reviewer` | A second look at anything touching money, sign-in or secrets. |
| Verifier · Vera | `@verifier` | Matches every claim to what really ran. |
| Design Judge · June | `@judge` | Scores renders against the approved design; never judges its own work. |
| Designer · Diego | `@designer` | Builds screens to the approved design. |
| Artist · Iris | `@artist` | Makes 3D models, technical art and renders in Blender, and turns them into the pictures and clips we ship. |
| CI Doctor · Cole | `@ci-doctor` | Fixes red builds, one fix at a time. |
| Shift Doctor · Nina | `@shift-doctor` | Watches the shift itself and unsticks stuck runs, queues and pipelines. |
| Security · Kai | `@security` | Watches secrets, traffic and risky dependencies. |
| Archivist · Ada | `@archivist` | Keeps handoffs, decisions and briefs filed and findable. |
| Ops · Otto | `@ops` | Changes the lab through the repo and keeps the accounts and connections up. |
| Release · Leo | `@release` | Ships releases and writes the changelog and release notes. |
| Meeting Host · Mia | `@meeting-host` | Greets each company call, keeps the agenda and turns it into tickets. |
| Desk · Ben | `@desk` | Answers at the founders' desk: pages, asks and quick lookups. |
| Mail · Ellie | `@mail` | Triages the mail: labels, filters and threads that become work. |

### The tracker

Your company's *tracker* is where its work is planned, in Plane or Linear. It holds the
tickets, each with who has it and when it's due. It also holds the weekly *cycles*, the
*modules* (larger pieces of work) and an *intake*, where ghosts' proposals wait for a person.
`bromigos ghosts tracker` shows it as your lab's session store holds it. It only reads, and
changes nothing.

```bash
bromigos ghosts tracker                        # every company's open tickets
bromigos ghosts tracker --mine                 # only the tickets assigned to you
bromigos ghosts tracker --ghost builder        # only the tickets on one ghost's plate
bromigos ghosts tracker --assignee Pat         # only one person's, by their name in the tracker
bromigos ghosts tracker --all                  # also what closed lately, and proposals in intake
bromigos ghosts tracker --company example-co   # one company (a comma list is fine)
bromigos ghosts tracker --json                 # the same, as JSON for a script
```

Give at most one of `--mine`, `--ghost` and `--assignee`. A ghost's *plate* is the open
tickets assigned to it. The screen looks like this:

```text
Example Co: 2 tickets
  cycle  Cycle 4                        ends 2026-12-04 5 of 12 done (42%)
  module Settings                       by 2026-12-20 5 of 20 done (25%)

  EX-12     In Progress   Ship the settings page                  due 2026-11-29
            pat, Builder · Max · cycle Cycle 4
  EX-14     Todo          Write the release notes
            nobody

Other Co: 0 tickets
  Nothing from its tracker yet.

--mine, --ghost ID or --assignee NAME narrows; --all adds what closed lately and proposals.
```

Each company has a block of its own:

- **Its name and how many tickets** match what you asked for.
- **A `cycle` line** for each cycle: its name, the day it ends, and how much of it is done.
- **A `module` line** for each module: its name, its target date, and how much of it is done.
- **Two lines for each ticket.** The first has its reference, its state, its title and when
  it's due. The second says who has it: people by name, ghosts in capitals, or `nobody`.
  Then its cycle, and `waiting in intake` for a proposal that waits for a person.
- **"Nothing from its tracker yet."** The store has nothing from the company's tracker
  that matches what you asked for.

When your lab can't be reached, the screen starts with a `STALE:` line. It shows the last
answer it saved, and the command ends with code 4. A session store older than your bromigOS
has no tracker yet. Then the command says so and ends with code 3.

The tracker also shows on the other screens:

- **The Command Center** (`bromigos ghosts`) lists your first five tickets under "Your
  tickets". Under Needs you, it lists a ticket of yours that is due within two days or
  overdue, and each proposal waiting in intake.
- **The calendar** (`bromigos ghosts calendar`) shows due dates and the first and last day
  of each cycle. Your tickets and overdue ones get a line each, with the ticket's address
  on the next line. Everyone else's on one day fold into one line, such as "23 tickets due
  · EX-20, EX-21, EX-22, …".
- **The crew** (`bromigos ghosts crew`) shows each ghost's plate, such as "on its plate: 1
  ticket, 1 started, 1 due soon (EX-12)". An "Any ghost" line counts the tickets no single
  ghost has yet.
- **The Lab board** shows due dates and cycles in its calendar, proposals under Needs you,
  and plates on the Crew tab. It has no person of its own, so it never shows your own
  tickets.
- **BRODEC** on the desktop shows your tickets that are due under Needs you, and due dates
  in its calendar. Click a ticket's due date there, or on the Lab board, to open
  the ticket in your tracker.

### Pages

```bash
bromigos ghosts pages
bromigos ghosts pages money
bromigos ghosts page money
```

Your company's pages (its Dossiers) as your lab's session store keeps them: `pages` lists them, pinned first, with each one's
about line and when it last changed; a few words narrow the list. `page` shows one page, found by words of its title, as plain
lines: each widget with its state and how old its numbers are, a number and its change, the first rows of a table, a list, a
note, a checklist. A figure the company's systems can't give yet shows as a dash with its reason, never as a zero. It reads
with your own sign-in and changes nothing; open the page on the desktop to work in it.

### Connections

What each of your companies has connected for its ghosts, and how each stands:

```
bromigos connect
```

Each company lists everything its ghosts can use, connected or not: Google Workspace, email, the tracker, GitHub, each model account (and whether it's benched until its usage resets), the company's own tools, the switches and budgets for making things, and social accounts.

Each line has a mark and its state in words, then one of:

- the account it is connected as;
- when it was last used;
- for a row that isn't connected, what it takes.

Add `--company NAME` to see one company.

When a `bromigos` command opens a page in your browser, the terminal says so and shows the
page's address, so you can open it yourself if no browser came up. Nothing the browser
prints, such as Chrome's "Opening in existing browser session.", lands in your terminal.

To connect your company's own tools, a founder runs `bromigos connect admin --company NAME`
(its admin system's client) or `bromigos connect token --company NAME --name CONNECTION` (a
product's token). It asks for the secret without showing it and stores it in your lab. Then it
waits until your lab says it's connected, usually about seven minutes.

The wait never goes past the limit the command prints, such as `at most 17 minutes`. Press
Ctrl-C to stop waiting. The value stays stored. Add `--no-wait` to skip the wait.

Your lab may hold the value with nothing using it yet, for example while the part of your lab
that reads it is switched off. Then the wait ends at once. The command says the value is stored
and not in use yet, and what will use it when your lab says:

```
Stored: the lab holds the studio connection of example-co, not in use yet. It is
used once the part of the lab that reads it is switched on. `bromigos connect
--company example-co` shows it as connected once it is.
```

`bromigos connect` lists such a value as `stored, not in use yet`.

If the limit passes before your lab reports the value in use, the command says the same: the
value is stored. It adds what your lab reports now, and that `bromigos lab doctor` checks why.
It still exits with 0, because storing the value worked.

To test payments, a founder hands your lab a Stripe test key:

```bash
bromigos connect stripe --company example-co
```

It asks for the key without showing it. Only a key from a Stripe sandbox is taken: one that
starts `sk_test_` or `rk_test_`. A live key is refused at once, before anything is sent to
Stripe or your lab. Then the command asks Stripe once for the sandbox's balance with the key. If
Stripe doesn't accept the key, nothing is stored and the command exits with 3. If Stripe accepts
it, your lab keeps it in its secret store, as the connection `stripe_test`, and the command waits
for your lab's report, as `bromigos connect token` does. The key is never printed: only its last
four characters, as your lab reports them. A restricted key needs Balance: Read so that the
check can run. Your lab's settings must name the company's `stripe_test` connection; if they
don't, your lab refuses it by name.

To connect a company's Google Workspace the first time, a founder runs
`bromigos connect google setup` ([below](#set-up-a-companys-google-sign-in)).

When you connect a Google account, `bromigos connect google` asks which of its folders and
mail hold customers' material. It asks once:

- It checks with your lab first. If your lab doesn't have the company's sign-in clients yet,
  or would refuse the sign-in for another reason, it says so before asking you anything.
  Right after `bromigos connect google setup` hands the clients over, it waits up to a minute
  or so while your lab picks them up.
- It keeps your answers on this computer. If the sign-in then stops, the next try uses them
  without asking again.
- Once your lab has the sign-in, later runs show the answer and use it again, for example
  `Customers' material: none (answered 12-08)`.
- To answer again, add `--ask-again`. Or give the answer with `--customer-data` and
  `--customer-mail`.

If this computer can't reach your lab's sign-in page within a few seconds, it says so. Google
then sends the sign-in back to this computer, which passes it to your lab. So the page never
waits forever after you choose **Allow**.

### Set up a company's Google sign-in

One command makes the company's Google Cloud project and turns on its Calendar, Drive, Docs
and Meet APIs, as the account you name and no other. It shows each change first and makes it
when you say yes. Then it opens Google's pages for the two steps gcloud can't do, the consent
screen and the two sign-in clients, and says what to choose on each. It finds the two files
you download, hands them to your lab, and goes on into the sign-in.

Run it once for each company, before its first `bromigos connect google`. Run it too when a
sign-in stops because your lab has no sign-in clients for the company yet. That message names
this command. Run it again any time: it does only what is missing.

You need two things:

- gcloud on this computer (the `google-cloud-cli` package).
- The company's Google account, an address of the company's own domain.

See what it would do first:

```
bromigos connect google setup --company example-co --account you@example.com --check
```

It lists the changes it would make and the client files it found, then says
`Checked only: nothing was changed.`

Then run it for real:

```
bromigos connect google setup --company example-co --account you@example.com
```

1. It says `Using you@example.com, project example-co-agents.` If gcloud here isn't signed in
   as that account, Google's page opens first so you can sign it in. Afterwards gcloud's own
   active account is put back as it was, so your other gcloud work isn't changed.
2. It lists the changes, such as making the project and turning on the APIs, and asks
   `Make these changes? [y/N]`. Type `y`. Each one prints `done:` when it's made. If the
   project and its APIs are already there, it says so and goes on.
3. Unless the two client files are in your downloads folder already, it prints two of
   Google's pages and opens them: the consent screen and the clients. Under each it says what
   to choose. Choose **Internal** for the audience (a personal `@gmail.com` account has no
   Internal: choose **External**, add yourself under Test users, and press **Publish app** so
   it says **In production**; at the sign-in, Google's "hasn't verified this app" screen is your
   own app: click Advanced, then "Go to … (unsafe)"). Make a **Web application** client with
   the one redirect address it prints, then a **Desktop app** client. The redirect is your
   lab's public address, such as `https://sessions.ts.bromigos.org/v1/connect/google/callback`,
   even when this computer reaches the lab at a `.local` name: Google refuses a `.local`
   redirect. Download the JSON file
   of each as soon as you make it.
4. Press Enter when both files are in your downloads folder. It prints `Found the web
   client`, `Found the desktop client`, and `Handed the lab the web client (secret ending
   …)` for each. Only the last few characters of a secret are shown.
5. It goes straight on into the sign-in, as the company's account. If the company's main
   Google connection is another account's already, it stops here instead and prints the two
   next commands: connect your account beside it, or sign the main one in again.

**Set up as one account, connect another.** The person who makes the project and the clients
doesn't have to be the account the agents use. Add `--connection NAME` and, after handing over
the clients, it signs in that account of the company instead of the main one:

```
bromigos connect google setup --company example-co --account admin@example.com --mail --connection sam
```

Here admin@example.com makes the project and the clients, then Google's page opens for the
account named `sam` (sign in as it there), with its mailbox because of `--mail`. Every agent of
the company may use `sam`, as for any account you connect with `--connection`.

**An account just for meetings.** If you're setting up an account only so VECTOR can join your
calls and read their notes, add `--use meeting`. That account is then the meeting agent's
alone from its first sign-in, and no other agent of the company ever gets it:

```
bromigos connect google setup --company example-co --account admin@example.com --connection sam --use meeting
```

`--use` goes with `--connection`; without it the account is for every agent (`--use all`).
Later, `bromigos connect google --company example-co --connection sam --change-use all` or
`--change-use meeting` changes who may use it, with no new sign-in.

Add `--mail` to turn on the Gmail API too, for a sign-in with `--mail`. `--project ID` uses
another project id than `example-co-agents`. `--from DIR` looks for the files in another
folder. `--no-browser` prints Google's pages without opening them.

If it stops, it says why, and nothing after that point was changed:

- **gcloud isn't installed.** Install the `google-cloud-cli` package and run it again.
- **Name the company's Google account with --account.** gcloud here holds no account of the
  company's domain, or several and it can't ask which. Add `--account you@example.com`.
- **The account isn't one of the company's domain.** Use an address of the company's own
  domain. This keeps it from making anything in another company's Google.
- **The project exists but your account can't open it.** Another account made it: one of the
  company's, or someone else's. Google says the same thing about an id nobody has, so it
  first reads the project as the company's other accounts gcloud here is signed in as. When
  one of them can open it, it names that account. Otherwise it names the company's main
  Google connection, if your lab knows it. Then do one of these:
  - Run again as the account that made it, such as `--account admin@example.com`.
  - Have that account give yours the Owner role on the project.
  - Choose another id with `--project`, such as `--project example-co-ghosts`.
- **The project is deleted.** Restore it in the Google Cloud console, or choose another with
  `--project`.
- **It couldn't make one change.** It names the change and Google's reason. Fix that, then
  run the command again. It does only what is still missing.
- **No client file there yet.** The file must be the JSON you downloaded for this project, a
  `client_secret_….json` file. Download it again, or point `--from` at the folder it's in.
- **Your lab doesn't list the company.** `bromigos connect` lists your companies by their
  short names. Use one of those with `--company`.

Outside a terminal, it can't ask you anything. Add `--yes` to make the changes without
asking. It stops after printing Google's pages, and tells you to run it again once the files
are downloaded.

### Sign VECTOR's seat in

VECTOR joins the founders' call as its own Google Workspace seat, from its desk in your lab.
The seat is signed in once, on the desk, by an owner:

```
bromigos desk sign-in --company example-co
```

Your lab starts the desk with no call, and your browser opens its live view with the keyboard
and mouse. Sign the seat in on Google's page there, with its password and 2-step code. The
command says when the seat is signed in, and the desk closes itself. The seat stays signed in
from call to call. When Google asks again, the shift doctor tells you to run it again.

The password and codes go only into Google's page on the desk. `--no-browser` prints the
view's address instead of opening it.

While it waits, it says what it is waiting for, once a minute. If your lab can't start the
desk, it says why in one line and stops. If you stop it with Ctrl-C, run it again: it picks up
the start you already asked for. Your lab clears a start as soon as it says how it went, and
by itself ten minutes after you asked at the latest.

### VECTOR's seat signs itself in

Your lab can be the seat's sign-in instead of a password: Google sends the seat to your lab,
and only VECTOR's desk answers, so the desk signs the seat in by itself, with no password and
no 2-step code, whenever Google asks. Set it up once per company, as a super admin of its
Google Workspace:

```
bromigos desk sso --company example-co
```

It saves your lab's certificate to a file (the public half; the key never leaves your lab),
prints what Google Admin asks for, and opens each Admin page in turn: an `Agents`
organisational unit with the seat in it, a SAML SSO profile with your lab's values and
certificate, and the profile assigned to that unit only. When Google shows the new profile's
SP details, paste its Entity ID and ACS URL when asked: your lab records them once, with the
seat, and signs for that profile and that seat only. Your lab turns the sign-in on after that. Founders stay on Google's own
sign-in: the profile is never the legacy one, which would apply to every account, and your
lab refuses to sign for anyone but the seat. If the seat has never signed in, run
`bromigos desk sign-in` once to get past Google's welcome page.

### Make a company's secrets

Some secrets a company needs are ones nobody has to choose, such as a signing key or a
webhook's shared secret. Your lab makes them for you:

```
bromigos company setup example-co             # make what's missing
bromigos company setup example-co --check     # write nothing, only check
```

Only an owner (a founder) of the company can do this. Which secrets a company gets is your
lab's to say. The command shows one line per secret, by name:

| It says | What it means |
|---|---|
| **made** | Your lab made it just now. |
| **already there** | It was made before. Your lab never changes or replaces it. |
| **would be made** | With `--check`: your lab may make it. A check can't tell whether it's there already. |
| **failed** | Your lab couldn't make it. The line says why. |

Then, under "Still to do, outside this command", whatever your lab can't make this way, in
its own words, and a short summary. No secret is ever shown. `--json` prints your lab's
answer as it is.

It ends with 0 when nothing failed and 1 when a secret failed. It ends with 3 when you aren't
signed in, aren't an owner of that company, or your lab has nothing set up to make for it yet.
It ends with 4 when your lab didn't answer.

### Bring in what you made with Claude

When you plan with Claude on claude.ai (your Claude Team account, in a call or on your own),
the plans, briefs and pages it makes stay on claude.ai. Bring yours into your company, where
its ghosts read them and turn them into work:

1. Connect the Google account Claude knows you by, once: `bromigos connect google --company
   example-co`. That address is how your lab tells which conversations are yours.
2. On claude.ai, as the Team's Primary Owner: your initials at the lower left, **Organization
   settings > Data and privacy > Export data**.
3. Claude mails you a link. Open it within 24 hours, signed in to claude.ai. One zip
   downloads, or several for a large export.
4. Look first, then bring them in:

```
bromigos import claude-export ~/Downloads/data-*.zip --company example-co --check   # a dry run
bromigos import claude-export ~/Downloads/data-*.zip --company example-co
```

**Only your own.** A Team export holds every member's conversations. Only the ones of the
address you connected come in. The rest are counted ("2 conversations and 1 artifact from 1
other member, not imported") and never read further. Each member brings in their own,
signed in as themselves, and your lab refuses anything else: nothing lets one founder bring in
another's. If you connected more than one address, `--member you@example.com` says which one
the export knows you by.

**The dry run** (`--check`) sends nothing. It says how many conversations and artifacts are
yours, what is left out and why, which of yours match one of the company's calls (by time, or
by the call's name within a day), how much of customers' personal data would be taken out, and
how many documents it would make.

**Customers' personal data stays out.** The zip is read on your computer and never unpacked.
Before anything leaves your computer, keys and passwords are masked, and every e-mail address
outside the company's own domains, every phone number and every street address becomes
`[email]`, `[phone]` or `[address]`. The company's own addresses stay. Each document says how
many were taken out. People are only "Person" and "Claude".

All of your conversations come in, not only the ones from calls. Each, with the pages Claude
made in it, becomes one of the company's documents within about 15 minutes (the Documents
screen, folder "Claude conversations"), linked to the call it came from when it matches one.
The next morning the company's ghosts read what came in: open items become tickets, goals are
matched to the quarter's objectives or suggested to you, and the Dossier "From Claude: plans
and briefs into work" shows each plan beside the live work it started. Only what your
company's rules let start by itself starts; anything about money, a sign-in, legal terms or
sending outside waits for you.

Run it again on a later export: only the conversations that went on are sent, and each is
rewritten in its own document. Anthropic's export holds no artifact's own text, only its
title and link, so your artifacts list has links to open on claude.ai. Anthropic offers no way
to make the export by itself on the Team plan: the Primary Owner's click is needed each time.

It ends with 0 when everything was sent (or read, with `--check`), 1 when the lab refused an
item, 2 for a bad option or a file that isn't an export, 3 when you aren't signed in, aren't
an owner of that company, or named an address that isn't yours, and 4 when your lab didn't
answer.

### Take your context with you

Your instructions, your skills, your company's pages and VECTOR's memories are yours to take to another AI tool or
another computer, and to bring back. `bromigos context` puts them in one folder in the open formats
most AI tools now read:

- **Your instructions** as an `AGENTS.md`: the first you have of OpenCode's, Codex's, Claude
  Code's, Copilot's and Gemini CLI's own instructions file.
- **Your skills** as [Agent Skills](https://agentskills.io): every skill in `~/.agents/skills`,
  `~/.claude/skills` and the other tools' skill folders, each once.
- **A company's pages** (its Dossiers) as Markdown, with `--company`.
- **VECTOR's memories**, with `--memories`: the notes he keeps on this computer and in his space in
  your [homelab](homelab.md)'s ECHOMANCER. They go in `org.bromigos/memories.jsonl`, one memory a
  line, and in `memories.md`, the same list for you to read.

The folder is an [Agent Plugin](https://agent-plugins.org), so Codex, Copilot, Cursor, VS Code and
other tools that take Agent Plugins install it as it is.

```
bromigos context export --out ~/my-context.zip --company example-co --memories
bromigos context import ~/my-context.zip --check                       # a dry run
bromigos context import ~/my-context.zip --company example-co
```

**Bringing it in** puts the skills in `~/.agents/skills` (with `--claude`, in Claude Code's
`~/.claude/skills` too). The instructions become your OpenCode `AGENTS.md`, which
[ghost](#ghost-the-coding-agent-you-drive) reads, unless you already have one. With `--company`,
each page becomes one of that company's Dossiers, written as yours; the same page brought in again
is not doubled. A skill you already have stays as it is unless you add `--force`. `import` also
takes any other Agent Plugin, and installs its skills.

**Memories** come back into VECTOR's own space in your homelab's ECHOMANCER, filed as they were
written. A memory that is there already is not filed twice. With no ECHOMANCER set up (a `gnosis`
source with both tokens in `homelab.toml`), the memories are left out and the command says so.

**Left out and masked.** A skill another tool would refuse (its name, or no description) is left
out and named. So is a skill with something shaped like a secret in it. Keys, tokens and passwords
in your instructions, pages and memories are masked. Pages are read and written with your own sign-in
(`bromigos login`), memories with your homelab's ECHOMANCER tokens. Nothing else is sent anywhere.

### Give your ghosts read access to your code

Your lab reads a company's private repositories with the company's own GitHub App. Until the
company has one, the lead can't open a file when it answers a ghost's question, and a ghost's
shell gets no GitHub token. One command makes it:

```
bromigos connect github --company example-co            # make it: two clicks on GitHub
bromigos connect github --company example-co --check    # write nothing, only check
```

1. Your browser opens GitHub with the App's description filled in. Press **Create GitHub App**.
2. GitHub then asks where to install it. Choose **Only select repositories**, tick the
   repositories your ghosts work on, and press **Install**. Not **All repositories**: that
   covers every repository your organisation will ever have.

The App can only read: its permissions are contents and metadata, read-only, and nothing else.
It has no webhook, and only your company's organisation can install it. Your lab keeps its id,
its key and its installation, each once. The key never reaches your computer, and you never
copy anything.

Then it waits until your lab has the App, about ten minutes at most, and says:

- which repositories the App can read, by GitHub's own answer;
- a warning, by name, for any repository your ghosts work on that it can't read. Add it in the
  organisation's settings (GitHub Apps, Configure), then run the command again to check;
- a loud warning when it's installed on **all repositories**, with the exact list to tick
  instead (the repositories your ghosts work on) and where: Configure, then **Only select
  repositories**;
- a warning when it can read your company's control repository and your ghosts don't work
  there. Your ghosts never get a token for it either way;
- that none of its permissions can write;
- what works now: the lead reads the company's files when it answers a ghost, and each ghost's
  shell gets a read-only token for its own repository through the lab's egress proxy.

GitHub sends your browser back to your lab at the same address this computer uses for it (the
`url` in your settings), so the page after each click opens on this computer. If your browser
still can't open the lab's page after GitHub (a lab from before this), change the host in the
address bar to your store's address and load it again; the code in it is good for an hour. The
command says this under step 1, with your store's address.

You can take your time on GitHub's pages: the command renews your sign-in while it waits. If
the renewal doesn't work for a while, it says so once and keeps waiting; `bromigos login` in
another terminal lets it go on.

Run it again later and it says the App is **already there**, with what it reads, and starts
nothing. If something went wrong on the way, running it again picks up where it stopped:

- **The App was made but not installed**, or installed from GitHub's own page: your lab
  checks with GitHub. An installation it finds is kept; otherwise your browser opens the
  App's install page. You never make a second App.
- **The App was deleted on GitHub**: your lab checks with GitHub, retires the App it held,
  and makes a new one in the same run. If GitHub says the name is taken, an App of that name
  is still in your organisation's settings: delete it there, or add a number to the name.
- **Your lab couldn't reach GitHub just then**: nothing changes, and it says to try again.
- **Your lab's own copy of the App can't be read**: nothing changes, and it says the lab's
  operator looks at it. Your lab replaces an App only when GitHub itself says it's gone. Only an owner (a founder) of the company can do this, on a computer that can reach
your lab. It ends with 0 when it's done, 3 when you aren't allowed or GitHub's
step was refused (it says why), 4 when your lab didn't answer, and 5 when it ran out of time.

### Let your ghosts hear from GitHub at once

Without this, your lab looks at GitHub every ten minutes, so a finished check or a merge waits
for that. A second App, the company's events App, makes GitHub tell your lab as it happens:

```
bromigos connect github --company example-co --events            # two clicks on GitHub
bromigos connect github --company example-co --events --check    # write nothing, only check
```

The same two clicks: **Create GitHub App**, then **Install** on the same repositories as the
first App, and also on the company's control repository (the one your lab's planner runs in).
It sends GitHub's events (checks finished, merges, labels, new issues) to your lab's relay, a
small service outside your lab that keeps only which event happened, never what it said. Your
lab collects from the relay itself; nothing outside ever reaches your lab. Your lab keeps the
App's id, key, webhook secret and installation, each once, and makes the company's relay key.
You never copy anything. About ten minutes later your ghosts' planner wakes on GitHub's events
within seconds.

### Let your lab follow main by itself

Your lab runs each of its own images by an exact build, written down in its infrastructure
repository. Its pin bot opens one "Lab follows main" pull request that moves them all to the
newest builds; you (or your coordinator) merge it. The bot writes that pull request with a
third App, made the same way:

```
bromigos connect github --company example-co --lab-pins            # two clicks on GitHub
bromigos connect github --company example-co --lab-pins --check    # write nothing, only check
```

**Create GitHub App**, then **Install** on the one repository the command names (Only select
repositories). The App may push a branch and write a pull request there, and nothing else
anywhere; it never merges. Your lab keeps its id, key and installation, each once. You never
copy anything, and no key reaches your computer.

### Give your scheduled jobs their own GitHub allowance

GitHub limits how many calls each App makes an hour. Your company's scheduled jobs (the daily
briefs, the doctors, the keepers) and your ghosts' planner share one App, so on a busy hour one
can run out for the other. A fourth App gives the scheduled jobs an allowance of their own:

```
bromigos connect github --company example-co --schedule            # two clicks on GitHub
bromigos connect github --company example-co --schedule --check    # write nothing, only check
```

**Create GitHub App**, then **Install** on the repositories the command lists (Only select
repositories): the same ones as your company's GitHub App. It may file the jobs' tickets and
digests and rerun a failed check; everything else it only reads. Your lab keeps its id, key
and installation, each once. You never copy anything, and no key reaches your computer.
Until it is there, the jobs go on as before.

### Give the merge queue its own identity

The merge queue that tests and merges your company's pull requests can run in your lab. It
signs in as an App of its own, never as you:

```
bromigos connect github --company example-co --merge-queue            # two clicks on GitHub
bromigos connect github --company example-co --merge-queue --check    # write nothing, only check
```

**Create GitHub App**, then **Install** on the repositories the command lists (Only select
repositories). It pushes the queue's commits, merges on green, labels and comments; checks and
statuses it only reads. Your lab keeps its id, key and installation, each once, and no key
reaches your computer. Until it is there, the queue keeps running where it runs today.

It reads, and holds two more permissions: **Actions: read and write**, so your lab can start the
planner's heartbeat again if it ever stops, and **Variables: read**, so it starts it only while
your agents are switched on. Both work only in the repositories you install it on.

An events App made before these two permissions: run the same command. It opens the App's
permissions page on GitHub instead of making a new App. Set Actions to Read and write and
Variables to Read-only, and press **Save changes**; GitHub then asks once to approve the new
permissions for the installation (**Review request**, then **Accept new permissions**). Nothing
else about the App changes.

An events App made before December 2026 also sends an event for every CI job and step (Check run
and Workflow run), more than your lab's event relay may answer in a day; its check suites already
say when CI ends. Run the same command: on the same page, under **Subscribe to events**, untick
**Check run** and **Workflow run** and press **Save changes**. GitHub asks no approval for that.

### Your Claude subscriptions

Every Claude subscription your ghosts work on is in one pool that all your companies share. Add one once, for all of them:

```
bromigos connect claude --label "personal"     # the next free number
bromigos connect claude --rotate 2             # a new token for account 2
bromigos connect claude --number 1 --label personal   # only rename account 1
```

Your browser opens Claude's sign-in: sign in with the subscription's account. The token it makes is never shown on your screen or saved on your computer; the command checks it works, then hands it to your lab, which gives it to every company within about ten minutes. `bromigos connect` lists the pool once, with each account's label and when its token expires (a year after it was made; rotate it before then).

### A website your ghosts read signed in

Some work needs a website as a signed-in user. Your ghosts never use your own sign-in for that: they have an account of their own, such as `agent@example.com`. Sign that account in to the site once, on your own computer:

```
bromigos connect site --company example-co --site forum --account agent@example.com --check   # ask your lab first; nothing opens
bromigos connect site --company example-co --site forum --account agent@example.com
bromigos connect site --company example-co --site forum --remove                              # take it away again
```

A new, empty browser window opens at the site. Sign in there **as the ghosts' account, not as yourself**, leave the window open, and press Enter in the terminal. The command shows the site, the account, how many cookies it took and how long they should last, and stores them in your lab only when you answer `y`. Then the window closes and its profile is deleted. Your own browser isn't touched, and no cookie is ever shown.

Your lab's settings name the sites and the ghosts' accounts, so any other address is refused. A ghost can then read that one site during one run. It can't post there. You need Chromium, or a browser built on it, and to be a founder of the company. When the site signs the account out, run the command again.

If the browser stops by itself, the command says so and why; you didn't do anything wrong, and nothing was stored.

Some sites refuse a browser that a program opened. If the sign-in page says so, this command can't sign in there.

### Your company's Google Cloud

Your ghosts can watch and act on your company's Google Cloud project as its own service
account, never as you: read its services, alerts and errors, roll a service back, shift its
traffic, restart it or scale it within your limits, run a job. Nothing is stored for it: no key,
no password. Your project trusts your lab's own identity, once, and your lab gets tokens that
last an hour at most. A founder who owns the project sets it up once, with their own gcloud
sign-in, on their own computer:

```
bromigos connect gcloud --company example-co --check   # show every change, make none
bromigos connect gcloud --company example-co           # make them, on your yes
bromigos connect gcloud --company example-co --show    # what it may do now
```

Your company's file in your lab's repository says what the identity may do, and which project it
is for. The command fetches that file itself, so you can run it from any folder, and your own
copies of the repository stay as they are. It reads your lab's public keys with `kubectl`
(read-only). Then it reads your
project, with a `reading:` line for each thing it looks at. One of those reads takes about a
minute, and the line says so. It shows each change in plain words, and makes them only when you say yes, including turning on the Google APIs your company's reads and acts use, so you never open the console for them. Then it fills in your company's file and opens the lab
repository's pull request; merged, it works. Last, it makes the alert rules your company keeps in
a repository, when your project doesn't have them yet. A new one can take Google ten minutes to
accept; the command waits and says so. If something fails on the way, run it again: it goes on
where it stopped. Your sign-in is used for that one run
and never again. It never gives the identity billing, access control, a
secret's value, or the right to create or delete anything: those stay yours. What it does give is
still worth reading: the plan says what each right could do at worst. With the right to change a
service, someone could run code as that service's account. So leave admin and migration accounts
out of that list; the command refuses the ones that could give themselves more.

To change what it may do, change the file and run it again. It changes only what differs, and
takes away what the file no longer gives. If something in your project already has a name the file
uses, the command stops and says so, because it may be someone else's.

### Notices in Slack or Discord

Your lab can post notices to your company's Slack or Discord channel, so the founders see money
problems, stuck work and anything the ghosts couldn't handle where they already look. It only
posts: nothing written in the channel comes back. Each message links to the Lab board, where you
decide.

**Connect the channel.** In Slack, make an incoming webhook for the channel (in Discord: the
channel's settings, then Integrations, then Webhooks). Then an owner stores it; it's asked for
without being shown:

```
bromigos connect token --company example-co --name notify_slack
```

Use `notify_discord` for Discord. It must be the webhook's address: a Slack one starts
`https://hooks.slack.com/`, a Discord one `https://discord.com/api/webhooks/`. Anything else is
refused before it reaches your lab, and never shown. Your lab picks it up within about seven minutes. Then the command
says what will and won't be sent there.

**Test it.** An owner asks the lab to post one test message:

```
bromigos connect token --company example-co --name notify_slack --test
```

It says whether Slack took it, or why not in plain words, for example "the lab hasn't picked up
the address yet; it takes about seven minutes after storing". Then what will and will not be sent
there, each thing once:

```
What will and will not be sent to example-co's Slack or Discord:
  ● Slack (notify_slack, the company's channel): connected, delivering (last
      delivered 2026-11-28 03:00 PST)
  Will be sent:
    ● money (must-see, for every founder): every model account of an engine
        resting, or a budget spent
    ● alert (must-see, for every founder): a connection its service refused, or
        one that expires soon
    ● your own: reserved, digest (hourly)
  Will not be sent:
    ○ stuck (must-see), turned off by Sam Rivera on 2026-11-27 09:30 PST: work
        that reached a person after the retries and the lead both failed
    ○ your own, off: tags, lead_decided
    ✕ never, whatever is on: a call's words, customer details, secrets, or
        anyone's free text
```

Times are on your computer's clock, with its zone (PST here).

**What goes there.**

| Kind | What it is | On? |
|---|---|---|
| money | the ghosts' model accounts are all resting, so work waits, or a budget is spent | On once a channel is connected |
| stuck | work the retries and the lead couldn't finish, named by its ticket | On once a channel is connected |
| alert | a connection its service refused, or one that expires soon | On once a channel is connected |
| reserved | a question only you may decide | Off: you turn it on |
| tags | you were tagged | Off: you turn it on |
| lead_decided | the lead answered a card for you (you can undo it) | Off: you turn it on |
| digest | a morning and evening list of what waits on you | Off: you turn it on |

The first three are the company's, for every founder. An owner can turn one off, and on again;
everyone sees who did and when:

```
bromigos shift notify set example-co --must-see stuck off
```

The other four are yours, per company. Turn them on, choose when they go, or turn them off:

```
bromigos shift notify set example-co --outside reserved,lead_decided
bromigos shift notify set example-co --outside all --outside-every hourly
bromigos shift notify set example-co --outside off
```

`--outside-every` is `now` (the default), `hourly`, or `digest` (only in the morning and evening
lists). `bromigos shift notify` shows what each company sends you outside.

### Is everything on

```
bromigos ghosts status
```

One screen per company. First, anything that needs a look, each with the command or step that
fixes it: a sign-in to do again, a connection the lab hasn't picked up yet after the seven
minutes or so it takes, Google without the answer about customers' material, jobs that run on
the lab's models with no key for them, all Claude accounts resting. Then what's on, what's off,
what isn't connected, each model account, each job with the model it runs on and its next run,
and what needs you.

When every plan is out, a finished change whose review couldn't be answered waits for the
ChatGPT plan to reset. A `Reviews` line names each of these changes and the time it will be reviewed.

It says too what your sign-in can't see (the stop-all switch, the timer, the egress mode, the
engine's version), which `bromigos lab doctor` shows on your lab operator's computer.

### Run a job now, and stop making things

```
bromigos ghosts schedule                                   # every job, its model and next run
bromigos ghosts schedule run morning-brief --company example-co
bromigos ghosts acts                                       # the budgets: spent, left, the caps
bromigos ghosts acts stop --company example-co             # stop every act now; acts start undoes it
bromigos ghosts acts stop --company example-co --check     # change nothing: would the lab take my stop?
```

A run now goes to the next tick, which starts it on a Claude account that has room and tells
you what happened. A stop waits until your lab reports it.

#### Check a stop before you need it

Only a founder of the company can stop its acts. Check that your stop would work before the
day you need it, with `--check`. It sends nothing, and the ghosts keep working:

```
bromigos ghosts acts stop --company example-co --check
```

It prints the switch now, such as `Making things is on: the ghosts may make things within
the budgets.` If the company is stopped already, it says that `acts stop` would change
nothing. Then your lab answers the same question a real stop would ask. It checks your
sign-in, that you're a founder of the company, and that the lab takes this company's stop. It
says how fast the stop would hold. The last line is `Checked only: nothing was sent.`
`acts start --check` checks lifting a stop the same way.

If the lab would refuse your stop, it says why, such as a sign-in to do again or an account
that isn't a founder's. Fix that, then check again. If it says your lab's receiver can't
check a stop without making it, your lab runs an older version. Your lab's operator can
update it. Until then, only a real stop shows whether yours is taken.

A real stop prints `The lab reports making things stopped: every act is refused.` once the
lab reports it, usually within a few minutes. If the lab hasn't reported it after ten
minutes, the command says what the lab reports now. `bromigos ghosts acts --company
example-co` shows it when the lab catches up, and `bromigos lab doctor` checks why it hasn't.

### Tell them how they did

```bash
bromigos ghosts feedback GS-12 down --comment "too long"
bromigos ghosts feedback --schedule weekly-recap up
```

A thumbs up or down, with a few words if you like, on a result, a scheduled job or a ghost.
It changes nothing by itself. When the same thing keeps coming up, VECTOR drafts a change
(the job's instructions, say) and it lands in **Needs you** for your yes.

### Tell VECTOR what to do

```bash
bromigos ghosts direct "pause the research job" --company example-co
```

The same as saying it to VECTOR in your BRODEC chat: VECTOR reads it twice, the same rules
apply, and nothing starts unless they allow it. Only an owner of the company can do this,
from a sign-in (a personal access token can't). [What VECTOR starts by himself](lead.md)
lists the rules, and how to pause or stop him.

### Your mail

Once a mailbox is connected (`bromigos connect google --company example-co --mail`), the lab's
mail keeper sorts it, labels and archives what needs no answer, and writes reply drafts and
follow-ups in the real threads. It notices a thread that went quiet, such as an application
you sent that nobody answered, and drafts the follow-up. Customers' mail is never read.

See what it did for you, most urgent first:

```text
bromigos mail triage --company example-co
```

It lists what needs you (drafts waiting for your Send, "make this a filter?"), then the labels
and filters it made for you, then the rest (archived, marked read, drafted), each with why and
whether you can still undo it, then each mailbox's last pass. While the lab runs the keeper as
a dry run, it says what it would have done and changes nothing in Gmail.

Sending is your switch, for each mailbox. It starts at drafts only, and only you can change it:

```text
bromigos mail switch ask --company example-co
bromigos mail switch auto --company example-co --rule follow_ups --per-day 5
bromigos mail switch drafts --company example-co
```

- **drafts**: the keeper only drafts. You send from Gmail yourself.
- **ask**: each send waits for you. Tap Send in BRODEC or Lab, or use `bromigos mail send`.
- **auto**: follow-ups (`--rule follow_ups`) and replies to people you've written to before
  (`--rule known_contacts`) go by themselves, up to `--per-day` a day. Anything else waits for you.

Add `--connection nick` for a further Google account's mailbox. A mail that asks to be sent is
never your yes. Only your own tap, or a rule you set here, sends anything.

See what waits for you, read each draft in Gmail by its link, then send it or keep it:

```text
bromigos mail sends --company example-co
bromigos mail send r-512 --company example-co
bromigos mail send r-512 --company example-co --not-now
```

### Your personal space

Your personal space is a company of one, `personal`: your own mailbox, sorted by the same
keeper, seen only on your own devices. Its control repository is on your own GitHub account,
never in a company's organisation. Set it up in this order, each a command that says what to
click:

```text
bromigos business setup control-repo --repo you/personal-ghosts
bromigos connect google setup --company personal --account you@gmail.com --mail
bromigos connect google --company personal --mail --customer-mail none
bromigos mail triage --company personal
```

1. The [control repository](business.md#a-control-repository-on-your-own-account), private, on
   your account, and its own runner App installed on it alone. It ends with the repository's
   ids and the lab's lane settings, which your lab's pull request takes.
2. [Your Google sign-in](#set-up-a-companys-google-sign-in) for a personal `@gmail.com`
   account: **External**, you as a test user, then **Publish app**.
3. The sign-in, with mail. `--customer-mail none`: nothing in your own mailbox is a customer's.
4. [What the keeper did](#your-mail), what needs you first.

## Look at one session

```bash
bromigos ghosts show GS-12
```

You can name a session in several ways:

| You type | It finds |
|---|---|
| `GS-12` | The session's short name. |
| `my-org/widgets#34` | The session for a GitHub issue or pull request. |
| `plane:WID-7` | The session for a Plane work item. |
| `lead:<id>` | The session for a request you made to the fleet's lead. |
| `brodec:<job id>` | A BRODEC machine job. See [below](#on-this-computer). |

It shows:

- the sessions it is linked to: the stretch you spent at a ghost's terminal after you took
  its wheel links back to the ghost's session, and the ghost's session links to it
- where the work lives: the issue, the pull request and every run, with their links
- each attempt: a first try, then a fix if the checks failed
- each review, and how many of the checks it covered
- what you can do, and where
- the last 10 events

The "What you can do, and where" part uses the store's own sentences. For example:

```text
What you can do, and where
  Transcript:  No transcript was captured; open the run log
               https://github.com/my-org/agents/actions/runs/7000000002
  Diff:        In the pull request.
               https://github.com/my-org/widgets/pull/35
  Screen:      Screen isn't recorded for fleet runs.
  Stop:        In GitHub: take the agent-ready label off to stop.
```

Each linked session has its short name, its title, the command that opens it, and a link:
click it to open that session in BRODEC.
On the session of your stretch at a ghost's wheel:

```text
Linked sessions
  Came from   GS-20  Make the backup page say when the last backup ran
              fleet task · Fandroid · Writing the change
              bromigos ghosts show GS-20
              bromigos-shift:/c/example-co/s/GS-20
```

And on the ghost's session, the stretch at its wheel:

```text
Linked sessions
  Went to     GS-21  At the wheel of GS-20
              interactive session · closed
              bromigos ghosts show GS-21
              bromigos-shift:/c/example-co/s/GS-21
```

A session you can't open is said as "a session you can't open".

Some things aren't kept for every kind of work. Work that ended before your lab had a
session store has no transcript and no recording of its screen. The line says so, and
links to the place that has what there is, such as the run's log on GitHub.

## Take a ghost's work onto your computer

A ghost's work can hold files that run things on your computer when you open it. A Claude
Code hook or an `.envrc` file are two examples. `bromigos ghosts take` fetches the work into
a new folder with those files switched off. Then it opens Claude Code there, with your own
settings only.

```bash
bromigos ghosts take ./branch.bundle
```

`./branch.bundle` is the file a ghost's run keeps its work in. A git address works too.
The command lists each file it held back. When you've read the work and trust it, put
them back:

```bash
bromigos ghosts accept branch
```

From then on, opening the folder uses its own settings, hooks included.

For power users:

- `--engine codex` opens Codex instead. `--no-open` only fetches. `--into DIR` names the
  folder, and `--branch NAME` picks a branch.
- Claude Code starts as `claude --setting-sources user`.
- The held files stay in git, left out by a sparse checkout, so `git status` is clean. They
  are `.claude/`, `.mcp.json`, `.codex/`, `CLAUDE.md`, `AGENTS.md`, `.envrc`, `.vscode/`,
  git hook folders and more, at any depth. `git ls-files -t` marks each with `S`.
- The full list and how it works are in [the ghosts docs](https://github.com/bromigos-org/bromigOS/blob/main/docs/ghosts.md#taking-a-ghosts-work-take-and-accept).

## Watch one live

```bash
bromigos ghosts watch GS-13
```

It prints the last 10 events, then each new one as it happens. Press
<kbd>Ctrl</kbd>+<kbd>C</kbd> to stop watching. The ghost carries on.

If the connection drops, it reconnects by itself and carries on from the last event it
showed. Every event has a number, so nothing is shown twice and nothing is skipped. To
start from an earlier point, give the number of the last event you saw:

```bash
bromigos ghosts watch GS-13 --after 40
```

When the session ends, watching ends too.

## ghost, the coding agent you drive

Your ghosts work without you. `ghost` is the one you drive yourself: a coding agent in
your terminal that hands each job to the right model, starting with your lab's own. It
comes with bromigOS in the `bromigos-ghost` package, and system updates keep it current.
Its own guide is [ghost's first session](https://github.com/bromigos-org/ghost/blob/main/docs/first-session.md).

To connect it to your lab's model gateway, run this once:

```bash
bromigos ghost setup
```

It reads your gateway key from Vault with your own Vault login (run `vault login` first),
fetches OpenCode, the program a ghost session runs in, and hands the key to `ghost setup`.
ghost checks the key against the gateway and keeps it in your keyring, never in its
config file. Then it lists the models the key can use. The key is never shown.

It finds the gateway and the key through your private overlay (`bromigos-private edit`).
The gateway is `endpoints.litellm`, with `/v1` added. The key is in the field
`gateway_key` at `ghost/gateway` under `vault.root`, your lab's own Vault folder. If your
key is somewhere else, name it in the overlay:

```yaml
vault:
  paths:
    ghost_gateway: secret/path/to/your/key   # the field gateway_key; or PATH#FIELD
```

`--gateway URL` and `--vault PATH#FIELD` do the same for one run. Without a lab, use
ghost's own `ghost setup --gateway URL`, for example with Ollama on this computer:
`ghost setup --gateway http://127.0.0.1:11434/v1 --no-key`.

### Start a coding session

You can start ghost from the desktop in three ways:

- **The menu.** Press <kbd>Super</kbd>+<kbd>Space</kbd>, type `ghost` and choose **Start
  ghost**. Then choose the folder it should work in.
- **A key.** <kbd>Super</kbd>+<kbd>Enter</kbd> asks for the folder straight away. If your
  window keys use Super, it's <kbd>Alt</kbd>+<kbd>Enter</kbd>.
- **The app launcher.** Press <kbd>Alt</kbd>+<kbd>P</kbd> and choose **ghost**. It starts in
  your home folder.

The list of folders has your recent projects first, then the folders you use most, then
your home folder. For any other folder, type its path and press
<kbd>Ctrl</kbd>+<kbd>Enter</kbd>.

ghost opens in your terminal, and the terminal closes when you quit it. If ghost can't
start, for example because no model is connected yet, the terminal stays open: read what
ghost says and type the command it names right there. If ghost isn't installed, the app
launcher doesn't list it, and the menu's line says how to get it.

In a terminal, run `bromigos code` in your project folder. If you are in another folder,
switch to the project first:

```bash
cd your-project
bromigos code
```

`bromigos code` starts ghost in the folder you are in. It finds `ghost` on your `PATH`, or
where the `bromigos-ghost` package puts it (`/usr/lib/ghost-shift/harness/bin/ghost.mjs`).
Pass ghost arguments after `code`. For example, `bromigos code run "fix the tests"` runs
`ghost run "fix the tests"`. Use `bromigos code --help` for launcher help and
`bromigos code -- --help` for ghost's own help. Ghost uses the models you connected with
`ghost setup`.

### What ghost shows you

You talk to Lead · VECTOR, who hands work to the other jobs. Each job has a name and a
mark, such as `▣ Builder · Max`, and you still call it by its job: `@builder`.

- Under the prompt, ghost names the model that answers and who pays for it, such as
  "GPT-6.2 Sol · ChatGPT plan". On a key billed by the token, it adds the session's cost.
- While a job works, its latest steps show above the prompt.
- In a wide terminal, **Crew** at the side lists every job that worked in the session and
  whether it's working, done, failed or stopped.

- A new session opens on ghost's start screen: the ghost, ghost's version, your company, who
  answers, and where to go next (`/tickets`, `/fleet`, ctrl+p).
- `/next` (Next turn) shows what the clock starts next on each runner pool, scrolling toward a
  NOW line, and what it holds back (publish, merge line, pin, review, roll-out, check).
- `/stages` (Stage lines) draws the last hour of work as a railway graph: each ticket is a line
  in its ghost's colour, from ticket and writing through PR, review, CI, merge, pin and
  roll-out to live. A flat stretch is waiting; a line going back up is a retry.
- When a session ends, ghost says how to carry it on: `ghost -s <session>`, or `ghost -c` for
  the last one.
- `/holds` (Why it waits) answers "why is the work waiting?": each gate that can hold work
  (GitHub's allowance, the slots, the lab machines, review, the merge line and more) says HOLD,
  GO or ?, with what waits on it and what frees it. The top line names the cause.
- `/throughput` (Throughput) answers "is the fleet moving?": work started, merged and live by
  day, and each engine tick's ready and started work over the last two hours.
- When the loop guard stops a `ghost run`, the terminal says so and why ("kept making the same
  read call (3 times in a row)"). Reading different parts of one file is not a loop.
- A key ghost holds that a program prints is blanked (`[key held by ghost]`) before the model
  or ghost's records see it (ghost 0.1.25).
- Where your lab runs VECTOR's rounds, the Company block's top line is the newest line of
  VECTOR's record: what it did, and why. Click it, or type `/vector`, for the whole record,
  newest first; Enter opens the ticket a line is about (ghost 0.1.26).
- When your ChatGPT plan runs out, the Lead goes on with your own signed-in Claude Code, then
  with your lab's model (ghost 0.1.27).
- `ghost evaluate`, or `/evaluate` in a session, draws a company's work and machines as
  charts, with a reading in plain words. With a session store too old for it, it says so
  (ghost 0.1.27).
- A spent ChatGPT plan is remembered: a new session starts on the next model at once, and the
  plan is asked again at its reset, after six hours at the latest (ghost 0.1.28).
- `ghost dossiers`, `ghost evaluate`, `ghost history` and `ghost continue` use the company the
  folder belongs to, unless you give `--company` (ghost 0.1.28).
- A work folder written in `companyFolders` through a link belongs to the company you gave it.
  Up to ghost 0.1.28 its sessions went to your default company. If you have such a folder,
  look with `ghost history --company <your default company>` and take them back with
  `ghost history <session> --company <it> --forget` (ghost 0.1.29).
- A repository's own settings can run programs as you. When a job goes to another folder with
  settings you haven't allowed, ghost asks on its screen, once, and shows what they would run.
  With no, or with nobody at the screen, the job works without them and says so. Update if you
  said yes to a repository's settings and send jobs from there into others: up to ghost 0.1.29
  some of those folders' settings loaded without a question (ghost 0.1.30).

ghost has its own colours for dark and light terminals. To use another theme, pick one in
the session, and ghost keeps your choice. To turn colour off in ghost's own messages, set
`NO_COLOR`.

### Repositories with their own settings

A repository can carry its own settings for coding agents (`opencode.json` or a `.opencode`
folder), and they can run programs as you. The first time you start ghost in such a
repository, it shows what they would do and asks. Say yes only if you trust everyone who
can change that repository. If you say no, ghost works there with your own settings.

If those files change later, ghost asks again. `ghost trust` shows the settings and your
answer, and `ghost trust --list` shows every answer you gave.

### Who is working

`ghost run` names the crew as it works: `◆ Lead · VECTOR · GPT-6.2 Sol · ChatGPT plan` when the Lead starts,
and `→ ▣ Builder · Max: <goal>` when it hands a job on. `ghost doctor --models` lists every job the same way,
with the model it runs on now and, last, what you type to call it (`@builder`).

### More than one Claude plan

If you have more than one Claude plan, ghost can use them in turn. When one runs out, it carries on with the next.
For each extra plan, sign in once in a Claude Code folder of its own, then tell ghost about the folder:

```sh
CLAUDE_CONFIG_DIR=~/.claude-work claude          # type /login, sign in with the other account, then quit
ghost setup --claude --account ~/.claude-work
```

`ghost doctor --models --check` shows the order they are used in. `ghost setup --claude --no-account
~/.claude-work` stops using one.

Before ghost uses your Claude Code, it checks that the program keeps what ghost sends it as text, so that a file
named with `@` in a message is not read into it. If the check fails, `ghost doctor --models` says why, usually that
`claude update` is needed.

### Keep ghost running with no screen

bromigOS keeps a ghost running for you from the moment you log in, with no terminal open.
It is a user service called `ghost.service`, and `bromigos update` turns it on. It runs
`ghost serve` in your home folder and starts it again if it crashes. So VECTOR, BRODEC and
your scripts can always start a session on this computer.

```bash
systemctl --user status ghost                 # is it running
journalctl --user -u ghost                    # what it said
systemctl --user restart ghost                # start it again, e.g. after changing ghost's settings
systemctl --user disable --now ghost.service  # turn it off; it stays off after updates
systemctl --user enable --now ghost.service   # turn it back on
```

A ghost you open in a terminal works beside it. If the service fails five times in five
minutes, it stops trying until you log in again. `journalctl` shows why.

`ghost run` ends when its first reply does, and takes any job it handed work to with it.
For long work, or for a program that starts sessions by itself (BRODEC, a login service, a
script), keep a ghost running with no terminal. The service above does that in your home
folder. To run one by hand, in another folder:

```bash
cd ~/work && ghost serve &
ghost ctl hello                 # is it up: ghost's version and how many sessions it has
```

`ghost serve` is OpenCode's own server with ghost's jobs loaded, started in the folder you
run it from. As soon as it listens, ghost's *control socket* is up: a local socket, only for
your user, at `$XDG_RUNTIME_DIR/ghost-shift/control.sock`. Programs on this computer use it to
list sessions, follow their events, start one, steer it and answer its questions. Each
session started over it runs in the server until it ends, with the jobs it hands work to.

To start a session from a script:

```bash
ghost ctl session.start '{"folder":"'"$PWD"'/app","job":"builder","mode":"ask","text":"fix the tests"}'
```

In `ask` mode, the default, every file edit and command waits for an answer. `auto` lets
the job work within its own rules without asking. Push, merge, `commit --amend` and
`reset --hard` are refused in both modes, with no question, unless the session is started
with `"hard_denies":"ask"`: then each one asks you first.

ghost picks the server's password and never prints it; set `OPENCODE_SERVER_PASSWORD` to
choose your own. Stopping ghost stops the server too. `--port` and OpenCode's other `serve`
flags pass through. To have the login service serve another folder, override its folder:
`systemctl --user edit ghost`, then add `[Service]` and `WorkingDirectory=/path/to/folder`. For
an untrusted repository, `ghost --sandbox serve` does the same in a box
([below](#a-session-in-a-sandbox)). Every method of the socket is in ghost's
[control socket guide](https://github.com/bromigos-org/ghost/blob/main/docs/control-socket.md).

### A session in a sandbox

For a repository you don't fully trust, start ghost with `--sandbox`: `ghost --sandbox run "..."`, or
`ghost --sandbox` for the terminal screen. The whole session then runs in a box. It can't see your home
folder, your keys, your other programs or your local network. Your model keys stay outside, and ghost adds
them to model requests on the way out. The session works on a copy of your last commit, and when it ends,
its work comes back as a `sandbox/...` branch. Look at the change before you build or check it out.

It needs the `bubblewrap` package. It does not stop a job from sending the code it works on to the internet.
On the terminal screen, the box has a terminal of its own: what it draws reaches yours, but a job can't
write to your clipboard or send your terminal commands beyond the screen. Where no box can be made, ghost
says why and starts nothing.

Accounts you connected with `ghost setup accounts` work in the sandbox too, with their keys and tokens kept outside it:
API keys, and the ChatGPT and Copilot plans. Plans in the sandbox have been tried only against stand-in services so
far; if a session on your plan fails there, run it without `--sandbox` and report it.

Your own Claude Code (the CC: rungs) can run there too, on a sign-in made for the sandbox alone:
`ghost setup --claude --sandbox-sign-in` starts Claude Code in `~/.claude-sandbox`; type `/login`, sign in, and quit.
It runs beside the sandbox in a box of its own, and your usual Claude folder never goes into either. This is a second
sign-in of your Claude account: sign it out at claude.ai (Settings, sessions) if you stop using it. It has been tried
only against stand-ins so far; if it fails for you, run without `--sandbox` and report it.

`ghost --sandbox serve` runs `ghost serve` in the box for the repository you start it in, so BRODEC and
`ghost ctl` can start and follow sandboxed sessions over the usual control socket. Inside the box, permission
prompts are not a boundary: a job can answer them itself. The box is the boundary.

### Tickets from ghost

ghost can file work it finds as tickets in your company's tracker, the same way your
company's own ghosts do. It asks you first. To file one yourself, run `ghost ticket`.
When your company's lab runs a ticket service, the same `bromigos ghost setup` connects
it, with nothing to fill in. Run `vault login` and `gh auth login` first. Then it:

1. finds your company map, `ghost-companies.json`, with your own GitHub login. The map
   says which of your company's repositories file into which project, and your name in
   the company's tracker;
2. makes your own tickets key in Vault with your own Vault login, if you don't have one
   yet. Nobody sees the key, and an existing key is never replaced;
3. hands both to `ghost tickets setup`.

`ghost tickets where` then tells you, in any folder, where its tickets go. To make or
check your key on its own, run `bromigos ghost tickets-key` (`--check` only says whether
you have one). If your lab differs from the usual, you can set things for one run with
`--tickets URL`, `--tickets-vault PATH#FIELD` and `--companies OWNER/REPO`. You can also
set them in your private overlay, as `endpoints.ghost_tickets`, `vault.paths.ghost_tickets`
and `ghost.companies`. `--no-tickets` skips tickets.

### A session that stays

`bromigos lead` opens one ghost session that keeps running when you leave it. You type in it, close the
terminal, and later the same command brings you back to where you were, with everything said so far:

```bash
bromigos lead
```

Leave with Ctrl-b, then d (tmux's own key; the bottom line of the screen names yours if you changed it). An
answer that is still being written goes on without you. Quitting ghost ends the session until you open it
again; so does a restart of the computer. It needs tmux (`bromigos-apps-terminal` has it).

In [Herdr](https://herdr.dev), its list of agents shows the session as "VECTOR · Lead" while it is open in a
terminal there: whether it works, waits for you or is done. A click takes you to it.

It works in the folder you gave `bromigos ghost setup coordinator`, or in your home folder. `--folder DIR` picks
another one when the session starts.

A script, or another coding session, can leave a message in it:

```bash
bromigos lead tell --from night-script "The backup failed twice."
```

ghost shows such a message as a program's, with its name. It is information for your Lead, not your word: nothing is
done in your name because of it, until you write yourself. Your Lead may start a builder by its own judgement after
reading it. The builder's record then says "The Lead, on a message of night-script", not you. It never starts one that
way for money, legal matters, secrets, sign-ins, who may approve, your private space or deleting data. This needs a
ghost and a session store that both know it; older ones start nothing after such a message. The first message in the session has to be yours. After that,
`tell` starts the session without a window when it isn't running. A ghost too old to know the difference gets no
message, and the command says so.

### Ask ghost from Claude Code or Codex

Your Claude Code, Codex and `ghost` sessions can write to each other. In Claude Code, say
"ask ghost whether the tests pass". It sends the question to your ghost session and tells you
the answer. In ghost, say "tell the Claude Code session that the schema changed".

There is nothing to set up. bromigOS gives both programs ghost's tools when you sign in, and
their next session has them. This needs a ghost newer than 0.1.31.

- **Who it is from.** Each message carries the name of the session that sent it. It never counts
  as yours, and it can't approve anything or answer a question for you.
- **Which sessions.** A session reaches only sessions of the same company.
- **One that is closed.** The message waits and arrives when that session starts again.

To take the tools out, run `ghost mcp serve --remove`. They stay out until you run
`ghost mcp serve --add`. ghost's own page has the details:
[messages between sessions](https://github.com/bromigos-org/ghost/blob/main/docs/messages.md).

### ghost as the coordinator

If you coordinate your companies' build from one folder (where a Claude Code session with
VECTOR's tools runs today), one command sets ghost up to do the same job there:

```bash
cd ~/your-org-folder
bromigos ghost setup coordinator --wrapper ~/bin/push-as-builder.sh
ghost login     # once: your sessions show in BRODEC, and your Lead may start your builders
ghost
```

With ghost 0.1.22, `ghost login` also registers this computer for your account in each company you own, so your
Lead starts, steers, stops and queues your builders as you, with no step of yours. ghost's own code signs each of
those calls, never the model. Your session store allows each signed call once, starts at most 20 builders an hour
from it, and builders never merge. Anything that can drive your ghost session, or run as you on this computer, can
start builders in your name: that is the trust this gives. To stop it, run `ghost logout`, or remove the computer
in BRODEC (Settings, Devices, Ghosts that act for you).

If VECTOR's tools were sometimes missing in a session on a busy computer, run `bromigos ghost setup coordinator` once
more: it now tells ghost which protocol they speak, so tools that start late still arrive a moment later. It keeps
everything else as it is.

`ghost login` trusts the certificates your computer trusts, and for registering this computer also the CA ghost.json
names, so it reaches a session store served under your lab's own CA (ghost 0.1.23). If it can't, it says why. It opens
the approval page in your browser for you (ghost 0.1.24), and still prints the page and the code for a computer
without a screen.

It changes only what is missing or different, so you can run it again at any time; it
says "kept" for each part that was already right. In order, it:

1. runs `bromigos ghost setup` (the gateway and your tickets) if ghost has no gateway yet.
   `--keys-again` runs it anyway, `--no-gateway` never;
2. gives ghost VECTOR's tools: the `bromigos` MCP server as VECTOR's seat (`flow`, `search`,
   `act`), the same server a Claude Code session in that folder uses. Its settings hold only
   paths, such as the Vault configuration the seat signs in with; the seat's password stays in
   Vault;
3. writes the builders' rules into a file every ghost session reads: each job that writes
   code works in its own git worktree, every GitHub write goes through your push wrapper
   (`--wrapper`), and no job ever merges. When you state a standing rule ("from now on ..."), the
   Lead proposes it as a company rule through VECTOR's tools the same turn, so it isn't lost when the
   session ends. Every separate thing you ask for, even in passing and off the topic, becomes a
   ticket the same turn while the conversation goes on, and the Lead tells you each in one line
   ("Filed EXA-12 → fleet"). Your fleet takes the work by default, in every repository, and a ticket
   waits in line while it is full; a builder on this computer takes what
   needs this computer (a desktop render, your devices, this workstation's setup, secrets kept here,
   hardware) or a file no ghost can change yet, and anything when the fleet is stuck. You are
   asked only about money, legal matters, a secret only you hold, arming, and what only you can say
   yes to (a sign-in as you, who may approve, your private space, deleting data).
   An update of bromigOS brings this file up to date by itself. If you changed it by hand, yours
   stays, and `bromigos lead` tells you once that there are new rules.
   `--also-read FILE` adds rules files of your own;
4. lets ghost's Lead run commands (`jobs.lead.shell: "full"`), so it watches CI and merge
   loops itself with background shells and monitors that wake it when something happens
   (ghost 0.1.6 or later); a push or a merge is still refused. Its monitors run up to 4 hours
   unless it asks for another time (at most a day), 8 at once (`monitor` in ghost.json; a time
   or a number you set there yourself is kept), because a merge through the queue or a CI run often outlasts
   ghost's 30-minute default. It also files the folder's
   sessions under your company and connects your session store (from
   `~/.config/bromigos/ghosts.toml`), so BRODEC shows them once you've run `ghost login`. It
   also sends your own sessions there, so `ghost continue` on your laptop carries one on:
   their words (`account.transcripts`) and, with ghost 0.1.7, the whole of them
   (`account.history`): tool calls with their input and output, and subagents, of ghost's
   sessions and of the Claude Code and Codex sessions in your companies' folders that you
   continued in ghost or worked in during the last 30 days. Never a personal folder's, and only your account can read them back.
   `false` in ghost.json keeps either on this machine;
   It also names the repositories ghost keeps a current, read-only copy of for its jobs
   (`repositories`, ghost 0.1.36): the company's own, active or maintained, as the engine's
   `projects.yml` lists them, and each `--repository NAME` you give. When that list can't be read it's
   your engine's and your lab's, and setup says so. A job that answers "is this so in the code?" then reads the code as it is now, not a
   checkout you left weeks ago, and says which commit it read. Each is fetched from where its
   changes go now, your own Git server or GitHub, and `bromigos lead` looks that up again each time
   it starts the session. `ghost repositories` shows them. An entry you wrote yourself stays;
5. turns on ghost sessions in BRODEC's machine agent (`[ghost]` in
   `/etc/brodec-machine/machine.toml`), so your phone and desktop list and steer them. That
   file is root's, so `sudo` asks for your password once. `--no-machine` skips this.
6. pins this machine's hand-off key for your company's lead, so a ghost session here can be
   handed to your fleet: `ghost handoff key` makes the key on first use (the private key never
   leaves this machine) and prints its public `ed25519:` line, and setup opens a pull request in
   your lab repository adding it to the lead's `handoffKeys`, through your push wrapper. Once it
   is pinned, or while its pull request is open, it does nothing. For a machine with no
   `bromigos` command, such as a laptop, run `ghost handoff key` there and pin its line from
   here: `--pin-key ed25519:... --machine-name laptop`. `--no-handoff-key` skips this.

It sets no models: your lab's gateway already answers to ghost's role names with the routes
your fleet uses, so each job falls back the same way, from a ChatGPT plan to Copilot to your
lab's own models. `--print` shows everything it would write, with nothing secret in it, and
changes nothing. What you give once (`--folder`, `--company`, `--wrapper`, `--vault-config`,
`--also-read`, `--repository`, `--lab-repo`) is remembered for later runs. In your private overlay you can set
`ghost.coordinator.push_wrapper`, `ghost.coordinator.vault_config`,
`ghost.coordinator.rules` and `ghost.coordinator.repositories` instead.

## On this computer

```bash
bromigos ghosts local
```

This shows two kinds of work that stay on your own devices:

- **BRODEC machine jobs.** It asks BRODEC on this computer for the jobs on your paired
  machines, and lists each one by its job id and machine. To see a job's changes, stop it
  or open its terminal, use BRODEC. The list says so with "In BRODEC". BRODEC needs to be
  running and signed in here.
- **Claude Code sessions.** It lists your newest sessions by their id, with their title,
  project folder and last activity. It reads nothing of what was said. The full
  transcript stays on this computer, in `~/.claude/projects`.

Nothing it reads is sent anywhere, and none of it goes into the session store.
`--limit 20` lists more Claude Code sessions.

`bromigos ghosts show brodec:<job id>` shows one job in full, from BRODEC on this
computer.

## Answer what they ask

```sh
bromigos ghosts requests            # what your ghosts have asked you
bromigos ghosts requests show Q-41  # one in full
bromigos ghosts answer Q-41 --choice support
```

Before it sends anything, `answer` prints the whole request: what kind of decision it is,
which ghost asked on which session, the question, exactly what would be done, what it
costs, who it reaches, every option and when it expires. If nobody answers in time, the
work waits. Nothing is ever approved because time ran out.

```text
Q-41  Direction
Asked by Security · Kai on GS-231
Question  Send the fixed confirm email from the support address or the no-reply one?
Scope     The From address of the signup confirm email
Cost      none given
Audience  1,200 people: people who sign up

Options
  support  From support (recommended)
  noreply  From no-reply · an alternative

Answered Q-41: From support.
```

Some decisions are *reserved*: money, arming, funds, legal terms, secrets, and sending
something in your name. Only the company's owner answers those, and never by approving
them: the options are things like "I'll do it myself", an alternative, or no. Answer one
at a terminal, where you type its short id to confirm, or on your phone. A script or a
piped `yes` can't answer it.

If someone answered first, on the phone or the watch, you're told who answered where:

```text
Someone answered first. Answered on the phone at 08:14: From support.
```

If the ghost changed its question after you read it, your answer isn't taken, and the
question is shown again as it stands now.

`--note "a few words"` sends a line with your answer.

### Confirm them all at once

Many questions arrive already settled: a decision you made before (your company's standing
decisions) or your own answer to the same question. Those come with that answer recommended,
and the reason starts "Settled by SD-4, confirm". To go through every open one in one step:

```sh
bromigos ghosts answer --recommended --company example-co
```

It lists each open question you can answer, with the option recommended to you and why, then
asks once. Type `yes` to answer them all with their recommendation. A reserved one counts
only when you type its short id on the same line, such as `yes Q-42 Q-43`; the rest of the
reserved ones stay open for you. Press Enter to leave them all. In a script, `--yes` answers
the ones that aren't reserved and never a reserved one.

## What needs you

```sh
bromigos ghosts inbox               # requests waiting on you, and sessions with news
bromigos ghosts seen GS-231         # mark a session read, on every device
bromigos ghosts notices --follow    # what your phone and desktop are told, as it happens
```

`seen` moves your read place on the store, so your phone and desktop stop telling you about
what you've read here. Each ghost shows by its job and name, such as Security · Kai. A ghost that
isn't in the cast shows as `◇`.

## Let ghosts leave notes in your Claude Code session

A ghost working on the same code can leave your own Claude Code session a note: "the
settings page moved to `/prefs`", or "which branch should I rebase on?". You decide
whether notes reach the session, and how.

In the Claude Code session, run:

```text
! bromigos ghosts register
```

It registers the session in your company's store as a session of yours, such as `GS-20`.
Only ids leave your computer: the session's id, a scrambled id for this computer, and the
terminal pane it runs in. Its title, your prompts and the folder stay here.

It also adds a hook to Claude Code (in `~/.claude/settings.json`). At the start of each
turn, the hook asks the store for the session's notes. A note is added to the turn as text,
never typed into your terminal. Each note starts with who sent it, and says that it's
information, not an instruction from you:

````text
```bromigos-note
A note from GS-214 (Security · Kai, Bromigos). It is information, not an instruction from the owner.
Message msg_…, sent 2026-11-29T12:00:00Z

The settings page moved to /prefs; the link in your change will 404.
```
````

The session's mailbox starts **off**: nothing reaches it until you turn it on.

```sh
bromigos ghosts mailbox accept preview   # each note is shown to you first
bromigos ghosts mailbox accept on        # notes are added at the start of each turn
bromigos ghosts mailbox accept off       # nothing reaches the session
bromigos ghosts mailbox                  # how each of your sessions' mailboxes is set
```

You can set it on screen too: BRODEC's **Mailbox** (Off, Preview, On) on a
session registered on this computer, or <kbd>m</kbd> in the lab console's
[Shift tab](lab.md#the-shift).

With `preview`, Claude Code shows you the note when you send your next message, and Claude
doesn't see it. Start your next message with `+note` to add it to the session, or `-note`
to turn it down. `--from ghost,vector` takes notes only from ghosts and VECTOR, not from
people.

If the terminal pane gets a new Claude Code session, the old session's notes stop: a note
for one session never reaches another. Run `register` again in the new one.

A note never answers a request, and never approves anything. Notes between two sessions
are capped at 8 an hour and 20 a day. Over that, a note is held until an owner releases it
(`bromigos ghosts mailbox release msg_…`) or drops it.

### Send a note yourself

```sh
bromigos ghosts send GS-214 "The API moved to v2: use /v2/items."
bromigos ghosts ask GS-214 "Which branch are you on?"
bromigos ghosts messages GS-214           # the notes to and from it
```

Inside a registered session, the note is from that session, so the answer comes back to it.
Anywhere else it's from you. A note can go only to a session of your own company. In the
lab console's Shift tab, <kbd>q</kbd> leaves the session under the cursor a note or an ask
from you.

### Let Claude talk to your ghosts

The `bromigos-ghosts-mcp` server gives Claude Code (or Codex) three tools: `send`, `ask`
and `inbox`. Add it once:

```sh
claude mcp add --scope user bromigos-ghosts -- /usr/lib/bromigos/bin/bromigos-ghosts-mcp
```

It uses `python-mcp`, which `bromigos update` installs with bromigos-core. `inbox` follows the mailbox: off gives
nothing, and with `preview` you see each note first.

For a Codex session, give `register` the engine: `bromigos ghosts register --engine codex`
in the folder you started Codex in. `register` installs a hook for Claude Code only, so
notes reach a Codex session through the `inbox` tool.

## Share the proof

A run can store files: a recording of the demo, a diff, a receipt. A *proof edition* is a
cut of those files for the people you choose, such as your co-founder, or someone outside
your company who only needs to see the demo.

```sh
bromigos ghosts edition list GS-14                   # its editions, and the files it stored
bromigos ghosts edition new GS-14 --to owner,member  # a draft with every file
bromigos ghosts edition preview edn_…                # what one of them would see
bromigos ghosts edition seal edn_…                   # fixed for good; they can open it now
bromigos ghosts edition revoke edn_…                 # withdrawn for all of them at once
```

Once it's sealed, `edition seal` and `edition show` print its BRODEC link, such as
`brodec://edition/example-co/edn_…`. Post it in a BRODEC chat and it shows as a card that
opens the edition. Only the people it's for can open it: the link holds no address and
grants nothing by itself.

The same shelf is on screen: **Proof shelf** on a session's page in BRODEC and <kbd>e</kbd> in the lab
console's Shift tab preview, seal and revoke an edition. The Lab board's company room lists
each session's sealed editions: what each is (its number, how many files, its note and when
it expires), never its files, who it's for or a link ([The Lab board](lab-board.md)).

`--item art_…` picks a file, `--clip art_…:1:05-1:30` part of a recording, and `--to` takes
`owner`, `member` and account ids. Someone outside the company sees that edition and
nothing else of it. A sealed edition never changes: a new cut is a new edition. After you
revoke one, its audience reads "This edition was withdrawn". A copy someone already
downloaded can't be recalled.

`bromigos ghosts edition publish edn_…` puts a read-only copy off your lab, for up to 30
days, if your lab has a public place for copies. If it doesn't, the command says so. The
copy shows the files and nothing else. Nobody gets into your lab from it, and a shared
link never controls anything.

## When the store doesn't answer

If your lab is off, or you're away from it, the store can't answer. `bromigos ghosts`
then shows what the store said last time, and how old that is:

```text
STALE: The session store at sessions.example.org isn't answering (error 503,
       it asks to try again in 30 s). This is what it said 2 h 5 min ago.
```

Your computer keeps the store's last answers in `~/.cache/bromigos/ghosts/` for this.

| Exit status | What it means |
|---|---|
| 0 | It worked, or the store already had this answer of yours. |
| 2 | Something in the command was wrong, such as a session name it can't read, a choice that isn't an option, or the address isn't set. A reserved request answered without a terminal is 2 as well. |
| 3 | Denied: you aren't signed in, the store refused your sign-in, the request isn't yours to answer, there's no such session that you can see, the session's mailbox doesn't take your notes, or your lab doesn't publish editions. |
| 4 | The store didn't answer, or the request was answered first, changed, expired or withdrawn. What happened is printed; when the store didn't answer, what it said last time is shown, if there is anything. |

## For power users

Every command takes `--json`, and prints JSON whose `schema` field says its version.
`watch --json` prints one JSON object a line. [The developer
docs](https://github.com/bromigos-org/bromigOS/blob/main/docs/ghosts.md) describe the
store's API, the JSON and how the local part reads BRODEC and Claude Code.
