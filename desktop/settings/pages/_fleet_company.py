"""Company onboarding form; the business command owns validation and persistence."""
import json
from collections.abc import Callable
from pathlib import Path

from bromigos_settings import Context
from gi.repository import Adw, Gtk


def build_company(ctx: Context, page: Gtk.Widget, selected: Callable[[str], None]) -> Callable[[], tuple[str, str, str]]:
    """Save a non-runnable draft until verified account identity is supplied."""
    group = ctx.group(page, "Your company", "Create a company file using your own accounts. "
                      "Missing identity details are saved as a draft, never as a running fleet.",
                      hint="bromigos business init validates the same manifest used by the CLI")
    fields: dict[str, Adw.EntryRow] = {}
    for key, title, value in (
        ("path", "Company file", str(Path.home() / ".config/bromigos/company.yaml")),
        ("id", "Company ID", ""), ("name", "Company name", ""), ("owner", "Owner's GitHub login", ""),
        ("org", "GitHub organisation", ""), ("repo", "Control repository name", ""),
        ("app_slug", "GitHub App slug", ""), ("runner_slug", "Runner App slug (if separate)", ""), ("timezone", "Time zone", "UTC"), ("engine", "Engine version", ""),
        ("gateway", "Fleet gateway (derived from company ID)", ""), ("gate", "Gate model alias", ""),
        ("gpt_model", "GPT writer model", ""), ("local_model", "Local writer model", ""),
        ("reviewers", "Reviewer aliases (comma separated)", ""),
        ("families", "Reviewer families (alias=claude,gpt,lab or gemini)", ""),
    ):
        fields[key] = ctx.entry_row(group, title, value, hint=title, key=f"company-{key}")
        fields[key].set_show_apply_button(False)
    fields["gateway"].set_editable(False)
    def update_gateway(*_args) -> None:
        company_id = fields["id"].get_text().strip()
        fields["gateway"].set_text(f"http://fleet-gateway.fleet-{company_id}.svc.cluster.local:4000" if company_id else "")
    fields["id"].connect("changed", update_gateway)
    versions = Gtk.StringList.new([])
    release_choice = Adw.ComboRow(title="Available public runtime", model=versions)
    group.add(release_choice)
    release_choice.set_sensitive(False)
    def choose_release(*_args):
        item = release_choice.get_selected_item()
        if item:
            fields["engine"].set_text(item.get_string())
    release_choice.connect("notify::selected", choose_release)
    def loaded_releases(response, _error):
        available = response.get("versions", []) if response else []
        versions.splice(0, versions.get_n_items(), available)
        release_choice.set_sensitive(bool(available))
        if available and not fields["engine"].get_text():
            fields["engine"].set_text(available[0])
    ctx.json(["bromigos", "fleet", "releases", "--json"], loaded_releases)
    writers = {}
    for family, label in (("claude", "Claude"), ("gpt", "GPT"), ("local", "Local model")):
        writers[family] = ctx.switch_row(group, f"Use {label} writers", active=False,
                                        hint="Uses your own provider account; sign-in is a separate step")
    reuse = ctx.switch_row(group, "Use the agent App for runners", "Requires verified runner registration permission.",
                           active=False, hint="Explicitly reuse your own App only after GitHub verifies both permission sets")
    advanced = Adw.ExpanderRow(title="Verified GitHub identity", subtitle="Required before the draft can run")
    group.add(advanced)
    for key, title in (("org_id", "Organisation ID"), ("repo_id", "Repository ID"), ("branch", "Default branch"),
                       ("app_id", "App ID"),
                       ("installation_id", "App installation ID"), ("bot_user_id", "App bot user ID"),
                       ("runner_app_id", "Runner App ID"), ("runner_installation_id", "Runner App installation ID")):
        field = Adw.EntryRow(title=title)
        field.set_tooltip_text("Use the real value from your GitHub organisation or App settings")
        fields[key] = field
        advanced.add_row(field)
    result = ctx.note(group, "No company file saved yet.")
    detail = Gtk.Label(xalign=0, wrap=True, selectable=True)
    group.add(detail)
    busy = False

    def save() -> None:
        """Pass only user-provided values to the shared company initializer."""
        nonlocal busy
        if busy:
            return
        values = {key: row.get_text().strip() for key, row in fields.items()}
        models = {"author": [name for name, row in writers.items() if row.get_active()],
                  "gateway": values["gateway"], "gate": [v.strip() for v in values["gate"].split(",") if v.strip()], "second_reviewer": "gateway",
                  "second_models": [v.strip() for v in values["reviewers"].split(",") if v.strip()]}
        families = {}
        for item in values["families"].split(","):
            if item.strip():
                alias, separator, family = item.strip().partition("=")
                if not separator:
                    detail.set_label("Reviewer families use alias=family, separated by commas.")
                    return
                families[alias.strip()] = family.strip()
        models["model_families"] = families
        for family in ("gpt", "local"):
            if writers[family].get_active():
                models[f"work_{family}"] = {"model": values[f"{family}_model"], "merge": "after_review"}
        control = {"name": values["repo"], "default_branch": values["branch"] or "main"}
        github = {"org": values["org"], "control_repo": control}
        if values["org_id"]:
            github["org_id"] = values["org_id"]
        if values["repo_id"]:
            control["id"] = values["repo_id"]
        app = {"permissions": "default"}
        if values["app_slug"]:
            app["slug"] = values["app_slug"]
        for key in ("app_id", "installation_id", "bot_user_id"):
            if values[key]:
                try:
                    app[key] = int(values[key])
                except ValueError:
                    detail.set_label(f"{key.replace('_', ' ')} must be a numeric GitHub ID.")
                    return
        github["agent_app"] = app
        runner = {"secret": f"local:fleet/{values['id']}-runner-app"}
        if values["runner_slug"]:
            runner["slug"] = values["runner_slug"]
        for field, key in (("runner_app_id", "app_id"), ("runner_installation_id", "installation_id")):
            if values[field]:
                try:
                    runner[key] = int(values[field])
                except ValueError:
                    detail.set_label("Runner App IDs must be numeric GitHub IDs.")
                    return
        github["runner_app"] = runner
        doc = {"schema": "bromigos.business/v1", "id": values["id"], "name": values["name"],
               "timezone": values["timezone"], "people": {"owners": [values["owner"]],
               "start_work": [values["owner"]]}, "github": github,
               "engine": {"version": values["engine"], "form": "engine"}, "models": models,
               "lab": {"profile": "lab", "broker": True, "timer": True,
                       "lane": {"runners": 1, "memory_per_runner": "12Gi"}}}
        busy = True
        group.set_sensitive(False)
        result.set_title("Saving company…")

        def done(response: dict | None, error: str) -> None:
            nonlocal busy
            busy = False
            group.set_sensitive(True)
            if not response or not response.get("ok"):
                result.set_title("Company was not saved")
                detail.set_label(json.dumps(response, indent=2) if response else error)
                return
            ready = response.get("status") == "ready"
            result.set_title("Company file ready" if ready else "Draft saved — identity details still needed")
            detail.set_label("\n".join([response.get("path", ""), *response.get("missing", []),
                                        *response.get("next_actions", [])]))
            if ready:
                selected(response["path"])

        ctx.json(["timeout", "60", "bromigos", "business", "init", str(Path(values["path"]).expanduser()),
                  "--replace-draft", "--json"], done, stdin=json.dumps(doc))

    def resume() -> None:
        """Restore the form's saved draft after leaving or restarting Settings."""
        target = Path(fields["path"].get_text()).expanduser()
        draft = Path(str(target) + ".draft.json")
        try:
            doc = json.loads(draft.read_text())
            if doc.get("schema") != "bromigos.business-draft/v1":
                raise ValueError("This is not a company onboarding draft")
            github = doc.get("github", {})
            control = github.get("control_repo", {})
            app = github.get("agent_app", {})
            runner = github.get("runner_app", {})
            models = doc.get("models", {})
            values = {"id": doc.get("id", ""), "name": doc.get("name", ""),
                      "timezone": doc.get("timezone", "UTC"),
                      "owner": next(iter(doc.get("people", {}).get("owners", [])), ""),
                      "org": github.get("org", ""), "org_id": github.get("org_id", ""),
                      "repo": control.get("name", ""), "repo_id": control.get("id", ""), "branch": control.get("default_branch", "main"),
                      "engine": doc.get("engine", {}).get("version", ""),
                      "gate": ",".join(models.get("gate", [])),
                      "reviewers": ",".join(models.get("second_models", [])),
                      "families": ",".join(f"{key}={value}" for key, value in models.get("model_families", {}).items()),
                      "app_slug": app.get("slug", ""), "runner_slug": runner.get("slug", ""),
                      "runner_app_id": runner.get("app_id", ""), "runner_installation_id": runner.get("installation_id", "")}
            for key in ("app_id", "installation_id", "bot_user_id"):
                values[key] = str(app.get(key, ""))
            for family in ("gpt", "local"):
                values[f"{family}_model"] = models.get(f"work_{family}", {}).get("model", "")
            for key, value in values.items():
                fields[key].set_text(str(value))
            for family, row in writers.items():
                row.set_active(family in models.get("author", []))
            result.set_title("Draft restored — complete the missing identity details")
            detail.set_label(str(draft))
        except (OSError, ValueError, TypeError, AttributeError) as error:
            result.set_title("Could not restore the draft")
            detail.set_label(str(error))

    def discover() -> None:
        """Fill immutable IDs only from matching, authenticated GitHub reads."""
        nonlocal busy
        if busy:
            return
        busy = True
        group.set_sensitive(False)
        for key in ("org_id", "repo_id", "app_id", "installation_id", "bot_user_id", "runner_app_id", "runner_installation_id"):
            fields[key].set_text("")
        result.set_title("Checking your GitHub identity…")

        def checked(response: dict | None, error: str) -> None:
            nonlocal busy
            busy = False
            group.set_sensitive(True)
            if not response:
                result.set_title("GitHub identity could not be checked")
                detail.set_label(error)
                return
            identity = response.get("identity", {})
            for key in ("owner", "org_id"):
                if key in identity:
                    fields[key].set_text(str(identity[key]))
            repository = identity.get("control_repo", {})
            if "id" in repository:
                fields["repo_id"].set_text(str(repository["id"]))
                fields["branch"].set_text(repository["default_branch"])
            for key in ("app_id", "installation_id", "bot_user_id"):
                if key in identity.get("agent_app", {}):
                    fields[key].set_text(str(identity["agent_app"][key]))
            runner = identity.get("runner_app", {})
            if runner:
                fields["runner_slug"].set_text(runner["slug"])
                fields["runner_app_id"].set_text(str(runner["app_id"]))
                fields["runner_installation_id"].set_text(str(runner["installation_id"]))
            result.set_title("GitHub identity verified" if response.get("ok") else "GitHub setup still needed")
            detail.set_label("\n".join([*response.get("blockers", []), *response.get("setup_urls", [])]))

        ctx.json(["timeout", "240", "bromigos", "business", "discover", "--org", fields["org"].get_text().strip(),
                  "--control-repo", fields["repo"].get_text().strip(), "--app", fields["app_slug"].get_text().strip(),
                  "--runner-app", fields["app_slug"].get_text().strip() if reuse.get_active() else fields["runner_slug"].get_text().strip(),
                  "--json"], checked)

    ctx.row(group, "Verify your own GitHub account", "Reads IDs only; creates no Apps, repositories or tokens",
            hint="Sign in as an organisation owner, then check the selected organisation, repository and App",
            buttons=[("Sign in to GitHub", lambda: ctx.terminal(["gh", "auth", "login", "--hostname", "github.com", "--web"]),
                      "Open GitHub's own sign-in flow in a terminal"),
                     ("Check GitHub identity", discover, "Fill the advanced identity fields with verified GitHub IDs")])
    button = ctx.button("Save company", save, "Validate this company; missing identity creates only a draft")
    resume_button = ctx.button("Resume draft", resume, "Restore the saved draft beside the company file")
    controls = Gtk.Box(spacing=8)
    controls.append(resume_button)
    controls.append(button)
    ctx.row(group, "Create the company file", control=controls,
            hint="Existing runnable company files are never overwritten")
    return lambda: (fields['org'].get_text().strip(), fields['app_slug'].get_text().strip(),
                    fields['app_slug'].get_text().strip() if reuse.get_active() else fields['runner_slug'].get_text().strip())
