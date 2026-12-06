"""Release only unused, wholly target-owned LVM before archinstall erases a disk."""
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass


class EraseBlocked(RuntimeError):
    """The selected disk cannot safely be released."""


def command(args: Sequence[str]) -> str:
    result = subprocess.run(args, capture_output=True, text=True, timeout=30, check=True)
    return result.stdout


def device_id(path: Path) -> str:
    device = path.stat()
    if not stat.S_ISBLK(device.st_mode):
        raise EraseBlocked(f"{path} is not a block device")
    return f"{os.major(device.st_rdev)}:{os.minor(device.st_rdev)}"


def sys_device(identity: str) -> Path:
    return (Path('/sys/dev/block') / identity).resolve(strict=True)


def descendants(nodes: set[str]) -> set[str]:
    result = set(nodes)
    pending = list(nodes)
    while pending:
        node = sys_device(pending.pop())
        children = list((node / 'holders').iterdir())
        children += [p for p in node.iterdir() if (p / 'partition').exists()]
        for child in children:
            identity = (child / 'dev').read_text().strip()
            if identity not in result:
                result.add(identity)
                pending.append(identity)
    return result


def ensure_unused(nodes: set[str]) -> None:
    # mountinfo covers bind mounts and mapper aliases by kernel device number.
    mounted = {line.split()[2] for line in Path('/proc/self/mountinfo').read_text().splitlines()}
    if nodes & mounted:
        raise EraseBlocked('The disk or one of its volumes is mounted. Close it and unmount it first.')
    for line in Path('/proc/swaps').read_text().splitlines()[1:]:
        path = Path(line.split()[0])
        item = path.stat()
        number = item.st_rdev if stat.S_ISBLK(item.st_mode) else item.st_dev
        if f'{os.major(number)}:{os.minor(number)}' in nodes:
            raise EraseBlocked('The disk has active swap. Turn off that swap before erasing it.')
    # Also protect a live medium identified by the boot loader, even if unmounted.
    from bromigos_installer.disks import medium_disks
    if any(device_id(Path(path)) in nodes for path in medium_disks()):
        raise EraseBlocked('This is the live installation medium. Choose another disk.')


@dataclass(frozen=True)
class Group:
    uuid: str
    name: str
    devices: frozenset[str]


def groups() -> tuple[Group, ...]:
    """Read complete VG membership, including missing PVs; never infer from holders alone."""
    pvs = json.loads(command(['pvs', '--reportformat', 'json', '-o', 'pv_name,vg_uuid,vg_name']))['report'][0]['pv']
    vgs = json.loads(command(['vgs', '--reportformat', 'json', '-o', 'vg_uuid,vg_name,pv_count']))['report'][0]['vg']
    result = []
    for vg in vgs:
        uuid = vg['vg_uuid'].strip()
        if not re.fullmatch(r'[A-Za-z0-9]{6}(?:-[A-Za-z0-9]{4}){5}-[A-Za-z0-9]{6}', uuid):
            raise EraseBlocked('LVM reported an invalid volume group identifier')
        members = [pv for pv in pvs if pv['vg_uuid'].strip() == uuid]
        # Missing/unknown members must remain explicit so a partial VG cannot pass.
        devices = frozenset(pv['pv_name'].strip() for pv in members)
        if len(devices) != int(vg['pv_count']):
            raise EraseBlocked('LVM could not account for every physical volume')
        result.append(Group(uuid, vg['vg_name'].strip(), devices))
    return tuple(result)


@dataclass(frozen=True)
class Preparation:
    disk: Path
    base: frozenset[str]
    groups: tuple[Group, ...]


def inspect_disk(disk: Path) -> Preparation:
    identity = device_id(disk)
    node = sys_device(identity)
    if (node / 'partition').exists() or (node / 'dm').exists() or (node / 'md').exists():
        raise EraseBlocked(f'{disk} is not a whole physical disk')
    base = {identity} | {(p / 'dev').read_text().strip() for p in node.iterdir() if (p / 'partition').exists()}
    all_nodes = descendants(base)
    ensure_unused(all_nodes)
    holders = all_nodes - base
    if not holders:
        return Preparation(disk, frozenset(base), ())
    candidates = groups()
    owned = []
    for group in candidates:
        member_ids = set()
        for path in group.devices:
            try:
                member_ids.add(device_id(Path(path)))
            except (OSError, EraseBlocked):
                member_ids.add('unknown')
        if member_ids & base:
            if not member_ids <= base:
                raise EraseBlocked(f'LVM group {group.name} also uses another or missing disk. Release it manually first.')
            owned.append(group)
    prefixes = tuple('LVM-' + group.uuid.replace('-', '') for group in owned)
    for holder in holders:
        holder_node = sys_device(holder)
        slaves = {(p / 'dev').read_text().strip() for p in (holder_node / 'slaves').iterdir()}
        if not slaves or not slaves <= all_nodes:
            raise EraseBlocked('An active holder also depends on another disk. Release it manually first.')
        uuid_file = holder_node / 'dm/uuid'
        if not uuid_file.exists() or not prefixes or not uuid_file.read_text().strip().startswith(prefixes):
            raise EraseBlocked('The disk has an unknown active holder. Release it manually first.')
    return Preparation(disk, frozenset(base), tuple(owned))


def prepare(disks: Sequence[Path]) -> None:
    """Check all selected targets before releasing any; no wipe or forced unmount here."""
    plans = tuple(inspect_disk(disk) for disk in disks)
    for plan in plans:
        ensure_unused(descendants(set(plan.base)))
        for group in plan.groups:
            print(f'Releasing unused LVM group {group.name} on {plan.disk}', flush=True)
            command(['vgchange', '--activate', 'n', '--select', f'vg_uuid={group.uuid}'])
        command(['udevadm', 'settle', '--timeout=10'])
        remaining = descendants(set(plan.base))
        ensure_unused(remaining)
        if remaining != set(plan.base):
            raise EraseBlocked(f'{plan.disk} still has active holders. Nothing was erased.')
        # BLKRRPART detects remaining opens before archinstall writes a new table.
        with plan.disk.open('rb') as stream:
            fcntl.ioctl(stream.fileno(), 0x125f)
