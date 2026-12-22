"""Verify a user's GitHub App key before importing encrypted runner credentials."""
import argparse
import base64
import hashlib
import json
import os
import pwd
import stat
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from bromigos_homelab import secretstore
from bromigos_homelab.business import manifest

from .config import SetupError
from .operations import run as command_run
from .result import Result


@dataclass(frozen=True, slots=True)
class AppKey:
    company: Path
    pem: Path
    role: str


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise SetupError('GitHub App verification refused an HTTP redirect.')


def _get(endpoint: str, token: str) -> dict:
    request = urllib.request.Request('https://api.github.com/' + endpoint, headers={
        'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json',
        'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'bromigos-fleet'})
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=15) as response:
            payload = response.read(1048577)
        if len(payload) > 1048576:
            raise SetupError('GitHub App response exceeded its size limit.')
        value = json.loads(payload)
        if not isinstance(value, dict):
            raise SetupError('GitHub App response was not an object.')
        return value
    except (OSError, ValueError) as error:
        raise SetupError('GitHub could not verify this App key and installation; check the selected App and its permissions.') from error


def read_key(path: Path) -> bytes:
    try:
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), 'rb') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077:
                raise SetupError('The App PEM must be a regular private file; set its permissions to 600.')
            owner = int(os.environ.get('PKEXEC_UID', os.environ.get('SUDO_UID', str(os.getuid()))))
            if info.st_uid != owner:
                raise SetupError('Select an App key owned by your signed-in operating-system user.')
            payload = stream.read(16385)
        if len(payload) > 16384 or b'PRIVATE KEY-----' not in payload:
            raise SetupError('Select the RSA private-key PEM downloaded from your own GitHub App.')
        payload.decode('ascii')
        return payload
    except (OSError, ValueError) as error:
        raise SetupError('Cannot read the selected private App key.') from error


def jwt(key: bytes, app_id: int) -> str:
    def encoded(value: bytes) -> str:
        return base64.urlsafe_b64encode(value).rstrip(b'=').decode()
    now = int(time.time())
    message = encoded(b'{"alg":"RS256","typ":"JWT"}') + '.' + encoded(json.dumps({'iat': now - 60, 'exp': now + 300, 'iss': str(app_id)}).encode())
    descriptor = os.memfd_create('fleet-app-key', os.MFD_CLOEXEC)
    try:
        os.write(descriptor, key)
        os.lseek(descriptor, 0, os.SEEK_SET)
        result = subprocess.run(['openssl', 'dgst', '-sha256', '-sign', f'/proc/self/fd/{descriptor}'],
                                input=message.encode(), capture_output=True, timeout=15, check=False, pass_fds=(descriptor,))
        if result.returncode:
            raise SetupError('The selected file is not a usable unencrypted RSA App private key.')
        return message + '.' + encoded(result.stdout)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise SetupError('OpenSSL could not sign the GitHub App verification request.') from error
    finally:
        os.close(descriptor)



def _owner_read(endpoint: str) -> dict:
    uid = os.getuid()
    if os.geteuid() == 0:
        value = os.environ.get('PKEXEC_UID', os.environ.get('SUDO_UID', ''))
        if not value.isdigit() or int(value) == 0:
            raise SetupError('Run App import from your own signed-in desktop user through sudo or pkexec.')
        uid = int(value)
    try:
        person = pwd.getpwuid(uid)
        command = ['/usr/bin/gh', 'api', '--hostname', 'github.com', '--method', 'GET', endpoint]
        environment = {'PATH': '/usr/bin:/bin', 'HOME': person.pw_dir, 'USER': person.pw_name,
                       'XDG_RUNTIME_DIR': f'/run/user/{uid}', 'DBUS_SESSION_BUS_ADDRESS': f'unix:path=/run/user/{uid}/bus'}
        options = {'user': uid, 'group': person.pw_gid, 'extra_groups': []} if os.geteuid() == 0 else {}
        result = subprocess.run(command, check=False, env=environment, capture_output=True, text=True, timeout=20, **options)
        if result.returncode or len(result.stdout) > 1048576:
            raise SetupError('Sign in to GitHub as the owner of your selected organisation before importing its App key.')
        value = json.loads(result.stdout)
        if not isinstance(value, dict):
            raise SetupError('GitHub identity response was invalid.')
        return value
    except (OSError, KeyError, ValueError, subprocess.TimeoutExpired) as error:
        raise SetupError('Cannot verify your own GitHub identity for App import.') from error


def api_id(value: object) -> str:
    if type(value) is not int or value <= 0:
        raise SetupError('GitHub returned an invalid immutable identity.')
    return str(value)

def verify(request: AppKey) -> tuple[Result, dict[str, str | int]]:
    raw_company = request.company.read_bytes()
    company = manifest.loads(raw_company.decode('utf-8'), str(request.company))
    app = company['github'].get(request.role + '_app', {})
    if request.role not in ('runner', 'agent') or not app.get('app_id') or not app.get('installation_id') or app.get('shared_lab_app'):
        raise SetupError('Select your own verified App identity in the company manifest first.')
    key = read_key(request.pem)
    repository = company['github']['org'] + '/' + company['github']['control_repo']['name']
    repo = _owner_read('repos/' + repository)
    member = _owner_read('user/memberships/orgs/' + company['github']['org'])
    owner = repo.get('owner')
    if (api_id(repo.get('id')) != str(company['github']['control_repo']['id']) or not isinstance(owner, dict)
            or api_id(owner.get('id')) != str(company['github']['org_id']) or member.get('state') != 'active' or member.get('role') != 'admin'):
        raise SetupError('Your GitHub login does not own the exact company repository and organisation.')
    token = jwt(key, app['app_id'])
    identity = _get('app', token)
    install = _get(f"app/installations/{app['installation_id']}", token)
    repository = company['github']['org'] + '/' + company['github']['control_repo']['name']
    scope = _get(f'repos/{repository}/installation', token)
    account = install.get('account')
    if not isinstance(account, dict):
        raise SetupError('GitHub returned an invalid installation owner.')
    if (api_id(identity.get('id')) != str(app['app_id']) or identity.get('slug') != app['slug']
            or api_id(install.get('id')) != str(app['installation_id']) or api_id(install.get('app_id')) != str(app['app_id'])
            or api_id(account.get('id')) != str(company['github']['org_id'])
            or install.get('suspended_at') or api_id(scope.get('id')) != str(app['installation_id'])):
        raise SetupError('This private key or installation belongs to a different App, organisation or repository.')
    required = {'organization_self_hosted_runners': 'write'} if request.role == 'runner' else {
        'contents': 'write', 'issues': 'write', 'pull_requests': 'write', 'checks': 'read', 'actions': 'read', 'statuses': 'read', 'metadata': 'read'}
    permissions = install.get('permissions', {})
    if not isinstance(permissions, dict) or any(permissions.get(name) not in (('read', 'write') if level == 'read' else ('write',)) for name, level in required.items()):
        raise SetupError('The App installation lacks the required ' + request.role + ' permissions.')
    if request.role == 'agent' and permissions.get('workflows') not in (None, 'none'):
        raise SetupError('The agent App must not have workflow-file write access.')
    if request.company.read_bytes() != raw_company:
        raise SetupError('The company manifest changed during App verification; check again.')
    digest = hashlib.sha256(raw_company + key + request.role.encode()).hexdigest()
    result = Result(True, 'planned', fingerprint=digest, control_repo=repository,
                    actions=(f"Verified {request.role} App {app['slug']} for {repository}.",))
    return result, {'github_app_id': app['app_id'], 'github_app_installation_id': app['installation_id'], 'github_app_private_key': key.decode()}


def import_runner(request: AppKey, expected: str) -> Result:
    if os.geteuid() != 0:
        raise SetupError('Importing the runner key into encrypted system storage needs administrator privileges.')
    raw_company = request.company.read_bytes()
    checked, credential = verify(request)
    if hashlib.sha256(raw_company + str(credential['github_app_private_key']).encode() + request.role.encode()).hexdigest() != checked.fingerprint:
        raise SetupError('The company changed during import; verify it again.')
    if request.role != 'runner' or not expected or checked.fingerprint != expected:
        raise SetupError('App inputs changed or were not reviewed; run github-app check again.')
    company = manifest.loads(raw_company.decode('utf-8'), str(request.company))
    name = 'fleet/' + company['id'] + '-runner-app'
    if company['github']['runner_app'].get('secret') != 'local:' + name:
        raise SetupError('The runner App secret must reference local:fleet/<company-id>-runner-app.')
    try:
        secretstore.open_store(config={'backend': 'local'}).put(name, json.dumps(credential))
    except secretstore.SecretError as error:
        raise SetupError('The verified runner App could not be saved to encrypted local storage.') from error
    return Result(True, 'configured', fingerprint=checked.fingerprint, control_repo=checked.control_repo,
                  actions=('Verified runner App saved in encrypted local storage.',))



def publish_agent(request: AppKey, expected: str) -> Result:
    if os.geteuid() == 0:
        raise SetupError('Publish the agent App secrets as your signed-in desktop user, without administrator privileges.')
    raw_company = request.company.read_bytes()
    checked, credential = verify(request)
    if request.role != 'agent' or not expected or checked.fingerprint != expected:
        raise SetupError('Agent App inputs changed or were not reviewed; run github-app check --role agent again.')
    # The manifest's very bytes the verified fingerprint covers (as import_runner holds them): never a second reading.
    if hashlib.sha256(raw_company + str(credential['github_app_private_key']).encode() + request.role.encode()).hexdigest() != checked.fingerprint:
        raise SetupError('The company changed during publication; verify it again.')
    from .repositoryapi import ENVIRONMENTS, create_environments, require_environments
    branch = _owner_read('repos/' + checked.control_repo).get('default_branch')
    expected = manifest.loads(raw_company.decode('utf-8'), str(request.company))['github']['control_repo'].get('default_branch')
    # The branch the reviewed company manifest names, and GitHub's now, the same: the key goes only where it was reviewed to.
    if not isinstance(branch, str) or not branch or branch != expected:
        raise SetupError('The control repository\'s default branch is not the one the company manifest names; nothing was published.')
    # Both protected environments first (made, default branch only, where one is missing), then the secrets into each:
    # never into one whose policy was not checked.
    create_environments(checked.control_repo, branch)
    require_environments(checked.control_repo, branch)
    for environment in ENVIRONMENTS:
        for name, value in (('AGENT_APP_ID', str(credential['github_app_id'])), ('AGENT_APP_PRIVATE_KEY', credential['github_app_private_key'])):
            try:
                # The repository on github.com by name, as every policy check read it: never another host GH_HOST names.
                command_run(['/usr/bin/gh', 'secret', 'set', name, '--repo', 'github.com/' + checked.control_repo, '--env', environment],
                            str(value), timeout=30)
            except SetupError as error:
                raise SetupError(f'Agent App secret publication did not complete; review the {environment} environment secrets before retrying.') from error
    return Result(True, 'configured', control_repo=checked.control_repo,
                  actions=('Verified agent App secrets published only to the protected agents and agents-write environments; '
                           'the scheduler remains unchanged.',))

def add_parser(commands) -> None:
    parser = commands.add_parser('github-app', help='Verify your own App PEM and import runner credentials')
    operations = parser.add_subparsers(dest='app_operation', required=True)
    for operation in ('check', 'import-runner', 'publish-agent'):
        command = operations.add_parser(operation)
        command.add_argument('company', type=Path)
        command.add_argument('--key-file', type=Path, required=True)
        command.add_argument('--role', choices=('runner', 'agent'), default='agent' if operation == 'publish-agent' else 'runner')
        command.add_argument('--json', action='store_true')
        if operation in ('import-runner', 'publish-agent'):
            command.add_argument('--expected-plan', required=True)


def run(args: argparse.Namespace) -> Result:
    request = AppKey(args.company, args.key_file, args.role)
    match args.app_operation:
        case 'check':
            return verify(request)[0]
        case 'import-runner':
            return import_runner(request, args.expected_plan)
        case 'publish-agent':
            return publish_agent(request, args.expected_plan)
        case _:
            raise SetupError('Unknown App operation.')
