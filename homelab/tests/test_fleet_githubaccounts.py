import hashlib
import base64
import json
import subprocess
from pathlib import Path

import pytest
import yaml
from bromigos_homelab.fleetsetup import githubaccounts as apps
from bromigos_homelab.fleetsetup.config import SetupError


@pytest.fixture
def key(tmp_path: Path) -> Path:
    path = tmp_path / 'own.pem'
    subprocess.run(['openssl', 'genpkey', '-algorithm', 'RSA', '-pkeyopt', 'rsa_keygen_bits:2048', '-out', str(path)], capture_output=True, check=True)
    path.chmod(0o600)
    return path


def test_real_rsa_jwt_signature_and_private_file_boundary(key: Path, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv('SUDO_UID', raising=False)
    monkeypatch.delenv('PKEXEC_UID', raising=False)
    token = apps.jwt(apps.read_key(key), 123)
    header, payload, signature = token.split('.')
    assert json.loads(base64.urlsafe_b64decode(payload + '==='))['iss'] == '123'
    public = tmp_path / 'public.pem'
    subprocess.run(['openssl', 'pkey', '-in', str(key), '-pubout', '-out', str(public)], capture_output=True, check=True)
    signed = tmp_path / 'signature'
    signed.write_bytes(base64.urlsafe_b64decode(signature + '==='))
    verified = subprocess.run(['openssl', 'dgst', '-sha256', '-verify', str(public), '-signature', str(signed)],
                              input=(header + '.' + payload).encode(), capture_output=True, check=False)
    assert verified.returncode == 0
    key.chmod(0o644)
    with pytest.raises(SetupError, match='permissions to 600'):
        apps.read_key(key)
    link = tmp_path / 'linked.pem'
    link.symlink_to(key)
    with pytest.raises(SetupError):
        apps.read_key(link)


def test_wrong_app_or_installation_never_reaches_storage(key: Path, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv('SUDO_UID', raising=False)
    monkeypatch.delenv('PKEXEC_UID', raising=False)
    source = Path(__file__).parent / 'fixtures/business/example-co.yaml'
    company = yaml.safe_load(source.read_text())
    company['github']['runner_app'] = {'slug': 'own-runner', 'app_id': 123, 'installation_id': 456, 'secret': 'local:fleet/example-co-runner-app'}
    path = tmp_path / 'company.yaml'
    path.write_text(yaml.safe_dump(company))
    request = apps.AppKey(path, key, 'runner')
    monkeypatch.setattr(apps, '_owner_read', lambda endpoint: {'id': int(company['github']['control_repo']['id']), 'owner': {'id': int(company['github']['org_id'])}} if endpoint.startswith('repos/') else {'state': 'active', 'role': 'admin'})
    identity = {'id': 123, 'slug': 'own-runner'}
    install = {'id': 456, 'app_id': 123, 'account': {'id': int(company['github']['org_id'])}, 'permissions': {'organization_self_hosted_runners': 'write'}}
    monkeypatch.setattr(apps, '_get', lambda endpoint, token: identity if endpoint == 'app' else install)
    checked, credential = apps.verify(request)
    assert checked.ok and credential['github_app_id'] == 123
    writes = []
    monkeypatch.setattr(apps.secretstore, 'open_store', lambda **kwargs: writes.append(kwargs))
    monkeypatch.setattr(apps.os, 'geteuid', lambda: 0)
    identity['id'] = 999
    with pytest.raises(SetupError, match='different App'):
        apps.import_runner(request, checked.fingerprint)
    assert writes == []
    identity['id'] = 123
    install['account']['id'] = 999
    with pytest.raises(SetupError, match='different App'):
        apps.import_runner(request, checked.fingerprint)
    assert writes == []


@pytest.mark.parametrize('value', [True, False, '123', None, 0, -1])
def test_api_identity_requires_positive_json_integer(value) -> None:
    with pytest.raises(SetupError, match='immutable identity'):
        apps.api_id(value)


def test_agent_secret_publication_requires_protected_environment(tmp_path: Path, monkeypatch) -> None:
    from bromigos_homelab.fleetsetup import repositoryapi
    from bromigos_homelab.fleetsetup.result import Result
    request = apps.AppKey(tmp_path / 'company', tmp_path / 'key', 'agent')
    (tmp_path / 'company').write_text('reviewed manifest')
    monkeypatch.setattr(apps.manifest, 'loads', lambda text, where: {'github': {'control_repo': {'default_branch': 'main'}}})
    monkeypatch.setattr(apps.os, 'geteuid', lambda: 1000)
    reviewed = hashlib.sha256(b'reviewed manifest' + b'synthetic-private-key' + b'agent').hexdigest()
    monkeypatch.setattr(apps, 'verify', lambda request: (
        Result(True, 'planned', fingerprint=reviewed, control_repo='own/control'),
        {'github_app_id': 123, 'github_app_private_key': 'synthetic-private-key'}))
    monkeypatch.setattr(apps, '_owner_read', lambda path: {'default_branch': 'main'})
    writes, events = [], []
    def write(argv, data, timeout):
        writes.append((argv, data))
        events.append('secret')
    monkeypatch.setattr(apps, 'command_run', write)
    monkeypatch.setattr(repositoryapi, 'create_environments', lambda repository, branch: events.append(('made', repository, branch)))
    def refused(repository, branch, name='agents'):
        if name == 'agents-write':
            raise SetupError('Environment policy is too broad')
    monkeypatch.setattr(repositoryapi, 'require_environment', refused)
    with pytest.raises(SetupError, match='too broad'):
        apps.publish_agent(request, reviewed)
    assert writes == [], 'both environments checked before any secret is written to either'
    monkeypatch.setattr(repositoryapi, 'require_environment', lambda repository, branch, name='agents': events.append(('checked', name)))
    events.clear()
    assert apps.publish_agent(request, reviewed).ok
    assert events[:3] == [('made', 'own/control', 'main'), ('checked', 'agents'), ('checked', 'agents-write')], \
        'both made and both checked before the first secret'
    assert events[3:] == ['secret'] * 4
    assert [argv[-1] for argv, _ in writes] == ['agents', 'agents', 'agents-write', 'agents-write']
    assert all(argv[-2] == '--env' for argv, _ in writes)
    assert all(argv[argv.index('--repo') + 1] == 'github.com/own/control' for argv, _ in writes), 'the host named, never the one GH_HOST names'
    assert [argv[3] for argv, _ in writes] == ['AGENT_APP_ID', 'AGENT_APP_PRIVATE_KEY'] * 2
    assert all('synthetic-private-key' not in argv for argv, _ in writes)



def test_agent_secrets_go_only_to_the_branch_the_manifest_names(tmp_path: Path, monkeypatch) -> None:
    from bromigos_homelab.fleetsetup import repositoryapi
    from bromigos_homelab.fleetsetup.result import Result
    request = apps.AppKey(tmp_path / 'company', tmp_path / 'key', 'agent')
    (tmp_path / 'company').write_text('reviewed manifest')
    monkeypatch.setattr(apps.manifest, 'loads', lambda text, where: {'github': {'control_repo': {'default_branch': 'main'}}})
    monkeypatch.setattr(apps.os, 'geteuid', lambda: 1000)
    reviewed = hashlib.sha256(b'reviewed manifest' + b'synthetic-private-key' + b'agent').hexdigest()
    monkeypatch.setattr(apps, 'verify', lambda request: (
        Result(True, 'planned', fingerprint=reviewed, control_repo='own/control'),
        {'github_app_id': 123, 'github_app_private_key': 'synthetic-private-key'}))
    monkeypatch.setattr(apps, '_owner_read', lambda path: {'default_branch': 'other'})
    writes = []
    monkeypatch.setattr(apps, 'command_run', lambda argv, data, timeout: writes.append(argv))
    monkeypatch.setattr(repositoryapi, 'create_environments', lambda *a, **k: writes.append('made'))
    with pytest.raises(SetupError, match='company manifest names'):
        apps.publish_agent(request, reviewed)
    assert writes == []



def test_agent_secrets_follow_the_manifest_bytes_that_were_verified(tmp_path: Path, monkeypatch) -> None:
    from bromigos_homelab.fleetsetup import repositoryapi
    from bromigos_homelab.fleetsetup.result import Result
    request = apps.AppKey(tmp_path / 'company', tmp_path / 'key', 'agent')
    (tmp_path / 'company').write_text('reviewed manifest')
    monkeypatch.setattr(apps.manifest, 'loads', lambda text, where: {'github': {'control_repo': {'default_branch': 'other' if 'swapped' in text else 'main'}}})
    monkeypatch.setattr(apps.os, 'geteuid', lambda: 1000)
    reviewed = hashlib.sha256(b'reviewed manifest' + b'synthetic-private-key' + b'agent').hexdigest()

    def verify(request):
        result = (Result(True, 'planned', fingerprint=reviewed, control_repo='own/control'),
                  {'github_app_id': 123, 'github_app_private_key': 'synthetic-private-key'})
        (tmp_path / 'company').write_text('swapped manifest')       # changed after it was verified
        return result
    monkeypatch.setattr(apps, 'verify', verify)
    monkeypatch.setattr(apps, '_owner_read', lambda path: {'default_branch': 'other'})
    writes = []
    monkeypatch.setattr(apps, 'command_run', lambda argv, data, timeout: writes.append(argv))
    monkeypatch.setattr(repositoryapi, 'create_environments', lambda *a, **k: writes.append('made'))
    with pytest.raises(SetupError):
        apps.publish_agent(request, reviewed)
    assert writes == []
