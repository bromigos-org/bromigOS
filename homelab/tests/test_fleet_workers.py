import json
import subprocess
from pathlib import Path

import pytest
import yaml
from bromigos_homelab.fleetsetup import workers
from bromigos_homelab.fleetsetup.config import SetupError

CHART = Path(__file__).resolve().parents[1] / "share/fleet-runtime/charts/workers"


@pytest.fixture
def company(tmp_path: Path) -> Path:
    document = yaml.safe_load((Path(__file__).parent / "fixtures/business/example-co.yaml").read_text())
    document.pop("tickets")
    document["github"]["runner_app"] = {
        "slug": "example-runner", "app_id": 4, "installation_id": 5,
        "secret": "local:fleet/example-co-runner-app",
    }
    target = tmp_path / "company.yaml"
    target.write_text(yaml.safe_dump(document))
    return target


def test_upstream_chart_renders_company_runners_in_kata(company: Path, tmp_path: Path) -> None:
    settings = tmp_path / "workers.json"
    settings.write_text(json.dumps(workers.values(company)))
    result = subprocess.run(["helm", "template", "fleet-workers", str(CHART), "--include-crds",
                             "--namespace", "fleet-example-co-workers", "-f", str(settings)],
                            capture_output=True, text=True, timeout=30, check=True)
    resources = [row for row in yaml.safe_load_all(result.stdout) if row]
    sets = [row for row in resources if row["kind"] == "AutoscalingRunnerSet"]
    assert {row["spec"]["runnerScaleSetName"] for row in sets} == {
        "example-co-agents", "example-co-agents-timer", "example-co-agents-shell"}
    assert len([row for row in resources if row["kind"] == "CustomResourceDefinition"]) == 4
    for row in sets:
        assert row["metadata"]["namespace"] == "fleet-example-co-workers"
        assert row["spec"]["githubConfigUrl"] == "https://github.com/example-org"
        assert row["spec"]["githubConfigSecret"] == "fleet-runner-app"
        pod = row["spec"]["template"]["spec"]
        assert pod["runtimeClassName"] == "kata-qemu-runtime-rs"
        assert pod["automountServiceAccountToken"] is False
        assert all("hostPath" not in volume for volume in pod["volumes"])
        assert not pod.get("hostNetwork") and not pod.get("hostPID") and not pod.get("hostIPC")
        assert len(pod["containers"]) == 1
        runner = pod["containers"][0]
        assert runner["image"] == workers.RUNNER_IMAGE
        assert runner["securityContext"]["privileged"] is False
        assert runner["command"] == ["/home/runner/run.sh"]
    deployments = {row["metadata"]["name"]: row for row in resources if row["kind"] == "Deployment"}
    assert set(deployments) == {"fleet-arc-controller", "fleet-egress-proxy"}
    controller = deployments["fleet-arc-controller"]
    manager = controller["spec"]["template"]["spec"]["containers"][0]
    assert manager["image"] == workers.CONTROLLER_IMAGE
    assert "--watch-single-namespace=fleet-example-co-workers" in manager["args"]
    assert not any(row["kind"] == "Secret" for row in resources)


@pytest.mark.parametrize("change", ["shared", "foreign-secret", "hosted"])
def test_rejects_unowned_or_hosted_runner_configuration(company: Path, change: str) -> None:
    document = yaml.safe_load(company.read_text())
    if change == "shared":
        document["github"]["runner_app"] = {"shared_lab_app": True, "secret": "vault:secret/lab/runners"}
    elif change == "foreign-secret":
        document["github"]["runner_app"]["secret"] = "local:fleet/other-company-runner-app"
    else:
        del document["lab"]
    company.write_text(yaml.safe_dump(document))
    with pytest.raises(SetupError):
        workers.values(company)
