# The Lab board

The Lab board is your server's own web page. Open it in any browser on your home network
to see your apps, your drives, your backups and what the server is doing. It needs no
account and no password: you sign in with a short code from the server.

![The Lab board's Home: the lab drawn as a station, with each machine on its deck and the lab's status line](images/lab-board-home.webp)

## Get it

On bromigOS Server, the Home services, Media, Storage and Game server roles set the board
up for you. If you picked another role, add it:

```bash
sudo bromigos lab apps add board
```

You can also find it under **Lab core** in the board's own Supply page, or tick it in the
Server installer.

## Open it

In a browser on your home network, open:

```text
https://<server>.local
```

Put your server's name in place of `<server>`, for example `https://myserver.local`.

The first time, your browser warns that it doesn't know the page's certificate. The server
made its own, as it does for every app's address. Accept it once per browser.

**Who can reach it.** Only your home network and your lab's private network
([Your lab's private network](lab-network.md)). The internet never can, even when you
opened other ports to everyone. So from outside your home, join the lab's private network
first, then open the same address.

## Sign in

Before you sign in, the page is **the door**: your household's apps, each with a link
that opens it. Nothing else shows there.

![The door: the ways to sign in, and the household's apps to open](images/lab-board-door.webp)

There are two ways in. Neither types a password into the page.

**With your Bromigos account.** Press **Sign in with Bromigos**. The page shows a short code,
the account page's address and a QR code. Scan it with your phone's camera, or open the
address on any computer where you're signed in to your account, check the code and approve.
The page signs in by itself. It's the same account as `bromigos login` and BRODEC.

This works once the server's owner lists who may sign in, in `/etc/bromigos/server.toml`:

```toml
[board]
members = [
  { sub = "<your account id>", role = "owner" },
  { sub = "<another account id>", role = "member" },
]
```

An owner sees and changes everything; a member sees the board and changes nothing. Anyone
else is told the lab isn't shared with their account. Take an account off the list and it's
signed out straight away.

**With a one-time code**, which works with no internet. Make one at the server, at its
console or over SSH:

```bash
sudo bromigos server board code
```

Press **Type a code** on the page and type it. A code works once, for ten minutes. The
browser then stays signed in for 30 days. When the board runs in a Kubernetes cluster, the
door shows the command for that instead, such as
`kubectl -n board exec deploy/board -- bromigos-board code`.

To see which browsers are signed in, and sign one out:

```bash
sudo bromigos server board sessions             # the browsers signed in
sudo bromigos server board sessions --end ID    # sign one out
sudo bromigos server board sessions --end-all   # sign every browser out
```

**People › Ways in** and **Settings › Sign-in** on the page list the same browsers, with
the account each signed in with, its role and a sign-out for each. A member sees only their
own.

## What it shows

- **Home.** Your lab drawn as a small station, with each machine on its deck. Under it:
  what needs you (each item links to where it's fixed), what fixed itself, and a tile for
  each machine. The line at the top only says "all nominal" when every part was read and
  is well.
- **A machine.** Its status, its apps with **Open** buttons, and its storage, backups and
  updates. **Vitals** has four gauges and a trend chart. **Hardware** lists the cores,
  memory, graphics card and drives.
- **Activity.** What the server is doing: each job with its steps, what it asks and how it
  ended. Its picture, *the post*, is a small space station whose crew walk to each running
  job and work there. Hover over a crew member, a machine or a room to read what it is;
  press it to open the job. Your lab's creation jobs show here too, and so do
  [your coding agents' tasks](activity.md#your-coding-agents-tasks).
- **Data.** Each drive and how healthy it is, with what to do about one that isn't. Your
  backups: the last good copy, where the copies go, and the last test restore.
- **Supply.** The apps you have, the whole catalogue to browse, and the updates waiting.
  **Add** shows the exact command, and adds the app from the page when the server allows
  it.
- **One app.** What it is, where it answers, the memory and disk it uses, its folder, and
  the commands for its logs. **Restart** and **Remove** are buttons when the server
  allows them. Removing an app keeps its data.
- **Shift.** Your companies' AI workers (*ghosts*). It opens on **All companies**: every
  company the board reads, on one screen, each item with a dot in its company's colour and
  its name. Tabs across the top switch the view:
  - **Command Center** (`#room`): the crew by face, who is at work first, then a chip for
    each active project, then four columns: **Needs you**, the most urgent first; **Going on
    now**; **Coming up**, the rest of today then a line a day for the week; and **Done**,
    failures and merged changes first, then findings, then the scheduled digests. A long
    column has a **Show more** button, so the page fits one screen. See
    [The Command Center](command-center.md).

    A project's chip shows its CI, its open bugs, the days since its last release and the
    docs gaps proposed for it, as the company's project keeper last checked them. One that
    needs attention has an amber edge and comes first. Hover it to read every number in
    words; click it to open the company's projects view in its tracker.
  - **Calendar** (`#room/calendar`): the week, Monday to Sunday, a column a day, with every
    company's scheduled jobs, the runs that happened and deadlines. **←** and **→** step a
    week back or on, and **This week** comes back. A small mark on each job says its model:
    a local model, a frontier model or plan tokens. Under the week is every job: when it
    runs, what it reads, what it may write and its model.
  - **Crew** (`#room/crew`): each company's ghosts, with their role, the jobs they own, this
    week's work, how often it lands, what they cost to run and what's on their plate.
  - **Accounts** and **Station**: what each company's ghosts are connected to, and the
    ghosts drawn at their work.
  - **Mail** (`#room/mail`): shows whether mailbox data is available. The board currently
    has no mailbox data source.
  - **Flow** (`#room/flow`): your work in motion. Each company has a line of stations, from
    **Queued**, **Picked up** and **Coding** through **Checks**, **Review**, **Merge** and
    **Pin** to **Live**. Each piece of work is a round marker with its ghost's face, at the
    station it has reached, with a ring showing how far its checks (GitHub Actions) got. It
    moves along only when the work does. Work that stopped or asks you something waits beside
    the line in amber. Under the line are the checks running now, a chip for each job, with
    links to the pull request and the run on GitHub. Beside them is the week: work started,
    merged and gone live each day, and the build runners with how many runs wait. Hover
    anything to read what it is; click a marker to open its work.

  When a company keeps its work in a tracker (Plane or Linear), the big screen shows that
  too. It's read-only:
  - **Due dates, in the calendar.** A ticket's due date is an all-day line. An overdue one
    has a line of its own in red, such as "EX-12 due: …". If you signed in with your
    Bromigos account, your own tickets have a line each too, "Yours: EX-13 due: …", red
    while due. The rest of a company's due dates that day fold into one line: how many and
    the first few, such as "23 tickets due · EX-20, EX-21, …". A ticket's own line opens the
    ticket in the tracker, in a new tab.
  - **Cycles, in the calendar.** A cycle's first and last day are all-day lines with its
    progress, such as "5 of 12 done (42%)".
  - **Proposals, under Needs you.** A ghost's proposal waiting in the tracker's intake is a
    card marked "Proposal in intake".
  - **Plates, on the Crew tab.** Each ghost's card says what's on its plate: its open
    tickets, how many are started and due soon, and the first few, such as "on its plate:
    2 tickets, 1 started, 1 due soon · EX-12, EX-14". Tickets no one ghost has yet show on
    an **Any ghost** card.

  ![The Command Center on the big screen: the crew by face, the projects, then Needs you, Going on now, Coming up and Done, every company at once](images/lab-board-command-center.webp)

  ![Crew: each company's ghosts with their jobs, their week and what's on their plate, and the Any ghost card](images/lab-board-crew.webp)

  The company buttons beside the tabs narrow the view to one or a few companies, each with
  how many items need you there. **All** brings every company back. The line under them
  says how many need you, how many are at work and when the board last read the stores. It
  also names a company whose items may be old because something that feeds its store
  stopped reporting. On the desktop, BRODEC (`bromigos shift`) opens on the same
  Command Center. On a session store older than the Command Center, Shift shows each
  company's room instead.

  Each company's **room** is a link beside those buttons. It shows one company's ghosts and
  their sessions. Across the top is the crew: each ghost's face, name and role, with its ring
  showing what it's doing. Under it are four columns:
  - **Needs you**: what the ghosts asked you to decide, first, as cards with the question, what
    exactly it would do, what it costs and when it expires. A lock marks one only the owner can
    answer. If you're the lab's owner, signed in with your Bromigos account, its options are
    buttons that send your answer, as you. Anyone else is told to answer on the phone or with
    `bromigos ghosts answer`. See [Steer a ghost](steering.md). Then the sessions only you can
    move on.
  - **Working**, with **Waiting** under it: each session's face, title and latest finding.
  - **Proof shelf**: finished work with the evidence for it and its sealed editions (what each
    is, never its files, who it's for or a link).
  - **Answered**: who answered each decision.

  At the bottom are the schedules, with what their last run did, the account windows, and
  **Now**. **Details** adds each session's id, attempts and links. Click a session to open
  it. On a phone it's one column. It needs your lab's session store, set up as
  [The shift](lab.md#the-shift) describes, and the reader token your store gives the board
  in the `[[shift]]` table's `token_file`.

  If the board has never read a company's session store, Shift doesn't just look empty. A
  plain banner above the rooms says so: "The board has never read the session store for
  example-co, so nothing of it can show here." It adds the reason the board got, such as a
  token file it can't read. [Is the board reading the store?](#is-the-board-reading-the-store)
  says how to check it from outside the page.
- **Settings.** How the server is set, read-only: the lab's name, the world the page
  wears, where alerts go and what the page may do. Each setting names the file or
  command that changes it.

![Shift: a company's room, with the crew across the top and Needs you, Working, Proof shelf and Answered under it](images/lab-board-room.webp)

![The Shift place's week: every company's scheduled jobs by day](images/lab-board-calendar.webp)

![Activity: the post, with a crew member at work in each room that has a job, and the counts under it](images/lab-board-activity.webp)

![A machine's page: the server pulled out of the station, its groups of apps, and its storage, backups and updates](images/lab-board-machine.webp)

Parts that aren't built yet carry a dashed **PLANNED** mark, such as Den, Network,
People › Household and Activity's History. A reading the server doesn't measure yet says
"not measured". The board never makes a number up.

At phone width the rail on the left becomes a bar along the bottom.

## On a lab that is a cluster

A lab that runs Kubernetes has no single server for the board to be the page of. There
the board runs as a container behind your cluster's own ingress, from the image
`ghcr.io/bromigos-org/bromigos-board`. You give it the name people open. Activity and the
post work in full. The pages about one server's drives and apps stay empty there for now.
[In a container](https://github.com/bromigos-org/bromigOS/blob/main/docs/board.md#in-a-container)
has the steps.

## Is the board reading the store?

Shift shows only what the board reads from each company's session store. Two addresses
tell you whether those reads work. Both need no sign-in. Like the rest of the board, they
answer only your home network and your lab's private network.

- `https://<server>.local/api/health` answers in JSON. For each company it gives a state,
  whether the board has ever read its store, and when it last read it. Times are in
  milliseconds. It never holds an error's words or a store's address.
- `https://<server>.local/api/metrics` says the same as Prometheus text, for your lab's
  monitoring to collect.

The states:

| State | Means |
|---|---|
| `ok` | The last read worked |
| `down` | The last try to read the store failed |
| `absent` | The store answered, but doesn't offer what the board reads |
| `never` | The board has not once read this company's store |

The metrics, one of each per company:

| Metric | Says |
|---|---|
| `bromigos_board_store_read_ok` | 1 when the last read worked |
| `bromigos_board_store_ever_read` | 0 until the first read |
| `bromigos_board_store_last_read_seconds` | When it last read the store, in Unix seconds |
| `bromigos_board_store_down` | 1 when the last try failed, even for a store it never could read |

The board reads the stores only while a signed-in browser is looking. So an old last read
usually means nobody has opened the board, not that something broke. To be told when
something did break, alert on `bromigos_board_store_down`.

## For power users

- **What the page may do.** A signed-in browser can restart, add and remove apps, and
  answer, stop or restart a job that allows it. Deleting an app's data, or a job's answer
  that can't be undone, needs a fresh code each time. To narrow that, set the list as
  root in `/etc/bromigos/server.toml`, then the page offers only those:

  ```toml
  [board]
  actions = ["restart"]   # [] makes the page look-only
  ```

- **Turn the door off**, so nothing shows before sign-in: `door = false` under `[board]`.
  `world = "tidewell"` picks the world the page wears; it's the Wick when left out.
- **Behind your own reverse proxy**, give the name people open as
  `address = "board.mylab.example"` under `[board]`.
- **The board also answers** at `home-<server>.local`, the old start page's name.
- **The pieces.** `bromigos-board` is the service (an API on a local socket, with no
  network of its own, behind Caddy). `bromigos-board-web` is the page. A reader runs as
  root only while a browser is signed in, every 15 seconds, and gathers the same `--json`
  the commands print: `bromigos server status`, `storage health`, `lab backups status`,
  `activity list`, `alerts` and `lab apps list`.
- **The page fetches nothing from another site.** No CDN, no remote fonts, no analytics.

The [Lab board developer docs](https://github.com/bromigos-org/bromigOS/blob/main/docs/board.md)
have the API, sign-in in detail, who can reach it, and every file.
