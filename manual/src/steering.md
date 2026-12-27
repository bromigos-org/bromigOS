# Steer a ghost

A *ghost* is an AI coding agent that works for you. It works on its own, within the rules
your company set in its [business manifest](business.md). To *steer* a ghost is to change
what it does: answer what it asked, tell it something, tell VECTOR what you want, say how its
work went, or take over and stop it.

This page lists each way to steer, and where you can do it. It assumes you've set up
[the shift](shift.md), the view of your ghosts' work.

## What you can do, and where

| You want to | BRODEC | The lab console | A terminal | The Lab board |
|---|---|---|---|---|
| [Answer a question](#answer-a-question) | Yes | <kbd>a</kbd> | `bromigos ghosts answer` | The lab's owner |
| [Leave a note](#leave-a-note) | The session's **Talk to** box | <kbd>q</kbd> | `bromigos ghosts send` | No |
| [Tell VECTOR what to do](#tell-vector-what-to-do) | Talk to VECTOR, on Home | No | `bromigos ghosts direct` | Only a card's own choices |
| [Rate finished work](#rate-finished-work) | 👍, 👎, **Comment** | No | `bromigos ghosts feedback` | No |
| [Take the wheel or stop it](#take-the-wheel-or-stop-it) | **Take the wheel**, **Stop**, **Pause** | <kbd>s</kbd>, <kbd>Enter</kbd> | `bromigos ghosts show` says where | No |

The bar's pill and Peek don't steer anything themselves. Clicking the pill opens
[Peek](shift.md#peek). Its **Open** takes you to the right place in BRODEC, its
**Attach** opens a session where it lives, such as its terminal pane, and **Later** closes
Peek. Your phone can answer questions too.

Some of these are an owner's alone. See [Who can do what](#who-can-do-what).

## The words

The desktop's screens that send a ghost a message use the same five words, and no others,
for what the message does:

| Word | What it means | Where you find it |
|---|---|---|
| **Note** | Information for the session. It reaches the session between its turns, and it's never an instruction. A note can ask for a reply. | A session's **Talk to** box in BRODEC. The lab console's note box (<kbd>q</kbd>) and the session's **Note** line there. The Lab board's **Note or steer** box names it, and sends nothing yet |
| **Steer** | A note with standing: the ghost must say what it changes, or why it can't. | The **Steer** tick under BRODEC's **Talk to** box. <kbd>s</kbd> in the lab console opens the place where the session is steered. **STEER (VECTOR)** on the Swarm deck asks VECTOR to send one |
| **Queue** | The message waits for the session to finish its turn, then reaches it. Notes and steers are queued today. | <kbd>q</kbd> in the lab console |
| **Interrupt** | The message cuts the session's turn short and reaches it at once. | Not offered yet: the session store doesn't take it |
| **Stop** | The session's run ends now. | BRODEC's **Stop** button on the session. The line "Stop ends the run now" in a session's capabilities, in the lab console's Shift tab and in `bromigos ghosts show`, when the session can be stopped. You stop it where the session is steered |

Ghosts don't wait in the background, so there's no word for speaking into a wait.

For power users: the words live in `MESSAGE_WORDS` in
`homelab/lib/bromigos_homelab/shift.py`. The session store takes the message kinds `note`,
`ask` (a note that asks for a reply) and `steer`.

## Answer a question

A ghost can ask you to decide something, such as which address an email goes out from. That's
a *request*, with a short id such as `Q-41`. Requests head **Needs you** everywhere. If
nobody answers before a request expires, the work waits. Nothing is approved because time
ran out.

- **In BRODEC**, on Home's **Needs you** or on the session's page, press the option you choose:
  that's your answer.
- **In the lab console's Shift tab**, select the question and press <kbd>a</kbd>.
- **In a terminal**, run `bromigos ghosts answer Q-41 --choice support`. It prints the whole
  request before it sends anything. See [Answer what they ask](ghosts.md#answer-what-they-ask).
  To confirm every open question with its recommendation in one step, run
  `bromigos ghosts answer --recommended`. See [Confirm them all at once](ghosts.md#confirm-them-all-at-once).
- **On the Lab board**, the lab's owner can answer when signed in with their Bromigos account.
  Anyone else sees the command to run instead.

After you answer, the card says what the store did, such as "Answered.". If someone answered
first, on the phone or the watch, you're told who answered, and where.

Some requests are *reserved*: money, arming, funds, legal terms, secrets, and sending
something in your name. Only the company's owner answers those, and no option approves them.
The options are things like "I'll do it myself", an alternative, or no. In BRODEC, a
reserved request asks you to type its short id before it sends. A request that isn't yours to answer says "Not yours to
answer: an owner's call."

## Leave a note

A *note* tells a session something without stopping it, such as "the API moved to v2". It's
information for the ghost, never an instruction, and it never answers a request. It reaches
the session between its turns.

- **In BRODEC**, open the session. In its **Talk to** box, type the note and press
  <kbd>Enter</kbd>. Tick **Steer** when it must say what it changes, or why it can't.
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

- **In BRODEC**, type in the box under VECTOR's brief on
  [Home](command-center.md#tell-vector-something), such as "pause the research job", and press
  <kbd>Enter</kbd>, or say it. He works out which company it's for.
- **In a terminal**, run:

  ```bash
  bromigos ghosts direct "pause the research job" --company example-co
  ```

He answers in your chat with him. Nothing starts unless the company's rules allow it.
[What VECTOR starts by himself](lead.md) lists those rules: what starts by itself, what waits
for your yes, what he never does, and how to pause or stop him.

The Lab board has no box to type in. Some of its cards send their choice to VECTOR for you,
such as a failed job's **Run it again** or a proposal's **Accept**. That works only for the
lab's owner, signed in with their Bromigos account. The card then says "Sent to VECTOR: he'll
do it and tell you here."

## Rate finished work

Tell VECTOR how a piece of work went: a thumbs up or down, with a few words if you like.
A rating changes nothing by itself. When the same thing keeps coming up, VECTOR drafts a
change, such as new instructions for a job, and asks you first in **Needs you**. That may
never happen, so don't wait for it to know that your rating counted.

- **In BRODEC**, find the work under **Done** on Home. Click 👍 or 👎. Click **Comment** to
  add a few words, such as "too long", then send them.
- **In a terminal**, rate a session, a scheduled job or a ghost:

  ```bash
  bromigos ghosts feedback GS-12 down --comment "too long"
  bromigos ghosts feedback --schedule weekly-recap up
  ```

### Check that it was recorded

- **In BRODEC**, a line appears under the card at once: "Thanks: VECTOR's lead reads it with
  the rest of this week's feedback." If the store refused it, the line says why, such as "Only
  the company's owners give feedback."
- **Later**, close BRODEC and open it again. The thumb you chose is still lit while the
  work is under **Done**. The store sends your rating back with it.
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

- **In BRODEC**, open the session. **Take the wheel** opens it where you drive it. **Stop**, the
  button with a square, asks first, then sends the stop with the store's own sentence for what
  will happen; **Pause** and **Resume** do the same. Hover over each to read what it does. A
  button is greyed out when the session can't do it. **Watch it live** follows what it's doing,
  line by line, and never takes control.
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
