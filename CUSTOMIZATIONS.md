# Customization ledger

## 2026-12-23: Canonical full backup in QuickEnv

The backup executor is now vendored under
`services/syncthing/backup/host-backup` and installed directly from this
repository. The server no longer imports a sibling `sub2api-extra` checkout for
backup code, so the GitHub commit and the deployed executor are the same source.

- `backup-all.sh` remains the only cron entry point and starts the reviewed
  systemd unit.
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
