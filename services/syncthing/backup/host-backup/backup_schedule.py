"""The systemd timer owns scheduling. Preserve unrelated root cron jobs."""
import os
from pathlib import Path
import re
import shlex
import subprocess


TIMER = 'sub2api-online-backup.timer'
LEGACY_WRAPPERS = {
    home + '/syncthing/scripts/backup-all.sh' for home in ('/root', '$HOME', '${HOME}', '~')
} | {'/usr/local/libexec/vps-full-backup.py'}


def root_crontab():
    """New hosts may have no cron package or no root crontab."""
    try:
        result = subprocess.run(['crontab', '-l'], capture_output=True,
                                env={**os.environ, 'LC_ALL': 'C'})
    except FileNotFoundError:
        return b''
    if result.returncode == 1 and result.stderr.strip() == b'no crontab for root':
        return b''
    result.check_returncode()
    return result.stdout


def legacy_job(line):
    if not line or line.startswith('#') or re.match(r'^\w+\s*=', line):
        return False
    fields = 1 if line.startswith('@') else 5
    parts = line.split(None, fields)
    if len(parts) <= fields:
        return False
    try:
        args = shlex.split(parts[-1], comments=True)
    except ValueError:
        return False
    # Only migrate standalone backup invocations, not other commands which
    # happen to mention their paths or share a shell command line.
    if not args or any(re.search(r'[;|]|(?<!>)&', word) for word in args):
        return False
    for i, arg in enumerate(args):
        if re.match(r'^\d*>', arg):
            args = args[:i]
            break
    if args and Path(args[0]).name in ('bash', 'sh', 'python3'):
        args = args[1:]
    if not args:
        return False
    if Path(args[0]).name == 'systemctl':
        return [arg for arg in args[1:] if arg != '--no-block'] in (
            ['start', 'sub2api-online-backup.service'], ['start', 'sub2api-online-backup'])
    if args == ['/usr/local/libexec/sub2api-online-backup/vps_backup.py', 'run']:
        return True
    return len(args) == 1 and args[0] in LEGACY_WRAPPERS


def without_legacy_jobs(content):
    lines = content.decode('utf-8', 'surrogateescape').splitlines(keepends=True)
    removed = {i for i, line in enumerate(lines) if legacy_job(line.strip())}
    # Older installs appended a dedicated CRON_TZ and job at the very end.
    # Never change the timezone of a surviving job.
    for i in sorted(removed):
        if i and lines[i - 1].strip() == 'CRON_TZ=Asia/Shanghai' and all(
                j in removed or not line.strip() or line.lstrip().startswith('#')
                for j, line in enumerate(lines[i:], i)):
            removed.add(i - 1)
    return ''.join(line for i, line in enumerate(lines) if i not in removed).encode('utf-8', 'surrogateescape')


def enable_timer():
    subprocess.run(['systemctl', 'daemon-reload'], check=True)
    subprocess.run(['systemctl', 'enable', '--now', TIMER], check=True)
    subprocess.run(['systemctl', 'is-active', '--quiet', TIMER], check=True)
    subprocess.run(['systemctl', 'is-enabled', '--quiet', TIMER], check=True)
    current = root_crontab()
    cleaned = without_legacy_jobs(current)
    if cleaned != current:
        if root_crontab() != current:
            raise RuntimeError('Root crontab changed during installation; retry')
        subprocess.run(['crontab', '-'], input=cleaned, check=True)
