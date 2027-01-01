# bromigos-mcp on its own (macOS)

`bromigos mcp` ([docs/coordinator-mcp.md](../../../docs/coordinator-mcp.md)) as one download for a Mac without bromigOS. It serves VECTOR's tools over MCP on stdio, acting **as the person who connected it**, with that person's own role in each of their companies (`--delegation`). It needs no Vault, no seat password and no Python on the Mac.

```sh
curl -fsSL https://github.com/bromigos-org/bromigOS/releases/download/mcp-v0.1.0/install.sh | sh
export BROMIGOS_STORE_URL=https://sessions.example.org     # your company's session store
~/.local/bin/bromigos-mcp connect                          # your browser opens: choose Allow
~/.local/bin/bromigos-mcp check --delegation               # who you are, and each company you can read
```

An MCP client starts `~/.local/bin/bromigos-mcp serve --delegation` with `BROMIGOS_STORE_URL` in its environment. `flow`, `search` and `read` only read; `act` can write.

| What | How |
|---|---|
| The files | `~/.local/share/bromigos-mcp/<version>` and the link `~/.local/bin/bromigos-mcp`; no sudo. The installer checks the download's sha256 before it changes anything, and is safe to run again. `install.sh --uninstall` removes them |
| What it talks to | the session store, and the Bromigos account system (`auth.bromigos.org`). Nothing else |
| Whose it is | nobody's until you connect it: it has no store address, company or account built in, and no seat mode. It sees the companies your own account is a member of; the store answers about any other as if it weren't there |
| The store's address | `BROMIGOS_STORE_URL`, else `url` in `~/.config/bromigos/ghosts.toml`, else `account.store` in ghost's `ghost.json` |
| The grant | one item of the login keychain (`org.bromigos.vector`): a refresh token and the key its tokens are bound to. It is this Mac's own grant: `bromigos-mcp disconnect` ends it and no other. Like any item a command-line tool keeps there, programs running as you can read it |
| Certificates | the Mac's own trust settings, a CA you added included |
| Exit codes | `connect` and `check --delegation`: 0 fine; 3 not connected, or not allowed; 4 the account system or the store didn't answer; 5 nobody answered the page; 1 anything else |
| Which Macs | Apple silicon. Intel is not built: `cryptography` has no ready-made build for it any more |

## Building and releasing

- `build.sh OUT` makes the archive and its installer, for the computer it runs on: PyInstaller, with every package locked by hash in `requirements.txt` (from `requirements.in`). A folder rather than a single file, because a single-file build unpacks itself at every start.
- `test_installed.py` uses the installed program end to end against a stand-in account system and store.
- `.github/workflows/mcp-standalone.yml` builds it and uses it end to end on Linux for every change. What differs on a Mac (this folder, the program itself, the keychain and browser parts) is also built, installed and used on two Macs before it lands; any other change on `main`, once it has landed. Only what passed there on `main` is published: it makes the release `mcp-v<VERSION>` when there is none yet. To release a change, raise `VERSION`.
