#!/bin/bash
# The canonical executor is installed from this QuickEnv checkout by
# services/syncthing/service.sh.  Keep this tiny wrapper as the single cron
# entry point so an old cron line cannot accidentally run a second backup.
set -euo pipefail
if [[ ! -f /etc/sub2api-online-backup.json || ! -x /usr/local/libexec/sub2api-online-backup/vps_backup.py ]]; then
    echo 'QuickEnv online backup is not installed; run the Syncthing service installer first.' >&2
    exit 1
fi
exec systemctl start sub2api-online-backup.service
