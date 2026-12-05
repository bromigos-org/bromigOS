import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / "jetson"
sys.path.insert(0, str(SOURCE))
import host
import workload

spec = importlib.util.spec_from_file_location("jetson_server", SOURCE / "server.py")
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)

IMAGE = "example.org/vision@sha256:" + "a" * 64
TX2 = host.Host("aarch64", "ubuntu", "18.04", ("nvidia,p2771-0000", "nvidia,tegra186"), "32.7.6")


class Platform(unittest.TestCase):
    def test_only_supported_vendor_platform_is_admitted(self):
        host.require_supported(TX2)
        for values in ({"architecture": "x86_64"}, {"distribution": "arch"},
                       {"version": "22.04"}, {"compatible": ("nvidia,tegra194",)},
                       {"l4t": "32.7.1"}, {"l4t": ""}):
            with self.subTest(values=values), self.assertRaises(host.UnsupportedHost):
                host.require_supported(TX2._replace(**values))

    def test_reads_vendor_files_without_executing_os_release(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "etc").mkdir()
            device = root / "sys/firmware/devicetree/base"
            device.mkdir(parents=True)
            (device / "compatible").write_bytes(b"nvidia,p2771-0000\0nvidia,tegra186\0")
            (root / "etc/os-release").write_text('ID=ubuntu\nVERSION_ID="18.04"\nNAME=$(false)\n')
            (root / "etc/nv_tegra_release").write_text("# R32 (release), REVISION: 7.6, GCID: 123\n")
            with patch("host.platform.machine", return_value="aarch64"):
                self.assertEqual(host.detect(root), TX2)


class Configuration(unittest.TestCase):
    def load(self, **changes):
        doc = dict(image=IMAGE, command=["python3", "detect.py"], memory_mib=2048, cpus=2)
        doc.update(changes)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "workload.json"
            path.write_text(json.dumps(doc))
            return workload.load(path)

    def test_retains_literal_command_arguments(self):
        command = ["python3", "detect.py", "$(touch /tmp/not-a-command)", "two words"]
        work = self.load(command=command)
        self.assertEqual(work.command, command)
        self.assertEqual(work.image, IMAGE)

    def test_rejects_unpinned_images_and_unbounded_resources(self):
        for values in ({"image": "latest"}, {"image": "--privileged"}, {"image": ""},
                       {"memory_mib": 0}, {"memory_mib": 3073}, {"memory_mib": True},
                       {"cpus": 0}, {"cpus": 5}, {"cpus": 1.5},
                       {"command": "sh -c bad"}, {"command": ["x\0y"]}, {"privileged": True}):
            with self.subTest(values=values), self.assertRaises(workload.WorkloadError):
                self.load(**values)

    def test_accepts_resource_boundaries(self):
        for memory, cpus in ((256, 1), (3072, 4)):
            work = self.load(memory_mib=memory, cpus=cpus)
            self.assertEqual((work.memory_mib, work.cpus), (memory, cpus))


class Runtime(unittest.TestCase):
    def test_docker_protocol_limits_workload_and_host_access(self):
        command = ["python3", "detect.py"]
        args = workload.argv(workload.Workload(IMAGE, command, 1024, 1))
        boundary = args.index(IMAGE)
        options = args[:boundary]
        self.assertEqual(args[boundary + 1:], command)
        for flag in ("--memory=1024m", "--memory-swap=1024m", "--cpus=1", "--pids-limit=256",
                     "--cap-drop=ALL", "--security-opt=no-new-privileges", "--pull=never"):
            self.assertIn(flag, options)
        self.assertEqual([arg for arg in options if arg.startswith("type=bind,")],
                         ["type=bind,src=/var/lib/bromigos/jetson/workload,dst=/work"])
        self.assertNotIn("--privileged", options)
        self.assertNotIn("--network=host", options)

    def test_requires_registered_runtime_key(self):
        for raw, expected in (('{"nvidia":{"path":"nvidia-container-runtime"}}', True),
                              ('{"runc":{"path":"/opt/nvidia/runc"}}', False),
                              ('{"nvidia":null}', False), ('[]', False)):
            with self.subTest(raw=raw), patch("workload.output", return_value=raw):
                self.assertEqual(workload.runtime_ready(), expected)

    def test_rejects_incompatible_local_images(self):
        work = workload.Workload(IMAGE, [], 2048, 2)
        for details in ("linux|amd64|32.7.6", "linux|arm64|35.1", "linux|arm64|<no value>"):
            with self.subTest(details=details), patch("workload.runtime_ready", return_value=True), \
                    patch("workload.output", return_value=details), self.assertRaises(workload.WorkloadError):
                workload.validate_image(work)

    def test_missing_runtime_never_starts_workload(self):
        work = workload.Workload(IMAGE, [], 2048, 2)
        with patch("workload.load", return_value=work), patch("workload.runtime_ready", return_value=False), \
                patch("workload.control") as launch, self.assertRaises(workload.WorkloadError):
            workload.start()
        launch.assert_not_called()

    def test_reports_docker_errors_without_echoing_credentials(self):
        with patch("workload.subprocess.run", side_effect=subprocess.CalledProcessError(
                1, ["docker"], stderr="rtsp://private:password@camera")):
            with self.assertRaises(workload.WorkloadError) as raised:
                workload.output(["docker"])
        self.assertNotIn("password", str(raised.exception))

    def test_stop_refuses_foreign_container_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            receipt = Path(directory) / "container.id"
            receipt.write_text("b" * 64)
            with patch.object(workload, "CID", receipt), \
                    patch("workload.output", side_effect=["b" * 64, "foreign"]), \
                    patch("workload.control") as stop, self.assertRaises(workload.WorkloadError):
                workload.halt()
            stop.assert_not_called()

    def test_successfully_removed_workload_does_not_fail_during_stop(self):
        with tempfile.TemporaryDirectory() as directory:
            receipt = Path(directory) / "container.id"
            receipt.write_text("c" * 64)
            with patch.object(workload, "CID", receipt), patch("workload.output", return_value=""), \
                    patch("workload.control") as stop:
                self.assertEqual(workload.halt(), 0)
            stop.assert_not_called()

    def test_start_requires_exact_qualified_image_before_service_activation(self):
        work = workload.Workload(IMAGE, [], 2048, 2)
        with patch("workload.load", return_value=work), \
                patch("workload.output", side_effect=['{"nvidia":{}}', 'linux|arm64|32.7.6']), \
                patch("workload.control", return_value=0) as activate:
            self.assertEqual(workload.start(), 0)
        activate.assert_called_once()


class Command(unittest.TestCase):
    def test_doctor_reports_runtime_readiness_without_claiming_gpu_validation(self):
        for ready in (True, False):
            with self.subTest(ready=ready):
                with patch.object(server, "detect", return_value=TX2), \
                        patch("workload.runtime_ready", return_value=ready), \
                        patch("workload.state", return_value="inactive"), \
                        contextlib.redirect_stdout(io.StringIO()) as capture:
                    code = server.main(["doctor", "--json"])
                report = json.loads(capture.getvalue())
                self.assertEqual(code, 0 if ready else 1)
                self.assertEqual(report["container_runtime_ready"], ready)
                self.assertFalse(report["gpu_execution_verified"])

    def test_rejects_arch_server_mutations_on_jetson(self):
        for command in ("update", "setup", "role"):
            with self.subTest(command=command), contextlib.redirect_stderr(io.StringIO()), \
                    self.assertRaises(SystemExit) as raised:
                server.main([command])
            self.assertEqual(raised.exception.code, 2)

    def test_stop_remains_available_after_vendor_upgrade(self):
        with patch.object(server, "detect", return_value=TX2._replace(l4t="35.1")), \
                patch("os.geteuid", return_value=0), patch("workload.stop", return_value=0) as stop:
            self.assertEqual(server.main(["workload", "stop"]), 0)
        stop.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
