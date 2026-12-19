# The Command Center

The *Command Center* is one view of every company you belong to, at once. It answers four
questions: what needs you, what's going on now, what's coming up, and what finished since
you last looked. Each item wears its company's name, in that company's colour, so you can
tell them apart.

It reads the same session store as [the shift](shift.md). Set that up first.

## Open it

| Where | How |
|---|---|
| BRODEC | Run `bromigos shift`, or right-click the shift's pill on the bar. BRODEC opens on its Home, which is the Command Center. |
| Peek | Click the pill. When the most urgent thing is in another company, the card has a **Command Center** button. |
| A terminal | Run `bromigos ghosts`. See [Your ghosts](ghosts.md#see-what-theyre-doing). |
| The lab console | `bromigos lab shift`. The Command Center is a band across the top of the Shift tab. |
| The Lab board | Open its **Shift** place. See [The Lab board](lab-board.md). |

The lab console shows its band whenever the session store answers the Command Center's
read. That's the same whether you belong to one company or several. It hides the band when
the read fails, such as on an older store that has no Command Center. Then each place shows
one company's shift instead, as before. If your account belongs to no company, the Shift tab
says "This account isn't a member of any company in the store." in place of the shift.

![The Command Center on BRODEC's Home: VECTOR's brief and the box to talk to him, what needs you, what's happening now and what's coming next](images/shift-command-center.webp)

## What it shows

### Needs you

On the left of BRODEC's Home, under VECTOR's brief, the most urgent first:

- **A ghost's question.** A *request* is a decision a ghost asked you to make. Its options are
  buttons: the one you press is your answer. A question only you may decide asks for its
  number to be typed first. See [Answer a question](steering.md#answer-a-question).
- **A job VECTOR drafted.** VECTOR can propose a new scheduled job. The card shows when it
  runs, what it reads, what it may write, which model it uses, and the pull request that adds
  it. Answer it with its options, such as **Add it** or **Not now**. Nothing runs until you
  say yes.
- **A failed job**, or **stuck work.** **Open** shows it on its session's page in BRODEC.
- **A proposal**, and your own tickets that are due within two days or overdue.

On a ghost's question, the due date is when the question expires. If nobody answers in
time, the work waits. Nothing goes ahead because time ran out. On a ticket, the due date is
the ticket's own.

### Happening now

Who is working on what, and for how long. Click a row to open its session.

### Coming up

The rest of today's scheduled jobs and the week ahead, a day a column. **Open the calendar**
shows the whole week in place; BRODEC's **Library › Calendar** has the day, the week and the
month.

### Done since you last looked

Merged changes, digests and findings you haven't read yet. Click a title to open it and mark
it read.

If you're an owner of the company, each one also has 👍, 👎 and **Comment**. They tell VECTOR
how it went. See [Rate finished work](steering.md#rate-finished-work).

## Tell VECTOR something

Under VECTOR's brief on Home is the box to talk to him. Type what you want, such as "pause the
research job" or "tell the reviewer to skip the docs", and press <kbd>Enter</kbd>, or hold the
microphone and say it. VECTOR passes it to the right company's lead. See
[Tell VECTOR what to do](steering.md#tell-vector-what-to-do).

## Show one company

The company pills across the top show one company only. **All companies** shows them all
again. The pills only narrow the view. Every company stays one click away.

In a terminal, add `--company example-co` to `bromigos ghosts` for the same.

## The calendar and the crew

BRODEC's rail has two more views of every company:

- **The calendar** (Library › Calendar). Every company's scheduled jobs, deadlines, ticket due
  dates and cycles, by day, week or month. Each is a card edged in its company's colour, with
  what ran, what failed and what's next; a ticket opens in your tracker. Run `bromigos shift
  open calendar`, or `bromigos ghosts calendar` in a terminal.
- **The crew** (Work › Board, By ghost). Each company's ghosts: their role, what they're on,
  this week's work, how often their work lands, the jobs they own and what they cost to run.
  That's plan tokens, a free local model, or a metered frontier model. Run `bromigos shift
  open crew`, or `bromigos ghosts crew`.

![A short loop in BRODEC: the Command Center, the calendar's week, the crew, then one session](images/command-center-tour.webp)

## What it changes

The Command Center only writes what is yours: your answers, how far you've read, your
ratings and your words to VECTOR. It never starts, stops or changes a ghost's work by itself.
