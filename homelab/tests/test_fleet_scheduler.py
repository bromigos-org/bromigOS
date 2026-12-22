import pytest
import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from bromigos_homelab.business import manifest, render_github
from bromigos_homelab.business.render_lab import LabSite
from bromigos_homelab.fleetsetup import scheduler
from bromigos_homelab.fleetsetup.config import SetupConfig

COMPANY = Path(__file__).parent / 'fixtures/business/example-co.yaml'


def git_blob(data: bytes) -> str:
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()


def test_reviewed_source_and_company_binding_reject_remote_drift(monkeypatch, tmp_path: Path) -> None:
    company = manifest.load(COMPANY)
    engine = tmp_path / 'engine'
    (engine / '.github/workflows').mkdir(parents=True)
    (engine / '.engine.json').write_text(json.dumps({'commit': 'a' * 40}))
    (engine / '.github/workflows/heartbeat.yml').write_text('reviewed engine heartbeat\n')
    rendered = render_github.render(company, LabSite(broker_url='http://fleet-broker.fleet-example-co.svc.cluster.local:8080'))
    files = {path.relative_to(engine).as_posix(): path.read_bytes() for path in engine.rglob('*') if path.is_file()}
    files.update({path: value.encode() for path, value in rendered['files'].items()})
    tree = [{'path': path, 'sha': git_blob(value), 'type': 'blob', 'mode': '100644'} for path, value in files.items()]
    repository = company['github']['org'] + '/' + company['github']['control_repo']['name']
    monkeypatch.setattr(scheduler, 'load', lambda path: SimpleNamespace(control_repo=repository, source_commit='a' * 40))
    runs = []
    secret_names = ['AGENT_APP_ID', 'AGENT_APP_PRIVATE_KEY']
    write_secret_names = ['AGENT_APP_ID', 'AGENT_APP_PRIVATE_KEY']
    miscount = [None]
    environment_ok = True
    checked = []
    def require_environment(repository, branch, name='agents'):
        checked.append(name)
        if not environment_ok:
            raise scheduler.SetupError('agents environment policy does not restrict the default branch')
    monkeypatch.setattr(scheduler, 'require_environment', require_environment)
    def api(path):
        if '/environments/agents-write/secrets?' in path:
            count = len(write_secret_names) if miscount[0] is None else miscount[0]
            return {'total_count': count, 'secrets': [{'name': name} for name in write_secret_names]}
        if '/environments/agents/secrets?' in path:
            return {'total_count': len(secret_names), 'secrets': [{'name': name} for name in secret_names]}
        if '/git/trees/' in path:
            return {'tree': tree, 'truncated': False}
        if '/commits/' in path:
            return {'sha': 'b' * 40}
        if '/actions/variables' in path:
            return {'total_count': len(rendered['variables']), 'variables': [{'name': key, 'value': value} for key, value in rendered['variables'].items()]}
        if '/runs?' in path:
            return {'workflow_runs': runs}
        if '/jobs?' in path:
            return {'jobs': [{'conclusion': 'success', 'labels': ['example-co-agents-timer'], 'runner_id': 123}]}
        return {'id': int(company['github']['control_repo']['id']), 'owner': {'id': int(company['github']['org_id'])},
                'default_branch': company['github']['control_repo']['default_branch'], 'permissions': {'admin': True}}
    monkeypatch.setattr(scheduler, '_api', api)
    config = SetupConfig(COMPANY, tmp_path)
    healthy = scheduler.inspect(config)
    assert healthy.blockers == ()
    assert not healthy.enabled and not healthy.witnessed
    secret_names.pop()
    assert 'protected agents environment' in scheduler.inspect(config).blockers[0]
    secret_names.append('AGENT_APP_PRIVATE_KEY')
    # The writers' environment needs the App's secrets too, and its own default-branch policy checked.
    assert {'agents', 'agents-write'} <= set(checked)
    write_secret_names.pop()
    assert 'protected agents-write environment' in scheduler.inspect(config).blockers[0]
    write_secret_names.append('AGENT_APP_PRIVATE_KEY')
    # A count that disagrees with the rows listed is no inventory.
    miscount[0] = 0
    assert 'secret inventory' in scheduler.inspect(config).blockers[0]
    miscount[0] = None
    environment_ok = False
    assert 'environment policy' in scheduler.inspect(config).blockers[0]
    environment_ok = True
    assert not scheduler.inspect(config).blockers
    tree[0]['mode'] = '120000'
    assert 'reviewed engine source' in scheduler.inspect(config).blockers[0]
    tree[0]['mode'] = '100644'
    runs.append({'head_sha': 'b' * 40, 'conclusion': 'success', 'id': 3, 'updated_at': datetime.now(UTC).isoformat()})
    assert scheduler.inspect(config).witnessed
    runs[0]['updated_at'] = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    assert not scheduler.inspect(config).witnessed
    next(row for row in tree if row['path'].endswith('heartbeat.yml'))['sha'] = 'c' * 40
    assert 'reviewed engine source' in scheduler.inspect(config).blockers[0]
    next(row for row in tree if row['path'].endswith('heartbeat.yml'))['sha'] = git_blob(files['.github/workflows/heartbeat.yml'])
    next(row for row in tree if row['path'] == 'business.yml')['sha'] = 'd' * 40
    assert 'rendered company settings' in scheduler.inspect(config).blockers[0]


def test_every_read_names_github_com_whatever_gh_host_says(monkeypatch):
    seen = []
    monkeypatch.setenv('GH_HOST', 'other.example')
    monkeypatch.setattr(scheduler, 'run', lambda argv, timeout=15: seen.append(argv) or '{}')
    scheduler._api('repos/own/control/environments/agents-write/secrets?per_page=100')
    assert seen[0][:4] == ['gh', 'api', '--hostname', 'github.com']


def test_activation_writes_name_github_com(monkeypatch):
    from types import SimpleNamespace
    from bromigos_homelab.fleetsetup import health
    monkeypatch.setenv('GH_HOST', 'other.example')
    monkeypatch.setattr(scheduler.os, 'geteuid', lambda: 1000)
    monkeypatch.setattr(scheduler, 'fingerprint', lambda config: 'reviewed')
    monkeypatch.setattr(health, 'status', lambda config: SimpleNamespace(can_activate=True))
    monkeypatch.setattr(scheduler, 'inspect', lambda config: SimpleNamespace(blockers=(), repository='own/control', head='b' * 40))
    monkeypatch.setattr(scheduler.manifest, 'load', lambda path: {'github': {'control_repo': {'default_branch': 'main'}}})
    monkeypatch.setattr(scheduler, '_api', lambda path: {'sha': 'b' * 40, 'default_branch': 'main'})
    writes = []
    def run(argv, timeout=15):
        writes.append(argv)
        if argv[1:3] == ['workflow', 'run']:
            raise scheduler.SetupError('dispatch refused')
        return ''
    monkeypatch.setattr(scheduler, 'run', run)
    with pytest.raises(scheduler.SetupError, match='dispatch refused'):
        scheduler.activate(SimpleNamespace(company_manifest='x'), 'reviewed')
    assert len(writes) == 3, 'set, dispatch, and the rollback'
    assert all(argv[argv.index('--repo') + 1] == 'github.com/own/control' for argv in writes)



def test_activation_acts_only_on_githubs_own_default_branch(monkeypatch):
    from types import SimpleNamespace
    from bromigos_homelab.fleetsetup import health
    monkeypatch.setattr(scheduler.os, 'geteuid', lambda: 1000)
    monkeypatch.setattr(scheduler, 'fingerprint', lambda config: 'reviewed')
    monkeypatch.setattr(health, 'status', lambda config: SimpleNamespace(can_activate=True))
    monkeypatch.setattr(scheduler, 'inspect', lambda config: SimpleNamespace(blockers=(), repository='own/control', head='b' * 40))
    monkeypatch.setattr(scheduler.manifest, 'load', lambda path: {'github': {'control_repo': {'default_branch': 'other'}}})   # swapped
    monkeypatch.setattr(scheduler, '_api', lambda path: {'sha': 'b' * 40, 'default_branch': 'main'})                       # same commit
    writes = []
    monkeypatch.setattr(scheduler, 'run', lambda argv, timeout=15: writes.append(argv) or '')
    result = scheduler.activate(SimpleNamespace(company_manifest='x'), 'reviewed')
    assert not result.ok and writes == []
