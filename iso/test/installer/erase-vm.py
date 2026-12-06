#!/usr/bin/env python3
"""Destructive regression ONLY in a disposable VM: sudo python3 erase-vm.py LIB.

Owns sparse loop disks in a temporary directory. Refuses non-VM environments.
Tests the kernel reread failure and target-only LVM release with real storage tools.
"""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from uuid import uuid4

sys.path.insert(0, sys.argv[1])
from bromigos_installer import erase


def run(*args: str, input: str | None = None) -> str:
    return subprocess.check_output(args, input=input, text=True, stderr=subprocess.STDOUT).strip()


def table(disk: Path) -> str:
    return run('sfdisk', '--dump', str(disk))


def snapshot(disk: Path) -> str:
    with disk.open('rb') as stream:
        if (Path('/sys/class/block') / disk.name / 'loop').exists():
            return hashlib.file_digest(stream, 'sha256').hexdigest()
        # Only the live-root guard uses the guest's large, changing system disk.
        return hashlib.sha256(stream.read(4 * 1024 * 1024)).hexdigest()


def blocked(disk: Path, label: str) -> None:
    run('sync')
    before = snapshot(disk)
    try:
        erase.prepare([disk])
    except (erase.EraseBlocked, OSError, subprocess.SubprocessError) as error:
        print(f'PASS {label}: {error}', flush=True)
    else:
        raise AssertionError(f'{label}: unsafe disk accepted')
    assert snapshot(disk) == before, f'{label}: disk was changed'


def archinstall_scenario(target: Path, sentinel: Path, mount: Path) -> None:
    """Use pinned archinstall's real config parser and filesystem handler."""
    import importlib.metadata
    import builtins
    from unittest.mock import patch
    import io
    from archinstall.lib.disk.device_handler import device_handler
    from archinstall.lib.disk.filesystem import FilesystemHandler
    from archinstall.lib.models.device import DiskLayoutConfiguration, DiskLayoutType, ModificationStatus
    from archinstall.lib.plugins import load_plugin, plugins
    from bromigos_installer import progress
    assert importlib.metadata.version('archinstall') == '4.5'
    device_handler.load_devices()
    plugin = Path(sys.argv[1]) / 'archinstall_prepare.py'
    original = FilesystemHandler.perform_filesystem_operations
    before_import = (snapshot(target), snapshot(sentinel))
    real_import = builtins.__import__
    def failed_import(name, *args, **kwargs):
        if name == 'archinstall.lib.disk.filesystem':
            raise RuntimeError('injected filesystem import failure')
        return real_import(name, *args, **kwargs)
    with patch('builtins.__import__', side_effect=failed_import):
        try:
            load_plugin(plugin)
        except SystemExit as error:
            assert 'injected filesystem import failure' in str(error)
        else:
            raise AssertionError('archinstall swallowed the safety plugin import failure')
    assert FilesystemHandler.perform_filesystem_operations is original
    assert (snapshot(target), snapshot(sentinel)) == before_import
    print('PASS actual plugin loader propagates import failure before filesystem operations', flush=True)
    load_plugin(plugin)
    load_plugin(plugin)
    assert FilesystemHandler.perform_filesystem_operations._bromigos_erase_original is original
    assert not hasattr(plugins[plugin.name], 'on_pacstrap'), 'online path must not copy'
    os.environ['BROMIGOS_COPY_ENABLED'] = '1'
    load_plugin(plugin)
    assert plugins[plugin.name].on_pacstrap.__self__.__class__.__module__ == 'archinstall_copy'
    del os.environ['BROMIGOS_COPY_ENABLED']
    load_plugin(plugin)
    def config(disk: Path):
        def size(value: int):
            return {'value': value, 'unit': 'MiB', 'sector_size': {'value': 512, 'unit': 'B'}}
        return DiskLayoutConfiguration.parse_arg({
            'config_type': 'default_layout', 'device_modifications': [{
                'device': str(disk), 'wipe': True, 'partitions': [
                    {'obj_id': str(uuid4()), 'status': 'create', 'type': 'primary', 'start': size(start), 'size': size(64),
                     'fs_type': 'ext4', 'mountpoint': None, 'mount_options': [], 'flags': [],
                     'btrfs': [], 'dev_path': None} for start in (1, 65)]}]})
    selected = config(target)
    # The menu edits the final configuration after the plugin is loaded.
    selected.device_modifications = config(sentinel).device_modifications
    sentinel_volume = run('lvs', '--noheadings', '-o', 'lv_path', '--select',
                          'lv_name=root').splitlines()
    volume = next(Path(line.strip()) for line in sentinel_volume if 'sentinel' in line)
    run('mount', '-o', 'ro,noload', str(volume), str(mount))
    before = (snapshot(target), snapshot(sentinel))
    try:
        try:
            FilesystemHandler(selected).perform_filesystem_operations()
        except SystemExit as error:
            output = io.StringIO()
            progress.main(io.StringIO(str(error) + '\n'), output)
            assert output.getvalue().startswith('::error Cannot erase')
            print(output.getvalue(), end='', flush=True)
        else:
            raise AssertionError('Changed menu disk bypassed mounted guard')
        assert (snapshot(target), snapshot(sentinel)) == before
        assert run('findmnt', '-nro', 'TARGET', '--target', str(mount)) == str(mount)
    finally:
        run('umount', str(mount))
    print('PASS final menu choice rejected before unmount/wipe; refusal survives progress transport', flush=True)
    # A pre-mounted reinstall must not inspect/release its selected disk.
    config_pre = DiskLayoutConfiguration(DiskLayoutType.Pre_mount, selected.device_modifications)
    FilesystemHandler(config_pre).perform_filesystem_operations()
    kept = config(sentinel)
    mod = kept.device_modifications[0]
    mod.wipe = False
    part = mod.partitions[0]
    part.status = ModificationStatus.EXIST
    part.dev_path = Path(str(sentinel) + 'p1')
    mod.partitions = [part]
    holders = erase.descendants({erase.device_id(sentinel)})
    FilesystemHandler(kept).perform_filesystem_operations()
    assert erase.descendants({erase.device_id(sentinel)}) == holders
    print('PASS alongside and pre-mounted reinstall leave LVM active', flush=True)
    calls = []
    def trace(frame, event, arg):
        if event == 'call' and frame.f_code is erase.prepare.__code__:
            calls.append(1)
    sys.setprofile(trace)
    try:
        FilesystemHandler(config(target)).perform_filesystem_operations()
    finally:
        sys.setprofile(None)
    assert len(calls) == 1, calls
    print('GREEN archinstall 4.5 direct-config parsed, guarded once, partitioned and formatted', flush=True)


def main() -> None:
    assert os.geteuid() == 0
    assert run('systemd-detect-virt', '--vm') in ('kvm', 'qemu'), 'Run in an owned disposable VM only'
    suffix = str(os.getpid())
    target_vg, sentinel_vg = 'erase' + suffix, 'sentinel' + suffix
    loops = []
    with tempfile.TemporaryDirectory(prefix='erase-vm-') as directory:
        root = Path(directory)
        try:
            for name in ('target', 'sentinel', 'extra'):
                image = root / name
                with image.open('wb') as stream:
                    stream.truncate(384 * 1024 * 1024)
                disk = Path(run('losetup', '--find', '--show', '--partscan', str(image)))
                loops.append(disk)
                run('sfdisk', str(disk), input='label: gpt\n,8M\n,16M\n,\n')
            target, sentinel, extra = loops
            for disk, vg in ((target, target_vg), (sentinel, sentinel_vg)):
                run('pvcreate', str(disk) + 'p3')
                run('vgcreate', vg, str(disk) + 'p3')
                run('lvcreate', '-L', '32M', '-n', 'root', vg)
                run('lvcreate', '-L', '48M', '-n', 'data', vg)
            run('mkfs.ext4', '-q', f'/dev/{sentinel_vg}/root')
            sentinel_before = snapshot(sentinel)
            sentinel_table = table(sentinel)
            sentinel_nodes = erase.descendants({erase.device_id(sentinel)})
            target_table = table(target)
            result = subprocess.run(['blockdev', '--rereadpt', str(target)], capture_output=True, text=True)
            assert result.returncode != 0 and 'busy' in result.stderr.lower(), result
            print('RED kernel reread with unmounted active LVM: ' + result.stderr.strip(), flush=True)
            # Same libparted table replacement and kernel commit called by archinstall.
            import parted
            disk = parted.freshDisk(parted.getDevice(str(target)), 'gpt')
            try:
                disk.commit()
            except parted.IOException as error:
                print(f'RED pyparted commitToOS: {error}', flush=True)
            else:
                raise AssertionError('pyparted did not reproduce busy partitions')
            run('sfdisk', '--no-reread', '--no-tell-kernel', str(target), input=target_table + '\n')
            assert table(target) == target_table
            volume = Path('/dev') / target_vg / 'root'
            run('mkfs.ext4', '-q', str(volume))
            mount = root / 'mount'
            mount.mkdir()
            run('mount', '-o', 'ro,noload', str(volume), str(mount))
            try:
                blocked(target, 'mounted LV rejected before wipe')
            finally:
                run('umount', str(mount))
            run('mkswap', str(volume))
            run('swapon', str(volume))
            try:
                blocked(target, 'swap LV rejected before wipe')
            finally:
                run('swapoff', str(volume))
            run('pvcreate', str(extra) + 'p3')
            run('vgextend', target_vg, str(extra) + 'p3')
            blocked(target, 'cross-disk VG rejected before wipe')
            run('vgreduce', target_vg, str(extra) + 'p3')
            mapper = 'unknown' + suffix
            run('dmsetup', 'create', mapper, '--table', f'0 4096 linear {extra}p1 0')
            try:
                blocked(extra, 'unknown holder rejected before wipe')
            finally:
                run('dmsetup', 'remove', mapper)
            root_source = Path(run('findmnt', '-nro', 'SOURCE', '/'))
            root_disk = Path('/dev') / run('lsblk', '-no', 'PKNAME', str(root_source)).splitlines()[0]
            blocked(root_disk, 'live root rejected before wipe')
            # Even a non-mounted open LV must fail activation change without forcing it.
            with volume.open('rb'):
                blocked(target, 'open LV cannot be deactivated')
            if '--archinstall' in sys.argv:
                archinstall_scenario(target, sentinel, mount)
            else:
                erase.prepare([target])
                run('sfdisk', str(target), input='label: gpt\n,64M\n,\n')
            parted.Disk(parted.getDevice(str(target))).commitToOS()
            assert len(parted.Disk(parted.getDevice(str(target))).partitions) == 2
            assert snapshot(sentinel) == sentinel_before
            assert table(sentinel) == sentinel_table
            assert erase.descendants({erase.device_id(sentinel)}) == sentinel_nodes
            print('GREEN target partitioned; unrelated sentinel VG active and unchanged', flush=True)
        finally:
            for vg in (target_vg, sentinel_vg):
                exists = subprocess.run(['vgs', vg], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if exists.returncode == 0:
                    run('vgchange', '-an', vg)
            for loop in loops:
                run('losetup', '-d', str(loop))


if __name__ == '__main__':
    main()
