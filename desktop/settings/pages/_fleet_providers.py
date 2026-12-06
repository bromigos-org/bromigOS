from collections.abc import Callable

from bromigos_settings import Context
from gi.repository import Gtk


def build_providers(ctx: Context, page: Gtk.Widget, config: Callable[[], str]) -> None:
    group = ctx.group(page, "Your provider accounts", "After applying the runtime, sign in with your own accounts. "
                      "Model probes send a small request only when you choose Probe model.",
                      hint="Uses the deployed fleet gateway and the same provider CLI")
    for family, label in (("chatgpt", "ChatGPT"), ("claude", "Claude")):
        ctx.row(group, f"Sign in to {label}", "Opens the provider's sign-in flow in a terminal",
                buttons=[("Sign in", lambda family=family: ctx.terminal(
                    ["sudo", "/usr/lib/bromigos/bin/bromigos-fleet", "provider", "login", family, config()]),
                    "Sign in to your own fleet provider account")])
    family = ctx.combo_row(group, "Probe provider", current="gateway",
                           options=[(name, name) for name in ("gateway", "chatgpt", "local", "claude")],
                           hint="Gateway checks the selected model alias from your company manifest")
    model = ctx.entry_row(group, "Model alias to probe", "",
                          hint="Use an alias selected in your company manifest", key="provider-model")
    model.set_show_apply_button(False)
    result = ctx.note(group, "Provider readiness has not been checked.")
    detail = Gtk.Label(xalign=0, wrap=True, selectable=True)
    group.add(detail)
    busy = False

    def done(doc: dict | None, error: str) -> None:
        nonlocal busy
        busy = False
        group.set_sensitive(True)
        if not doc:
            result.set_title("Could not read provider readiness")
            detail.set_label(error)
            return
        result.set_title("Provider checks passed" if doc.get("ok") else "Provider setup needs attention")
        detail.set_label("\n".join([*doc.get("blockers", []), *doc.get("actions", []),
                                   *[f"{s['name']}: {s['state']}" for s in doc.get("services", [])],
                                  *([doc["error"]] if doc.get("error") else [])]))

    def check(action: str) -> None:
        nonlocal busy
        if busy:
            return
        if action == "probe" and not model.get_text().strip():
            detail.set_label("Enter a model alias from your company manifest first.")
            return
        argv = ["bromigos", "fleet", "provider", "status", config(), "--json"]
        if action == "probe":
            argv = ["pkexec", "/usr/lib/bromigos/bin/bromigos-fleet", "provider", "probe", config(),
                    "--family", ["gateway", "chatgpt", "local", "claude"][family.get_selected()],
                    "--model", model.get_text().strip(), "--json"]
        if action == "keys":
            argv = ["pkexec", "/usr/lib/bromigos/bin/bromigos-fleet", "provider", "keys", config(), "--json"]
        busy = True
        group.set_sensitive(False)
        result.set_title({"probe": "Probing model…", "keys": "Preparing model access…",
                          "status": "Reading cached provider checks…"}[action])
        ctx.json(["timeout", "700", *argv], done)

    ctx.row(group, "Provider readiness", "Refresh reads saved checks; it does not call a model",
            buttons=[("Refresh providers", lambda: check("status"), "Read cached provider readiness"),
                     ("Probe model", lambda: check("probe"), "Send an explicit model request and save the result")])
    ctx.row(group, "Prepare model access", "Create separate, model-restricted keys for authors and reviewers",
            buttons=[("Prepare keys", lambda: check("keys"), "Configure gateway access without calling a model")])
