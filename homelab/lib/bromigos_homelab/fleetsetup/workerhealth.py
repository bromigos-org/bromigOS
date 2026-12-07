"""Verify company ARC registrations and their live listeners, including idle fleets."""
import json

from bromigos_homelab.business import manifest

from .config import SetupConfig, SetupError
from .operations import kubectl
from .workers import RUNTIME_CLASS


def registered(config: SetupConfig, namespace: str) -> bool:
    company = manifest.load(config.company_manifest)
    expected = {company['id'] + '-agents' + suffix for suffix in ('', '-timer', '-shell')}
    url = 'https://github.com/' + company['github']['org']
    try:
        sets, listeners, pods = [json.loads(kubectl(config, ['get', kind, '-n', namespace, '-o', 'json']))['items']
                                 for kind in ('autoscalingrunnersets.actions.github.com', 'autoscalinglisteners.actions.github.com', 'pods')]
        found: set[str] = set()
        for row in sets:
            spec, meta = row['spec'], row['metadata']
            name = spec.get('runnerScaleSetName')
            if name not in expected or meta.get('namespace') != namespace or spec.get('githubConfigUrl') != url or spec['template']['spec'].get('runtimeClassName') != RUNTIME_CLASS:
                continue
            for listener in listeners:
                ls = listener['spec']
                if (ls.get('autoscalingRunnerSetName') != meta['name'] or ls.get('autoscalingRunnerSetNamespace') != namespace
                        or ls.get('githubConfigUrl') != url or type(ls.get('runnerScaleSetId')) is not int or ls['runnerScaleSetId'] <= 0
                        or str(ls['runnerScaleSetId']) != meta.get('annotations', {}).get('runner-scale-set-id')
                        or ls.get('githubConfigSecret') != spec.get('githubConfigSecret')
                        or listener['metadata'].get('namespace') != namespace):
                    continue
                for pod in pods:
                    owned = any(owner.get('uid') == listener['metadata']['uid'] for owner in pod['metadata'].get('ownerReferences', []))
                    ready = any(condition.get('type') == 'Ready' and condition.get('status') == 'True' for condition in pod.get('status', {}).get('conditions', []))
                    if owned and ready and not pod['metadata'].get('deletionTimestamp'):
                        found.add(name)
        return found == expected
    except (SetupError, ValueError, KeyError, TypeError, AttributeError):
        return False
