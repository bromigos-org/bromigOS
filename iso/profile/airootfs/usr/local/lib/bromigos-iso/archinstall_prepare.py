"""Guard archinstall's final erase choices, including changes made in its menu."""
import os
from pathlib import Path
import sys
import subprocess

__archinstall__version__ = 4.5
sys.path.insert(0, str(Path(__file__).resolve().parent))

# archinstall's plugin loader logs ordinary exceptions and continues. Fail closed.
try:
    from archinstall.lib.disk.filesystem import FilesystemHandler
    from archinstall.lib.models.device import DiskLayoutType
    from bromigos_installer.erase import EraseBlocked, prepare
    from archinstall_copy import Plugin as CopyPlugin
    installed = FilesystemHandler.perform_filesystem_operations
    original_operations = getattr(installed, '_bromigos_erase_original', installed)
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


class Plugin:
    def __init__(self) -> None:
        FilesystemHandler.perform_filesystem_operations = guarded_operations
        if os.environ.get('BROMIGOS_COPY_ENABLED') == '1':
            self.on_pacstrap = CopyPlugin().on_pacstrap
