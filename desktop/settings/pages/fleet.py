"""Native setup for the same fleet backend used by the installer and CLI."""
import importlib.util
from pathlib import Path
from typing import TypedDict

from bromigos_settings import Context, Entry, Page, Section
from gi.repository import Gtk


class Service(TypedDict):
    name: str
    state: str


class Result(TypedDict, total=False):
    ok: bool
    state: str
    blockers: list[str]
    services: list[Service]
    error: str
    fingerprint: str
    actions: list[str]
    installed_config: str
    control_repo: str
    can_activate: bool


def build(ctx: Context) -> Gtk.Widget:
    """Keep saved configuration separate from observed runtime readiness."""
    page = ctx.page()
    cluster_spec = importlib.util.spec_from_file_location("fleet_cluster", Path(__file__).with_name("_fleet_cluster.py"))
    cluster_form = importlib.util.module_from_spec(cluster_spec)
    cluster_spec.loader.exec_module(cluster_form)
    cluster_form.build_cluster(ctx, page)
    company_spec = importlib.util.spec_from_file_location("fleet_company", Path(__file__).with_name("_fleet_company.py"))
    company_form = importlib.util.module_from_spec(company_spec)
    company_spec.loader.exec_module(company_form)
    identity = company_form.build_company(ctx, page, lambda path: company.set_text(path))
    repository_spec = importlib.util.spec_from_file_location("fleet_repository", Path(__file__).with_name("_fleet_repository.py"))
    repository_form = importlib.util.module_from_spec(repository_spec)
    repository_spec.loader.exec_module(repository_form)
    repository_form.build_app_links(ctx, page, identity)
    form = ctx.group(page, "Advanced deployment", "Choose your company manifest and runtime release bundle. "
                     "Provider choices and account references come from the company manifest.",
                     hint="Uses bromigos fleet init, plan and apply; credentials stay outside this form")
    request = ctx.entry_row(form, "Setup request", str(Path.home() / ".config/bromigos/fleet.json"),
                            hint="Where Save request writes the fleet setup configuration", key="request")
    company = ctx.entry_row(form, "Company manifest", "",
                            hint="The company YAML file checked by bromigos business validate", key="company")
    bundle = ctx.entry_row(form, "Runtime bundle", "",
                           hint="Path to the fleet runtime release bundle", key="bundle")
    public = ctx.group(page, "Public runtime", "Download the runtime pinned by this operating system release for your company.",
                       hint="No runtime is available until its public source and image checksums are published")
    upstream = ctx.entry_row(public, "Local model server API URL (optional)", "",
                             hint="An OpenAI-compatible endpoint reachable from the gateway pod; separate from the internal fleet gateway", key="local-upstream")
    destination = ctx.entry_row(public, "Prepared runtime directory", str(Path.home() / ".local/share/bromigos/fleet-runtime"),
                                hint="Choose a new directory for the verified company runtime", key="public-runtime")
    public_detail = Gtk.Label(xalign=0, wrap=True, selectable=True)
    public.add(public_detail)
    def prepare_public():
        public.set_sensitive(False)
        def prepared(result, error):
            public.set_sensitive(True)
            public_detail.set_label("\n".join([*result.get("actions", []), *result.get("blockers", [])]) if result else error)
            if result and result.get("ok") and result.get("bundle_path"):
                bundle.set_text(result["bundle_path"])
        ctx.json(["bromigos", "fleet", "prepare", company.get_text().strip(), "--out", destination.get_text().strip(),
                  "--local-endpoint", upstream.get_text().strip(), "--json"], prepared)
    ctx.row(public, "Prepare the company runtime", buttons=[("Prepare public runtime", prepare_public,
            "Verify the pinned archive and compile your company's engine and services")], hint="Downloads public release files; starts no services")
    kubeconfig = ctx.entry_row(form, "Kubeconfig", "/etc/rancher/k3s/k3s.yaml",
                               hint="Explicit cluster credentials; never uses your ambient kubectl context", key="kubeconfig")
    context = ctx.entry_row(form, "Kubernetes context", "default",
                            hint="Explicit context in the selected kubeconfig", key="context")
    for field in (request, company, bundle, kubeconfig, context):
        field.set_show_apply_button(False)
    trust = ctx.switch_row(form, "Trust this reviewed company runtime bundle", "Review the company settings and source before enabling this, including public catalog builds.",
                           active=False, hint="Authorize this reviewed company-specific bundle; public source verification does not approve local settings", key="trust")
    actions = ctx.group(page, "Review and apply", "Saving a request does not start a fleet. "
                        "Review the plan before applying it to this computer.",
                        hint="Apply is available only after a successful plan")
    buttons = Gtk.Box(spacing=8)
    save = ctx.button("Save request", lambda: initialise(), "Write the setup request using the fleet backend")
    plan = ctx.button("Review plan", lambda: invoke("plan"), "Check dependencies and show blockers without installing")
    plan.add_css_class("suggested-action")
    apply = ctx.button("Apply", lambda: invoke("apply"), "Install the reviewed fleet; a password prompt may open")
    apply.set_sensitive(False)
    for button in (save, plan, apply):
        buttons.append(button)
    ctx.row(actions, "Set up this computer", control=buttons,
            hint="Review first. Changes to any input require another review", key="review")
    results = ctx.group(page, "Runtime status", hint="Observed readiness from bromigos fleet status")
    message = ctx.note(results, "Reading runtime status…")
    details = Gtk.Label(xalign=0, wrap=True, selectable=True)
    details.set_margin_top(8)
    results.add(details)
    refresh = ctx.button("Refresh status", lambda: invoke("status"), "Read actual installed service readiness")
    cluster = ctx.button("Refresh cluster", lambda: invoke("status", refresh_cluster=True),
                         "Read cluster readiness with administrator permission; does not install anything")
    ctx.row(results, "Refresh privileged cluster checks", control=cluster,
            hint="Updates the system readiness cache; a password prompt opens only when you choose this")
    ctx.row(results, "Check the installed fleet", control=refresh,
            hint="Reads the installed system configuration, independently of the setup request", key="status")
    activate = ctx.button("Activate scheduler", lambda: invoke("activate"),
                          "Enable autonomous work in the displayed company repository")
    activate.set_sensitive(False)
    activation = ctx.row(results, "Scheduler not ready", "Starts autonomous work only after all prerequisite checks pass",
                         control=activate, hint="Separate from installing the runtime")
    busy = False
    reviewed = False
    fingerprint = ""
    installed = ""
    activation_fingerprint = ""
    can_activate = False

    def invalidate(*_args: Gtk.Widget) -> None:
        """An edited request cannot reuse approval for an older plan."""
        nonlocal reviewed, can_activate
        reviewed = False
        can_activate = False
        apply.set_sensitive(False)
        activate.set_sensitive(False)

    for field in (request, company, bundle, kubeconfig, context):
        field.connect("changed", invalidate)
    trust.connect("notify::active", invalidate)

    def finished(action: str, doc: Result | None, error: str) -> None:
        """Display the backend result without promoting a saved request to ready."""
        nonlocal busy, reviewed, fingerprint, installed, activation_fingerprint, can_activate
        busy = False
        for widget in (save, plan, refresh, cluster, request, company, bundle, trust, kubeconfig, context):
            widget.set_sensitive(True)
        state = doc.get("state", "unknown") if doc else "unknown"
        blockers = doc.get("blockers", []) if doc else []
        reviewed = action == "plan" and bool(doc and doc.get("ok")) and state == "planned" and not blockers
        fingerprint = doc.get("fingerprint", "") if doc and reviewed else ""
        reviewed = reviewed and bool(fingerprint)
        apply.set_sensitive(reviewed)
        if not doc:
            message.set_title("Could not read the fleet result")
            details.set_label(error or "No result. Check that bromigos-lab is installed, then retry.")
            return
        if action in {"apply", "status"} and doc.get("installed_config"):
            installed = doc["installed_config"]
            request.set_text(installed)
        can_activate = bool(doc.get("can_activate") and doc.get("control_repo") and doc.get("fingerprint"))
        activation_fingerprint = doc.get("fingerprint", "") if can_activate else ""
        activate.set_sensitive(can_activate)
        activation.set_title(f"Start autonomous work in {doc['control_repo']}" if doc.get("control_repo") else "Scheduler not ready")
        titles = {"configured": "Request saved — runtime not started", "planned": "Plan reviewed — runtime not started",
                  "blocked": "Setup blocked", "ready": "Fleet ready", "degraded": "Fleet needs attention",
                  "not-configured": "Fleet not set up", "starting": "Scheduler starting — waiting for observed work"}
        message.set_title(titles.get(state, f"Fleet: {state}"))
        lines = list(blockers) + list(doc.get("actions", []))
        if doc.get("error"):
            lines.append(doc["error"])
        if error and not doc.get("ok") and not lines:
            lines.append(error)
        lines.extend(f"{service['name']}: {service['state']}" for service in doc.get("services", []))
        details.set_label("\n".join(lines))

    def run(action: str, argv: list[str]) -> None:
        """Bound subprocess execution and prevent overlapping writes."""
        nonlocal busy, reviewed
        if busy:
            return
        busy = True
        reviewed = False
        for widget in (save, plan, apply, activate, refresh, cluster, request, company, bundle, trust, kubeconfig, context):
            widget.set_sensitive(False)
        message.set_title("Applying fleet…" if action == "apply" else "Checking fleet…")
        details.set_label("")
        ctx.json(["timeout", "3660" if action == "apply" else "180", *argv], lambda doc, error: finished(action, doc, error))

    def initialise() -> None:
        """Let the common backend validate and persist the request."""
        run("init", ["bromigos", "fleet", "init", str(Path(request.get_text()).expanduser()),
                     "--company-manifest", str(Path(company.get_text()).expanduser()),
                     "--runtime-bundle", str(Path(bundle.get_text()).expanduser()),
                     "--kubeconfig", str(Path(kubeconfig.get_text()).expanduser()),
                     "--context", context.get_text(), "--json"])

    def invoke(action: str, refresh_cluster: bool = False) -> None:
        """Apply only a reviewed plan; status always reads the installed system."""
        if action == "apply" and not reviewed:
            return
        if action == "activate" and not can_activate:
            return
        argv = ["bromigos", "fleet", action]
        if action == "apply" or refresh_cluster:
            argv = ["pkexec", "/usr/lib/bromigos/bin/bromigos-fleet", action]
        if action != "status":
            argv.append(str(Path(request.get_text()).expanduser()))
        elif installed:
            argv.append(installed)
        if refresh_cluster:
            argv.append("--refresh-cluster")
        if action == "apply":
            argv.extend(["--expected-plan", fingerprint])
        if action == "activate":
            argv.extend(["--expected-plan", activation_fingerprint])
        if action in {"plan", "apply"} and trust.get_active():
            argv.append("--trust-local-bundle")
        run(action, [*argv, "--json"])

    invoke("status")
    repository_form.build_repository(ctx, page, lambda: request.get_text())
    github_spec = importlib.util.spec_from_file_location("fleet_github", Path(__file__).with_name("_fleet_github.py"))
    github_form = importlib.util.module_from_spec(github_spec)
    github_spec.loader.exec_module(github_form)
    github_form.build_github(ctx, page, lambda: company.get_text())
    provider_spec = importlib.util.spec_from_file_location("fleet_providers", Path(__file__).with_name("_fleet_providers.py"))
    provider_form = importlib.util.module_from_spec(provider_spec)
    provider_spec.loader.exec_module(provider_form)
    provider_form.build_providers(ctx, page, lambda: installed or str(Path(request.get_text()).expanduser()))
    return page


def shift_link(ctx: Context, page: Gtk.Widget) -> None:
    """Offer provisioning alongside the existing session-store connection."""
    group = ctx.group(page, "Set up a fleet", "Run your company's AI workers on this computer.",
                      hint="Opens the common fleet setup page")
    ctx.row(group, "Fleet setup", "Review provisioning, provider readiness and service blockers",
            key="fleet", hint="bromigos settings fleet",
            buttons=[("Open setup", lambda: ctx.launch(["bromigos", "settings", "fleet"]),
                      "Open fleet setup without changing the current session-store connection")])


PAGE = Page(id="fleet", title="Fleet setup", build=build, group="lab", order=35,
            icon="network-server-symbolic", summary="Provision workers and check readiness",
            intro="Set up a fleet on this computer with your own company and provider accounts.",
            keywords=["fleet", "company", "providers", "agents", "setup", "ghosts"],
            entries=[Entry("company", "Company manifest", ["company", "provider"]),
                     Entry("bundle", "Runtime bundle", ["runtime", "release"]),
                     Entry("status", "Fleet readiness", ["status", "blockers"])])
SECTION = Section(page="lab", id="fleet-setup", title="Fleet setup", build=shift_link, order=29,
                  entries=[Entry("fleet", "Fleet setup", ["fleet", "provision", "company"], "Fleet setup")])
