"""Guard archinstall's final erase choices, including changes made in its menu."""
import os
from pathlib import Path
import sys
import subprocess
import time

__archinstall__version__ = 4.5
sys.path.insert(0, str(Path(__file__).resolve().parent))

# archinstall's plugin loader logs ordinary exceptions and continues. Fail closed.
try:
    from archinstall.lib.disk.device_handler import DeviceHandler
    from archinstall.lib.disk.filesystem import FilesystemHandler
    from archinstall.lib.models.device import DiskLayoutType
    from bromigos_installer.erase import EraseBlocked, prepare
    from archinstall_copy import Plugin as CopyPlugin
    installed = FilesystemHandler.perform_filesystem_operations
    original_operations = getattr(installed, '_bromigos_erase_original', installed)
    installed_partition = DeviceHandler.partition
    original_partition = getattr(installed_partition, '_bromigos_settle_original', installed_partition)
except Exception as error:  # noqa: BROAD_EXCEPT_OK -- plugin loader must not swallow safety-check failures
    raise SystemExit(f'Cannot install the disk safety check: {error}') from error


def guarded_operations(handler: FilesystemHandler) -> None:
    config = handler._disk_config
    if config.config_type != DiskLayoutType.Pre_mount:
        disks = [mod.device_path for mod in config.device_modifications if mod.wipe and mod.partitions]
        try:
            prepare(disks)
        except (EraseBlocked, OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
            detail = str(error).rstrip('.')
            raise SystemExit(f'::error Cannot erase the selected disk: {detail}. Nothing was erased. '
                             'Close anything using the disk, then start the installer again.') from error
    original_operations(handler)


guarded_operations._bromigos_erase_original = original_operations

# archinstall's wipe_dev writes to each old partition and closes it; udev re-probes each one on
# that close, and if its blkid still holds a partition open when parted commits the new table,
# the commit fails: "Partition(s) 2 on /dev/vda have been written, but we have been unable to
# inform the kernel of the change" (the ISO's bios-offline-plain lane, 2026-12-10 and -13).
KERNEL_BUSY = 'unable to inform the kernel of the change'
PARTITION_TRIES = 3


def settle() -> None:
    subprocess.run(['udevadm', 'settle', '--timeout=30'], check=False, timeout=60)


def settled_partition(handler: DeviceHandler, modification, partition_table=None) -> None:
    """A whole-disk erase waits for udev between tries; anything else is archinstall's own."""
    if not modification.wipe:
        return original_partition(handler, modification, partition_table)
    settle()
    for attempt in range(1, PARTITION_TRIES + 1):
        try:
            return original_partition(handler, modification, partition_table)
        except Exception as error:  # noqa: BROAD_EXCEPT_OK -- pyparted raises _ped.IOException; only the busy race is retried
            if KERNEL_BUSY not in str(error) or attempt == PARTITION_TRIES:
                raise
            print(f'The kernel was still reading {modification.device_path} (try {attempt}); '
                  'waiting for it, then making the partitions again', flush=True)
            settle()
            time.sleep(attempt)


settled_partition._bromigos_settle_original = original_partition


class Plugin:
    def __init__(self) -> None:
        FilesystemHandler.perform_filesystem_operations = guarded_operations
        DeviceHandler.partition = settled_partition
        if os.environ.get('BROMIGOS_COPY_ENABLED') == '1':
            self.on_pacstrap = CopyPlugin().on_pacstrap
