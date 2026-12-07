"""Bind release resources and service identities to the selected company."""
import json

from .config import SetupConfig, SetupError
from .controlplane import settings
from .release import Release


def gateway(company: dict) -> str:
    expected = f"http://fleet-gateway.fleet-{company['id']}.svc.cluster.local:4000"
    if company['models']['gateway'] != expected:
        raise SetupError(f"Single-machine fleet models.gateway must be {expected}; configure local model servers as gateway upstreams.")
    return expected


def validate(config: SetupConfig, release: Release) -> None:
    from ..business import manifest
    gateway(manifest.load(config.company_manifest))
    expected = settings(config.company_manifest)
    name = expected['companyId']
    namespace = 'fleet-' + name
    allowed = {namespace, namespace + '-workers'}
    from .bootstrap import validate_chart
    bootstrap = [chart for chart in release.charts if chart.resource.name == "fleet-kata"]
    if len(bootstrap) != 1 or release.charts[0] != bootstrap[0]:
        raise SetupError("The release must install the pinned Kata bootstrap before workers.")
    validate_chart(bootstrap[0])
    resources = [chart.resource for chart in release.charts if chart not in bootstrap] + [secret.resource for secret in release.secrets]
    resources += [workload.resource for workload in release.workloads] + list(release.persistent_claims)
    if any(resource.namespace not in allowed for resource in resources) or release.runner_namespace != namespace + '-workers':
        raise SetupError('Runtime resources must belong to the selected company namespaces.')
    if any(not secret.name.startswith('fleet/' + name + '-') for secret in release.generated_secrets):
        raise SetupError('Generated runtime secrets must belong to the selected company.')
    charts = [chart for chart in release.charts if chart.resource.name == 'fleet-control-plane']
    if len(charts) != 1:
        raise SetupError('The release must contain the company control-plane chart.')
    try:
        values = json.loads(charts[0].values.read_text())
        sessions = values['sessionsConfig']
        if values['companyId'] != name or values['brokerConfig'] != expected['brokerConfig']:
            raise SetupError('Runtime broker identity differs from the selected company.')
        if set(sessions['tenants']) != {name} or sessions.get('readers'):
            raise SetupError('Runtime session tenants or readers differ from the selected company.')
        if sessions['writers'] != expected['sessionsConfig']['writers']:
            raise SetupError('Runtime writers must be restricted to the selected company.')
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SetupError('The company control-plane settings are invalid.') from error
