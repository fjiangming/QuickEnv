import importlib.util
import json
import subprocess
import unittest
from pathlib import Path
from unittest.mock import call, patch

import backup_schedule as schedule


ROOT = Path(__file__).parent
SPEC = importlib.util.spec_from_file_location('host_backup_install', ROOT / 'install.py')
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class InstallPolicyTests(unittest.TestCase):
    def test_upgrade_adds_optional_monitor_files_without_requiring_an_agent(self):
        defaults = json.loads((ROOT / 'server-config.example.json').read_text())
        existing = {'paths': ['/custom/service'], 'expected_containers': ['custom']}
        merged = MODULE.merge_policy(existing, defaults)
        monitor = {'/root/system-monitor', '/var/lib/system-monitor/agent', '/usr/local/bin/system-monitor'}
        self.assertTrue(monitor.issubset(merged['paths']))
        self.assertTrue(monitor.isdisjoint(merged['required_paths']))
        self.assertEqual(merged['expected_containers'], ['custom'])
        self.assertEqual(MODULE.merge_policy(merged, defaults), merged)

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


class ScheduleTests(unittest.TestCase):
    original = (b'CRON_TZ=Asia/Shanghai\n0 3 * * * /root/syncthing/scripts/backup-all.sh '
                b'>> /root/syncthing/backups/cron.log 2>&1\n')

    def test_migrates_old_and_restored_wrappers_but_not_other_tasks(self):
        preserved = (b'# example: /root/syncthing/scripts/backup-all.sh\n'
                     b'@daily echo /root/syncthing/scripts/backup-all.sh\n'
                     b'MAILTO=ops\n12 1 * * * /opt/backup-all.sh\n'
                     b'15 5 * * * /root/syncthing/scripts/backup-all.sh.old\n'
                     b'20 5 * * * /root/syncthing/scripts/backup-all.sh >> file & run-other-job\n'
                     b'25 2 * * * /opt/tools/job && systemctl start sub2api-online-backup\n')
        jobs = (b'@daily /usr/local/libexec/vps-full-backup.py\n'
                b'0 3 * * * $HOME/syncthing/scripts/backup-all.sh >> $HOME/syncthing/backups/cron.log 2>&1\n'
                b'@daily /usr/bin/systemctl start sub2api-online-backup.service\n'
                b'0 3 * * * python3 /usr/local/libexec/sub2api-online-backup/vps_backup.py run\n')
        self.assertEqual(schedule.without_legacy_jobs(preserved + jobs + self.original), preserved)
        self.assertEqual(schedule.without_legacy_jobs(self.original), b'')
        self.assertEqual(schedule.without_legacy_jobs(self.original + preserved),
                         b'CRON_TZ=Asia/Shanghai\n' + preserved)

    def test_second_install_does_not_write_cron_or_run_a_backup(self):
        with patch.object(schedule, 'root_crontab', side_effect=[self.original, self.original, b'']), \
                patch.object(schedule.subprocess, 'run') as run:
            schedule.enable_timer()
            schedule.enable_timer()
        timer_call = call(['systemctl', 'enable', '--now', schedule.TIMER], check=True)
        self.assertEqual(run.call_args_list.count(timer_call), 2)
        self.assertEqual([c for c in run.call_args_list if c.args[0][0] == 'crontab'],
                         [call(['crontab', '-'], input=b'', check=True)])
        self.assertFalse(any('sub2api-online-backup.service' in c.args[0] for c in run.call_args_list))
        timer = (ROOT / schedule.TIMER).read_text()
        self.assertEqual(timer.count('OnCalendar='), 1)
        self.assertIn('OnCalendar=*-*-* 03:00:00 Asia/Shanghai', timer)
        self.assertIn('RandomizedDelaySec=0', timer)
        self.assertIn('Persistent=false', timer)
        self.assertIn('AccuracySec=1s', timer)

    def test_failures_leave_cron_untouched(self):
        failure = subprocess.CalledProcessError(1, 'systemctl')
        with patch.object(schedule.subprocess, 'run', side_effect=failure), \
                patch.object(schedule, 'root_crontab') as read:
            with self.assertRaises(subprocess.CalledProcessError):
                schedule.enable_timer()
            read.assert_not_called()
        with patch.object(schedule.subprocess, 'run', side_effect=[None, None, None, failure]), \
                patch.object(schedule, 'root_crontab') as read:
            with self.assertRaises(subprocess.CalledProcessError):
                schedule.enable_timer()
            read.assert_not_called()
        with patch.object(schedule, 'root_crontab', side_effect=[self.original, b'new\n']), \
                patch.object(schedule.subprocess, 'run') as run:
            with self.assertRaises(RuntimeError):
                schedule.enable_timer()
            self.assertFalse(any(c.args[0][0] == 'crontab' for c in run.call_args_list))

    def test_empty_or_missing_cron_is_valid_but_errors_are_not_silenced(self):
        with patch.object(schedule.subprocess, 'run', side_effect=FileNotFoundError()):
            self.assertEqual(schedule.root_crontab(), b'')
        with patch.object(schedule.subprocess, 'run') as run:
            run.return_value = subprocess.CompletedProcess([], 1, b'', b'no crontab for root\n')
            self.assertEqual(schedule.root_crontab(), b'')
            run.return_value = subprocess.CompletedProcess([], 1, b'', b'access denied')
            with self.assertRaises(subprocess.CalledProcessError):
                schedule.root_crontab()


if __name__ == '__main__':
    unittest.main()
