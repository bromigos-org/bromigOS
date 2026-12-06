"""LVM report safety boundary; malformed membership must never authorise release.

The destructive kernel/partition regression lives in erase-vm.py and requires a VM.
"""
import json
from pathlib import Path
import sys
from unittest.mock import patch
import unittest

LIB = Path(__file__).resolve().parents[2] / 'profile/airootfs/usr/local/lib/bromigos-iso'
sys.path.insert(0, str(LIB))
from bromigos_installer import erase

UUID = 'aaaaaa-bbbb-cccc-dddd-eeee-ffff-gggggg'


class Membership(unittest.TestCase):
    def test_incomplete_or_ambiguous_membership_cannot_authorise_release(self):
        for uuid, count, paths in ((UUID, '2', ['/dev/a3']),
                                   (UUID, '2', ['/dev/a3', '/dev/a3']),
                                   ('invalid', '1', ['/dev/a3'])):
            with self.subTest(uuid=uuid, count=count, paths=paths):
                reports = [json.dumps({'report': [{'pv': [
                    {'pv_name': path, 'vg_uuid': uuid, 'vg_name': 'test'} for path in paths]}]}),
                    json.dumps({'report': [{'vg': [{'vg_uuid': uuid, 'vg_name': 'test', 'pv_count': count}]}]})]
                with patch.object(erase, 'command', side_effect=reports):
                    with self.assertRaises(erase.EraseBlocked):
                        erase.groups()

    def test_missing_pv_is_retained_for_ownership_rejection(self):
        reports = [json.dumps({'report': [{'pv': [
            {'pv_name': path, 'vg_uuid': UUID, 'vg_name': 'test'}
            for path in ('/dev/a3', '[unknown]')]}]}),
            json.dumps({'report': [{'vg': [{'vg_uuid': UUID, 'vg_name': 'test', 'pv_count': '2'}]}]})]
        with patch.object(erase, 'command', side_effect=reports):
            self.assertEqual(erase.groups()[0].devices, frozenset(('/dev/a3', '[unknown]')))


if __name__ == '__main__':
    unittest.main()
