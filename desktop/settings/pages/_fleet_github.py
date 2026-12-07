"""Own GitHub App keys, verified by the common fleet backend."""
from collections.abc import Callable
from pathlib import Path

from bromigos_settings import Context
from gi.repository import Gtk


def build_github(ctx: Context, page: Gtk.Widget, company: Callable[[], str]) -> None:
    group = ctx.group(page, "Your GitHub App keys", "Choose the PEM downloaded from your own GitHub App. "
                      "Verification checks your signed-in GitHub identity and the App installation before saving anything.",
                      hint="The runner key stays encrypted on this computer; agent keys go to your control repository")
    role = ctx.combo_row(group, "App role", current="runner", options=[("runner", "Runner App"), ("agent", "Agent App")],
                         hint="Use the matching App recorded in your company manifest")
    key = ctx.entry_row(group, "Private-key PEM file", "", hint="A private file owned by you, with permissions 600")
    key.set_show_apply_button(False)
    message = ctx.note(group, "Choose an App key and verify it first.")
    details = Gtk.Label(xalign=0, wrap=True, selectable=True)
    group.add(details)
    digest = ""
    reviewed_company = ""
    busy = False

    def invalidated(*_args) -> None:
        nonlocal digest
        digest = ""
        apply.set_sensitive(False)
        apply.set_label("Import runner key" if role.get_selected() == 0 else "Publish agent keys")

    def selected(dialog, response) -> None:
        if response == Gtk.ResponseType.ACCEPT and dialog.get_file():
            key.set_text(dialog.get_file().get_path())
        dialog.destroy()

    def browse() -> None:
        dialog = Gtk.FileChooserNative(title="Select your GitHub App private key", transient_for=page.get_root(),
                                       action=Gtk.FileChooserAction.OPEN, accept_label="Select", cancel_label="Cancel")
        dialog.connect("response", selected)
        dialog.show()

    ctx.row(group, "Choose your App PEM", control=ctx.button("Browse…", browse, "Select your own downloaded App private key"))

    def done(check: bool, selected_company: str, doc: dict | None, error: str) -> None:
        nonlocal busy, digest, reviewed_company
        busy = False
        group.set_sensitive(True)
        digest = doc.get("fingerprint", "") if check and doc and doc.get("ok") else ""
        reviewed_company = selected_company
        apply.set_sensitive(bool(digest))
        message.set_title("App verified — review the destination below" if digest else
                          "App keys saved" if doc and doc.get("ok") else "App verification needs attention")
        lines = [*doc.get("blockers", []), *doc.get("actions", [])] if doc else [error]
        if doc and doc.get("control_repo"):
            lines.insert(0, "Repository: " + doc["control_repo"])
        details.set_label("\n".join(lines))

    def invoke(check: bool) -> None:
        nonlocal busy
        if busy:
            return
        if not company().strip() or not key.get_text().strip():
            details.set_label("Choose the company manifest and your App PEM file first.")
            return
        if not check and (not digest or reviewed_company != company()):
            invalidated()
            details.set_label("The company or key changed. Verify it again before saving.")
            return
        selected_company = company()
        selected_role = "runner" if role.get_selected() == 0 else "agent"
        operation = "check" if check else "import-runner" if selected_role == "runner" else "publish-agent"
        argv = ["bromigos", "fleet", "github-app", operation]
        if operation == "import-runner":
            argv = ["pkexec", "/usr/lib/bromigos/bin/bromigos-fleet", "github-app", operation]
        argv.extend([str(Path(company()).expanduser()), "--key-file", str(Path(key.get_text()).expanduser()), "--role", selected_role, "--json"])
        if not check:
            argv.extend(["--expected-plan", digest])
        busy = True
        group.set_sensitive(False)
        message.set_title("Verifying App…" if check else "Saving verified App keys…")
        ctx.json(["timeout", "180", *argv], lambda doc, error: done(check, selected_company, doc, error))

    verify = ctx.button("Verify App", lambda: invoke(True), "Read GitHub identity and installation permissions without saving keys")
    apply = ctx.button("Import runner key", lambda: invoke(False), "Save the verified runner key locally or publish agent secrets to the displayed repository")
    apply.set_sensitive(False)
    controls = Gtk.Box(spacing=8)
    controls.append(verify)
    controls.append(apply)
    ctx.row(group, "Review and save", "Publishing agent keys changes secrets in the displayed repository", control=controls)
    key.connect("changed", invalidated)
    role.connect("notify::selected", invalidated)
