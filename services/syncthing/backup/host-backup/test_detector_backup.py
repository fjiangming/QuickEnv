from contextlib import closing
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch

import vps_backup as backup


class DetectorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.data = self.root / 'custom-volume'
        self.data.mkdir()
        self.snapshot = self.root / 'snapshot.db'
        self.db = self.data / 'degradation-detector.db'

    def test_artwork_pruned_before_inventory_without_hiding_other_services(self):
        for relative in ('custom-volume/artifacts/provider-artwork/item.html',
                         'custom-volume/artifacts/image.png', 'custom-volume/artifacts/scratch.tmp',
                         'custom-volume/.credential-key', 'custom-volume/fingerpoint/model.bin',
                         'custom-volume/degradation-detector.db', 'other/artifacts/document.pdf'):
            f = self.root / relative
            f.parent.mkdir(exist_ok=True, parents=True)
            f.write_bytes(b'test')
        with patch.object(os, 'scandir', wraps=os.scandir) as scan:
            files, size = backup.inventory([self.root], {})
        self.assertNotIn(self.data / 'artifacts', {Path(c.args[0]) for c in scan.call_args_list})
        self.assertEqual({p.name for p in files}, {'.credential-key', 'model.bin', 'degradation-detector.db', 'document.pdf'})
        self.assertEqual(size, 16)

    def test_direct_subdirectory_of_an_unmounted_detector_is_also_pruned(self):
        self.db.touch()
        output = self.data / 'artifacts' / 'provider-artwork' / 'one.html'
        output.parent.mkdir(parents=True)
        output.touch()
        self.assertEqual(backup.inventory([output.parent, output], {}), ([], 0))

    def test_runtime_files_cannot_reintroduce_artwork_via_docker_cp(self):
        obj = {'Name': '/sub2api-degradation-detector', 'Mounts': []}
        entry = {'container': 'sub2api-degradation-detector', 'path': '/app/server.js'}
        config = {'paths': [], 'runtime_files': [entry]}
        backup.source_inventory(config, [obj], [], set())
        for path in ('/app/data', 'app/data/artifacts', '/app/data/other/../artifacts/file.html'):
            entry['path'] = path
            with self.assertRaises(backup.BackupError):
                backup.source_inventory(config, [obj], [], set())

    def test_custom_container_mounts_and_orphan_volumes(self):
        other = self.root / 'artwork-mount'
        other.mkdir()
        (other / 'result.html').touch()
        (self.data / 'outputs' / 'artifacts').mkdir(parents=True)
        (self.data / 'outputs' / 'artifacts' / 'test.png').touch()
        custom = self.data / 'history.sqlite'
        custom.touch()
        obj = {'Name': '/custom', 'Config': {'Labels': {'com.docker.compose.service': 'degradation-detector'},
                'Env': ['DEGRADATION_DETECTOR_DATA_DIR=/srv/outputs', 'DEGRADATION_DETECTOR_DATABASE=/srv/history.sqlite']},
               'Mounts': [{'Source': str(self.data), 'Destination': '/srv', 'Type': 'bind'},
                          {'Source': str(other), 'Destination': '/srv/outputs/artifacts/all', 'Type': 'volume'}]}
        orphan = self.root / 'old-volume'
        (orphan / 'artifacts').mkdir(parents=True)
        (orphan / 'artifacts' / 'old.png').touch()
        volumes = [{'Name': 'old_degradation-detector-data', 'Mountpoint': str(orphan)}]
        _, _, files, _, policy = backup.source_inventory({'paths': [str(self.root)]}, [obj], volumes, set())
        self.assertEqual(files, [custom])
        with self.assertRaises(backup.BackupError):
            backup.verify_payload_paths([other / 'late.html'], policy.artifacts)
        # Legacy archives remain verifiable under their old contract.
        backup.verify_payload_paths(['files/old/artifacts/provider-artwork/test.html'])

    def test_rotating_artwork_does_not_affect_full_sqlite_snapshot(self):
        output = self.data / 'artifacts' / 'provider-artwork' / 'old.html'
        output.parent.mkdir(parents=True)
        output.write_text('generated')
        with closing(sqlite3.connect(self.db)) as src:
            src.execute('PRAGMA journal_mode=WAL')
            src.execute('CREATE TABLE monitors(id INTEGER, key_cipher TEXT)')
            src.execute('CREATE TABLE runs(id INTEGER, output_text TEXT, artifact_path TEXT)')
            src.execute("INSERT INTO monitors VALUES(7, 'encrypted')")
            src.execute("INSERT INTO runs VALUES(5, 'result', 'old.html')")
            src.commit()
            files, _ = backup.inventory([self.data], {})
            self.assertEqual(files, [self.db])
            output.unlink()
            self.assertEqual(backup.copy_file(files[0], self.snapshot, Mock()), 'sqlite')
        with closing(sqlite3.connect(self.snapshot)) as db:
            self.assertEqual(db.execute('SELECT * FROM monitors').fetchone(), (7, 'encrypted'))
            self.assertEqual(db.execute('SELECT * FROM runs').fetchone(), (5, 'result', 'old.html'))
            self.assertEqual(db.execute('PRAGMA quick_check').fetchone(), ('ok',))


if __name__ == '__main__':
    unittest.main()
