#!/bin/bash
# The canonical executor is installed from this QuickEnv checkout by
# services/syncthing/service.sh. Manual use only: the systemd timer schedules it.
set -euo pipefail
if [[ ! -f /etc/sub2api-online-backup.json || ! -x /usr/local/libexec/sub2api-online-backup/vps_backup.py ]]; then
    echo 'QuickEnv online backup is not installed; run the Syncthing service installer first.' >&2
    exit 1
fi
exec systemctl start sub2api-online-backup.service
