# The Command Center

The *Command Center* is one view of every company you belong to, at once. It answers four
questions: what needs you, what's going on now, what's coming up, and what finished since
you last looked. Each item wears its company's name, in that company's colour, so you can
tell them apart.

It reads the same session store as [the shift](shift.md). Set that up first.

## Open it

| Where | How |
|---|---|
| The shift window | Run `bromigos shift`, or right-click the shift's pill on the bar. The window opens here. |
| Peek | Click the pill. When the most urgent thing is in another company, the card has a **Command Center** button. |
| A terminal | Run `bromigos ghosts`. See [Your ghosts](ghosts.md#see-what-theyre-doing). |
| The lab console | `bromigos lab shift`. The Command Center is a band across the top of the Shift tab. |
| The Lab board | Open its **Shift** place. See [The Lab board](lab-board.md). |

The lab console shows its band whenever the session store answers the Command Center's
read. That's the same whether you belong to one company or several. It hides the band when
the read fails, such as on an older store that has no Command Center. Then each place shows
one company's shift instead, as before. If your account belongs to no company, the Shift tab
says "This account isn't a member of any company in the store." in place of the shift.

![The Command Center: what needs you on the left, with an answer in place and a job to approve; what's going on, coming up and done on the right; the bar to tell VECTOR along the bottom](images/shift-command-center.webp)

## What it shows

### Needs you

On the left of the window, the most urgent first:

- **A ghost's question.** A *request* is a decision a ghost asked you to make, with a short id
  such as `Q-41`. Pick an option, then **Answer**. See
  [Answer a question](steering.md#answer-a-question).
- **A job VECTOR drafted.** VECTOR can propose a new scheduled job. The card shows when it
  runs, what it reads, what it may write, which model it uses, and the pull request that adds
  it. Answer it with its options, such as **Add it** or **Not now**. Nothing runs until you
  say yes.
- **A failed job**, or **stuck work.** **Open the job**, or **Open**, shows it in the shift
  window.
- **A proposal**, and your own tickets that are due within two days or overdue.

On a ghost's question, the due date is when the question expires. If nobody answers in
time, the work waits. Nothing goes ahead because time ran out. On a ticket, the due date is
the ticket's own.

### Going on now

Who is working on what, and for how long. Click a row to open its session.

On the Lab board, a row whose session store says where its run is stopped has a round
button with a square, **Open stop controls**. It opens that place in a new tab, such as the
ghost's GitHub issue, and you stop the run there. Hover over it to read how, in the store's
words. A row with no such place has no button. See [Steer a ghost](steering.md).

### Coming up

The rest of today's scheduled jobs, then the week as a bar a day. Click the week to open the
calendar.

### Done since you last looked

Merged changes, digests and findings you haven't read yet. Click a title to open it and mark
it read.

If you're an owner of the company, each one also has 👍, 👎 and 💬. They tell VECTOR how it
went. See [Rate finished work](steering.md#rate-finished-work).

## Tell VECTOR something

Along the bottom of the window is the *direction bar*. Type what you want, such as "pause the
research job" or "tell GS-12 to skip the docs", and press <kbd>Enter</kbd>.

The pill at its left says which company it goes to. Click it to switch between the companies
you own. Until you pick one, it says **Which company?**, and nothing is sent. See
[Tell VECTOR what to do](steering.md#tell-vector-what-to-do).

## Show one company

The company pills across the top show one company only. **All companies** shows them all
again. The pills only narrow the view. Every company stays one click away.

In a terminal, add `--company example-co` to `bromigos ghosts` for the same.

## The calendar and the crew

The rail on the left of the window has two more views of every company:

- **The calendar.** Every company's scheduled jobs for the week, a day or a month. Each is a
  card edged in its company's colour, with what ran, what failed and what's next. It also
  shows deadlines, such as a question that expires. Run `bromigos shift open calendar`, or
  `bromigos ghosts calendar` in a terminal.
- **The crew.** Each company's ghosts: their role, the jobs they own, this week's work, how
  often their work lands, and what they cost to run. That's plan tokens, a free local model,
  or a metered frontier model. Run `bromigos shift open crew`, or `bromigos ghosts crew`.

![A short loop: the Command Center, the calendar's week, the crew, then one session](images/command-center-tour.webp)

## What it changes

The Command Center only writes what is yours: your answers, how far you've read, your
ratings and your words to VECTOR. It never starts, stops or changes a ghost's work by itself.
