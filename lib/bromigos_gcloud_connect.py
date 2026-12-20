"""`bromigos connect gcloud`: a company's own Google Cloud identity for its agents, set up once.

A company's agents act on its Google Cloud project as a service account of that project,
reached from the lab with no stored key and no sign-in: the project's workload identity
provider trusts the lab cluster's own service-account tokens (its public keys uploaded with
the provider, so the lab needs no public address), for exactly one subject, the lab's
account broker. This command makes those pieces in the project, once, with the founder's
own gcloud sign-in on this computer, which is used for this one run and never again:

  * the APIs the exchange needs (IAM, IAM Credentials, Security Token Service);
  * the workload identity pool and its OIDC provider: the lab's issuer, its public keys
    (JWKS), `google.subject=assertion.sub`, and the condition that the subject is the
    broker's;
  * the service account, its read roles, one custom role for its operational acts, and
    the one roles/iam.workloadIdentityUser binding for the broker's principal;
  * the Pub/Sub topics it may publish to and the subscriptions it may pull, when listed;
  * the event bus's plumbing (`roles.events`, BROMI-1188): each source's topic and pull
    subscription, publish on the topic for its sender alone (Cloud Monitoring's
    notification agent, Gmail's push account, or Meet's events push account, with the
    Workspace Events API turned on for it), the service account subscribe on the
    subscription, and an alert topic's Pub/Sub notification channel. Made here, with the
    founder's sign-in; the service account gets no permission to make or grant them;
  * the company's alerts (`alerts`): each alert rule, and each counter of log lines a rule
    reads, that is kept as a file in one of the company's repositories and is not in the
    project yet. One that is there is never changed;
  * the project's essential contacts (`roles.contacts`): who Google writes to about
    billing, legal terms, suspensions and technical notices (the agents' mailbox, so
    those notices reach the company's agents and the money ones its founders).

What to make comes from the company's file in the lab's repository
(`helm/agent-broker/gcp/<company>.json`: `setup`, `roles`, `broker`). The issuer and the
public keys come from the lab (`kubectl get --raw`, read-only). Everything is read first and
printed as a plan; nothing changes until the founder says yes. Run again, it changes only
what differs: a role the file no longer lists is removed from the service account, and so is
acting as a runtime account `roles.run_as` no longer gives.

Afterwards it records the project number, the service account and the key ids in the
company's file, marks it connected, and opens the lab repository's pull request; once that
is merged, the broker's pod gets its token and the identity works. The file is read and
changed in a checkout of its own, made from the lab repository's newest default branch and
removed afterwards (`fresh_checkout`), so no checkout of the founder's is touched.

Two rules hold throughout. A read that failed is never "it isn't there": the run stops, or
leaves that part alone and says so. And nothing is written, in Google or in the repository,
without a yes to a plan that showed exactly what.

Standard library only; gcloud, kubectl, git and gh are run as programs.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import typing

EXCHANGE_APIS = ("iam.googleapis.com", "iamcredentials.googleapis.com", "sts.googleapis.com")
# The Google APIs each of the broker's reads and acts calls (the engine's
# broker/gcp.py), turned on in the same run so a founder never opens the
# console for them. Only for what the company's file turns on.
READ_APIS = {
    "billing_costs": ("bigquery.googleapis.com",),
    "run_errors": ("logging.googleapis.com",),
    "edge_reads": ("compute.googleapis.com", "certificatemanager.googleapis.com", "dns.googleapis.com"),
    "search_console": ("searchconsole.googleapis.com",),
    "traces": ("cloudtrace.googleapis.com",),
    "image_cves": ("containeranalysis.googleapis.com",),
    "scc_findings": ("securitycenter.googleapis.com",),
    "secret_ages": ("secretmanager.googleapis.com",),
    "gke_health": ("container.googleapis.com",),
}
ACT_APIS = {
    "rollback_revision": ("run.googleapis.com",), "shift_traffic": ("run.googleapis.com",), "scale_service": ("run.googleapis.com",),
    "restart_service": ("run.googleapis.com",), "run_job": ("run.googleapis.com",),
    "set_error_group_status": ("clouderrorreporting.googleapis.com",), "set_alert_policy_enabled": ("monitoring.googleapis.com",),
    "pause_scheduler_job": ("cloudscheduler.googleapis.com",), "resume_scheduler_job": ("cloudscheduler.googleapis.com",),
    "run_scheduler_job": ("cloudscheduler.googleapis.com",), "publish_event": ("pubsub.googleapis.com",),
}
# Turning one of these on while Compute Engine is off turns Compute Engine on,
# which makes the project's default compute account, often with Editor. So
# they are never turned on here: with Compute Engine off there is nothing for
# the read to see, and a founder who starts using it turns it on.
COMPUTE_BOUND = ("compute.googleapis.com", "container.googleapis.com")
# Who publishes to an event topic (roles.events `sender`), by the project's number.
# Essential Contacts' notification categories a file may name.
CONTACT_CATEGORIES = ("billing", "legal", "suspension", "technical", "technical-incidents", "security", "product-updates")
_CONTACT = re.compile(r"[a-z0-9][a-z0-9._+-]{0,63}@[a-z0-9-]{1,63}(\.[a-z0-9-]{1,63})+")
SENDERS = {"monitoring": "serviceAccount:service-{number}@gcp-sa-monitoring-notification.iam.gserviceaccount.com",
           "gmail": "serviceAccount:gmail-api-push@system.gserviceaccount.com",
           # Google Workspace Events' Meet notices (a call ended, its transcript or
           # smart notes written), for the organiser's subscription the lab's broker
           # keeps (agents docs/google.md, "Within minutes of a call").
           "meet": "serviceAccount:meet-api-event-push@system.gserviceaccount.com"}
# The APIs a sender's topic needs besides Pub/Sub: the Workspace Events API takes the
# broker's Meet subscription in this project (the topic must be in the project of the
# Google sign-in client that subscribes).
SENDER_APIS = {"meet": ("workspaceevents.googleapis.com",)}
CHANNEL_NAME = "Agents' event bus"
FILE_DIR = os.path.join("helm", "agent-broker", "gcp")
# The company's alerts (`alerts`): where its rules are kept, and what a file may hold. No
# rule names a channel: the lab's broker adds it. Counters are in a folder of their own
# beside the rules.
_REPO_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,99}")
_FOLDER = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,99}(/[A-Za-z0-9_-][A-Za-z0-9._-]{0,99}){0,7}")
COUNTERS = "metrics"
_COUNTER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,99}")
_ALERT_FILE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}\.json")
_RULE_PARTS = {"displayName", "documentation", "userLabels", "conditions", "combiner", "severity", "alertStrategy"}
_COUNTER_PARTS = {"name", "description", "filter", "metricDescriptor", "labelExtractors", "valueExtractor", "bucketOptions"}
MAX_ALERT_FILE = 64 * 1024
# Google refuses a rule whose counter it doesn't know yet, for up to ten minutes after the
# counter was made ("Cannot find metric(s) that match type = ...").
_NOT_KNOWN_YET = re.compile(r"cannot find (any )?metric", re.I)
KNOWN_WITHIN, KNOWN_EVERY = 15 * 60, 30
# An API that was just turned on can take a few minutes to answer.
READY_WITHIN, READY_EVERY = 5 * 60, 15
_ACCOUNT = re.compile(r"[A-Za-z0-9._%+-]{1,128}@[A-Za-z0-9.-]{1,253}")
_PROJECT = re.compile(r"[a-z][a-z0-9-]{4,28}[a-z0-9]")
_NAME = re.compile(r"[a-z][a-z0-9-]{2,30}[a-z0-9]")
_ROLE = re.compile(r"roles/[a-zA-Z0-9_.]{3,100}")
_ROLE_ID = re.compile(r"[a-zA-Z0-9_.]{3,64}")
_PERMISSION = re.compile(r"[a-z][a-zA-Z0-9]*\.[a-zA-Z0-9]+\.[a-zA-Z0-9]+")
_SUBJECT = re.compile(r"system:serviceaccount:[a-z0-9-]{1,63}:[a-z0-9-]{1,253}")
_ISSUER = re.compile(r"https://[A-Za-z0-9.-]{1,200}(:[0-9]{1,5})?(/[A-Za-z0-9._~/-]{0,200})?")
_TOPIC = re.compile(r"[A-Za-z][A-Za-z0-9._~+%-]{2,254}")
_EMAIL = re.compile(r"[a-z][a-z0-9-]{4,28}[a-z0-9]@[a-z][a-z0-9-]{4,28}[a-z0-9]\.iam\.gserviceaccount\.com")
_RUNTIME = re.compile(r"[a-z][a-z0-9-]{4,28}[a-z0-9]@[a-z][a-z0-9-]{4,28}[a-z0-9]\.iam\.gserviceaccount\.com|[0-9]{6,20}-compute@developer\.gserviceaccount\.com")
# All that a company's file may ask for: the roles and permissions the broker's own reads and
# acts use (agents docs/gcp.md). One more is a change here, reviewed, never a line in a file.
# None gives access to anything, reads a secret's value or a log, or creates or deletes
# anything. They are not harmless: some show error messages with people's details in them, a
# service's plain settings, or a scheduled call's headers and body, and AT_WORST says what the
# ones that change something could do.
READ_ROLES = frozenset(f"roles/{name}" for name in (
    "monitoring.viewer", "errorreporting.viewer", "run.viewer", "cloudbuild.builds.viewer", "cloudscheduler.viewer", "pubsub.viewer",
    "dns.reader", "certificatemanager.viewer", "containeranalysis.occurrences.viewer", "securitycenter.findingsViewer", "secretmanager.viewer",
    "container.clusterViewer"))
ACT_PERMISSIONS = frozenset(f"{resource}.{verb}" for resource, verbs in {
    "run.services": "get list update", "run.revisions": "get list", "run.jobs": "get list run", "run.executions": "get list",
    "run.operations": "get list", "run.locations": "list",
    "monitoring.alertPolicies": "get list update",
    "errorreporting.groups": "list", "errorreporting.groupMetadata": "get update",
    "pubsub.topics": "get list",
    "cloudscheduler.jobs": "get list pause enable run", "cloudscheduler.locations": "list",
    "cloudtrace.traces": "list",
    "compute.forwardingRules": "list", "compute.globalForwardingRules": "list", "compute.sslCertificates": "list",
}.items() for verb in verbs.split())
# Asked for by files from before 18 December 2026, and what took their place.
REPLACED = {"pubsub.topics.publish": "publishing is given on each topic of broker.acts.topics alone, so leave it out",
            "roles/cloudtrace.user": "the permission cloudtrace.traces.list in roles.act does what it was for",
            "roles/compute.viewer": "the compute permissions in roles.act do what it was for"}
AT_WORST = {
    "run.services.update": "run any code as each account of roles.run_as, so read and change whatever that account can, its secrets included; send a service's "
                           "traffic to an old version, stop it, or scale it up at a cost",
    "run.jobs.run": "start any Cloud Run job, as that job's own account, as often as it likes: a migration, a clean-up (it can't change what the job runs)",
    "cloudscheduler.jobs.run": "make any scheduled call now",
    "cloudscheduler.jobs.pause": "stop any scheduled call, such as a backup or a sweep",
    "monitoring.alertPolicies.update": "switch off or rewrite any alert, so that an outage or a break-in goes unseen, or send it to another channel",
}
# What a runtime account may not have: whoever can put code on a service of its could use it to
# give itself more. Roles are judged by what they hold, Google's own too, not by their names.
_TOO_MUCH = re.compile(r"\.setIamPolicy$|^iam\.serviceAccounts\.(actAs|getAccessToken|getOpenIdToken|signBlob|signJwt|implicitDelegation)$"
                       r"|^iam\.serviceAccountKeys\.create$|^iam\.roles\.(create|update)$|^iam\.workloadIdentityPool(s|Providers)\.(create|update)$"
                       r"|^cloudbuild\.builds\.create$|^deploymentmanager\.deployments\.(create|update)$"
                       r"|^compute\.(instances\.setMetadata|projects\.setCommonInstanceMetadata)$|^container\.pods\.exec$")
# Not refused, but said beside the account's name.
_WORTH_SAYING = ((re.compile(r"^secretmanager\.versions\.access$"), "it can read every secret of the project"),
                 (re.compile(r"^firebaseauth\.users\.(create|update|delete)$"), "it can change people's sign-ins"))
# How this command knows what it made itself; anything else of that name is someone's, and is
# never rewritten without a word. This guards against a mistake in a name, not against someone
# who may already write descriptions in the project.
ACCOUNT_MARK = "The company's agents, through the lab's account broker. No key: workload identity only."
POOL_MARK = "The lab's account broker, by its own service-account tokens"
ROLE_MARK = " Made by bromigos connect gcloud."
MAX_ROLE_WORDS = 300        # Google's longest description of a custom role


class Problem(Exception):
    """Something the founder must know; `code` is the command's exit status."""

    def __init__(self, words: str, code: int = 3):
        super().__init__(words)
        self.words = words
        self.code = code


def run_program(argv: list, stdin: str | None = None) -> tuple[int, str, str]:
    """(status, stdout, stderr) of a program. The default runner; tests pass their own. Never this
    terminal's input: a prompt the program shows would be captured, unseen, and wait for ever (the
    owner's run sat at `gcloud iam roles create`), so its input is empty unless `stdin` is given."""
    try:
        if stdin is None:
            done = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300, check=False)
        else:
            done = subprocess.run(argv, input=stdin, capture_output=True, text=True, timeout=300, check=False)
    except FileNotFoundError:
        return 127, "", f"{argv[0]} is not installed"
    except subprocess.TimeoutExpired:
        return 124, "", f"{argv[0]} took longer than five minutes"
    return done.returncode, done.stdout, done.stderr


def quiet(run):
    """The runner with `--quiet` on every gcloud call: gcloud asks nothing and takes each prompt's
    default (a custom role with permissions in testing asks "Do you want to continue (Y/n)?"); the
    plan has said what each step does and the founder said yes to all of it."""
    def runner(argv, stdin=None):
        if argv and argv[0] == "gcloud" and "--quiet" not in argv:
            argv = [*argv, "--quiet"]
        return run(argv, stdin) if stdin is not None else run(argv)
    return runner


def signed_in(run) -> tuple:
    """(account, runner) of this computer's gcloud: the account it uses now, and a runner that
    names it on every gcloud call, so switching gcloud's account half way changes nothing here.
    A setting that would have gcloud act as someone else all the same is refused."""
    # gcloud takes these over the account it is told to use, and doesn't list all of them.
    given = sorted(name for name in os.environ if name.startswith("CLOUDSDK_AUTH_") and os.environ[name])
    if given:
        raise Problem(f"{', '.join(given)} is set here, and gcloud would act as that instead of your account: unset it, then run this again", 3)
    status, out, err = run(["gcloud", "config", "list", "--format=json"])
    try:
        settings = json.loads(out or "{}") if status == 0 else None
        account = (settings.get("core") or {}).get("account") or ""
        other = sorted(set(settings.get("auth") or {}) & {"impersonate_service_account", "access_token_file", "credential_file_override", "login_config_file"})
        elsewhere = sorted(settings.get("api_endpoint_overrides") or {})
    except (ValueError, AttributeError) as error:
        raise Problem(f"gcloud's settings on this computer could not be read. gcloud said: {said(err) or 'nothing'}", 3) from error
    if other:
        raise Problem(f"this computer's gcloud is set to act as another identity than its account (auth/{', auth/'.join(other)}): unset that "
                      "(`gcloud config unset`, or its CLOUDSDK_AUTH_ variable), then run this again", 3)
    if elsewhere:
        raise Problem(f"this computer's gcloud sends calls for {', '.join(elsewhere)} to another address than Google's: unset api_endpoint_overrides, "
                      "then run this again", 3)
    if not account:
        raise Problem("this computer's gcloud is not signed in: `gcloud auth login` as an owner of the project, then run this again", 3)
    if not _ACCOUNT.fullmatch(account):
        raise Problem("gcloud's account on this computer is not an address", 3)

    def runner(argv, stdin=None):
        if argv and argv[0] == "gcloud":
            argv = [*argv, f"--account={account}"]
        return run(argv, stdin) if stdin is not None else run(argv)
    return account, runner


def load_file(lab_repo: str, company: str) -> tuple[str, dict]:
    """(path, document) of the company's file, checked."""
    path = os.path.join(lab_repo, FILE_DIR, f"{company}.json")
    try:
        with open(path, encoding="utf-8") as handle:
            doc = json.load(handle)
    except FileNotFoundError as error:
        raise Problem(f"there is no {os.path.join(FILE_DIR, company + '.json')} in the lab repository ({lab_repo}): that file says what "
                      f"{company}'s agents may do in its Google Cloud project. Is --company the company's short name?", 2) from error
    except ValueError as error:
        raise Problem(f"{path} is not JSON", 2) from error
    if not isinstance(doc, dict) or doc.get("company") != company:
        raise Problem(f"{path} is not {company}'s file", 2)
    setup, roles, broker = doc.get("setup"), doc.get("roles"), doc.get("broker")
    if not all(isinstance(x, dict) for x in (setup, roles, broker)):
        raise Problem(f"{path} needs its setup, roles and broker parts", 2)
    if broker.get("managed", "lab") != "lab":
        raise Problem(f"{company}'s identity is set up by the company's own Terraform (managed: external), not by this command", 2)
    checks = ((_NAME, setup.get("pool"), "setup.pool"), (_NAME, setup.get("provider"), "setup.provider"),
              (re.compile(r"[a-z][a-z0-9-]{4,28}[a-z0-9]"), setup.get("service_account"), "setup.service_account"),
              (_ISSUER, setup.get("issuer"), "setup.issuer"), (_SUBJECT, setup.get("subject"), "setup.subject"))
    for rx, value, where in checks:
        if not isinstance(value, str) or not rx.fullmatch(value):
            raise Problem(f"{path}: {where} is not of its shape", 2)
    read = roles.get("read") or []
    act = roles.get("act") or {}
    if not isinstance(read, list) or not all(isinstance(r, str) and _ROLE.fullmatch(r) for r in read):
        raise Problem(f"{path}: roles.read is a list of roles/…", 2)
    if act and (not isinstance(act, dict) or not _ROLE_ID.fullmatch(str(act.get("id") or ""))
                or not all(isinstance(p, str) and _PERMISSION.fullmatch(p) for p in act.get("permissions") or [])):
        raise Problem(f"{path}: roles.act is {{id, title, description, permissions}}", 2)
    for name in [n for n in read if n not in READ_ROLES] + [n for n in act.get("permissions") or [] if n not in ACT_PERMISSIONS]:
        if name in REPLACED:
            raise Problem(f"{path}: {name} is no longer given: {REPLACED[name]}", 2)
        raise Problem(f"{path}: {name} isn't one of the roles and permissions the agents' identity may have (docs/ghosts.md, \"The company's "
                      "Google Cloud identity\")", 2)
    for entry in roles.get("contacts") or []:
        cats = entry.get("categories") if isinstance(entry, dict) else None
        if (not isinstance(entry, dict) or set(entry) - {"email", "categories"} or not isinstance(entry.get("email"), str)
                or not _CONTACT.fullmatch(entry["email"]) or not isinstance(cats, list) or not cats
                or not all(c in CONTACT_CATEGORIES for c in cats)):
            raise Problem(f"{path}: roles.contacts is [{{email, categories: [{', '.join(CONTACT_CATEGORIES)}]}}]", 2)
    for key in ("run_as", "subscriptions", "events", "contacts"):
        if not isinstance(roles.get(key, []), list):
            raise Problem(f"{path}: roles.{key} is a list", 2)
    for entry in roles.get("events") or []:
        if (not isinstance(entry, dict) or set(entry) - {"topic", "subscription", "sender", "channel"} or entry.get("sender") not in SENDERS
                or not all(isinstance(entry.get(k), str) and _TOPIC.fullmatch(entry[k]) for k in ("topic", "subscription"))
                or not isinstance(entry.get("channel", False), bool) or (entry.get("channel") and entry["sender"] != "monitoring")):
            raise Problem(f"{path}: roles.events is [{{topic, subscription, sender: monitoring | gmail | meet, channel: true | false}}] "
                          "(a channel only for Cloud Monitoring's alerts)", 2)
    listed = doc.get("alerts", [])
    for entry in listed if isinstance(listed, list) else [None]:
        if (not isinstance(entry, dict) or set(entry) != {"repo", "path"} or not all(isinstance(v, str) for v in entry.values())
                or not _REPO_NAME.fullmatch(entry["repo"]) or not _FOLDER.fullmatch(entry["path"])):
            raise Problem(f"{path}: alerts is [{{repo, path}}], a repository's name and the folder in it that holds the alert rules", 2)
    return path, doc


def project_of(path: str, doc: dict, given: str = "") -> str:
    """The project: the company's file's, or the one given for a file that names none. One given
    beside the file's must be the same, and no other company's file may name it."""
    named = doc["broker"].get("project") or ""
    if given and named and given != named:
        raise Problem(f"{doc['company']}'s file is for the project {named}, not {given}", 2)
    project = named or given
    if not project:
        raise Problem(f"{doc['company']}'s file names no Google Cloud project (broker.project): give it with --project", 2)
    if not isinstance(project, str) or not _PROJECT.fullmatch(project):
        raise Problem(f"{doc['company']}'s file: broker.project is not a Google Cloud project's id", 2)
    folder = os.path.dirname(path)
    for other in sorted(os.listdir(folder)):
        if other.endswith(".json") and other != os.path.basename(path):
            try:
                with open(os.path.join(folder, other), encoding="utf-8") as handle:
                    theirs = json.load(handle)["broker"].get("project")
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
                raise Problem(f"{FILE_DIR}/{other!a} can't be read, so it isn't certain that {project} is {doc['company']}'s alone", 2) from error
            if theirs == project:
                raise Problem(f"{FILE_DIR}/{other!a} names the project {project} too: one project is one company's", 2)
    return project


def repository(name: str, say=print) -> str:
    """The folder of one of the company's repositories: bromigos's own copy, brought up to date
    (bromigos_homelab.managedrepos), or the folder $BROMIGOS_<NAME>_REPO names, as it is."""
    env = f"BROMIGOS_{name.upper().replace('-', '_')}_REPO"
    given = os.environ.get(env, "")
    if given and os.path.isdir(os.path.expanduser(given)):
        return os.path.expanduser(given)
    try:
        from bromigos_homelab import managedrepos
    except ImportError:
        # In a checkout the lab's code is beside this folder; installed, it comes with bromigos-lab.
        checkout = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "homelab", "lib")
        if os.path.isdir(checkout) and checkout not in sys.path:
            sys.path.append(checkout)
        try:
            from bromigos_homelab import managedrepos
        except ImportError as error:
            raise Problem(f"fetching the {name} repository needs the bromigos-lab package: install it, or set ${env} to a checkout of it", 2) from error
    try:
        return managedrepos.get(name, env=env, say=say)
    except managedrepos.RepoError as error:
        raise Problem(str(error), 4) from error


def _address(run, repo: str) -> str:
    """Where a checkout's origin is, as its own settings write it."""
    for argv in (["config", "--get", "remote.origin.url"], ["remote", "get-url", "origin"]):
        status, out, _err = run(["git", "-C", repo, *argv])
        if status == 0 and out.strip():
            return out.strip()
    return ""


@contextlib.contextmanager
def fresh_checkout(run, name: str, source: str, may_be_old: bool, say=print):
    """A checkout of a repository's newest default branch, in a folder of its own that is removed
    afterwards. `source` (bromigos's copy, or a checkout it was told to use) only says where the
    repository is and saves fetching what it has; whatever it has checked out never matters.
    `may_be_old`: a run that changes nothing may read what `source` last fetched when GitHub
    can't be reached, and says so; one that may change something stops."""
    source = os.path.abspath(source)
    address = _address(run, source)
    if not address:
        raise Problem(f"{source} is not a git checkout with an origin", 2)
    with tempfile.TemporaryDirectory(prefix="bromigos-fresh-") as tmp:
        repo = os.path.join(tmp, name)

        def git(*args, must=True):
            status, out, err = run(["git", "-C", repo, *args])
            if status != 0 and must:
                raise Problem(f"couldn't read the {name} repository, so nothing was changed. git said: {said(err) or 'nothing'}", 4)
            return status, out, err
        status, _out, err = run(["git", "init", "--quiet", repo])
        if status != 0:
            raise Problem(f"couldn't make a checkout of the {name} repository. git said: {said(err) or 'nothing'}", 4)
        git("remote", "add", "origin", address)
        git("fetch", "--quiet", "--no-tags", source, "+refs/remotes/origin/*:refs/source/*")
        status, out, err = git("ls-remote", "--symref", "origin", "HEAD", must=False)
        found = re.search(r"^ref: refs/heads/(\S+)\tHEAD$", out, re.M) if status == 0 else None
        if found:
            branch = found.group(1)
            git("fetch", "--quiet", "--no-tags", "origin", f"+refs/heads/{branch}:refs/remotes/origin/{branch}")
        elif not may_be_old:
            raise Problem(f"couldn't reach the {name} repository, so nothing was changed. git said: {said(err) or 'nothing'}", 4)
        else:
            status, out, _err = run(["git", "-C", source, "symbolic-ref", "--short", "refs/remotes/origin/HEAD"])
            branch = out.strip().removeprefix("origin/")
            if status != 0 or not branch:
                raise Problem(f"couldn't reach the {name} repository, and {source} doesn't say which branch is its default", 4)
            say(f"The {name} repository couldn't be reached: reading what this computer last fetched of it, which may be old.")
            git("update-ref", f"refs/remotes/origin/{branch}", f"refs/source/{branch}")
        git("checkout", "--quiet", "-B", branch, f"refs/remotes/origin/{branch}")
        yield repo


class Unfit(Exception):
    """An alert's file this command won't use. The alerts are set aside, and the rest goes on."""


def _has_key(value, pattern) -> bool:
    if isinstance(value, dict):
        return any(pattern.search(str(k)) or _has_key(v, pattern) for k, v in value.items())
    return isinstance(value, list) and any(_has_key(v, pattern) for v in value)


def _alert_files(repo: str, folder: str, name: str, parts: set) -> list:
    """[(where, body)] of a folder's alert files. `where` is safe to print: the folder's name is
    checked with the company's file, and a file whose name isn't plain is refused unprinted."""
    root = os.path.join(repo, *folder.split("/"))
    if os.path.realpath(root) != os.path.join(os.path.realpath(repo), *folder.split("/")):
        raise Unfit(f"{name} {folder} is a link, or in one")
    out = []
    for entry in sorted(os.listdir(root)) if os.path.isdir(root) else []:
        path = os.path.join(root, entry)
        if not entry.endswith(".json"):
            continue
        if not _ALERT_FILE.fullmatch(entry):
            raise Unfit(f"a file in {name} {folder} has a name that isn't plain (letters, digits, dots, - and _): {entry!a:.120}")
        where = f"{name} {folder}/{entry}"
        if os.path.islink(path) or not os.path.isfile(path) or os.path.getsize(path) > MAX_ALERT_FILE:
            raise Unfit(f"{where} is not a file of its own of at most {MAX_ALERT_FILE // 1024} KB")
        try:
            with open(path, encoding="utf-8") as handle:
                body = json.load(handle)
        except (OSError, ValueError) as error:
            raise Unfit(f"{where} is not JSON") from error
        if not isinstance(body, dict) or set(body) - parts:
            extra = ", ".join(f"{k!a:.60}" for k in sorted(set(body) - parts)) if isinstance(body, dict) else "not an object"
            raise Unfit(f"{where} has more than {', '.join(sorted(parts))}: {extra}")
        if _has_key(body, re.compile("notification_?channel", re.I)):
            raise Unfit(f"{where} names a notification channel: the lab's broker adds that")
        out.append((where, body))
    return out


def alerts(doc: dict, folder_of) -> tuple[list, list, str]:
    """(counters, rules, why none) of the company's alerts, each {name, where, body}, from the
    folders its file names; `folder_of` gives a repository's fresh checkout. A folder that isn't
    there has none. One file that isn't fit sets every alert aside, because a rule without its
    counter can't work: then both lists are empty and the reason is said."""
    counters, rules = [], []
    try:
        for entry in doc.get("alerts") or []:
            repo = folder_of(entry["repo"])
            for where, body in _alert_files(repo, f"{entry['path']}/{COUNTERS}", entry["repo"], _COUNTER_PARTS):
                if not isinstance(body.get("name"), str) or not _COUNTER.fullmatch(body["name"]) or not isinstance(body.get("filter"), str):
                    raise Unfit(f"{where}: a counter has a name (letters, digits, - and _) and a filter")
                counters.append({"name": body["name"], "where": where, "body": body})
            for where, body in _alert_files(repo, entry["path"], entry["repo"], _RULE_PARTS):
                name, conditions = body.get("displayName"), body.get("conditions")
                if not isinstance(name, str) or not 1 <= len(name) <= 200 or not name.isprintable() or not isinstance(conditions, list) or not conditions:
                    raise Unfit(f"{where}: an alert has a displayName on one line and a list of conditions")
                rules.append({"name": name, "where": where, "body": body})
        for kind, found in (("counters", counters), ("alerts", rules)):
            names = [f["name"] for f in found]
            twice = sorted({n for n in names if names.count(n) > 1})
            if twice:
                raise Unfit(f"two {kind} have the same name: {', '.join(twice)}")
    except Unfit as error:
        return [], [], str(error)
    return counters, rules, ""


def _same(want, have) -> bool:
    """Whether what a file says is what Google has. Google leaves out what is zero or empty,
    and adds names, times and settings of its own, which don't count."""
    if isinstance(want, dict):
        return isinstance(have or {}, dict) and all(_same(v, (have or {}).get(k)) for k, v in want.items())
    if isinstance(want, list):
        return isinstance(have or [], list) and len(want) == len(have or []) and all(_same(w, h) for w, h in zip(want, have or []))
    return want == have if want else not have


KEY_PARTS = ("kty", "alg", "use", "kid", "n", "e", "crv", "x", "y")     # a public key's


def lab_keys(run, jwks_file: str = "", issuer: str = "") -> tuple[str, dict]:
    """(issuer, JWKS) of the lab cluster's service-account tokens: from the cluster with
    kubectl (read-only), or from a file of its public keys."""
    if jwks_file:
        try:
            with open(jwks_file, encoding="utf-8") as handle:
                jwks = json.load(handle)
        except (OSError, ValueError) as error:
            raise Problem(f"{jwks_file} is not a JWKS file", 2) from error
    else:
        status, out, err = run(["kubectl", "get", "--raw", "/.well-known/openid-configuration"])
        if status != 0:
            raise Problem("kubectl could not read the lab cluster's issuer (is this computer's kubeconfig the lab's?); "
                          f"or give --jwks with the cluster's public keys. kubectl said: {said(err) or 'nothing'}", 4)
        try:
            issuer = json.loads(out).get("issuer") or ""
        except ValueError as error:
            raise Problem("the cluster's OpenID configuration is not JSON", 4) from error
        status, out, err = run(["kubectl", "get", "--raw", "/openid/v1/jwks"])
        if status != 0:
            raise Problem(f"kubectl could not read the lab cluster's public keys. kubectl said: {said(err) or 'nothing'}", 4)
        try:
            jwks = json.loads(out)
        except ValueError as error:
            raise Problem("the cluster's JWKS is not JSON", 4) from error
    keys = jwks.get("keys") if isinstance(jwks, dict) else None
    if not isinstance(keys, list) or not keys or not all(isinstance(k, dict) and isinstance(k.get("kid"), str) for k in keys):
        raise Problem("the cluster's JWKS has no keys", 4)
    if any("d" in k or "p" in k or "q" in k for k in keys):
        raise Problem("that JWKS holds a private key: only the cluster's public keys go to Google", 2)
    return issuer, {"keys": [{k: v for k, v in key.items() if k in KEY_PARTS} for key in keys]}


# What a program last said when it failed (the last lines of its stderr, tokens cut out): every
# refusal here quotes it, so a founder and whoever helps them see gcloud's own reason.
_LAST_ERROR = {"text": "", "denied_project": False, "missing": False, "api_off": False}
# A list that some place didn't answer: gcloud warns, and still ends well.
_HALF_RE = re.compile(r"did not respond|may be incomplete|unreachable", re.I)
# Google's own words for a thing that isn't there, and for an API the project doesn't have on.
_MISSING_RE = re.compile(r"\bNOT_FOUND\b")
_API_OFF_RE = re.compile(r"SERVICE_DISABLED|has not been used in project|is not enabled on project|API \[[^\]]+\] not enabled|it is disabled", re.I)
_SECRET_RE = re.compile(r"ya29\.[A-Za-z0-9._-]+|1//[A-Za-z0-9._-]+|eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_.-]+|sk-[A-Za-z0-9_-]{20,}"
                        r"|(?i:bearer)\s+\S+|(?i:(?:access|refresh|id)_token|client_secret|password|token)[\"']?\s*[:=]\s*[\"']?[^\s\"',]+"
                        r"|[A-Za-z0-9+/_-]{40,}")
_REAUTH_RE = re.compile(r"reauth|credential|invalid_grant|token has been expired|login|not currently have an active account", re.I)


def said(err: str, lines: int = 3) -> str:
    """The last `lines` lines a program wrote to stderr, one line each, joined, with anything
    token-shaped cut out (an access or refresh token, a JWT, a bearer header, a long key)."""
    every = [line.strip() for line in (err or "").splitlines() if line.strip()]
    errors = [i for i, line in enumerate(every) if line.startswith("ERROR")]
    kept = every[errors[-1]:errors[-1] + lines] if errors else every[-lines:]
    words = " / ".join(_SECRET_RE.sub("<hidden>", line)[:300] for line in kept)[:900]
    return "".join(c if c.isprintable() else " " for c in words)


def last_error() -> str:
    return _LAST_ERROR["text"]


def _json(run, argv: list):
    status, out, err = run(argv)
    if status != 0:
        _LAST_ERROR["text"] = said(err)
        # gcloud billed the call to another project (its default): the reason word, from the whole of what it said.
        _LAST_ERROR.update(denied_project="USER_PROJECT_DENIED" in (err or ""), api_off=bool(_API_OFF_RE.search(err or "")),
                           missing=bool(_MISSING_RE.search(err or "")) and "PERMISSION_DENIED" not in (err or ""))
        return None
    if _HALF_RE.search(err or "") or not out.strip():
        # Nothing there is `[]` or `{}`; a blank or a half answer is none.
        _LAST_ERROR.update(text=said(err) or "nothing: its answer was blank", denied_project=False, api_off=False, missing=False)
        return None
    try:
        found = json.loads(out)
    except ValueError:
        _LAST_ERROR.update(text="its answer is not JSON", denied_project=False, api_off=False, missing=False)
        return None
    # An answer: what an earlier call said no longer holds. `null` is no answer, never "not there".
    _LAST_ERROR.update(text="" if found is not None else "its answer was null", denied_project=False, api_off=False, missing=False)
    return found


# An AuditLogConfig's `logType`, the LogType enum of Google's Policy reference.
LOG_TYPES = frozenset({"LOG_TYPE_UNSPECIFIED", "ADMIN_READ", "DATA_WRITE", "DATA_READ"})


def _strings(found) -> bool:
    return isinstance(found, list) and all(isinstance(item, str) for item in found)


def _audit_config(found) -> bool:
    """An AuditConfig: `service` a string and `auditLogConfigs` a list, both there; each log config an
    object whose `logType` is one of LOG_TYPES and whose `exemptedMembers`, when there, are strings."""
    return (isinstance(found, dict) and isinstance(found.get("service"), str) and found["service"]
            and isinstance(found.get("auditLogConfigs"), list)
            and all(isinstance(c, dict) and isinstance(c.get("logType"), str) and c["logType"] in LOG_TYPES
                    and _strings(c.get("exemptedMembers", []))
                    for c in found["auditLogConfigs"]))


# A binding's `condition`, an Expr (https://cloud.google.com/iam/docs/reference/rest/Shared.Types/Expr).
EXPR_FIELDS = frozenset({"expression", "title", "description", "location"})


def _condition(found) -> bool:
    """A binding's condition, when there: an Expr object with only Expr's fields, each a string, not
    all of them blank, and its `expression` (what decides when the role holds), when there, not blank.
    `{}`, `{"title": ""}` or a field that is not a string says nothing of when the role holds, and an
    empty one would read as no condition at all (bromigOS#666). An expression is not required here
    yet: the command's own stand-in gives `{"title": ...}` alone."""
    return (isinstance(found, dict) and not set(found) - EXPR_FIELDS and all(isinstance(v, str) for v in found.values())
            and any(found.values()) and found.get("expression", "x") != "")


def is_policy(found) -> bool:
    """Whether an answer is a whole IAM policy, as Google's Policy reference gives it
    (https://cloud.google.com/iam/docs/reference/rest/v1/Policy): an object with only the Policy's
    fields, `version` (the integer 0, 1 or 3; never a float such as 1.0, nor a boolean), `bindings`,
    `auditConfigs` and `etag` (a string), and at least one of them (Google gives `{"etag": "ACAB"}`
    for a policy with no bindings); its `bindings`, when there, a list of objects, each with a `role`
    string and its `members`, a list of strings, and its `condition`, when there, an Expr (`_condition`); its
    `auditConfigs`, when there, a list of AuditConfig objects (`_audit_config`). Anything else,
    `{"bindings": false}`, `{}`, `{"auditConfigs": [{}]}`, a binding without its members or an error
    body such as `{"error": {"code": 403}}` too, is not a policy and is never read as one that gives
    nothing (bromigOS#666)."""
    if not isinstance(found, dict) or not found or set(found) - {"version", "bindings", "auditConfigs", "etag"}:
        return False
    version = found.get("version", 0)
    if type(version) is not int or version not in (0, 1, 3) or not isinstance(found.get("etag", ""), str):
        return False
    audits = found.get("auditConfigs", [])
    if not isinstance(audits, list) or not all(_audit_config(a) for a in audits):
        return False
    bindings = found.get("bindings", [])
    return isinstance(bindings, list) and all(
        isinstance(b, dict) and isinstance(b.get("role"), str) and b["role"]
        and _strings(b.get("members")) and ("condition" not in b or _condition(b["condition"])) for b in bindings)


class Step(typing.NamedTuple):
    """One change of the plan: what it is in words, the call, and what exactly it makes."""
    words: str
    argv: list
    details: tuple = ()
    counters: frozenset = frozenset()     # those it makes or reads


class Plan:
    """What is there and what to change, read with the founder's gcloud."""

    def __init__(self, run, doc: dict, project: str, issuer: str, jwks: dict, say=None, counters=(), rules=(), patience: int = 0, account: str = "", adopt=()):
        self.run, self.doc, self.project, self.issuer, self.jwks = run, doc, project, issuer, jwks
        self.counters, self.rules = list(counters), list(rules)
        self.account = account
        self.adopt = set(adopt)     # what the person said to take over, by name
        self.planned: set = set()   # what an event's plan makes already, for one that shares its topic
        self.holds: dict = {}       # what each role holds, once asked
        self.above: list | None = None      # bindings on the folders and the organisation; None: not read
        self.policies: dict = {}    # who may act as each service account of the project
        self.countable: set = set()     # the counters that are there, or are made in this run
        self.off: list = []         # the APIs this plan turns on
        self.unknown: list = []     # what Google couldn't say because one of them is off
        self.patience = patience    # seconds to wait for an API that was just turned on
        self.files = {"jwks": jwks}     # what a step reads from a file: `{jwks}` in its call is that file's path
        self.say = say or (lambda words: None)
        setup = doc["setup"]
        self.pool, self.provider, self.subject = setup["pool"], setup["provider"], setup["subject"]
        self.email = f"{setup['service_account']}@{project}.iam.gserviceaccount.com"
        self.number = ""
        self.steps: list = []      # Step, or (words, argv)
        self.alert_steps: list = []     # the counters and alerts, made last and each on its own
        self.aside: list = []      # why some of the company's alerts are not made
        self.notes: list = []      # what it will not do, said once
        self.kids = sorted(k["kid"] for k in jwks["keys"])

    def _read(self, words: str, argv: list):
        """One read of the plan, said first ("reading: ..."): some take a minute (the testable
        permissions), and a plan that prints nothing looks hung. Like apply's "working:"."""
        self.say(f"  reading: {words}")
        return _json(self.run, argv)

    def _find(self, words: str, argv: list):
        """One read of something that may not be there: None only when Google says it isn't. While
        an API is off that this run turns on, Google can't say: it is taken as not there for the
        plan, and `unknown` keeps it, to be read again once the API is on. Any other failure stops
        the run: what could not be read is never taken as missing."""
        found = self._read(words, argv)
        while found is None and _LAST_ERROR["api_off"] and self.patience > 0:
            self.say(f"  waiting: an API that was just turned on isn't ready yet ({words})")
            time.sleep(READY_EVERY)
            self.patience -= READY_EVERY
            found = _json(self.run, argv)
        if found is None and _LAST_ERROR["api_off"] and self.off:
            self.unknown.append(words)
        elif found is None and not _LAST_ERROR["missing"]:
            raise Problem(f"gcloud could not read {words}, so nothing more was changed. gcloud said: {last_error() or 'nothing'}", 3)
        return found

    def _policy(self, words: str, argv: list) -> dict:
        """Who holds what on one thing the project has (it was listed): a policy, whole. A blank
        answer, one that is not a policy, or any error, NOT_FOUND too, stops the run: an
        unread policy is never taken as one that gives nothing (bromigOS#666)."""
        found = self._read(words, argv)
        if not is_policy(found):
            why = last_error() or "nothing" if found is None else "its answer is not a policy"
            raise Problem(f"gcloud could not read {words}, so nothing more was changed. gcloud said: {why}", 3)
        return found

    def _list(self, words: str, argv: list) -> list:
        """A list of the project's things, whole: what isn't in it isn't there. This, and no
        answer to a question about one thing, decides what is made ("denied, or it may not exist"
        says neither)."""
        found = self._find(words, argv)
        if found is not None and not isinstance(found, list):
            # None of them is `[]`; a blank answer is no answer.
            raise Problem(f"gcloud's answer about {words} is not a list, so nothing more was changed", 3)
        return [item for item in found or [] if isinstance(item, dict)]

    def _named(self, items: list, rest: str) -> dict | None:
        """The one of a list with this full name under the project; a deleted one whose name Google
        still keeps stops the run."""
        names = {f"projects/{self.project}/{rest}", f"projects/{self.number}/{rest}"}
        found = next((i for i in items if i.get("name") in names), None)
        if found and found.get("state") == "DELETED":
            raise Problem(f"{found['name']} was deleted, and Google keeps its name for about 30 days: undelete it, or give it another name in the company's file", 3)
        return found

    def _take(self, kind: str, name: str, marked: bool, now: tuple, argv: list) -> None:
        """Something of this name is there already. This command's own is used; another is
        refused, unless the person said to take it over, and then the plan says what it is."""
        if marked:
            return
        if name not in self.adopt:
            raise Problem(f"{self.project} has a {kind} {name} already, and this command didn't make it, so nothing was changed. It may be someone's: "
                          f"give it another name in the company's file. If it is meant to be the agents', run this again with --adopt {name}", 3)
        self.steps.append(Step(f"take over the {kind} {name}, which this command didn't make", argv, now))

    @property
    def principal(self) -> str:
        return (f"principal://iam.googleapis.com/projects/{self.number}/locations/global/workloadIdentityPools/{self.pool}"
                f"/subject/{self.subject}")

    @property
    def condition(self) -> str:
        return f"assertion.sub == '{self.subject}'"

    def g(self, *args) -> list:
        return ["gcloud", *args, f"--project={self.project}", f"--billing-project={self.project}"]

    def _own(self, account: str) -> bool:
        """Whether a service account is the project's own."""
        return bool(_RUNTIME.fullmatch(account)) and account.split("@", 1)[1] in (f"{self.project}.iam.gserviceaccount.com",
                                                                                   "developer.gserviceaccount.com") and (
            not account.endswith("@developer.gserviceaccount.com") or account.startswith(f"{self.number}-"))

    def runtime_accounts(self, listed: list) -> list:
        """The runtime accounts `roles.run_as` names: addresses as given; `auto`, every
        account the project's Cloud Run services and jobs run as now, except the
        default compute account; `default-compute`, that account, named on purpose
        (it often holds Editor: acting as it is acting as Editor)."""
        default = f"{self.number}-compute@developer.gserviceaccount.com"
        out = []
        self.runtimes_known = True     # False when `auto` could not read the services or jobs
        for item in listed:
            if item == "default-compute":
                out.append(default)
            elif item == "auto":
                found = []
                for job in (False, True):
                    items = self._read(f"the project's Cloud Run {'jobs' if job else 'services'} (their runtime accounts)",
                                       self.g("run", "jobs" if job else "services", "list", "--format=json"))
                    if items is None:
                        self.runtimes_known = False
                    found += [_runtime_of(i, job) or default for i in items or [] if isinstance(i, dict)]
                for account in sorted(set(found)):
                    if account == default:
                        self.notes.append(f"Some of the project's Cloud Run services or jobs run as the default compute account ({default}). "
                                          "It is not given by `auto`: acting as it is often acting as Editor. Name `default-compute` in roles.run_as "
                                          "to give it on purpose, or give those services a runtime account of their own.")
                    elif not self._own(account):
                        self.notes.append(f"A Cloud Run service or job runs as {account!a:.120}, which isn't an account of {self.project}: it is not given.")
                    else:
                        out.append(account)
            elif isinstance(item, str) and _RUNTIME.fullmatch(item):
                if not self._own(item):
                    raise Problem(f"roles.run_as: {item} is not a service account of {self.project}", 2)
                out.append(item)
            else:
                raise Problem(f"roles.run_as: {str(item)[:80]} is not a service account's address, auto or default-compute", 2)
        return list(dict.fromkeys(out))

    def read(self) -> "Plan":
        run, p = self.run, self.project
        found = self._read(f"the project {p}", ["gcloud", "projects", "describe", p, "--format=json", f"--billing-project={p}"])
        if not found or not str(found.get("projectNumber") or "").isdigit():
            error = last_error() if found is None else "its answer has no project number"
            hint = ("gcloud billed the call to a project this account may not use. Before this version gcloud used its own default "
                    f"project for that (`gcloud config get-value project`), which can be another company's; now every call names {p}. If "
                    f"this still appears, the account needs to be an owner of {p}."
                    if _LAST_ERROR["denied_project"] and found is None else
                    "Its stored sign-in needs a fresh one: run `gcloud auth login --force` (and `gcloud auth application-default login` "
                    "if it names application-default credentials), then this again." if _REAUTH_RE.search(error) else
                    "Is it the right id, and is that account one of its owners? `gcloud auth login --force` signs in again.")
            raise Problem(f"gcloud could not read the project {p}, signed in as {self.account}. gcloud said: {error or 'nothing'}. {hint}", 3)
        self.number = str(found["projectNumber"])
        enabled = self._read("its APIs", self.g("services", "list", "--enabled", "--format=json"))
        if not isinstance(enabled, list):
            raise Problem(f"gcloud could not read which Google APIs {p} has on, so nothing was changed. gcloud said: {last_error() or 'nothing'}", 3)
        have = {str((s.get("config") or {}).get("name") or s.get("name", "").rsplit("/", 1)[-1]) for s in enabled if isinstance(s, dict)}
        broker = self.doc["broker"]
        uses = {}
        for read in broker.get("reads") or []:
            for api in READ_APIS.get(read, ()):
                uses.setdefault(api, []).append(read)
        for verb in ((broker.get("acts") or {}).get("verbs") or []) if (broker.get("acts") or {}).get("switch") == "on" else []:
            for api in ACT_APIS.get(verb, ()):
                uses.setdefault(api, []).append(verb)
        # The event bus's plumbing and the essential contacts need their APIs too (BROMI-1188).
        roles = self.doc["roles"]
        if roles.get("events") or roles.get("subscriptions") or (broker.get("acts") or {}).get("topics"):
            uses.setdefault("pubsub.googleapis.com", []).append("the event bus" if roles.get("events") else "its topics and subscriptions")
        if roles.get("events"):
            if any(e.get("channel") for e in roles["events"]):
                uses.setdefault("monitoring.googleapis.com", []).append("the alerts' channel")
            for entry in roles["events"]:
                for api in SENDER_APIS.get(entry.get("sender"), ()):
                    uses.setdefault(api, []).append(f"{entry['sender']}'s events")
        if self.counters:
            uses.setdefault("logging.googleapis.com", []).append("the alerts' counters")
        if self.rules:
            uses.setdefault("monitoring.googleapis.com", []).append("the alerts")
        if roles.get("contacts"):
            uses.setdefault("essentialcontacts.googleapis.com", []).append("essential contacts")
        missing = [a for a in EXCHANGE_APIS if a not in have]
        held = []
        for api in sorted(uses):
            if api in have or api in missing:
                continue
            if api in COMPUTE_BOUND and "compute.googleapis.com" not in have:
                held.append(api)
                continue
            missing.append(api)
        self.off = list(missing)
        # Off and not turned on here: the file names nothing of it, so there is nothing to look at.
        self.no_pubsub = "pubsub.googleapis.com" not in have and "pubsub.googleapis.com" not in missing
        if missing:
            why = ["the token exchange"] if any(a in EXCHANGE_APIS for a in missing) else []
            for api in missing:
                if api in uses:
                    why.append(f"{api.split('.')[0]} for {', '.join(sorted(set(uses[api])))}")
            self.steps.append((f"turn on {len(missing)} Google API(s): {', '.join(missing)} ({'; '.join(why)})",
                               self.g("services", "enable", *missing)))
        if held:
            self.notes.append(f"Not turned on: {', '.join(held)} (for {', '.join(sorted({u for a in held for u in uses[a]}))}). Compute Engine is off "
                              "in this project, and turning these on would turn it on and make the default compute account, often with Editor. "
                              "With it off there is nothing for those reads to see; they answer that the API is off.")
        pool = self._named(self._list("the project's workload identity pools", self.g("iam", "workload-identity-pools", "list", "--location=global",
                                                                                      "--show-deleted", "--format=json")),
                           f"locations/global/workloadIdentityPools/{self.pool}")
        about = ["--display-name=Lab agents", f"--description={POOL_MARK}"]
        provider = None
        if pool is None:
            self.steps.append((f"make the workload identity pool {self.pool}",
                               self.g("iam", "workload-identity-pools", "create", self.pool, "--location=global", *about)))
        else:
            self._take("workload identity pool", self.pool, pool.get("description") == POOL_MARK, (f"described as {json.dumps(pool.get('description') or '')}",),
                       self.g("iam", "workload-identity-pools", "update", self.pool, "--location=global", *about))
            providers = self._list(f"the providers of {self.pool}", self.g(
                "iam", "workload-identity-pools", "providers", "list", "--location=global", f"--workload-identity-pool={self.pool}", "--show-deleted",
                "--format=json"))
            provider = self._named(providers, f"locations/global/workloadIdentityPools/{self.pool}/providers/{self.provider}")
            # The broker's right is for a subject of the whole pool, whichever provider vouches for it.
            others = sorted(str(x.get("name")).rsplit("/", 1)[-1] for x in providers if x is not provider and x.get("state") != "DELETED")
            if others:
                raise Problem(f"the workload identity pool {self.pool} has other providers ({', '.join(others)}): whoever they vouch for could act as the agents' "
                              "identity. Give this one a pool of its own in the company's file, or take them away", 3)
        common = ["--location=global", f"--workload-identity-pool={self.pool}", f"--issuer-uri={self.issuer}",
                  "--attribute-mapping=google.subject=assertion.sub", f"--attribute-condition={self.condition}", "--jwk-json-path={jwks}"]
        if provider is None:
            self.steps.append((f"make the OIDC provider {self.provider}: issuer {self.issuer}, the lab's public keys {', '.join(self.kids)}, "
                               f"only the subject {self.subject}", self.g("iam", "workload-identity-pools", "providers", "create-oidc", self.provider, *common)))
        else:
            oidc = provider.get("oidc") or {}
            try:
                there = {str(k.get("kid")): {x: y for x, y in k.items() if x in KEY_PARTS} for k in json.loads(oidc.get("jwksJson") or "{}").get("keys", [])}
            except (ValueError, AttributeError):
                there = {}
            uploaded = sorted(there)
            differs = [w for w, bad in (("issuer", oidc.get("issuerUri") != self.issuer), ("keys", there != {k["kid"]: k for k in self.jwks["keys"]}),
                                        ("condition", provider.get("attributeCondition") != self.condition),
                                        ("mapping", (provider.get("attributeMapping") or {}) != {"google.subject": "assertion.sub"}),
                                        ("it is switched off: switch it on", provider.get("disabled") is True)) if bad]
            if differs:
                self.steps.append((f"bring the provider {self.provider} up to date ({', '.join(differs)}"
                                   + (f": keys {', '.join(uploaded) or 'none'} to {', '.join(self.kids)}" if "keys" in differs else "")
                                   + (" (other keys under the same ids)" if "keys" in differs and uploaded == self.kids else "") + ")",
                                   self.g("iam", "workload-identity-pools", "providers", "update-oidc", self.provider, *common,
                                          *(["--no-disabled"] if provider.get("disabled") is True else []))))
        policy = self._find("the project's role bindings", ["gcloud", "projects", "get-iam-policy", p, "--format=json", f"--billing-project={p}"])
        if not is_policy(policy):
            raise Problem(f"gcloud could not read the project's role bindings, so nothing more was changed. gcloud said: {last_error() or 'nothing'}", 3)
        self.bindings = [b for b in policy.get("bindings") or [] if isinstance(b, dict)]
        # What the folders and the organisation above give holds here too. Often a project's owner may not read it.
        above = self._read("the roles given above the project (folders, organisation)",
                           ["gcloud", "projects", "get-ancestors-iam-policy", p, "--format=json", f"--billing-project={p}"])
        self.above = [b for a in above if isinstance(a, dict) and a.get("type") != "project" for b in (a.get("policy") or {}).get("bindings") or []
                      if isinstance(b, dict)] if isinstance(above, list) else None
        accounts = {str(a["email"]): a for a in self._list("the project's service accounts", self.g("iam", "service-accounts", "list", "--format=json"))
                    if a.get("email")}
        for email in sorted(accounts):
            self.policies[email] = self._policy(f"who may act as {email}", self.g("iam", "service-accounts", "get-iam-policy", email, "--format=json"))
        mine = accounts.get(self.email)
        about = ["--display-name=Lab agents", f"--description={ACCOUNT_MARK}"]
        if mine is None:
            self.steps.append((f"make the service account {self.email}",
                               self.g("iam", "service-accounts", "create", self.doc["setup"]["service_account"], *about)))
        else:
            if mine.get("disabled"):
                self.notes.append(f"The service account {self.email} is switched off. Left as it is; the agents can't use it until you enable it.")
            keys = self._list(f"the keys of {self.email}", self.g("iam", "service-accounts", "keys", "list", f"--iam-account={self.email}", "--managed-by=user",
                                                                  "--format=json"))
            if keys:
                self.notes.append(f"{self.email} has {len(keys)} key(s) someone made: whoever holds one can act as it. Delete them in the console; nothing needs one.")
            marked = mine.get("description") == ACCOUNT_MARK
            now = () if marked or self.email not in self.adopt else (
                f"described as {json.dumps(mine.get('description') or '')}", f"its roles on the project: {self._roles(self.email)}",
                f"who may act as it or make its tokens: {', '.join(self._users_of(self.email)) or 'nobody'}", f"keys someone made: {len(keys)}")
            self._take("service account", self.email, marked, now, self.g("iam", "service-accounts", "update", self.email, *about))
        roles = self.doc["roles"]
        wanted = list(dict.fromkeys(roles.get("read") or []))
        act = roles.get("act") or {}
        if act:
            role_name = f"projects/{p}/roles/{act['id']}"
            wanted.append(role_name)
            permissions = sorted(set(act.get("permissions") or []))
            # What Google says of each permission in a custom role of this project: one in testing
            # makes gcloud ask before it is used (said here, so the yes covers it); one a custom role
            # can't hold would fail the step, so it is left out, and said.
            testable = self._find("which permissions a custom role may hold (about a minute)",
                                  ["gcloud", "iam", "list-testable-permissions", f"//cloudresourcemanager.googleapis.com/projects/{p}",
                                   "--format=json", f"--billing-project={p}"])
            levels = {str(t.get("name")): str(t.get("customRolesSupportLevel") or "SUPPORTED") for t in testable or [] if isinstance(t, dict)}
            testing = [x for x in permissions if levels.get(x) == "TESTING"]
            unsupported = [x for x in permissions if levels.get(x) == "NOT_SUPPORTED"]
            if testing:
                self.notes.append(f"In testing for custom roles, so Google may change them: {', '.join(testing)}. The custom role takes them all the same.")
            if unsupported:
                self.notes.append(f"Left out of the custom role (Google doesn't let a custom role in this project hold them): {', '.join(unsupported)}.")
                permissions = [x for x in permissions if x not in unsupported]
            current = self._named(self._list("the project's custom roles", self.g("iam", "roles", "list", "--show-deleted", "--format=json")), f"roles/{act['id']}")
            if current is not None:
                current = self._find(f"the custom role {act['id']}", self.g("iam", "roles", "describe", act["id"], "--format=json"))
                if not isinstance(current, dict) or not current.get("name"):
                    raise Problem(f"gcloud could not read the custom role {act['id']}, so nothing more was changed. gcloud said: {last_error() or 'nothing'}", 3)
            words = str(act.get("description") or "")[:MAX_ROLE_WORDS - len(ROLE_MARK)] + ROLE_MARK
            flags = [f"--title={act.get('title') or act['id']}", f"--description={words}", f"--permissions={','.join(permissions)}", "--stage=GA"]
            holds = _by_resource(permissions) + tuple(f"at worst: {AT_WORST[x]} ({x})" for x in permissions if x in AT_WORST)
            if current is not None:
                others = sorted({m for b in self.bindings if b.get("role") == role_name for m in b.get("members") or []} - {f"serviceAccount:{self.email}"})
                if others:
                    self.notes.append(f"Others hold the custom role {act['id']} too, and change with it: {', '.join(others)}.")
                if current.get("deleted"):
                    self.steps.append(Step(f"bring back the custom role {act['id']}, as it was", self.g("iam", "roles", "undelete", act["id"]),
                                           _by_resource(current.get("includedPermissions") or [])))
                self._take("custom role", act["id"], str(current.get("description") or "").endswith(ROLE_MARK),
                           (f"described as {json.dumps(current.get('description') or '')}", f"who else holds it: {', '.join(others) or 'nobody'}",
                            "its permissions now:", *_by_resource(current.get("includedPermissions") or [])),
                           self.g("iam", "roles", "update", act["id"], f"--description={words}"))
            if current is None:
                self.steps.append(Step(f"make the custom role {act['id']} ({len(permissions)} permissions)",
                                       self.g("iam", "roles", "create", act["id"], *flags), holds))
            else:
                have_p = sorted(current.get("includedPermissions") or [])
                if have_p != permissions:
                    added, gone = sorted(set(permissions) - set(have_p)), sorted(set(have_p) - set(permissions))
                    self.steps.append(Step(f"change the custom role {act['id']}: " + "; ".join(x for x in (
                        f"add {', '.join(added)}" if added else "", f"remove {', '.join(gone)}" if gone else "") if x),
                        self.g("iam", "roles", "update", act["id"], *flags[:3]), tuple(h for h in holds if h.startswith("at worst"))))
        if roles.get("billing_dataset"):
            wanted.append("roles/bigquery.jobUser")
            self.notes.append(f"Give {self.email} roles/bigquery.dataViewer on the billing export dataset {roles['billing_dataset']} only "
                              "(BigQuery's dataset sharing, or bq add-iam-policy-binding); this command does not change a dataset's access.")
        member = f"serviceAccount:{self.email}"
        bound = sorted({b.get("role") for b in self.bindings if member in (b.get("members") or []) and not b.get("condition")})
        for role in sorted({str(b.get("role")) for b in self.bindings if member in (b.get("members") or []) and b.get("condition")}):
            self.notes.append(f"It also has {role} under a condition. Left as it is; take it away in the console if it should not.")
        for role in wanted:
            if role not in bound:
                self.steps.append((f"give it {role}", ["gcloud", "projects", "add-iam-policy-binding", p, f"--billing-project={p}", f"--member={member}", f"--role={role}",
                                                       "--condition=None", "--format=none"]))
        for role in bound:
            if role not in wanted:
                self.steps.append((f"take {role} away (the file no longer lists it)",
                                   ["gcloud", "projects", "remove-iam-policy-binding", p, f"--billing-project={p}", f"--member={member}", f"--role={role}", "--condition=None",
                                    "--format=none"]))
        users = {m for b in self.policies.get(self.email, {}).get("bindings") or [] if b.get("role") == "roles/iam.workloadIdentityUser" for m in b.get("members") or []}
        if self.principal not in users:
            self.steps.append((f"let the lab's broker act as it: roles/iam.workloadIdentityUser for {self.principal} alone",
                               self.g("iam", "service-accounts", "add-iam-policy-binding", self.email, "--role=roles/iam.workloadIdentityUser",
                                      f"--member={self.principal}", "--format=none")))
        others = sorted(users - {self.principal})
        if others:
            self.notes.append(f"Others may also act as {self.email} (roles/iam.workloadIdentityUser): {', '.join(others)}. "
                              "Left as they are; take them away in the console if they should not.")
        for who in sorted({f"{m} ({b.get('role')})" for b in self.policies.get(self.email, {}).get("bindings") or [] if b.get("role") != "roles/iam.workloadIdentityUser"
                           for m in b.get("members") or []}):
            self.notes.append(f"This one also has a right on {self.email}: {who}. Left as it is; take it away in the console if it should not.")
        runtimes, listed = [], roles.get("run_as") or []
        held_now = {a for a, b in self.policies.items() if any(x.get("role") == "roles/iam.serviceAccountUser" and member in (x.get("members") or [])
                                                               for x in b.get("bindings") or [])}
        for runtime in self.runtime_accounts(listed):
            why = self._too_much(runtime) if runtime in accounts else "the project has no such service account"
            if why and (runtime in listed or runtime.endswith("@developer.gserviceaccount.com")):
                raise Problem(f"roles.run_as: {runtime} can't be one of them: {why}. Whoever can change a service that runs as it could use that, so nothing more "
                              "was changed", 2)
            if why and runtime in held_now:
                self._sure(runtime)
            if why:
                self.notes.append(f"A Cloud Run service or job runs as {runtime}, which is not given: {why}. Whoever can change that service could use it.")
                continue
            runtimes.append(runtime)
            has = f"{runtime}, whose roles are: {self._roles(runtime)}" + "".join(f"; {w}" for rx, w in _WORTH_SAYING if any(
                rx.search(x) for x in self._permissions(runtime)))
            if any(b.get("role") == "roles/iam.serviceAccountUser" and member in (b.get("members") or []) for b in self.policies[runtime].get("bindings") or []):
                self.notes.append(f"It may run code as {has}.")
                continue
            self.steps.append(Step(f"let it make Cloud Run revisions as {runtime} (restart and scale need it)",
                                   self.g("iam", "service-accounts", "add-iam-policy-binding", runtime, "--role=roles/iam.serviceAccountUser",
                                          f"--member={member}", "--format=none"), (has,)))
        if roles.get("run_as"):
            self.notes.append("What an account of roles.run_as may do is read from the roles on the project" + (", on what is above it" if self.above is not None else
                              "") + " and on each service account. Not read: a right given through a group, or on one thing alone, such as a secret or a service"
                              + ("." if self.above is not None else ", and what the folders and the organisation give (this account may not read that)."))
        self._run_as_gone(runtimes, member)
        self._contacts(roles.get("contacts") or [])
        if not self.no_pubsub:
            self._pubsub(roles, member)
        # The counters first: a rule can't be made before the counter it reads.
        self._missing("counter", self.counters, "logging.googleapis.com", ("logging", "metrics"), "name", "--config-from-file")
        self._missing("alert", self.rules, "monitoring.googleapis.com", ("monitoring", "policies"), "displayName", "--policy-from-file")
        self.notes.append("Billing at the billing-account level (roles/billing.viewer) is not given: it sees every project on the account. "
                          "A founder gives it separately if wanted.")
        return self

    def _missing(self, kind: str, wanted: list, api: str, group: tuple, key: str, flag: str) -> None:
        """The company's counters, or alerts, that the project doesn't have under their name: made.
        One it has is left as it is, and said when it isn't what the file says."""
        if kind == "alert":
            wanted = [entry for entry in wanted if self._can_count(entry)]
        if not wanted and not (kind == "counter" and any(_counters_of(entry) for entry in self.rules)):
            return
        if api in self.off:
            self.unknown.append(f"the project's {kind}s")
        there = self._read(f"the project's {kind}s", self.g(*group, "list", "--format=json")) if api not in self.off else []
        if not isinstance(there, list):
            # Made anyway, an alert that is there already would be there twice.
            self.aside.append(f"the project's {kind}s could not be read, so none is made. gcloud said: {last_error() or 'nothing'}")
            return
        if kind == "counter":
            self.countable = {str(c.get("name")) for c in there if isinstance(c, dict)} | {entry["name"] for entry in wanted}
        for entry in wanted:
            found = [t for t in there if isinstance(t, dict) and t.get(key) == entry["name"]]
            if not found:
                holder = f"{kind}{len(self.files)}"
                self.files[holder] = entry["body"]
                # All it says but its name, in JSON, which has no way to write over a line.
                details = tuple(f"{k}: {json.dumps(v)}" for k, v in entry["body"].items() if k != key)
                self.alert_steps.append(Step(f"make the {kind} \"{entry['name']}\" ({entry['where']})",
                                             self.g(*group, "create", *([entry["name"]] if kind == "counter" else []), f"{flag}={{{holder}}}"), details,
                                             frozenset([entry["name"]] if kind == "counter" else _counters_of(entry))))
                continue
            differs = sorted(k for k, v in entry["body"].items() if not any(_same(v, f.get(k)) for f in found))
            if differs:
                self.notes.append(f"The {kind} \"{entry['name']}\" is there already, but not as {entry['where']} says ({', '.join(differs)}). "
                                  "Left as it is; change it in the console, or delete it there and run this again.")
            if kind == "alert" and all(f.get("enabled") is False for f in found):
                self.notes.append(f"The alert \"{entry['name']}\" is there, but switched off. Left as it is.")

    def _can_count(self, entry: dict) -> bool:
        """Whether every counter an alert reads is there or is made in this run: Google takes no
        alert on one that isn't, so such an alert is left out, and said."""
        gone = sorted(_counters_of(entry) - self.countable)
        if gone:
            self.aside.append(f"the alert \"{entry['name']}\" reads {', '.join(gone)}, which isn't known to be there and isn't made in this run")
        return not gone

    def _role(self, name: str) -> dict | None:
        """A role, with its permissions: Google's own, the project's or the organisation's. None
        when it can't be read, or doesn't say what it holds."""
        owner, _, rest = name.partition("/")
        if owner in ("projects", "organizations"):
            whose, _, bare = rest.partition("/roles/")
            argv = ["gcloud", "iam", "roles", "describe", bare, f"--{owner[:-1]}={whose}"]
        else:
            argv = ["gcloud", "iam", "roles", "describe", name]
        found = self._read(f"the role {name}", [*argv, "--format=json", f"--billing-project={self.project}"])
        return found if isinstance(found, dict) and isinstance(found.get("includedPermissions"), list) else None

    def _held(self, account: str) -> list:
        """The roles an account has on the project and above it, those everyone has and those
        under a condition included."""
        who = {f"serviceAccount:{account}", "allUsers", "allAuthenticatedUsers"}
        return sorted({str(b.get("role")) for b in self.bindings + (self.above or []) if who & set(b.get("members") or [])})

    def _roles(self, account: str) -> str:
        return ", ".join(self._held(account)) or "none"

    def _of_role(self, name: str) -> set | None:
        """What a role holds, asked once; None: it can't be told."""
        if name not in self.holds:
            role = self._role(name)
            self.holds[name] = None if role is None else {str(x) for x in role["includedPermissions"]}
        return self.holds[name]

    def _permissions(self, account: str) -> set:
        return set().union(*(self._of_role(role) or () for role in self._held(account)))

    def _strong(self, role: str, itself: bool = False) -> str:
        """What makes a role too much for a runtime account, in words, or ''. `itself`: it is given
        on the account's own self, where acting as it adds nothing; signing as it does, because
        that can mint a sign-in for anyone."""
        if role in ("roles/owner", "roles/editor"):
            return "gives nearly everything"
        holds = self._of_role(role)
        if holds is None:
            return f"can't be read, so what it gives isn't known (gcloud said: {last_error() or 'nothing'})"
        found = sorted(x for x in holds if _TOO_MUCH.search(x) and not (itself and x == "iam.serviceAccounts.actAs"))
        return f"holds {found[0]}" if found else ""

    def _too_much(self, account: str) -> str:
        """Why an account is never one the agents may run code as, or ''."""
        for role in self._held(account):
            strong = self._strong(role)
            if strong:
                return f"its {role} {strong}"
        for target, policy in self.policies.items():
            for b in policy.get("bindings") or []:
                if f"serviceAccount:{account}" in (b.get("members") or []):
                    strong = self._strong(str(b.get("role")), itself=target == account)
                    if strong:
                        return f"its {b['role']} on {'itself' if target == account else target} {strong}"
        return ""

    def _sure(self, account: str) -> None:
        """Before a right that is there is taken from an account for what its roles hold: every one
        of them was read. One that wasn't, perhaps for a moment, stops the run."""
        unread = [role for role in {*self._held(account), *(str(b.get("role")) for policy in self.policies.values() for b in policy.get("bindings") or []
                                                            if f"serviceAccount:{account}" in (b.get("members") or []))}
                  if role not in ("roles/owner", "roles/editor") and self._of_role(role) is None]
        if unread and not any(self._strong(role) for role in self._held(account) if role not in unread):
            raise Problem(f"{account}'s role {sorted(unread)[0]} could not be read, so it isn't certain whether the agents may keep running code as it. Nothing more was "
                          "changed; run the command again, or name the accounts in roles.run_as", 3)

    def _users_of(self, account: str) -> list:
        """Who may act as a service account or make its tokens, and by which role."""
        acts = re.compile(r"^iam\.serviceAccounts\.(actAs|getAccessToken|getOpenIdToken|signBlob|signJwt|implicitDelegation)$|^iam\.serviceAccountKeys\.create$")
        on_it = [b for b in self.policies[account].get("bindings") or []]
        return sorted({f"{m} ({b.get('role')})" for b in on_it + self.bindings + (self.above or [])
                       if b.get("role") in ("roles/owner", "roles/editor") or self._of_role(str(b.get("role"))) is None
                       or any(acts.search(x) for x in self._of_role(str(b.get("role"))))
                       for m in b.get("members") or []})

    def _run_as_gone(self, runtimes: list, member: str) -> None:
        """Reconciled like the project's roles: acting as a service account of the project
        (roles/iam.serviceAccountUser) that roles.run_as no longer gives is taken away, so
        narrowing the file narrows what the identity may run as. Read from every service
        account of the project, so one given before, by hand or by `auto`, is found too."""
        if not self.runtimes_known:
            self.notes.append("The project's Cloud Run services or jobs could not be read, so `auto` is not known in full: no runtime "
                              "account's acting right is taken away in this run, but from one that may never have it. Run it again once gcloud can read them.")
        for account in sorted(set(self.policies) - set(runtimes) - {self.email}):
            given = [b for b in self.policies[account].get("bindings") or [] if b.get("role") == "roles/iam.serviceAccountUser" and member in (b.get("members") or [])]
            why = "roles.run_as no longer gives it" if self.runtimes_known else self._too_much(account) if given else ""
            if given and not self.runtimes_known and why:
                self._sure(account)
            if why and any(not b.get("condition") for b in given):
                self.steps.append((f"stop it making Cloud Run revisions as {account} ({why})",
                                   self.g("iam", "service-accounts", "remove-iam-policy-binding", account, "--role=roles/iam.serviceAccountUser",
                                          f"--member={member}", "--format=none")))
            elif any(b.get("condition") for b in given):
                self.notes.append(f"It may act as {account} under a condition (roles/iam.serviceAccountUser), which roles.run_as does not give. "
                                  "Left as it is; take it away in the console.")

    def _pubsub(self, roles: dict, member: str) -> None:
        """The topics and subscriptions the file names: made, and each right on one of them given
        there alone. A right on one the file no longer names is taken away."""
        publish = (self.doc["broker"].get("acts") or {}).get("topics") or []
        events, named = roles.get("events") or [], roles.get("subscriptions") or []
        for kind, names in (("broker.acts.topics", publish), ("roles.subscriptions", named)):
            for name in names:
                if not isinstance(name, str) or not _TOPIC.fullmatch(name):
                    raise Problem(f"{kind}: {str(name)[:80]!a} is not a name", 2)
        topics, subs = ({name[len(head):]: item for item in self._list(f"the project's {group}", self.g("pubsub", group, "list", "--format=json"))
                         if (name := str(item.get("name"))).startswith(head)} for group in ("topics", "subscriptions")
                        for head in [f"projects/{self.project}/{group}/"])
        for entry in events:
            self._event(entry, topics, subs)
        for topic in dict.fromkeys(publish):
            if topic not in topics and topic not in [e["topic"] for e in events]:
                self.steps.append((f"make the topic {topic} (its agents may publish to it)", self.g("pubsub", "topics", "create", topic)))
        for sub in named:
            if sub not in subs and sub not in [e["subscription"] for e in events]:
                raise Problem(f"roles.subscriptions: {self.project} has no subscription {sub}; one this command is to make is in roles.events, with its topic", 2)
        wanted = {"topics": dict.fromkeys(publish), "subscriptions": dict.fromkeys([*named, *(e["subscription"] for e in events)])}
        for group, role, there in (("topics", "roles/pubsub.publisher", topics), ("subscriptions", "roles/pubsub.subscriber", subs)):
            one = group[:-1]
            for name in [*wanted[group], *sorted(set(there) - set(wanted[group]))]:
                policy = self._policy(f"who may use the {one} {name}", self.g("pubsub", group, "get-iam-policy", name, "--format=json")) if name in there else {}
                given = [b for b in policy.get("bindings") or [] if member in (b.get("members") or [])]
                if name in wanted[group] and not any(b.get("role") == role and not b.get("condition") for b in given):
                    source = f" (of the topic {str(there[name].get('topic')).rsplit('/', 1)[-1]})" if group == "subscriptions" and name in there else ""
                    self.steps.append((f"let it {'publish to the topic' if one == 'topic' else 'pull the subscription'} {name}{source}",
                                       self.g("pubsub", group, "add-iam-policy-binding", name, f"--member={member}", f"--role={role}", "--format=none")))
                for b in given:
                    if b.get("condition"):
                        self.notes.append(f"It has {b.get('role')} on the {one} {name} under a condition. Left as it is; take it away in the console.")
                    elif name not in wanted[group] or b.get("role") != role:
                        self.steps.append((f"take {b.get('role')} on the {one} {name} away (the file doesn't give it)",
                                           self.g("pubsub", group, "remove-iam-policy-binding", name, f"--member={member}", f"--role={b.get('role')}",
                                                  "--format=none")))

    def _contacts(self, wanted: list) -> None:
        """The project's essential contacts the file lists: made, or their
        categories brought to the file's. Contacts it does not list are left."""
        if not wanted:
            return
        have = self._find("the project's essential contacts", self.g("essential-contacts", "list", "--format=json"))
        have = [c for c in have if isinstance(c, dict)] if isinstance(have, list) else []
        for entry in wanted:
            cats = sorted(set(entry["categories"]))
            gcloud_cats = ",".join(cats)
            found = next((c for c in have if str(c.get("email") or "").lower() == entry["email"].lower()), None)
            if found is None:
                self.steps.append((f"make {entry['email']} the project's contact for {', '.join(cats)}",
                                   self.g("essential-contacts", "create", f"--email={entry['email']}", f"--notification-categories={gcloud_cats}",
                                          "--language=en")))
                continue
            current = sorted(str(c).lower().replace("_", "-") for c in found.get("notificationCategorySubscriptions") or [])
            if current != cats and found.get("name"):
                self.steps.append((f"bring {entry['email']}'s categories to {', '.join(cats)}",
                                   self.g("essential-contacts", "update", str(found["name"]).rsplit("/", 1)[-1],
                                          f"--notification-categories={gcloud_cats}")))

    def _event(self, entry: dict, topics: dict, subs: dict) -> None:
        """One `roles.events` entry: its topic, the sender's publish right, its subscription and,
        for an alert topic, its notification channel (the subscriber's right is `_pubsub`'s)."""
        p = self.project
        topic, sub = entry["topic"], entry["subscription"]
        if topic not in topics and topic not in self.planned:
            self.steps.append((f"make the event topic {topic}", self.g("pubsub", "topics", "create", topic)))
        sender = SENDERS[entry["sender"]].format(number=self.number)
        policy = self._policy(f"who may publish to {topic}", self.g("pubsub", "topics", "get-iam-policy", topic, "--format=json")) if topic in topics else {}
        if (topic, sender) not in self.planned and not any(b.get("role") == "roles/pubsub.publisher" and sender in (b.get("members") or [])
                                                           for b in policy.get("bindings") or []):
            self.steps.append((f"let {sender.split(':', 1)[1]} publish to {topic} (and nobody new else)",
                               self.g("pubsub", "topics", "add-iam-policy-binding", topic, f"--member={sender}", "--role=roles/pubsub.publisher",
                                      "--format=none")))
        if sub in self.planned:
            raise Problem(f"roles.events names the subscription {sub} twice", 2)
        channel = entry.get("channel") and (topic, "channel") not in self.planned
        self.planned |= {topic, sub, (topic, sender), *([(topic, "channel")] if channel else [])}
        if sub not in subs:
            self.steps.append((f"make the subscription {sub} on {topic} (7 days, never expiring)",
                               self.g("pubsub", "subscriptions", "create", sub, f"--topic={topic}", "--ack-deadline=60",
                                      "--message-retention-duration=7d", "--expiration-period=never")))
        elif subs[sub].get("topic") != f"projects/{p}/topics/{topic}":
            raise Problem(f"roles.events: the subscription {sub} is there, but of {str(subs[sub].get('topic'))!a:.200}, not of the topic {topic}", 2)
        if channel:
            full = f"projects/{p}/topics/{topic}"
            channels = self._find("the alerts' notification channels",
                                  self.g("beta", "monitoring", "channels", "list", '--filter=type="pubsub"', "--format=json"))
            found = [c for c in channels if isinstance(c, dict) and (c.get("labels") or {}).get("topic") == full] if isinstance(channels, list) else []
            if not found:
                self.steps.append((f"make the alerts' Pub/Sub notification channel to {topic} (the broker adds it to the alerting policies)",
                                   self.g("beta", "monitoring", "channels", "create", f"--display-name={CHANNEL_NAME}", "--type=pubsub",
                                          f"--channel-labels=topic={full}")))


def _counters_of(entry: dict) -> set:
    """The log counters an alert reads."""
    return set(re.findall(r"logging\.googleapis\.com/user/([A-Za-z0-9_-]+)", json.dumps(entry["body"].get("conditions"))))


def _by_resource(permissions: list) -> tuple:
    """Permissions as lines, one for each resource: `run.services: get, list, update`."""
    lines: dict = {}
    for name in sorted(str(p) for p in permissions):
        resource, _, verb = name.rpartition(".")
        lines.setdefault(resource, []).append(verb)
    return tuple(f"{resource}: {', '.join(verbs)}" for resource, verbs in lines.items())


def _runtime_of(item: dict, job: bool) -> str:
    spec = (item.get("spec") or {}).get("template") or {}
    if job:
        spec = (spec.get("spec") or {}).get("template") or {}
    return str((spec.get("spec") or {}).get("serviceAccountName") or "")


@contextlib.contextmanager
def _caller(plan: Plan):
    """Runs a step's call, with what it reads (the public keys, an alert) in a file of its own."""
    with tempfile.TemporaryDirectory(prefix="bromigos-gcloud-") as tmp:
        paths = {}
        for name, body in plan.files.items():
            paths[f"{{{name}}}"] = os.path.join(tmp, f"{name}.json")
            with open(paths[f"{{{name}}}"], "w", encoding="utf-8") as handle:
                json.dump(body, handle)

        def call(argv: list) -> tuple[int, str]:
            for holder, path in paths.items():
                argv = [a.replace(holder, path) for a in argv]
            status, _out, err = plan.run(argv)
            return status, err
        yield call


def apply(plan: Plan, say, steps=None) -> None:
    """The identity's steps in order (`steps`: only these). One that fails stops the run."""
    steps = plan.steps if steps is None else steps
    with _caller(plan) as call:
        for n, (words, argv, *_more) in enumerate(steps, 1):
            say(f"  working: {words}")              # a slow step is seen to be under way
            status, err = call(argv)
            if status != 0:
                left = len(steps) - n
                raise Problem(f"step {n}, {words}, failed. gcloud said: {said(err) or 'nothing'}. {left} step(s) not made; run the command again once it is fixed "
                              "(it reads what is there and goes on).", 3)
            say(f"  done: {words}")


def apply_alerts(plan: Plan, say) -> list:
    """The counters and alerts, each on its own: one that Google refuses never holds up another,
    and an alert whose counter was refused isn't tried. An alert whose counter Google doesn't
    know yet is tried again for a while. Returns what wasn't made, in words."""
    failed, missing, patience = [], set(), KNOWN_WITHIN
    with _caller(plan) as call:
        for step in plan.alert_steps:
            if step.counters & missing:
                failed.append(f"{step.words}: the counter it reads was not made")
                continue
            say(f"  working: {step.words}")
            status, err = call(step.argv)
            if status != 0 and _NOT_KNOWN_YET.search(err or "") and patience > 0:
                say("  waiting: Google can take ten minutes to know a new counter; trying again every half minute")
                while status != 0 and _NOT_KNOWN_YET.search(err or "") and patience > 0:
                    time.sleep(KNOWN_EVERY)
                    patience -= KNOWN_EVERY
                    status, err = call(step.argv)
            if status != 0:
                failed.append(f"{step.words}: gcloud said: {said(err) or 'nothing'}")
                if "{counter" in " ".join(step.argv):
                    missing |= step.counters
                continue
            say(f"  done: {step.words}")
    return failed


def filled(path: str, doc: dict, plan: Plan) -> tuple[str, tuple]:
    """(the text, each change in words) of the company's file with what the broker needs,
    connected. ("", ()) when it says so already."""
    old = doc["broker"]
    new = dict(old, project=plan.project, project_number=plan.number, pool=plan.pool, provider=plan.provider, service_account=plan.email,
               jwks_kids=plan.kids, held=False)
    if new == old:
        return "", ()
    details = [f"broker.{k}: {json.dumps(old.get(k))} to {json.dumps(v)}" for k, v in new.items() if old.get(k) != v or k not in old]
    text = json.dumps(dict(doc, broker=new), indent=2, ensure_ascii=False) + "\n"
    with open(path, encoding="utf-8") as handle:
        if handle.read() != json.dumps(doc, indent=2, ensure_ascii=False) + "\n":
            details.append("its lines are laid out evenly; nothing else in it changes")
    return text, tuple(details)


class PullRequest:
    """The lab repository's pull request for the filled-in file, decided from what GitHub has,
    before anything is changed. Its branch is named after the file's new text, so nothing is
    ever pushed over: the same text is the same branch, and another text is another one."""

    def __init__(self, run, lab: str, path: str, company: str, text: str, details: tuple):
        self.run, self.lab, self.path, self.text, self.details = run, lab, path, text, details
        self.rel = os.path.relpath(path, lab)
        self.repo = _origin(run, lab)
        family = f"gcp-connect-{company}"
        self.branch = f"{family}-{hashlib.sha256(text.encode()).hexdigest()[:12]}"
        status, out, err = run(["gh", "pr", "list", "--repo", self.repo, "--state", "open", "--limit", "500", "--json",
                                "url,headRefName,isCrossRepository"])
        try:
            listed = json.loads(out) if status == 0 else None
        except ValueError:
            listed = None
        if not isinstance(listed, list):
            raise Problem(f"gh could not read the lab repository's pull requests, so nothing was changed. gh said: {said(err) or 'nothing'}", 4)
        mine = [p for p in listed if not p.get("isCrossRepository")]
        self.url = next((p["url"] for p in mine if p.get("headRefName") == self.branch), "")
        # Of an earlier run, with another text: left alone, and said.
        self.older = [p["url"] for p in mine if p.get("headRefName") == family
                      or re.fullmatch(re.escape(family) + "-[0-9a-f]{12}", str(p.get("headRefName"))) and p["headRefName"] != self.branch]
        status, out, err = run(["git", "-C", lab, "ls-remote", "--heads", "origin", f"refs/heads/{self.branch}"])
        if status != 0:
            raise Problem(f"git could not read the lab repository's branches, so nothing was changed. git said: {said(err) or 'nothing'}", 4)
        self.pushed = bool(out.strip())
        # What someone changed on it since: the file itself, and other files.
        self.changed, self.others = False, []
        if self.pushed:
            here = f"refs/remotes/origin/{self.branch}"
            for argv in (["fetch", "--quiet", "--no-tags", "origin", f"+refs/heads/{self.branch}:{here}"], ["diff", "--name-only", "-z", f"HEAD...{here}"]):
                status, out, err = run(["git", "-C", lab, *argv])
                if status != 0:
                    raise Problem(f"git could not read the lab repository's branch {self.branch}, so nothing was changed. git said: {said(err) or 'nothing'}", 4)
            self.others = sorted(f"{name!a:.120}" for name in out.split("\0") if name and name != self.rel)
            # A file that was deleted there is changed too.
            self.changed = run(["git", "-C", lab, "show", f"{here}:{self.rel}"])[:2] != (0, text)
            if not self.url and (self.changed or self.others):
                raise Problem(f"the lab repository has a branch {self.branch} that isn't what this run would write ("
                              + "; ".join([f"its {self.rel} differs"] * self.changed + [f"it also changes {', '.join(self.others)}"] * bool(self.others))
                              + "), so nothing was changed. Look at that branch, and delete it if nobody needs it", 5)

    @property
    def words(self) -> str:
        return (f"open the lab repository's pull request from its branch {self.branch}, which is there already" if self.pushed else
                f"fill in {self.rel} and open the lab repository's pull request ({self.repo}, branch {self.branch})")

    def open(self, company: str, plan: Plan) -> str:
        """Push the branch if it isn't there, and open the pull request; its address, or ''."""
        run, lab = self.run, self.lab
        title = f"{company}: its Google Cloud identity is connected ({plan.project})"
        body = (f"`bromigos connect gcloud --company {company}` made the company's Google Cloud identity and recorded it "
                f"here: project number {plan.number}, service account `{plan.email}`, the lab's key ids {', '.join(plan.kids)}. Merging this gives "
                "the account broker's pod its projected token, and the identity works.")
        again = "Run the command again once that is fixed: it goes on from there"
        if not self.pushed:
            with open(self.path, "w", encoding="utf-8") as handle:
                handle.write(self.text)
            for argv in (["checkout", "--quiet", "-b", self.branch], ["commit", "--quiet", "-m", title, "--", self.rel],
                         ["push", "--quiet", "origin", f"HEAD:refs/heads/{self.branch}"]):
                status, _out, err = run(["git", "-C", lab, *argv])
                if status != 0:
                    raise Problem(f"Google Cloud is set up, but the pull request was not opened (git {argv[0]}: {said(err) or 'nothing said'}). {again}", 5)
        status, out, err = run(["gh", "pr", "create", "--repo", self.repo, "--head", self.branch, "--title", title, "--body", body])
        if status != 0:
            raise Problem(f"Google Cloud is set up and the branch {self.branch} is pushed, but gh could not open the pull request: "
                          f"{said(err) or 'nothing said'}. {again}", 5)
        return out.strip().splitlines()[-1] if out.strip() else ""


def _origin(run, lab_repo: str) -> str:
    found = re.search(r"github\.com[:/]([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?$", _address(run, lab_repo))
    if not found:
        raise Problem("the lab repository's origin is not a GitHub repository", 5)
    return found.group(1)


def show(run, doc: dict, project: str) -> tuple[list, bool]:
    """(what the identity may do now, by Google's own answers, whether all of it could be read).
    Read-only. A part that could not be read says so; it never looks like "none"."""
    email = f"{doc['setup']['service_account']}@{project}.iam.gserviceaccount.com"
    member = f"serviceAccount:{email}"
    lines, whole = [f"{email}:"], True

    def read(argv: list, name: str, words, missing: str, shape=dict, may_be_gone=True, fits=None):
        """One part. "Not there" only when Google said NOT_FOUND and, for the account's own parts,
        Google said the account itself is not there; a blank answer, one of another shape, or any
        other error is "could not be read" (bromigOS#666)."""
        nonlocal whole
        found = _json(run, [*argv, f"--billing-project={project}", "--format=json"])
        if found is None and _LAST_ERROR["missing"] and may_be_gone:
            lines.append(f"  {name}: {missing}")
        elif not isinstance(found, shape) or fits and not fits(found):
            whole = False
            why = (last_error() or "nothing" if found is None else "its answer is not a policy" if fits
                   else f"its answer is not {'a list' if shape is list else 'an object'}")
            lines.append(f"  {name}: could not be read. gcloud said: {why}")
        else:
            lines.append(f"  {name}: {words(found)}")

    def holders(found, role):
        return sorted({m for b in found.get("bindings") or [] if b.get("role") == role for m in b.get("members") or []})
    read(["gcloud", "projects", "get-iam-policy", project], "roles on the project", lambda found: ", ".join(sorted(
        {str(b.get("role")) + (" (under a condition)" if b.get("condition") else "") for b in found.get("bindings") or []
         if member in (b.get("members") or [])})) or "none", "the project is not there", may_be_gone=False, fits=is_policy)
    act = (doc.get("roles") or {}).get("act") or {}
    if act:
        read(["gcloud", "iam", "roles", "describe", act["id"], f"--project={project}"], f"its acts ({act['id']})",
             lambda found: "the custom role is deleted" if found.get("deleted") else "; ".join(_by_resource(found.get("includedPermissions") or [])) or "none",
             "the custom role is not there")
    # The account itself, asked once: only Google's NOT_FOUND for it says its policy and keys are not
    # there. A lookup that is denied or fails says nothing about them.
    gone = _json(run, ["gcloud", "iam", "service-accounts", "describe", email, f"--project={project}", f"--billing-project={project}",
                       "--format=json"]) is None and _LAST_ERROR["missing"]
    read(["gcloud", "iam", "service-accounts", "get-iam-policy", email, f"--project={project}"], "who may act as it",
         lambda found: ", ".join(holders(found, "roles/iam.workloadIdentityUser")) or "nobody", "nobody: the account is not there", may_be_gone=gone,
         fits=is_policy)
    read(["gcloud", "iam", "service-accounts", "keys", "list", f"--iam-account={email}", f"--project={project}", "--managed-by=user"], "keys",
         lambda found: f"{len(found)} user-managed key(s): remove them, nothing needs one" if found else "none (workload identity only)",
         "none: the account is not there", shape=list, may_be_gone=gone)
    lines.append("To change what it may do: change the company's file in the lab's repository, then run this command without --show.")
    return lines, whole
