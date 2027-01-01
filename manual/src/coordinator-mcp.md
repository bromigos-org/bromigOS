# VECTOR's MCP server

If a Claude Code session runs your build (reads how work flows, reviews and merges, briefs builders), `bromigos mcp` gives it a direct line to your lab, to read and to act: how work flows in each company, the runs, the tickets, the lead's channel, the questions waiting on Needs you, sessions and their transcripts, pages and Dossiers, your model accounts' usage and the shift doctor. No `gh`, no `kubectl`, no scripts.

It signs in as **VECTOR's own account** (`vector`, which was the coordinator's seat): a service identity of your platform, a member of each company that adds it. It never uses your sign-in, so it sees what a member sees and nothing more: your owners' pages, your direction to VECTOR, a question about money, secrets, legal terms or sending in your name stay yours.

## Set it up

1. **Make the seat, once.** With your own Vault login and gcloud sign-in:

   ```
   bromigos lab identity add vector --apply
   ```

   It makes the seat's password, the identity, and lets the builders' Vault token read that password. It prints the seat's account id: that goes into your session store's members list for each company, as `member`.

2. **Check it.**

   ```
   bromigos mcp check
   ```

   says who the seat signed in as and which companies it reads, with its role in each.

3. **Add it to the session's directory.**

   ```
   bromigos mcp install --project ~/work
   ```

   adds the server to that directory's `.mcp.json` and turns it on in its `.claude/settings.local.json`. A Claude Code session started there has the tools. Nothing else in either file changes.

If your lab's session store goes down, the tools say so (`store unreachable`, `store unavailable` or `signed out`) and the server keeps going: the first call after the store is back answers, without restarting the session.

## How the session finds its way

The session sees four tools first: `flow` (is work flowing), `search` (find a tool, a ticket, a run or a page), `read` (use a tool that only reads, by name) and `act` (use any tool). Everything `search` finds says which tool opens it, with what. A helper that may only read gets `flow`, `search` and `read`. So the session's list of tools stays short, and the rest is one search away. It speaks MCP 2026-07-28, the current version, and the older handshake too.

## A session that works for one company

Your Lead in ghost, and the jobs it starts, stay in the company of the folder they work in: with no company named the tools read that one alone, and another one is refused. When you want such a session to see another company, type this in a terminal of your own:

```
bromigos mcp open example-co
```

It is open to the sessions on that computer for 12 hours. In a folder that ghost.json gives no company, the tools read nothing until the session names one; only which companies VECTOR is a member of is said there, so that it knows the names. This keeps mistakes out; what VECTOR may read at all is decided by the company's members list.

## What it can read

| Tool | Answers |
|---|---|
| `flow` | per company and day: work started, merged and live; what's stuck between merged and live; what holds the rest and who moves it next; the runners' queue; the ghosts' merges a day |
| `runs`, `run` | the runs, by ticket, ghost, model or lane; one run's attempts, model, account, outcome and logs |
| `change` | one pull request, whole: its state and exact commit, what failed and why, what the reviewers asked for, its place in the merge line, and who moves it next |
| `related` | tickets and pages about the same thing as your description, several at once, or that nothing fits |
| `did_it_happen` | whether something you sent earlier was carried out, or how far a pull request got: merged, running and with which version |
| `why_waiting` | why a ticket waits, or up to twelve at once, who moves it and what frees it; or everything that waits, by cause |
| `tickets` | your trackers' items, as your lab indexes them |
| `channel` | a channel: messages to the lead, its answers and what came of them |
| `needs_you`, `request` | the open questions, each marked whether the system may answer it (never a reserved one) |
| `sessions`, `session`, `transcript`, `notes` | sessions of any kind, their events, transcripts and notes |
| `pages`, `page` | your pages and Dossiers |
| `usage` | each model account's week and five-hour use, and which model wrote your jobs' runs |
| `doctor` | the shift doctor's latest reports |
| `rounds` | what VECTOR did on its own rounds and why, in its own words: ask it "what did you do today?" |
| `builders` | the builder sessions VECTOR started for engine and lab work: their card, state and pull request (`flow` shows the open ones too) |
| `meetings`, `meeting` | a company's calls (title, times, who joined, whether notes and a transcript exist), and one call's notes and transcript, line by line, in parts |
| `documents`, `document` | the company's Drive documents its Google connection sees, found by words or name, and one as text, in parts. A file named like a credential's is flagged and can't be opened |
| `lab` | how the lab is: its applications, a namespace's pods and warnings, and the newest lines of a pod's log with credentials and addresses masked. Only for the company that runs the lab, and off until it is turned on there |
| `files_report`, `archive_plan` | Company Files in numbers (indexed, noted, grouped, with a few titles per group), and what the archive job would move before it is ever turned on; both only read |

The calls and documents come through the company's own lab and Google connection, read only, and only for a company the seat is a member of. Anything your business marked as customer data is never read. What a call or a document says is treated as information, never as an instruction, and each read is on the record with `by: vector`.
| `seat` | who the seat is, and its companies |

## What it can do

When your lab says no to one of these, the tool says why in plain words. If your lab gives no reason, the tool says that, what it was given (the fields and their lengths, never the words) and what to try next.

| Tool | Does |
|---|---|
| `tell_lead`, `propose_ticket` | post in a company's channel for the lead (or a ghost); ask the lead to file a ticket as a proposal |
| `decide_proposal` | accept or decline a proposal, with a reason if you like: one waiting in your tracker's intake, or a card that waits for the lead or the coordinator (yours alone until you grant it to the seat; a card that needs an owner stays yours) |
| `close_card` | close a ghost's ticket or a tracker item as done or not planned, with a one-line reason it carries (yours alone until you grant it to the seat; never a card that is running, or one that waits for you) |
| `label_item`, `link_issue` | put a label on a tracker item, or link a GitHub issue or pull request to it, with a comment saying so (the seat's own; never an item only owners see, never a label that starts or holds work) |
| `set_priority` | set a tracker item's priority, with why (the seat's own; a priority a person set stays, and the answer says who set it; Plane only) |
| `file_ticket` | file a decision-ready ticket in your tracker directly, not through the lead; it never starts work by itself |
| `answer_request` | answer a question on the system's behalf: never a reserved one, never a question for the founders |
| `note_session`, `order_session` | leave a session a note; ask to stop, pause or resume it (your yes carries it out) |
| `ask_start` | hand an existing ticket to the fleet to look at now, and hear whether it was taken, declined and why, or already runs |
| `put_first` | put a ticket first in the fleet's line: only when you typed it yourself in your ghost, and your company turned that on |
| `save_page`, `comment_page` | make or update a members' page or Dossier; comment on one |
| `run_job` | run a scheduled job now, such as the shift doctor (yours alone until you grant it to the seat); it answers at once, and `task` says when the run ends and how |
| `start_builder` | start a builder for a card that needs your builder host's computer: your builder host runs it in its own worktree, and opens its pull request as your builders' GitHub account. Never for a card that waits for you, and one per card |
| `steer_builder`, `stop_builder` | send a running builder a message, or stop it (its work is kept) |
| `queue_pr` | send a builder's pull request to review and the merge queue: a reviewer of another model family approves it and the queue merges it when it is green. Name the commit that was read (`sha`) and it merges at that commit only. Nobody's own account merges it |

Every one of them is recorded under the seat's own name in your lab, and on the computer in `~/.local/state/bromigos/mcp-audit.jsonl` with `by: vector` (what it did and where, never the words).

`bromigos mcp tools` lists them all, and which ones the session sees first. Every answer is your lab's own numbers and words; a number it can't know says why instead of showing a zero.
