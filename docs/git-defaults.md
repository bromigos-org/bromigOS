# git's defaults on bromigOS

Every bromigOS computer (the desktop, bromigOS Server, Field Kit) ships one git setting as a
system-wide default. It hardens git against a repository that carries another, bare repository
inside its files.

| What | Where |
|---|---|
| The defaults | `/usr/share/bromigos/git/gitconfig` (bromigos-core; `packaging/bromigos-core/gitconfig`) |
| How git reads them | an `[include]` on the first lines of `/etc/gitconfig`, added by bromigos-core's `.install` |
| Tests | `tests/git-defaults` (in `check()` and in CI's core Python tests) |

## `safe.bareRepository = explicit`

git uses a bare repository only when it is named: `git --git-dir=PATH …`, `GIT_DIR=PATH`, or
`git -c safe.bareRepository=all …`. Running git inside a folder that is a bare repository no
longer picks it up. A normal repository and its `.git` folder, its worktrees, its submodules
(`.git/modules/…`) and the worktrees of a bare clone are not affected.

Why: a repository can carry a whole bare repository among its files, with its own `config`. In a
clone of it, `git status` (or a prompt or editor that runs git) in that folder would read that
config, so its author could choose what git runs. git's own documentation describes the setting
for this case (`git help config`, `safe.bareRepository`).

### What still works

Tried with git 2.56.1, the setting on, as an ordinary user:

- **git itself:** clone, fetch, ls-remote and push to a bare repository by path or `file://`;
  a server-side hook that runs git in its bare repository; `upload-pack` and `receive-pack`, as
  over SSH; `worktree add` with `--git-dir`, and status, commits and new worktrees in a worktree of
  a bare clone; the `project/.bare` + `.git` file layout; `gc` with `--git-dir`.
- **makepkg:** its `git+` sources keep a bare mirror and pass `-c safe.bareRepository=all` in it
  (and use their own system config, `/etc/makepkg.d/gitconfig`). A first build and a rebuild
  that fetches in the mirror both work.
- **yay:** `yay -G`, `yay -S` and a rebuild of a `-git` package, and `yay -Sua --devel`.
- **Other tools that fetch from git:** cargo (libgit2 and the git CLI), `go get` straight from
  git, uv and pip (`git+https` dependencies), pre-commit, pnpm and mise (a git plugin and its
  update, a `go:` tool).
- **lazygit** opens repositories and worktrees of bare clones as before. It doesn't open a bare
  repository either way. With the setting it says "Not in a git repository" there, not "does not
  support bare repos".

### What needs the repository named

Only a command run *inside* a bare repository's folder. `git -C repo.git log` becomes
`git --git-dir=repo.git log`. bromigOS's own code doesn't do that. Five of its tests did, on
their stand-in remotes, and name them now.

### Turning it off

Your own setting wins: `git config --global safe.bareRepository all` turns it off for you. A
line after the include in `/etc/gitconfig` turns it off for every user. Removing bromigos-core
takes the include out of `/etc/gitconfig` and leaves the rest of the file as it was.
