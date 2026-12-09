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
is merged, the broker's pod gets its token and the identity works.

Standard library only; gcloud, kubectl, git and gh are run as programs.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile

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
# Roles that a word below would refuse but that read metadata only: Secret
# Manager's viewer lists secrets and their versions' times, and has no access
# to a value.
_METADATA_ONLY = ("roles/secretmanager.viewer",)
# Never granted by this command, whatever a file says: the founders' areas.
_NEVER = re.compile(r"(owner|editor|admin|iam\.|securityAdmin|secretmanager|billing\.(admin|user)|serviceAccountKeyAdmin|"
                    r"serviceAccountTokenCreator|workloadIdentityPoolAdmin|resourcemanager|\.setIamPolicy|\.delete$|\.create$|"
                    r"actAs$|getData$|objects\.get$)")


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


def load_file(lab_repo: str, company: str) -> tuple[str, dict]:
    """(path, document) of the company's file, checked."""
    path = os.path.join(lab_repo, FILE_DIR, f"{company}.json")
    try:
        with open(path, encoding="utf-8") as handle:
            doc = json.load(handle)
    except FileNotFoundError as error:
        raise Problem(f"there is no {os.path.join(FILE_DIR, company + '.json')} in {lab_repo}: give --lab-repo the lab repository's checkout, "
                      "where the company's Google Cloud file is", 2) from error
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
    for name in read + list(act.get("permissions") or []):
        if _NEVER.search(name) and name not in _METADATA_ONLY:
            raise Problem(f"{path}: {name} is never given to the agents' identity (the founders' areas: IAM, secrets, billing, "
                          "creating or deleting anything)", 2)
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
    return path, doc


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
    return issuer, {"keys": [{k: v for k, v in key.items() if k in ("kty", "alg", "use", "kid", "n", "e", "crv", "x", "y")} for key in keys]}


# What a program last said when it failed (the last lines of its stderr, tokens cut out): every
# refusal here quotes it, so a founder and whoever helps them see gcloud's own reason.
_LAST_ERROR = {"text": "", "denied_project": False}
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
    return " / ".join(_SECRET_RE.sub("<hidden>", line)[:300] for line in kept)[:900]


def last_error() -> str:
    return _LAST_ERROR["text"]


def _json(run, argv: list):
    status, out, err = run(argv)
    if status != 0:
        _LAST_ERROR["text"] = said(err)
        # gcloud billed the call to another project (its default): the reason word, from the whole of what it said.
        _LAST_ERROR["denied_project"] = "USER_PROJECT_DENIED" in (err or "")
        return None
    try:
        return json.loads(out) if out.strip() else {}
    except ValueError:
        return None


class Plan:
    """What is there and what to change, read with the founder's gcloud."""

    def __init__(self, run, doc: dict, project: str, issuer: str, jwks: dict, say=None):
        self.run, self.doc, self.project, self.issuer, self.jwks = run, doc, project, issuer, jwks
        self.say = say or (lambda words: None)
        setup = doc["setup"]
        self.pool, self.provider, self.subject = setup["pool"], setup["provider"], setup["subject"]
        self.email = f"{setup['service_account']}@{project}.iam.gserviceaccount.com"
        self.number = ""
        self.steps: list = []      # (words, argv)
        self.notes: list = []      # what it will not do, said once
        self.kids = sorted(k["kid"] for k in jwks["keys"])

    def _read(self, words: str, argv: list):
        """One read of the plan, said first ("reading: ..."): some take a minute (the testable
        permissions), and a plan that prints nothing looks hung. Like apply's "working:"."""
        self.say(f"  reading: {words}")
        return _json(self.run, argv)

    @property
    def principal(self) -> str:
        return (f"principal://iam.googleapis.com/projects/{self.number}/locations/global/workloadIdentityPools/{self.pool}"
                f"/subject/{self.subject}")

    @property
    def condition(self) -> str:
        return f"assertion.sub == '{self.subject}'"

    def g(self, *args) -> list:
        return ["gcloud", *args, f"--project={self.project}", f"--billing-project={self.project}"]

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
                    elif _RUNTIME.fullmatch(account):
                        out.append(account)
            elif isinstance(item, str) and _RUNTIME.fullmatch(item):
                out.append(item)
            else:
                raise Problem(f"roles.run_as: {str(item)[:80]} is not a service account's address, auto or default-compute", 2)
        return list(dict.fromkeys(out))

    def read(self) -> "Plan":
        run, p = self.run, self.project
        found = self._read(f"the project {p}", ["gcloud", "projects", "describe", p, "--format=json", f"--billing-project={p}"])
        if not found or not str(found.get("projectNumber") or "").isdigit():
            error = last_error() if found is None else "its answer has no project number"
            status, account, _err = run(["gcloud", "config", "get-value", "account"])
            account = account.strip() if status == 0 and account.strip() else "no account"
            hint = ("gcloud billed the call to a project this account may not use. Before this version gcloud used its own default "
                    f"project for that (`gcloud config get-value project`), which can be another company's; now every call names {p}. If "
                    f"this still appears, the account needs to be an owner of {p}."
                    if _LAST_ERROR["denied_project"] and found is None else
                    "Its stored sign-in needs a fresh one: run `gcloud auth login --force` (and `gcloud auth application-default login` "
                    "if it names application-default credentials), then this again." if _REAUTH_RE.search(error) else
                    "Is it the right id, and is that account one of its owners? `gcloud auth login --force` signs in again.")
            raise Problem(f"gcloud could not read the project {p}, signed in as {account}. gcloud said: {error or 'nothing'}. {hint}", 3)
        self.number = str(found["projectNumber"])
        enabled = self._read("its APIs", self.g("services", "list", "--enabled", "--format=json")) or []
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
        if roles.get("events"):
            uses.setdefault("pubsub.googleapis.com", []).append("the event bus")
            if any(e.get("channel") for e in roles["events"]):
                uses.setdefault("monitoring.googleapis.com", []).append("the alerts' channel")
            for entry in roles["events"]:
                for api in SENDER_APIS.get(entry.get("sender"), ()):
                    uses.setdefault(api, []).append(f"{entry['sender']}'s events")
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
        if self._read(f"the workload identity pool {self.pool}",
                      self.g("iam", "workload-identity-pools", "describe", self.pool, "--location=global", "--format=json")) is None:
            self.steps.append((f"make the workload identity pool {self.pool}",
                               self.g("iam", "workload-identity-pools", "create", self.pool, "--location=global",
                                      "--display-name=Lab agents", "--description=The lab's account broker, by its own service-account tokens")))
        provider = self._read(f"the OIDC provider {self.provider}",
                              self.g("iam", "workload-identity-pools", "providers", "describe", self.provider, "--location=global",
                                     f"--workload-identity-pool={self.pool}", "--format=json"))
        common = ["--location=global", f"--workload-identity-pool={self.pool}", f"--issuer-uri={self.issuer}",
                  "--attribute-mapping=google.subject=assertion.sub", f"--attribute-condition={self.condition}", "--jwk-json-path={jwks}"]
        if provider is None:
            self.steps.append((f"make the OIDC provider {self.provider}: issuer {self.issuer}, the lab's public keys {', '.join(self.kids)}, "
                               f"only the subject {self.subject}", self.g("iam", "workload-identity-pools", "providers", "create-oidc", self.provider, *common)))
        else:
            oidc = provider.get("oidc") or {}
            try:
                uploaded = sorted(k.get("kid") for k in json.loads(oidc.get("jwksJson") or "{}").get("keys", []))
            except (ValueError, AttributeError):
                uploaded = []
            differs = [w for w, bad in (("issuer", oidc.get("issuerUri") != self.issuer), ("keys", uploaded != self.kids),
                                        ("condition", provider.get("attributeCondition") != self.condition),
                                        ("mapping", (provider.get("attributeMapping") or {}) != {"google.subject": "assertion.sub"}),
                                        ("disabled", provider.get("disabled") is True)) if bad]
            if differs:
                self.steps.append((f"bring the provider {self.provider} up to date ({', '.join(differs)}"
                                   + (f": keys {', '.join(uploaded) or 'none'} to {', '.join(self.kids)}" if "keys" in differs else "") + ")",
                                   self.g("iam", "workload-identity-pools", "providers", "update-oidc", self.provider, *common)))
        if self._read(f"the service account {self.email}", self.g("iam", "service-accounts", "describe", self.email, "--format=json")) is None:
            self.steps.append((f"make the service account {self.email}",
                               self.g("iam", "service-accounts", "create", self.doc["setup"]["service_account"], "--display-name=Lab agents",
                                      "--description=The company's agents, through the lab's account broker. No key: workload identity only.")))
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
            testable = self._read("which permissions a custom role may hold (about a minute)",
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
            current = self._read(f"the custom role {act['id']}", self.g("iam", "roles", "describe", act["id"], "--format=json"))
            flags = [f"--title={act.get('title') or act['id']}", f"--description={act.get('description') or ''}",
                     f"--permissions={','.join(permissions)}", "--stage=GA"]
            if current is None:
                self.steps.append((f"make the custom role {act['id']} ({len(permissions)} permissions)", self.g("iam", "roles", "create", act["id"], *flags)))
            else:
                if current.get("deleted"):
                    self.steps.append((f"bring back the custom role {act['id']}", self.g("iam", "roles", "undelete", act["id"])))
                have_p = sorted(current.get("includedPermissions") or [])
                if have_p != permissions:
                    added, gone = sorted(set(permissions) - set(have_p)), sorted(set(have_p) - set(permissions))
                    self.steps.append((f"change the custom role {act['id']}: " + "; ".join(x for x in (
                        f"add {', '.join(added)}" if added else "", f"remove {', '.join(gone)}" if gone else "") if x),
                        self.g("iam", "roles", "update", act["id"], *flags[:3])))
        if roles.get("billing_dataset"):
            wanted.append("roles/bigquery.jobUser")
            self.notes.append(f"Give {self.email} roles/bigquery.dataViewer on the billing export dataset {roles['billing_dataset']} only "
                              "(BigQuery's dataset sharing, or bq add-iam-policy-binding); this command does not change a dataset's access.")
        policy = self._read("the project's role bindings", ["gcloud", "projects", "get-iam-policy", p, "--format=json", f"--billing-project={p}"]) or {}
        member = f"serviceAccount:{self.email}"
        bound = sorted({b.get("role") for b in policy.get("bindings") or [] if member in (b.get("members") or []) and not b.get("condition")})
        for role in wanted:
            if role not in bound:
                self.steps.append((f"give it {role}", ["gcloud", "projects", "add-iam-policy-binding", p, f"--billing-project={p}", f"--member={member}", f"--role={role}",
                                                       "--condition=None", "--format=none"]))
        for role in bound:
            if role not in wanted:
                self.steps.append((f"take {role} away (the file no longer lists it)",
                                   ["gcloud", "projects", "remove-iam-policy-binding", p, f"--billing-project={p}", f"--member={member}", f"--role={role}", "--condition=None",
                                    "--format=none"]))
        sa_policy = self._read("who may act as the service account", self.g("iam", "service-accounts", "get-iam-policy", self.email, "--format=json")) or {}
        users = {m for b in sa_policy.get("bindings") or [] if b.get("role") == "roles/iam.workloadIdentityUser" for m in b.get("members") or []}
        if self.principal not in users:
            self.steps.append((f"let the lab's broker act as it: roles/iam.workloadIdentityUser for {self.principal} alone",
                               self.g("iam", "service-accounts", "add-iam-policy-binding", self.email, "--role=roles/iam.workloadIdentityUser",
                                      f"--member={self.principal}", "--format=none")))
        others = sorted(users - {self.principal})
        if others:
            self.notes.append(f"Others may also act as {self.email} (roles/iam.workloadIdentityUser): {', '.join(others)}. "
                              "Left as they are; take them away in the console if they should not.")
        runtimes = self.runtime_accounts(roles.get("run_as") or [])
        for runtime in runtimes:
            runtime_policy = self._read(f"who may act as {runtime}", self.g("iam", "service-accounts", "get-iam-policy", runtime, "--format=json")) or {}
            if any(b.get("role") == "roles/iam.serviceAccountUser" and member in (b.get("members") or []) for b in runtime_policy.get("bindings") or []):
                continue
            self.steps.append((f"let it make Cloud Run revisions as {runtime} (restart and scale need it)",
                               self.g("iam", "service-accounts", "add-iam-policy-binding", runtime, "--role=roles/iam.serviceAccountUser",
                                      f"--member={member}", "--format=none")))
        self._run_as_gone(runtimes, member)
        self._contacts(roles.get("contacts") or [])
        events = roles.get("events") or []
        for entry in events:
            self._event(entry, member)
        for sub in list(dict.fromkeys(list(roles.get("subscriptions") or []) + [e["subscription"] for e in events])):
            if not isinstance(sub, str) or not _TOPIC.fullmatch(sub):
                raise Problem(f"roles.subscriptions: {str(sub)[:80]} is not a subscription's name", 2)
            sub_policy = self._read(f"who may pull the subscription {sub}", self.g("pubsub", "subscriptions", "get-iam-policy", sub, "--format=json")) or {}
            if not any(b.get("role") == "roles/pubsub.subscriber" and member in (b.get("members") or []) for b in sub_policy.get("bindings") or []):
                self.steps.append((f"let it pull the subscription {sub}", self.g("pubsub", "subscriptions", "add-iam-policy-binding", sub,
                                                                                 f"--member={member}", "--role=roles/pubsub.subscriber", "--format=none")))
        for topic in ((self.doc["broker"].get("acts") or {}).get("topics") or []):
            if not isinstance(topic, str) or not _TOPIC.fullmatch(topic):
                raise Problem(f"broker.acts.topics: {str(topic)[:80]} is not a topic's name", 2)
            if self._read(f"the topic {topic}", self.g("pubsub", "topics", "describe", topic, "--format=json")) is None:
                self.steps.append((f"make the topic {topic} (its agents may publish to it)", self.g("pubsub", "topics", "create", topic)))
        self.notes.append("Billing at the billing-account level (roles/billing.viewer) is not given: it sees every project on the account. "
                          "A founder gives it separately if wanted.")
        return self

    def _run_as_gone(self, runtimes: list, member: str) -> None:
        """Reconciled like the project's roles: acting as a service account of the project
        (roles/iam.serviceAccountUser) that roles.run_as no longer gives is taken away, so
        narrowing the file narrows what the identity may run as. Read from every service
        account of the project, so one given before, by hand or by `auto`, is found too.
        When a list it needs could not be read, nothing is taken away, and the plan says so."""
        if not self.runtimes_known:
            self.notes.append("The project's Cloud Run services or jobs could not be read, so `auto` is not known in full: no runtime "
                              "account's acting right is taken away in this run. Run it again once gcloud can read them.")
            return
        accounts = self._read("the project's service accounts (who may still act as them)",
                              self.g("iam", "service-accounts", "list", "--format=json"))
        if not isinstance(accounts, list):
            self.notes.append("The project's service accounts could not be read: no runtime account's acting right is taken away in this run.")
            return
        keep = set(runtimes)
        for account in sorted({str(a.get("email") or "") for a in accounts if isinstance(a, dict)} - keep - {""}):
            policy = self._read(f"who may act as {account}", self.g("iam", "service-accounts", "get-iam-policy", account, "--format=json")) or {}
            given = [b for b in policy.get("bindings") or [] if b.get("role") == "roles/iam.serviceAccountUser" and member in (b.get("members") or [])]
            if any(not b.get("condition") for b in given):
                self.steps.append((f"stop it making Cloud Run revisions as {account} (roles.run_as no longer gives it)",
                                   self.g("iam", "service-accounts", "remove-iam-policy-binding", account, "--role=roles/iam.serviceAccountUser",
                                          f"--member={member}", "--format=none")))
            elif given:
                self.notes.append(f"It may act as {account} under a condition (roles/iam.serviceAccountUser), which roles.run_as does not give. "
                                  "Left as it is; take it away in the console.")

    def _contacts(self, wanted: list) -> None:
        """The project's essential contacts the file lists: made, or their
        categories brought to the file's. Contacts it does not list are left."""
        if not wanted:
            return
        have = self._read("the project's essential contacts", self.g("essential-contacts", "list", "--format=json"))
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

    def _event(self, entry: dict, member: str) -> None:
        """One `roles.events` entry: its topic, the sender's publish right, its
        subscription and, for an alert topic, its notification channel (the
        subscriber's right comes with roles.subscriptions)."""
        p = self.project
        topic, sub = entry["topic"], entry["subscription"]
        if self._read(f"the event topic {topic}", self.g("pubsub", "topics", "describe", topic, "--format=json")) is None:
            self.steps.append((f"make the event topic {topic}", self.g("pubsub", "topics", "create", topic)))
        sender = SENDERS[entry["sender"]].format(number=self.number)
        policy = self._read(f"who may publish to {topic}", self.g("pubsub", "topics", "get-iam-policy", topic, "--format=json")) or {}
        if not any(b.get("role") == "roles/pubsub.publisher" and sender in (b.get("members") or []) for b in policy.get("bindings") or []):
            self.steps.append((f"let {sender.split(':', 1)[1]} publish to {topic} (and nobody new else)",
                               self.g("pubsub", "topics", "add-iam-policy-binding", topic, f"--member={sender}", "--role=roles/pubsub.publisher",
                                      "--format=none")))
        if self._read(f"the subscription {sub}", self.g("pubsub", "subscriptions", "describe", sub, "--format=json")) is None:
            self.steps.append((f"make the subscription {sub} on {topic} (7 days, never expiring)",
                               self.g("pubsub", "subscriptions", "create", sub, f"--topic={topic}", "--ack-deadline=60",
                                      "--message-retention-duration=7d", "--expiration-period=never")))
        if entry.get("channel"):
            full = f"projects/{p}/topics/{topic}"
            channels = self._read("the alerts' notification channels",
                                  self.g("beta", "monitoring", "channels", "list", '--filter=type="pubsub"', "--format=json"))
            found = [c for c in channels if isinstance(c, dict) and (c.get("labels") or {}).get("topic") == full] if isinstance(channels, list) else []
            if not found:
                self.steps.append((f"make the alerts' Pub/Sub notification channel to {topic} (the broker adds it to the alerting policies)",
                                   self.g("beta", "monitoring", "channels", "create", f"--display-name={CHANNEL_NAME}", "--type=pubsub",
                                          f"--channel-labels=topic={full}")))


def _runtime_of(item: dict, job: bool) -> str:
    spec = (item.get("spec") or {}).get("template") or {}
    if job:
        spec = (spec.get("spec") or {}).get("template") or {}
    return str((spec.get("spec") or {}).get("serviceAccountName") or "")


def apply(plan: Plan, say) -> None:
    """Each step in order, with the public keys in a file of their own for the provider's."""
    with tempfile.TemporaryDirectory(prefix="bromigos-gcloud-") as tmp:
        jwks_path = os.path.join(tmp, "jwks.json")
        with open(jwks_path, "w", encoding="utf-8") as handle:
            json.dump(plan.jwks, handle)
        for n, (words, argv) in enumerate(plan.steps, 1):
            argv = [a.replace("{jwks}", jwks_path) for a in argv]
            say(f"  working: {words}")              # a slow step is seen to be under way
            status, _out, err = plan.run(argv)
            if status != 0:
                left = len(plan.steps) - n
                raise Problem(f"step {n}, {words}, failed. gcloud said: {said(err) or 'nothing'}. {left} step(s) not made; run the command again once it is fixed "
                              "(it reads what is there and goes on).", 3)
            say(f"  done: {words}")


def record(path: str, doc: dict, plan: Plan) -> dict:
    """The company's file with what the broker needs, connected."""
    broker = doc["broker"]
    broker.update(project=plan.project, project_number=plan.number, pool=plan.pool, provider=plan.provider, service_account=plan.email,
                  jwks_kids=plan.kids, held=False)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(doc, handle, indent=2)
        handle.write("\n")
    return doc


def pull_request(run, lab_repo: str, path: str, company: str, plan: Plan) -> str:
    """A branch, one commit and the lab repository's pull request; its address, or ''."""
    branch = f"gcp-connect-{company}"
    rel = os.path.relpath(path, lab_repo)
    title = f"{company}: its Google Cloud identity is connected ({plan.project})"
    body = (f"`bromigos connect gcloud --company {company} --project {plan.project}` made the company's Google Cloud identity and recorded it "
            f"here: project number {plan.number}, service account `{plan.email}`, the lab's key ids {', '.join(plan.kids)}. Merging this gives "
            "the account broker's pod its projected token, and the identity works.")
    for argv in (["git", "-C", lab_repo, "checkout", "-B", branch], ["git", "-C", lab_repo, "add", rel],
                 ["git", "-C", lab_repo, "commit", "-m", title, "--", rel], ["git", "-C", lab_repo, "push", "-u", "origin", branch, "--force-with-lease"]):
        status, _out, err = run(argv)
        if status != 0:
            raise Problem(f"the file is written but the pull request was not opened ({argv[3] if len(argv) > 3 else argv[0]}: {said(err)}): "
                          f"commit {rel} and open it yourself", 5)
    status, out, err = run(["gh", "pr", "create", "--repo", _origin(run, lab_repo), "--head", branch, "--title", title, "--body", body])
    if status != 0:
        raise Problem(f"the branch {branch} is pushed but gh could not open the pull request: {said(err)}", 5)
    return out.strip().splitlines()[-1] if out.strip() else ""


def _origin(run, lab_repo: str) -> str:
    status, out, _err = run(["git", "-C", lab_repo, "remote", "get-url", "origin"])
    found = re.search(r"github\.com[:/]([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?$", out.strip()) if status == 0 else None
    if not found:
        raise Problem("the lab repository's origin is not a GitHub repository", 5)
    return found.group(1)


def show(run, doc: dict, project: str) -> list:
    """What the identity may do now, by Google's own answers (read-only)."""
    email = f"{doc['setup']['service_account']}@{project}.iam.gserviceaccount.com"
    member = f"serviceAccount:{email}"
    lines = [f"{email}:"]
    policy = _json(run, ["gcloud", "projects", "get-iam-policy", project, "--format=json", f"--billing-project={project}"])
    if policy is None:
        raise Problem(f"gcloud could not read {project}'s access. gcloud said: {last_error() or 'nothing'}. Is this computer's gcloud signed in "
                      "as one of its owners? `gcloud auth login --force` signs in again.", 3)
    roles = sorted({b.get("role") for b in policy.get("bindings") or [] if member in (b.get("members") or [])})
    lines.append("  roles on the project: " + (", ".join(roles) if roles else "none"))
    act = (doc.get("roles") or {}).get("act") or {}
    if act:
        role = _json(run, ["gcloud", "iam", "roles", "describe", act["id"], f"--project={project}", f"--billing-project={project}", "--format=json"])
        perms = sorted((role or {}).get("includedPermissions") or [])
        lines.append(f"  its acts ({act['id']}): " + (", ".join(perms) if perms else "the custom role is not there"))
    sa_policy = _json(run, ["gcloud", "iam", "service-accounts", "get-iam-policy", email, f"--project={project}", f"--billing-project={project}",
                            "--format=json"]) or {}
    users = sorted({m for b in sa_policy.get("bindings") or [] if b.get("role") == "roles/iam.workloadIdentityUser" for m in b.get("members") or []})
    lines.append("  who may act as it: " + (", ".join(users) if users else "nobody"))
    keys = _json(run, ["gcloud", "iam", "service-accounts", "keys", "list", f"--iam-account={email}", f"--project={project}", f"--billing-project={project}",
                       "--managed-by=user", "--format=json"]) or []
    lines.append("  keys: none (workload identity only)" if not keys else f"  keys: {len(keys)} user-managed key(s): remove them, nothing needs one")
    lines.append("To change what it may do: change the company's file in the lab's repository, then run this command without --show.")
    return lines
