import argparse
import base64
import hashlib
import json
import re
import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from bromigos_homelab.business import manifest, render_github
from bromigos_homelab.business.render_lab import LabSite

from . import repositoryapi as api
from .config import SetupConfig, SetupError, load
from .githubaccounts import api_id
from .release import load as release_load
from .result import Result


@dataclass(frozen=True, slots=True)
class File:
    path: str
    content: str
    mode: str

    def digest(self) -> str:
        data = self.content.encode()
        return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()


@dataclass(frozen=True, slots=True)
class Review:
    repository: str
    branch: str
    base: str
    tree: str
    fingerprint: str
    source_digest: str
    files: tuple[File, ...]
    variables: dict[str, str]
    existing_variables: frozenset[str]
    source_commit: str
    # The environments as this review read and judged them (repositoryapi.inventory): publication makes them from
    # this reading, which the fingerprint covers, never from another.
    environments: dict | None = None

    def result(self) -> Result:
        return Result(True, 'planned', fingerprint=self.fingerprint, control_repo=self.repository,
                      actions=(f'Publish engine {self.source_commit} over default-branch commit {self.base}.',
                               f'Publish {len(self.files)} changed files through a review pull request; keep unrelated repository files.',
                               'Keep AGENTS_ENABLED=false. Configure company variables and the default-branch agents environment.',
                               'Review and merge the pull request in GitHub, then refresh fleet status before activation.',
                               *(f'{name}={value}' for name, value in self.variables.items())))


def review(config: SetupConfig) -> Review:
    if os.geteuid() == 0:
        raise SetupError('Publish as your signed-in desktop user, without administrator privileges.')
    release = release_load(config.runtime_bundle)
    release_bytes = (config.runtime_bundle / 'release.json').read_bytes()
    company_bytes = config.company_manifest.read_bytes()
    company = manifest.loads(company_bytes.decode(), str(config.company_manifest))
    repository = company['github']['org'] + '/' + company['github']['control_repo']['name']
    if release.control_repo != repository:
        raise SetupError('The prepared runtime belongs to another control repository.')
    engine = config.runtime_bundle / 'engine'
    try:
        marker = json.loads((engine / '.engine.json').read_text())
        if marker.get('commit') != release.source_commit or not (engine / '.github/workflows/heartbeat.yml').is_file():
            raise SetupError('Prepare a reviewed engine inventory for this company before publication.')
        files = tuple(File(p.relative_to(engine).as_posix(), p.read_text(), '100755' if p.stat().st_mode & 0o111 else '100644')
                      for p in sorted(engine.rglob('*')) if p.is_file())
    except (OSError, ValueError) as error:
        raise SetupError('The compiled engine inventory contains missing, binary or generated files. Prepare a clean runtime again.') from error
    rendered = render_github.render(company, LabSite(broker_url=f"http://fleet-broker.fleet-{company['id']}.svc.cluster.local:8080"))
    inventory = {file.path: file for file in files}
    checksums = json.loads(release_bytes)['files']
    if any(hashlib.sha256(file.content.encode()).hexdigest() != checksums.get('engine/' + file.path) for file in files):
        raise SetupError('The runtime changed while its publication inventory was read. Prepare it again.')
    if any(path not in inventory or inventory[path].content != text for path, text in rendered['files'].items()):
        raise SetupError('The company changed after runtime preparation. Prepare its runtime again before publication.')
    repo = api.document('repos/' + repository)
    branch = company['github']['control_repo']['default_branch']
    if (api_id(repo.get('id')) != str(company['github']['control_repo']['id']) or not isinstance(repo.get('owner'), dict)
            or api_id(repo['owner'].get('id')) != str(company['github']['org_id']) or repo.get('default_branch') != branch):
        raise SetupError('The authenticated repository identity differs from the selected company.')
    if not isinstance(repo.get('permissions'), dict) or repo['permissions'].get('admin') is not True:
        raise SetupError('Your GitHub account needs administration access to this exact control repository.')
    base = api.head(repository, branch)
    tree = api.document(f'repos/{repository}/git/trees/{base}?recursive=1')
    if tree.get('truncated') or not isinstance(tree.get('tree'), list) or len(tree['tree']) > 20000:
        raise SetupError('The repository tree is incomplete or exceeds the bounded publication inventory.')
    remote = {row['path']: row for row in tree['tree'] if isinstance(row, dict) and isinstance(row.get('path'), str)}
    if '.engine.json' in remote:
        old = api.document(f'repos/{repository}/git/blobs/{api.sha(remote[".engine.json"].get("sha"))}')
        try:
            previous = json.loads(base64.b64decode(old['content']))
        except (KeyError, ValueError, TypeError) as error:
            raise SetupError('The existing engine marker cannot be verified.') from error
        if previous.get('commit') != release.source_commit:
            raise SetupError('This repository has another engine revision. Use business engine take to review its upgrade before fleet publication.')
    for file in files:
        if file.path in rendered['files'] and file.path in remote and remote[file.path].get('sha') != file.digest():
            raise SetupError(f'{file.path} already has different company settings. Adopt that repository and prepare a matching manifest first.')
        for path in (Path(file.path), *Path(file.path).parents):
            row = remote.get(path.as_posix())
            if row and (row.get('type') != ('blob' if path.as_posix() == file.path else 'tree') or row.get('mode') in ('120000', '160000')):
                raise SetupError('A managed engine path conflicts with an existing directory, link or submodule; no files were changed.')
    variables = api.rows(api.document(f'repos/{repository}/actions/variables?per_page=100'), 'variables')
    actual = {row['name']: row['value'] for row in variables}
    if actual.get('AGENTS_ENABLED') not in (None, 'false'):
        raise SetupError('This control repository already has an active scheduler. Stop it explicitly before preparing publication.')
    # The fingerprint takes the very answers the environments were judged on (one reading, every answer checked).
    found = api.inventory(repository, branch)
    settings = {name: None if state == 'missing' else {'environment': environment, 'policies': policies}
                for name, (state, environment, policies) in found.items()}
    environment, policies = settings['agents'] and settings['agents']['environment'], settings['agents'] and settings['agents']['policies']
    desired = {'AGENTS_ENABLED': 'false', **rendered['variables']}
    digest = hashlib.sha256(company_bytes + release_bytes)
    digest.update(json.dumps({'repo': repository, 'base': base, 'variables': desired, 'branch': branch}, sort_keys=True).encode())
    for file in files:
        digest.update(json.dumps([file.path, file.mode, file.content]).encode())
    source_digest = digest.hexdigest()
    digest.update(json.dumps({'variables': {key: actual.get(key) for key in desired}, 'environment': environment, 'policies': policies,
                              'environments': settings}, sort_keys=True).encode())
    changed = tuple(file for file in files if remote.get(file.path, {}).get('sha') != file.digest() or remote.get(file.path, {}).get('mode') != file.mode)
    return Review(repository, branch, base, api.sha(tree.get('sha')), digest.hexdigest(), source_digest, changed, desired, frozenset(actual),
                  release.source_commit, found)


def publish(config: SetupConfig, expected: str) -> Result:
    checked = review(config)
    if not expected or checked.fingerprint != expected:
        raise SetupError('The company, source or repository head changed. Review publication again.')
    prefix = 'repos/' + checked.repository
    if api.head(checked.repository, checked.branch) != checked.base:
        raise SetupError('The default branch moved. Review publication again before changing repository settings.')
    for name, value in checked.variables.items():
        method = 'PATCH' if name in checked.existing_variables else 'POST'
        endpoint = prefix + '/actions/variables' + ('/' + name if method == 'PATCH' else '')
        api.request(endpoint, method, {'name': name, 'value': value})
    api.create_environments(checked.repository, checked.branch, checked.environments)
    if not checked.files:
        return Result(True, 'configured', control_repo=checked.repository,
                      actions=('The reviewed source is already published. Refresh status; the scheduler remains disabled.',))
    tree_sha = api.create_tree(checked.repository, checked.tree, [
        {'path': file.path, 'mode': file.mode, 'type': 'blob', 'content': file.content} for file in checked.files])
    branch = 'bromigos/fleet-' + checked.source_digest[:24]
    refs = api.collection(prefix + '/git/matching-refs/heads/' + quote(branch, safe=''))
    if refs:
        if len(refs) != 1 or refs[0].get('ref') != 'refs/heads/' + branch:
            raise SetupError('The publication branch has conflicting references; review it in GitHub.')
        commit_sha = api.sha(refs[0]['object']['sha'])
        commit = api.document(prefix + '/git/commits/' + commit_sha)
        if commit.get('tree', {}).get('sha') != tree_sha or [p.get('sha') for p in commit.get('parents', [])] != [checked.base]:
            raise SetupError('The review branch was changed by another writer; it will not be overwritten.')
    else:
        commit = api.document(prefix + '/git/commits', 'POST', {'message': 'Prepare reviewed company fleet', 'tree': tree_sha, 'parents': [checked.base]})
        commit_sha = api.sha(commit.get('sha'))
        if api.head(checked.repository, checked.branch) != checked.base:
            raise SetupError('The default branch moved during publication. Review a fresh plan.')
        api.document(prefix + '/git/refs', 'POST', {'ref': 'refs/heads/' + branch, 'sha': commit_sha})
    owner = checked.repository.split('/')[0]
    current = api.document(prefix + '/git/ref/heads/' + quote(branch, safe=''))
    if current.get('object', {}).get('sha') != commit_sha:
        raise SetupError('The review branch changed during publication. Inspect it before retrying.')
    pulls = api.collection(prefix + '/pulls?state=all&per_page=100&head=' + quote(owner + ':' + branch, safe=''))
    if pulls:
        if len(pulls) != 1 or pulls[0].get('head', {}).get('sha') != commit_sha or pulls[0].get('state') != 'open':
            raise SetupError('The previous publication pull request is closed or changed. Review its result in GitHub before continuing.')
        number = api_id(pulls[0].get('number'))
    else:
        pull = api.document(prefix + '/pulls', 'POST', {'title': 'Prepare this company fleet', 'head': branch, 'base': checked.branch,
            'body': 'Publish the locally reviewed engine and company settings. Unrelated repository files are retained. '
                    'The scheduler remains disabled. Review and merge this pull request, then refresh fleet status before activation.'})
        number = api_id(pull.get('number'))
    return Result(True, 'configured', control_repo=checked.repository,
                  actions=(f'https://github.com/{checked.repository}/pull/{number}',
                           'Review and merge this pull request, then refresh fleet status. The scheduler is disabled.'))


def environments(repository: str, apply: bool) -> Result:
    """The control repository's protected environments (repositoryapi.ENVIRONMENTS): each one's state, and with `apply`
    each missing one made, with its default-branch policy, before any secret can be published to it. For a fleet
    that already runs, where publication refuses an active scheduler; changes nothing else. Your own GitHub login."""
    if not re.fullmatch(r'[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}', repository or ''):
        raise SetupError('Name the control repository as OWNER/NAME.')
    repo = api.document('repos/' + repository)
    branch = repo.get('default_branch')
    if not isinstance(branch, str) or not branch or not repo.get('permissions', {}).get('admin'):
        raise SetupError('Sign in with your own GitHub account with administration access to the control repository.')
    found = api.inventory(repository, branch)
    states = {name: state for name, (state, _, _) in found.items()}
    if apply:
        api.create_environments(repository, branch, found)      # from this reading, never a second one
        states = {name: state for name, (state, _, _) in api.inventory(repository, branch).items()}
    actions = tuple(f'{name}: {state}' for name, state in states.items())
    ready = all(state == 'ready' for state in states.values())
    # With --apply, done only if every environment is ready when read again; otherwise not ok (a nonzero exit).
    return Result(ready or not apply, 'configured' if ready else 'planned', control_repo=repository,
                  actions=actions + (() if ready else ('Run again with --apply to make the missing environments, default branch only.',)))


def add_parser(commands) -> None:
    parser = commands.add_parser('repository', help='Review and publish prepared fleet source to your own control repository')
    operations = parser.add_subparsers(dest='repository_operation', required=True)
    envs = operations.add_parser('environments', help='Make the protected agents and agents-write environments, default branch only')
    envs.add_argument('--repo', required=True)
    envs.add_argument('--apply', action='store_true')
    envs.add_argument('--json', action='store_true')
    links = operations.add_parser('app-links', help='Show GitHub creation and installation pages for your own App')
    for field in ('org', 'slug'):
        links.add_argument('--' + field, required=True)
    links.add_argument('--role', choices=('runner', 'agent'), required=True)
    links.add_argument('--json', action='store_true')
    for operation in ('plan', 'publish'):
        command = operations.add_parser(operation)
        command.add_argument('file', type=Path)
        command.add_argument('--json', action='store_true')
        if operation == 'publish':
            command.add_argument('--expected-plan', required=True)


def run(args: argparse.Namespace) -> Result:
    try:
        if args.repository_operation == 'environments':
            return environments(args.repo, args.apply)
        if args.repository_operation == 'app-links':
            from .repositorylinks import links
            return links(args.org, args.slug, args.role)
        config = load(args.file)
        return publish(config, args.expected_plan) if args.repository_operation == 'publish' else review(config).result()
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise SetupError('Repository inputs or GitHub response could not be verified; no activation was performed.') from error
