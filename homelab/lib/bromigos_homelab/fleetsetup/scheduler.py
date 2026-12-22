"""Verify the selected repository before explicitly starting its existing scheduler."""
import hashlib
import json
import os
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from urllib.parse import quote

from bromigos_homelab.business import manifest, render_github
from bromigos_homelab.business.render_lab import LabSite

from .config import SetupConfig, SetupError
from .githubaccounts import api_id
from .operations import run
from .release import load
from .repositoryapi import ENVIRONMENTS, require_environment
from .result import Result
from .snapshot import fingerprint


@dataclass(frozen=True, slots=True)
class Scheduler:
    repository: str
    blockers: tuple[str, ...]
    enabled: bool
    witnessed: bool
    head: str


def _api(path: str) -> dict:
    # github.com by name, as every policy check reads it (repositoryapi): never another host GH_HOST names.
    value = json.loads(run(['gh', 'api', '--hostname', 'github.com', path], timeout=15))
    if not isinstance(value, dict):
        raise SetupError('GitHub returned an invalid response.')
    return value


def _blob(payload: bytes) -> str:
    return hashlib.sha1(b'blob ' + str(len(payload)).encode() + b'\0' + payload).hexdigest()


def inspect(config: SetupConfig) -> Scheduler:
    company = manifest.load(config.company_manifest)
    release = load(config.runtime_bundle)
    repository = company['github']['org'] + '/' + company['github']['control_repo']['name']
    blockers: list[str] = []
    if release.control_repo != repository:
        return Scheduler(repository, ('Release repository differs from the company.',), False, False, '')
    engine = config.runtime_bundle / 'engine'
    if not engine.is_dir() or not (engine / '.engine.json').is_file() or not (engine / '.github/workflows/heartbeat.yml').is_file():
        blockers.append('The runtime bundle has no reviewed engine source inventory; install a verified engine release before activation.')
    try:
        repo = _api('repos/' + repository)
        if (api_id(repo['id']) != str(company['github']['control_repo']['id']) or api_id(repo['owner']['id']) != str(company['github']['org_id'])
                or repo['default_branch'] != company['github']['control_repo']['default_branch']):
            raise SetupError('The authenticated GitHub repository identity differs from the company manifest.')
        if not repo.get('permissions', {}).get('admin'):
            raise SetupError('Sign in with your own GitHub account with administration access to the selected control repository.')
        for environment in ENVIRONMENTS:
            require_environment(repository, repo['default_branch'], environment)
            secrets = _api(f'repos/{repository}/environments/{environment}/secrets?per_page=100')
            if (type(secrets.get('total_count')) is not int or not 0 <= secrets['total_count'] <= 100
                    or not isinstance(secrets.get('secrets'), list) or secrets['total_count'] != len(secrets['secrets'])):
                raise SetupError('Agent environment secret inventory exceeds the bounded verification limit or is invalid.')
            names = {row['name'] for row in secrets['secrets']}
            if not {'AGENT_APP_ID', 'AGENT_APP_PRIVATE_KEY'} <= names:
                raise SetupError(f'Publish your agent App ID and private key to the protected {environment} environment before activation.')
        branch = quote(repo['default_branch'], safe='')
        head = _api(f'repos/{repository}/commits/{branch}')['sha']
        tree = _api(f'repos/{repository}/git/trees/{head}?recursive=1')
        if tree.get('truncated'):
            raise SetupError('GitHub source inventory was truncated; activation cannot verify this repository.')
        remote = {row['path']: row['sha'] for row in tree['tree'] if row['type'] == 'blob'}
        remote_modes = {row['path']: row.get('mode') for row in tree['tree'] if row['type'] == 'blob'}
        if engine.is_dir():
            marker = json.loads((engine / '.engine.json').read_text())
            if marker.get('commit') != release.source_commit:
                raise SetupError('Engine provenance differs from the reviewed runtime source.')
            for path in engine.rglob('*'):
                if path.is_file() and (remote.get(path.relative_to(engine).as_posix()) != _blob(path.read_bytes())
                        or remote_modes.get(path.relative_to(engine).as_posix()) != ('100755' if path.stat().st_mode & 0o111 else '100644')):
                    blockers.append('The control repository differs from the reviewed engine source inventory.')
                    break
        site = LabSite(broker_url=f"http://fleet-broker.fleet-{company['id']}.svc.cluster.local:8080")
        rendered = render_github.render(company, site)
        if any(remote.get(path) != _blob(text.encode()) for path, text in rendered['files'].items()):
            blockers.append('Publish the rendered company settings to the exact control repository before activation.')
        variables = _api(f'repos/{repository}/actions/variables?per_page=100')
        if variables.get('total_count', 0) > 100:
            raise SetupError('Repository variable inventory exceeds the bounded verification limit.')
        actual = {row['name']: row['value'] for row in variables['variables']}
        if any(actual.get(key) != value for key, value in rendered['variables'].items()):
            blockers.append('Control repository runner and broker variables differ from the selected company.')
        enabled = actual.get('AGENTS_ENABLED') == 'true'
        runs = _api(f'repos/{repository}/actions/workflows/heartbeat.yml/runs?event=workflow_dispatch&status=completed&per_page=1')['workflow_runs']
        witnessed = False
        latest_age = (datetime.now(UTC) - datetime.fromisoformat(runs[0]['updated_at'])).total_seconds() if runs else -1
        max_age = 2 * company['limits']['tick_minutes'] * 60 + 300
        if runs and 0 <= latest_age <= max_age and runs[0].get('head_sha') == head and runs[0].get('conclusion') == 'success':
            jobs = _api(f"repos/{repository}/actions/runs/{runs[0]['id']}/jobs?per_page=100")['jobs']
            witnessed = any(job.get('conclusion') == 'success' and company['id'] + '-agents-timer' in job.get('labels', [])
                            and isinstance(job.get('runner_id'), int) and job['runner_id'] > 0 for job in jobs)
        return Scheduler(repository, tuple(blockers), enabled, witnessed, head)
    except (SetupError, OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        blockers.append(str(error) if isinstance(error, SetupError) else 'GitHub readiness response could not be verified.')
        return Scheduler(repository, tuple(blockers), False, False, '')


def activate(config: SetupConfig, expected: str) -> Result:
    from .health import status
    if os.geteuid() == 0:
        return Result(False, 'blocked', ('Activate as your signed-in desktop user, without administrator privileges.',))
    if not expected or fingerprint(config) != expected:
        return Result(False, 'blocked', ('Setup inputs changed; refresh status and review activation again.',))
    checked = status(config)
    if not checked.can_activate:
        return checked
    reviewed = inspect(config)
    if reviewed.blockers or fingerprint(config) != expected:
        return Result(False, 'blocked', reviewed.blockers or ('Setup inputs changed during activation review.',))
    company = manifest.load(config.company_manifest)
    branch = company['github']['control_repo']['default_branch']
    # GitHub's own default branch, read now, is the branch the switch acts on: a manifest changed since the review
    # cannot name another branch that happens to point at the same commit.
    if _api(f'repos/{reviewed.repository}').get('default_branch') != branch:
        return Result(False, 'blocked', ('The control repository default branch differs from the company manifest; review again.',))
    if _api(f'repos/{reviewed.repository}/commits/{quote(branch, safe='')}').get('sha') != reviewed.head:
        return Result(False, 'blocked', ('Control repository changed during review; refresh and review again.',))
    repo = 'github.com/' + reviewed.repository      # by host, as every check read it: never another GH_HOST names
    run(['gh', 'variable', 'set', 'AGENTS_ENABLED', '--repo', repo, '--body', 'true'])
    try:
        run(['gh', 'workflow', 'run', 'heartbeat.yml', '--repo', repo, '--ref', branch])
    except SetupError:
        run(['gh', 'variable', 'set', 'AGENTS_ENABLED', '--repo', repo, '--body', 'false'])
        raise
    return replace(checked, ok=True, state='starting', can_activate=False,
                   blockers=('Scheduler dispatched; refresh status after its isolated worker completes the heartbeat.',))
