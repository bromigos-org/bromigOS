"""Native review of the existing local cluster provisioner."""
from gi.repository import Gtk


def build_cluster(ctx, page) -> None:
    group = ctx.group(page, "Local cluster", "Prepare this computer for isolated fleet workers.",
                      hint="Reuses the lab provisioner; preserves existing cluster membership")
    detail = Gtk.Label(xalign=0, wrap=True, selectable=True)
    group.add(detail)
    reviewed = ""

    def run(apply=False):
        nonlocal reviewed
        command = ["bromigos", "fleet", "cluster", "apply" if apply else "plan", "--json"]
        if apply:
            if not reviewed:
                return
            command = ["pkexec", "/usr/lib/bromigos/bin/bromigos-fleet", "cluster", "apply", "--json", "--expected-plan", reviewed]
        group.set_sensitive(False)
        def done(result, error):
            nonlocal reviewed
            group.set_sensitive(True)
            reviewed = result.get("fingerprint", "") if result and result.get("ok") and result.get("state") == "planned" else ""
            install.set_sensitive(bool(reviewed))
            detail.set_label("\n".join([result.get("state", "unknown"), *result.get("actions", []), *result.get("blockers", [])]) if result else error)
        ctx.json(command, done)

    install = ctx.button("Install local cluster", lambda: run(True), "Install the reviewed K3s and command-line prerequisites")
    install.set_sensitive(False)
    controls = Gtk.Box(spacing=8)
    controls.append(ctx.button("Review cluster setup", run, "Check this computer without changing it"))
    controls.append(install)
    ctx.row(group, "Cluster prerequisites", control=controls, hint="Administrator authorization is requested only for installation")
