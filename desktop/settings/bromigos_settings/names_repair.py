"""Run the lab's one-action DNS repair from Settings."""
import os

LAB_BIN = "/usr/lib/bromigos/bin/bromigos-lab"


def names_fix_command(lab_bin):
    return ["pkexec", lab_bin, "network", "names", "--fix", "--json"]


NAMES_FIX = names_fix_command(LAB_BIN)


def repair_names(ctx, refresh, *, lab_bin, before=None):
    """Check that the lab tool is installed, then run it once through polkit."""
    if not os.access(lab_bin, os.X_OK):
        ctx.toast("The repair comes with bromigos-lab, which isn't installed here")
        return
    if before is not None:
        before()

    def done(doc, err):
        ctx.toast(((doc or {}).get("words") or f"Not repaired: {err or 'the password prompt was dismissed'}")[:200],
                  timeout=8)
        refresh()

    ctx.json(names_fix_command(lab_bin), done)
