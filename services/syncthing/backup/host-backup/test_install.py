import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).parent
SPEC = importlib.util.spec_from_file_location('host_backup_install', ROOT / 'install.py')
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class InstallPolicyTests(unittest.TestCase):
    def test_merge_preserves_host_values_and_adds_new_coverage(self):
        existing = {
            'backup_root': '/custom/backups',
            'paths': ['/custom/service', '/etc/nginx'],
            'exclude_paths': ['/custom/backups'],
            'expected_containers': ['custom-container'],
            'postgres': {'custom-db': 'custom'},
            'redis': ['custom-redis'],
        }
        defaults = {
            'backup_root': '/root/syncthing/backups',
            'paths': ['/etc/nginx', '/etc/ssl', '/root/eshop'],
            'exclude_paths': ['/root/syncthing/backups'],
            'required_paths': ['/root/sub2api-deploy/.env'],
            'expected_containers': ['sub2api'],
            'postgres': {'postgres': 'new-api'},
            'redis': ['redis'],
        }
        merged = MODULE.merge_policy(existing, defaults)
        self.assertEqual(merged['backup_root'], '/custom/backups')
        self.assertEqual(merged['expected_containers'], ['custom-container'])
        self.assertEqual(merged['postgres']['custom-db'], 'custom')
        self.assertEqual(merged['postgres']['postgres'], 'new-api')
        self.assertEqual(set(merged['paths']), {'/custom/service', '/etc/nginx', '/etc/ssl', '/root/eshop'})
        self.assertEqual(set(merged['redis']), {'custom-redis', 'redis'})


if __name__ == '__main__':
    unittest.main()
