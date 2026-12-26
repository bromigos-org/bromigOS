# `bromigos context`: a person's context in open formats

`bromigos context export` and `import` (bin/bromigos-context, lib/bromigos_context.py) move a person's
instructions, Agent Skills, a company's pages and VECTOR's memories as one folder. The user-facing guide is the manual's
[Take your context with you](../manual/src/ghosts.md#take-your-context-with-you).

## The bundle

The bundle is an Agent Plugin ([agent-plugins.org](https://agent-plugins.org), specification 1.0.0),
so any tool that takes Agent Plugins installs its skills as they are:

```
my-context/
  plugin.json                          $schema (1.0.0), name, version (the export's date), description,
                                       extensions["org.bromigos"]
  AGENTS.md                            the person's own instructions (agents.md)
  skills/<name>/SKILL.md ...           each Agent Skill (agentskills.io), with its own files
  org.bromigos/pages/<company>/*.md    a company's pages as Markdown
  org.bromigos/memories.jsonl          VECTOR's memories (--memories), one JSON object a line
  memories.md                          the same memories as Markdown, grouped by kind
```

`extensions["org.bromigos"]` holds `format` (`bromigos.context/1`), `exported_at`, `skills` (their
names), `instructions` (`{file, from}`, the tool the file came from) and `pages`
(`[{file, company, title}]`) and, with `--memories`, `memories` (`{file, readable, count}`). The plugin specification keeps a reverse-domain folder (`org.bromigos/`)
and the `extensions` key for a client's own additions; other tools ignore both.

## Rules

- **Instructions**: the first of `$XDG_CONFIG_HOME/opencode/AGENTS.md`, `$CODEX_HOME/AGENTS.override.md`,
  `$CODEX_HOME/AGENTS.md`, `$CLAUDE_CONFIG_DIR/CLAUDE.md`, `~/.copilot/copilot-instructions.md` and
  `~/.gemini/GEMINI.md`. This is the same order ghost uses (ghost's docs/context.md).
- **Skills**: `~/.agents/skills`, then Claude Code's, Copilot's, Cursor's and Gemini CLI's folders, then any
  `--skills DIR`. The first copy of a name wins.
  - A skill whose `name` breaks the Agent Skills rules (1 to 64 of a-z, 0-9 and single hyphens, the same
    as its folder) is left out and named. So is one with no description, or a description over 1024
    characters.
  - A skill with secret-shaped text in any of its files is left out too, using the same masks as
    `bromigos import claude-export`.
  - Links, dot-files and `node_modules` are not carried. A bundle is at most 2000 files and 64 MiB, and a
    file at most 5 MiB.
- **Pages**: read with the person's sign-in. Each page's live declaration is rendered as Markdown: notes and
  checklists as written, other widgets by title with their reading at export time. Secrets are masked.
- **Memories** (`--memories`): this computer's store
  (`~/.local/share/bromigos/vector-memory.sqlite`), then VECTOR's space in ECHOMANCER when
  `homelab.toml` has a `gnosis` source whose two tokens resolve (the same rule as `bromigos memory`).
  ECHOMANCER is listed with the read token (`POST /v1/memories/list`). Each line of `memories.jsonl` is
  `{content, kind, created?}`: the text on one line, at most 4000 characters, secrets masked; `kind` is
  1 to 32 of a-z, 0-9, `_` and `-` (else `note`). When ECHOMANCER doesn't answer, nothing is exported
  (exit 4).
- **Import** checks `plugin.json` against the 1.0 and 1.1 `$schema` and a valid `name`, and refuses zip
  names outside the bundle.
  - Skills go into `~/.agents/skills`, and also `~/.claude/skills` with `--claude`. Each is written to a
    staging folder and renamed into place.
  - The instructions become `$XDG_CONFIG_HOME/opencode/AGENTS.md` only when there is none.
  - With `--company`, each page is saved as a new Dossier (one `note` widget) through `POST /v1/t/{c}/pages`.
    Its idempotency key is a hash of the company, title and text, so the same page twice is the store's
    duplicate.
  - The memories are filed in VECTOR's ECHOMANCER scope (the source's tenant, space `vector`, user
    `operator`, `private_user`) with the write token, through `POST /v1/memories` with `infer: false`,
    so each is kept as written. ECHOMANCER is listed first; a memory whose text is there already is
    kept, not filed twice. `--check` lists and counts and files nothing.
  - With no such `gnosis` source, the memories are left out and named (exit 1). A line that is not a
    memory is skipped and counted. A refusal stops the filing (exit 1); a gate that stops answering
    stops it too (exit 4). What was filed before stays filed, and the same import again files the rest.
