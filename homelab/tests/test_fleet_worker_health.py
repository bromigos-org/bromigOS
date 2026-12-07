import json
from pathlib import Path

from bromigos_homelab.fleetsetup import workerhealth
from bromigos_homelab.fleetsetup.config import SetupConfig
from bromigos_homelab.fleetsetup.workers import RUNTIME_CLASS

COMPANY = Path(__file__).parent / 'fixtures/business/example-co.yaml'


def records() -> dict:
    sets, listeners, pods = [], [], []
    for suffix in ('', '-timer', '-shell'):
        name = 'example-co-agents' + suffix
        sets.append({'metadata': {'name': name, 'namespace': 'fleet-example-co-workers', 'uid': name, 'annotations': {'runner-scale-set-id': str(len(sets) + 1)}}, 'spec': {'runnerScaleSetName': name,
                     'githubConfigUrl': 'https://github.com/example-org', 'githubConfigSecret': 'fleet-runner-app', 'template': {'spec': {'runtimeClassName': RUNTIME_CLASS}}},
                     'status': {'currentRunners': 0}})
        listeners.append({'metadata': {'name': name + '-listener', 'uid': name + '-listener', 'namespace': 'fleet-example-co-workers'},
                          'spec': {'autoscalingRunnerSetName': name, 'autoscalingRunnerSetNamespace': 'fleet-example-co-workers',
                                   'githubConfigUrl': 'https://github.com/example-org', 'githubConfigSecret': 'fleet-runner-app', 'runnerScaleSetId': len(sets)}})
        pods.append({'metadata': {'ownerReferences': [{'uid': name + '-listener'}]},
                     'status': {'conditions': [{'type': 'Ready', 'status': 'True'}]}})
    return dict(zip(('autoscalingrunnersets.actions.github.com', 'autoscalinglisteners.actions.github.com', 'pods'), (sets, listeners, pods)))


def test_idle_registered_company_and_foreign_workers(monkeypatch, tmp_path: Path) -> None:
    data = records()
    monkeypatch.setattr(workerhealth, 'kubectl', lambda config, args: json.dumps({'items': data[args[1]]}))
    config = SetupConfig(COMPANY, tmp_path)
    assert workerhealth.registered(config, 'fleet-example-co-workers')
    data['autoscalingrunnersets.actions.github.com'][0]['spec']['runnerScaleSetName'] = 'another-company-agents'
    assert not workerhealth.registered(config, 'fleet-example-co-workers')


def test_registration_without_ready_owned_listener_is_unavailable(monkeypatch, tmp_path: Path) -> None:
    data = records()
    monkeypatch.setattr(workerhealth, 'kubectl', lambda config, args: json.dumps({'items': data[args[1]]}))
    config = SetupConfig(COMPANY, tmp_path)
    data['pods'][0]['metadata']['ownerReferences'] = [{'uid': 'foreign-listener'}]
    assert not workerhealth.registered(config, 'fleet-example-co-workers')
    data['pods'][0]['metadata']['ownerReferences'] = [{'uid': 'example-co-agents-listener'}]
    data['autoscalinglisteners.actions.github.com'][0]['spec']['runnerScaleSetId'] = 0
    assert not workerhealth.registered(config, 'fleet-example-co-workers')


def test_stale_registration_id_cannot_satisfy_new_scale_set(monkeypatch, tmp_path: Path) -> None:
    data = records()
    monkeypatch.setattr(workerhealth, 'kubectl', lambda config, args: json.dumps({'items': data[args[1]]}))
    data['autoscalingrunnersets.actions.github.com'][0]['metadata']['annotations']['runner-scale-set-id'] = '900'
    assert not workerhealth.registered(SetupConfig(COMPANY, tmp_path), 'fleet-example-co-workers')
