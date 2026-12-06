"""Read GitHub identity for onboarding, without creating Apps or using their keys.

Uses the operator's gh login against github.com. Every request is GET, and only
verified identifiers leave this module. API documentation:
https://docs.github.com/en/rest/orgs/orgs#list-app-installations-for-an-organization
"""
import argparse
import json
import re
import subprocess
from dataclasses import asdict, dataclass
from urllib.parse import quote

from .routing import Value


@dataclass(frozen=True)
class Selection:
    org: str
    repository: str
    app: str
    runner_app: str = ""


@dataclass(frozen=True)
class Discovery:
    ok: bool
    identity: dict[str, Value]
    blockers: tuple[str, ...]
    setup_urls: tuple[str, ...]


class Unavailable(ValueError):
    """A requested identity could not be verified from GitHub."""


def record(value: Value) -> dict[str, Value]:
    """Require a JSON object at an API boundary."""
    if not isinstance(value, dict):
        raise Unavailable("GitHub returned an unexpected response.")
    return value


def identifier(doc: dict[str, Value], key: str = "id") -> int:
    """IDs must come from positive integer API fields, never guessed defaults."""
    value = doc.get(key)
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise Unavailable("GitHub did not return a valid immutable ID.")
    return value


def request(endpoint: str, pages: bool = False) -> Value:
    """Run bounded, read-only GitHub CLI requests without returning credentials."""
    argv = ["gh", "api", "--hostname", "github.com", "--method", "GET", endpoint]
    if pages:
        argv.extend(["--paginate", "--slurp"])
    try:
        result = subprocess.run(argv, capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Unavailable("GitHub could not be reached. Check gh auth login and retry.") from error
    if result.returncode:
        raise Unavailable("GitHub refused this read. Sign in with gh auth login as an organisation owner and check access.")
    if len(result.stdout) > 4 * 1024 * 1024:
        raise Unavailable("GitHub returned too much data to verify safely.")
    try:
        return json.loads(result.stdout)
    except ValueError as error:
        raise Unavailable("GitHub returned invalid JSON.") from error


def same(actual: Value, expected: str) -> bool:
    """GitHub login and repository comparisons ignore case, never identity."""
    return isinstance(actual, str) and actual.casefold() == expected.casefold()


def installation(selection: Selection, ids: tuple[int, int]) -> dict[str, Value]:
    """Find exactly one unsuspended installation for the selected App and org."""
    org_id, app_id = ids
    pages = request(f"orgs/{selection.org}/installations?per_page=100", pages=True)
    if not isinstance(pages, list):
        raise Unavailable("GitHub returned an unexpected installation list.")
    matches = []
    for page in pages:
        rows = record(page).get("installations")
        if not isinstance(rows, list):
            raise Unavailable("GitHub returned an unexpected installation page.")
        for row in rows:
            item = record(row)
            account = record(item.get("account"))
            if (item.get("app_id") == app_id and same(item.get("app_slug"), selection.app)
                    and account.get("id") == org_id and same(account.get("login"), selection.org)):
                if item.get("suspended_at"):
                    raise Unavailable("The selected App installation is suspended. Resume it in GitHub settings.")
                identifier(item)
                matches.append(item)
    if len(matches) != 1:
        raise Unavailable("Install the selected GitHub App on this organisation, then check again.")
    return matches[0]


def discover(selection: Selection) -> Discovery:
    """Return only verified identity fields and actionable missing prerequisites."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}", selection.org):
        return Discovery(False, {}, ("Enter a GitHub organisation name.",), ())
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", selection.repository) or selection.repository in {".", ".."}:
        return Discovery(False, {}, ("Enter the control repository name, without its owner or a URL.",), ())
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,33}", selection.app):
        return Discovery(False, {}, ("Enter the GitHub App slug from its GitHub page.",), ())
    identity: dict[str, Value] = {}
    urls = (f"https://github.com/organizations/{selection.org}/settings/installations",
            f"https://github.com/apps/{selection.app}/installations/new",
            f"https://github.com/{selection.org}/{selection.repository}")
    try:
        user = record(request("user"))
        login = user.get("login")
        if not isinstance(login, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}", login):
            raise Unavailable("GitHub did not identify the signed-in user.")
        membership = record(request(f"orgs/{selection.org}/memberships/{login}"))
        if membership.get("role") != "admin" or membership.get("state") != "active":
            raise Unavailable("The signed-in GitHub account must be an active owner of this organisation.")
        org = record(request(f"orgs/{selection.org}"))
        if not same(org.get("login"), selection.org) or org.get("type") != "Organization":
            raise Unavailable("GitHub returned a different organisation.")
        org_id = identifier(org)
        identity.update({"owner": login, "org": selection.org, "org_id": str(org_id)})
        repo = record(request(f"repos/{selection.org}/{selection.repository}"))
        owner = record(repo.get("owner"))
        if (not same(repo.get("name"), selection.repository) or owner.get("id") != org_id
                or not same(owner.get("login"), selection.org)):
            raise Unavailable("The repository belongs to a different organisation.")
        branch = repo.get("default_branch")
        if not isinstance(branch, str) or not branch:
            raise Unavailable("GitHub did not return the repository default branch.")
        identity["control_repo"] = {"name": selection.repository, "id": str(identifier(repo)),
                                    "default_branch": branch}
        app = record(request(f"apps/{selection.app}"))
        if not same(app.get("slug"), selection.app):
            raise Unavailable("GitHub returned a different App.")
        app_owner = record(app.get("owner"))
        if not (same(app_owner.get("login"), selection.org) or same(app_owner.get("login"), login)):
            raise Unavailable("The selected App must belong to your organisation or signed-in owner.")
        app_id = identifier(app)
        installed = installation(selection, (org_id, app_id))
        permissions = record(installed.get("permissions"))
        required = {"contents": "write", "issues": "write", "pull_requests": "write", "checks": "read", "actions": "read", "statuses": "read", "metadata": "read"}
        missing = [name for name, level in required.items() if permissions.get(name) not in (("read", "write") if level == "read" else ("write",))]
        if permissions.get("workflows") not in (None, "none"):
            raise Unavailable("The agent App must have no workflow-file access; use a separate events App for wake-up actions.")
        if missing:
            raise Unavailable("The agent App installation needs these exact repository permissions: " + ", ".join(f"{name}={required[name]}" for name in missing))
        installation_id = identifier(installed)
        bot_login = selection.app + "[bot]"
        bot = record(request("users/" + quote(bot_login, safe="")))
        if not same(bot.get("login"), bot_login) or bot.get("type") != "Bot":
            raise Unavailable("GitHub did not verify this App's bot account.")
        identity["agent_app"] = {"slug": selection.app, "app_id": app_id, "installation_id": installation_id,
                                 "bot_user_id": identifier(bot), "permissions": "default"}
        if selection.runner_app:
            runner = selection.runner_app
            if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,33}", runner):
                raise Unavailable("Enter a valid runner App slug.")
            runner_doc = app if runner == selection.app else record(request(f"apps/{runner}"))
            runner_owner = record(runner_doc.get("owner"))
            if not same(runner_doc.get("slug"), runner) or not (same(runner_owner.get("login"), selection.org)
                    or same(runner_owner.get("login"), login)):
                raise Unavailable("The runner App must belong to your organisation or signed-in owner.")
            runner_id = identifier(runner_doc)
            runner_install = installed if runner == selection.app else installation(
                Selection(selection.org, selection.repository, runner), (org_id, runner_id))
            runner_permissions = record(runner_install.get("permissions"))
            if runner_permissions.get("organization_self_hosted_runners") != "write":
                raise Unavailable("The runner App installation needs organisation self-hosted runners: write.")
            identity["runner_app"] = {"slug": runner, "app_id": runner_id, "installation_id": identifier(runner_install)}
        return Discovery(True, identity, (), urls)
    except Unavailable as error:
        return Discovery(False, identity, (str(error),), urls)


def register(commands: argparse._SubParsersAction) -> None:
    """Add the read-only discovery route to the business CLI."""
    parser = commands.add_parser("discover", help="Read your organisation, repository and App IDs from GitHub")
    parser.add_argument("--org", required=True)
    parser.add_argument("--control-repo", required=True)
    parser.add_argument("--app", required=True)
    parser.add_argument("--runner-app", default="", help="Verify this App for runner registration; use the agent App slug to reuse it explicitly")
    parser.add_argument("--json", action="store_true")
    parser.set_defaults(func=run)


def run(args: argparse.Namespace) -> int:
    """Print a nonsecret identity result for the CLI and native form."""
    result = discover(Selection(args.org, args.control_repo, args.app, args.runner_app))
    print(json.dumps(asdict(result)) if args.json else "\n".join(result.blockers or ("GitHub identity verified.",)))
    return 0 if result.ok else 1
