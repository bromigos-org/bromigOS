"""The installer's archinstall plugin waits for udev around a whole-disk erase's new partition
table: when parted could not tell the kernel ("unable to inform the kernel of the change", the
ISO's bios-offline-plain lane on 2026-12-10 and 2026-12-13), it settles and makes the partitions
again; any other error, and a disk that keeps its partitions, are archinstall's own.
A stand-in archinstall and udevadm; nothing on this machine is partitioned."""
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

PLUGIN = Path(__file__).resolve().parents[2] / 'profile/airootfs/usr/local/lib/bromigos-iso/archinstall_prepare.py'
BUSY = ('Partition(s) 2 on /dev/vda have been written, but we have been unable to inform the kernel '
        'of the change, probably because it/they are in use.')


class FakeDeviceHandler:
    calls = 0
    failures = 0
    message = BUSY

    def partition(self, modification, partition_table=None):
        type(self).calls += 1
        if type(self).calls <= type(self).failures:
            raise OSError(type(self).message)


def stand_ins():
    modules = {}
    for name in ('archinstall', 'archinstall.lib', 'archinstall.lib.disk', 'archinstall.lib.models'):
        modules[name] = types.ModuleType(name)
    handler = types.ModuleType('archinstall.lib.disk.device_handler')
    handler.DeviceHandler = FakeDeviceHandler
    filesystem = types.ModuleType('archinstall.lib.disk.filesystem')
    filesystem.FilesystemHandler = type('FilesystemHandler', (), {'perform_filesystem_operations': lambda self: None})
    device = types.ModuleType('archinstall.lib.models.device')
    device.DiskLayoutType = type('DiskLayoutType', (), {'Pre_mount': 'pre_mount'})
    copy = types.ModuleType('archinstall_copy')
    copy.Plugin = type('Plugin', (), {'on_pacstrap': lambda self, *a: None})
    modules.update({'archinstall.lib.disk.device_handler': handler, 'archinstall.lib.disk.filesystem': filesystem,
                    'archinstall.lib.models.device': device, 'archinstall_copy': copy})
    return modules


class PartitionSettle(unittest.TestCase):
    def setUp(self):
        FakeDeviceHandler.partition = PartitionSettle.original
        FakeDeviceHandler.calls, FakeDeviceHandler.failures, FakeDeviceHandler.message = 0, 0, BUSY
        with patch.dict(sys.modules, stand_ins()):
            spec = importlib.util.spec_from_file_location('archinstall_prepare_test', PLUGIN)
            self.plugin = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.plugin)
            self.plugin.Plugin()
        self.settles = []
        patcher = patch.object(self.plugin.subprocess, 'run', side_effect=lambda args, **kw: self.settles.append(args))
        patcher.start()
        self.addCleanup(patcher.stop)
        sleeper = patch.object(self.plugin.time, 'sleep')
        sleeper.start()
        self.addCleanup(sleeper.stop)

    def tearDown(self):
        FakeDeviceHandler.partition = PartitionSettle.original

    def erase(self, wipe=True):
        FakeDeviceHandler().partition(types.SimpleNamespace(wipe=wipe, device_path=Path('/dev/vda')))

    def test_a_table_the_kernel_was_still_reading_is_made_again(self):
        FakeDeviceHandler.failures = 1
        self.erase()
        self.assertEqual(FakeDeviceHandler.calls, 2)
        self.assertEqual(len(self.settles), 2, 'settled before the first try and before the second')
        self.assertTrue(all(args[:2] == ['udevadm', 'settle'] for args in self.settles))

    def test_three_busy_tries_are_archinstalls_error(self):
        FakeDeviceHandler.failures = 5
        with self.assertRaisesRegex(OSError, 'unable to inform the kernel'):
            self.erase()
        self.assertEqual(FakeDeviceHandler.calls, self.plugin.PARTITION_TRIES)

    def test_any_other_error_is_not_retried(self):
        FakeDeviceHandler.failures, FakeDeviceHandler.message = 1, 'disk is too small'
        with self.assertRaisesRegex(OSError, 'too small'):
            self.erase()
        self.assertEqual(FakeDeviceHandler.calls, 1)

    def test_a_disk_that_keeps_its_partitions_is_archinstalls_own(self):
        FakeDeviceHandler.failures = 1
        with self.assertRaises(OSError):
            self.erase(wipe=False)
        self.assertEqual((FakeDeviceHandler.calls, self.settles), (1, []))

    def test_loading_the_plugin_twice_wraps_once(self):
        with patch.dict(sys.modules, stand_ins()):
            spec = importlib.util.spec_from_file_location('archinstall_prepare_again', PLUGIN)
            again = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(again)
            again.Plugin()
        self.assertIs(FakeDeviceHandler.partition._bromigos_settle_original, PartitionSettle.original)


PartitionSettle.original = FakeDeviceHandler.partition

if __name__ == '__main__':
    unittest.main()
