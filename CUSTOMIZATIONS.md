# Customization ledger

## 2026-12-24: One systemd backup schedule

QuickEnv installs `sub2api-online-backup.timer` at 03:00 Asia/Shanghai with no
random delay or catch-up. It removes the old standalone backup entries from
root's crontab only after checking the timer is running and enabled. The legacy
wrapper remains available for explicit manual runs. QuickEnv `verify` checks
the inventory and service health without creating a backup. The schedule
descriptions below and in the November production notes are historical.

Skip the degradation detector's generated `artifacts/` tree before enumeration
so artwork rotation cannot invalidate the file list during database exports.
Keep its entire SQLite database (including detection history), key and model
files. Other services' `artifacts/` directories are not excluded by name.

Add the system monitor Compose directory, native agent directory and executable
to the optional host inventory. Docker volume discovery alone cannot cover them.

## 2026-12-23: Canonical full backup in QuickEnv

The backup executor is now vendored under
`services/syncthing/backup/host-backup` and installed directly from this
repository. The server no longer imports a sibling `sub2api-extra` checkout for
backup code, so the GitHub commit and the deployed executor are the same source.

- At the time of this change `backup-all.sh` started the reviewed systemd
  unit from cron. This was superseded by the systemd timer above.
- `vps_backup.py` discovers every container and named volume, retains legacy
  service paths, exports PostgreSQL/Redis, snapshots SQLite, preserves image
  archives and records coverage/exclusions in the manifest.
- `server-config.example.json` includes Nginx, certificates, x-ui, 3x-sub,
  eshop, `/opt/sync-tool`, cron/systemd and `/www` paths. Unlisted containers
  are included automatically.
- `verify_backup.py` and the focused `test_backup.py` remain alongside the
  executor for offline verification.

Validation completed locally: Python compilation, JSON validation and all twelve
focused backup tests pass. The server must be updated by running the QuickEnv
Syncthing installer; an old running systemd unit is not considered updated until
its installed `vps_backup.py` checksum matches this checkout.
