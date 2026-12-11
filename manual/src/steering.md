# Steer a ghost

A *ghost* is an AI coding agent that works for you. It works on its own, within the rules
your company set in its [business manifest](business.md). To *steer* a ghost is to change
what it does: answer what it asked, tell it something, tell VECTOR what you want, say how its
work went, or take over and stop it.

This page lists each way to steer, and where you can do it. It assumes you've set up
[the shift](shift.md), the view of your ghosts' work.

## What you can do, and where

| You want to | The shift window | The lab console | A terminal | The Lab board |
|---|---|---|---|---|
| [Answer a question](#answer-a-question) | Yes | <kbd>a</kbd> | `bromigos ghosts answer` | The lab's owner |
| [Leave a note](#leave-a-note) | **Queue** | <kbd>q</kbd> | `bromigos ghosts send` | No |
| [Tell VECTOR what to do](#tell-vector-what-to-do) | The direction bar | No | `bromigos ghosts direct` | Only a card's own choices |
| [Rate finished work](#rate-finished-work) | 👍, 👎, 💬 | No | `bromigos ghosts feedback` | No |
| [Take the wheel or stop it](#take-the-wheel-or-stop-it) | **Take the wheel**, **Stop** | <kbd>s</kbd>, <kbd>Enter</kbd> | `bromigos ghosts show` says where | No |

The bar's pill, Peek and the notices don't steer anything themselves. Clicking the pill opens
[Peek](shift.md#peek). Its **Open** takes you to the right place in the shift window, its
**Attach** opens a session where it lives, such as its terminal pane, and **Later** closes
Peek. Clicking a [notice](shift.md#notices) opens the request or the session. Your phone can
answer questions too.

Some of these are an owner's alone. See [Who can do what](#who-can-do-what).

## Answer a question

A ghost can ask you to decide something, such as which address an email goes out from. That's
a *request*, with a short id such as `Q-41`. Requests head **Needs you** everywhere. If
nobody answers before a request expires, the work waits. Nothing is approved because time
ran out.

- **In the shift window**, on the Command Center, pick an option and click **Answer**. In the
  shift view, a question opens as a card with its options, a box for a note, and **Answer**.
- **In the lab console's Shift tab**, select the question and press <kbd>a</kbd>.
- **In a terminal**, run `bromigos ghosts answer Q-41 --choice support`. It prints the whole
  request before it sends anything. See [Answer what they ask](ghosts.md#answer-what-they-ask).
- **On the Lab board**, the lab's owner can answer when signed in with their Bromigos account.
  Anyone else sees the command to run instead.

After you answer, the card says what the store did, such as "Answered.". If someone answered
first, on the phone or the watch, you're told who answered, and where.

Some requests are *reserved*: money, arming, funds, legal terms, secrets, and sending
something in your name. Only the company's owner answers those, and no option approves them.
The options are things like "I'll do it myself", an alternative, or no. In the Command
Center, a reserved request has **Answer in its card** instead of options. Its card asks you to
type its short id before it sends. A request that isn't yours to answer says "Not yours to
answer: an owner's call."

## Leave a note

A *note* tells a session something without stopping it, such as "the API moved to v2". It's
information for the ghost, never an instruction, and it never answers a request. It reaches
the session between its turns.

- **In the shift window**, open the session. In the box at its foot, choose **Queue**, type
  the note and press <kbd>Enter</kbd>.
- **In the lab console's Shift tab**, press <kbd>q</kbd> on the session.
- **In a terminal**, run:

  ```bash
  bromigos ghosts send GS-214 "The API moved to v2: use /v2/items."
  bromigos ghosts ask GS-214 "Which branch are you on?"
  ```

When a session doesn't take notes, the box is greyed out and says why, in the store's own
words. A note goes only to a session of your own company. For your own Claude Code
sessions, you choose whether notes reach them: see
[Let ghosts leave notes](ghosts.md#let-ghosts-leave-notes-in-your-claude-code-session).

## Tell VECTOR what to do

VECTOR, the desktop's AI assistant, hands out your ghosts' work. Tell him what you want, and
he decides who does it, within your company's rules. It's the same as saying it in your
BRODEC chat.

- **In the shift window**, type in the direction bar along the bottom of
  [the Command Center](command-center.md#tell-vector-something), such as "pause the research
  job", and press <kbd>Enter</kbd>. The pill at its left picks the company.
- **In a terminal**, run:

  ```bash
  bromigos ghosts direct "pause the research job" --company example-co
  ```

The window then says "Sent to VECTOR for Example Co. He answers in your chat." Nothing starts
unless the company's rules allow it.

The Lab board has no box to type in. Some of its cards send their choice to VECTOR for you,
such as a failed job's **Run it again** or a proposal's **Accept**. That works only for the
lab's owner, signed in with their Bromigos account. The card then says "Sent to VECTOR: he'll
do it and tell you here."

The shift view of the window also has a box at the bottom left. What you type there goes to
VECTOR on this desktop (`bromigos vector ask`), and he answers in his own console.

## Rate finished work

Tell VECTOR how a piece of work went: a thumbs up or down, with a few words if you like.
A rating changes nothing by itself. When the same thing keeps coming up, VECTOR drafts a
change, such as new instructions for a job, and asks you first in **Needs you**. That may
never happen, so don't wait for it to know that your rating counted.

- **In the shift window**, find the work under **Done since you last looked**. Click 👍 or
  👎. Click 💬 to add a few words, such as "too long", then **Send**.
- **In a terminal**, rate a session, a scheduled job or a ghost:

  ```bash
  bromigos ghosts feedback GS-12 down --comment "too long"
  bromigos ghosts feedback --schedule weekly-recap up
  ```

### Check that it was recorded

- **In the window**, a line appears under the card at once: "Kept. It changes nothing by
  itself; when it repeats, VECTOR proposes a change and asks you." If you'd already given the
  same rating, it says "You'd said that already." If the store refused it, the line is red and
  says why.
- **Later**, close the window and open it again. The thumb you chose is still lit while the
  work is under **Done since you last looked**. The store sends your rating back with it.
- **In a terminal**, the command prints what it kept, such as "Kept: thumbs down on GS-12
  (example-co)." Add `--json` to see the store's `status` and the rating's `feedback_id`.

## Take the wheel or stop it

Each session lives in one place, and you steer or stop it there. The session store says
where:

| The work | Where you steer and stop it |
|---|---|
| A fleet task | Its GitHub issue. |
| A job on one of your machines | BRODEC. |
| A coding session on your own computer | Its terminal pane, in Herdr. |

bromigOS opens that place for you:

- **In the shift window**, open the session. **Take the wheel** opens it where you drive it.
  **Stop**, the button with a square, opens the place where it can be stopped. Hover over
  either to read where, in the store's words. A button is greyed out when the session names no such
  place. **Watch** follows its events in a terminal, and never takes control.
- **On the Lab board's Command Center**, a row under Going on now has a round button with a
  square, **Open stop controls**, when the store names a web page where the run is stopped.
  It opens that page in a new tab. A row with no such page has no button.
- **In the lab console's Shift tab**, <kbd>s</kbd> opens the place where the session is
  steered, and <kbd>Enter</kbd> opens it where it lives.
- **In a terminal**, `bromigos ghosts show GS-12` lists "What you can do, and where". Its
  **Stop** line says how, such as taking a label off the GitHub issue.

## A stuck ticket on the Lab board

When a ghost's work gets stuck, the Lab board shows its card with choices: **Try again,
narrower**, **Hand to the coordinator** or **Drop it…**. **Drop it…** asks once more before
it sends. If you're the lab's owner, signed in with your Bromigos account, your choice is
sent as you. The card then shows what came of it. Anyone else sees the words to tell VECTOR
instead, with a copy button. See [The Lab board](lab-board.md).

## Run a job now, or stop making things

To start a scheduled job now, or to stop a company's ghosts from making things (its *acts*)
for a while, see
[Run a job now, and stop making
things](ghosts.md#run-a-job-now-and-stop-making-things).

## Who can do what

| What | Who |
|---|---|
| Answer a request | Whoever it asks. A reserved request: only the company's owner. |
| Leave a note | You, to a session of your own company. |
| Tell VECTOR what to do | An owner of the company, signed in. A personal access token can't. |
| Rate finished work | An owner of the company. Members don't see the buttons. |
| Choose on the Lab board | The lab's owner, signed in with their Bromigos account. |

To steer, the shift writes only these things of yours to the session store. It also keeps
how far you've read, your sessions' mailboxes and your proof editions, as
[Your ghosts](ghosts.md) describes. It never starts, stops or changes a ghost's work behind
your back.
