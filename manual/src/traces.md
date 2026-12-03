# The trace store

The trace store is where you see what your ghosts spend. Every ticket a ghost works on sends the
tokens its model used, tagged with the company, the project, the ticket, the attempt and the
model. So you can see what each ghost, each company, each ticket and each model cost, and
compare the same kind of work across models to find cheaper ones. It runs in your lab, on your home network only. It never stores what you or your
ghosts wrote: prompts, answers, tool arguments and anything shaped like a password are removed
before it keeps a thing.

## Sign in

```bash
bromigos traces sign-in
```

It opens the trace store in your browser, tells you which account to sign in as, and puts that
account's password on your clipboard for 45 seconds. Paste it, then change it in the trace store
(Settings › your account).

The address, the account and the password are read from your lab's cluster with your own access
to it (`kubectl` and your kubeconfig). It's never shown on screen, never saved to a file and never put on a command line.
If you have no clipboard here (no `wl-copy`, `xclip` or `xsel`), the command says how to read
it yourself.

- `--namespace NS` looks for the store in another namespace (`traces` by default).
- `--no-open` doesn't open the browser.
- `--clear-after 0` leaves the password on the clipboard; another number of seconds clears it
  then.

If it says your kube access isn't set up, you need the lab's kubeconfig on this computer first
(see [Your lab](lab.md)).
