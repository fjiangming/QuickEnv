# Online host backup

One host executor, installed by QuickEnv or directly from this directory. The
executor, policy and tests are versioned together here; a server does not depend
on a sibling checkout or a separately published image.

Deployment and acceptance evidence: [2026-11-17 repair](PRODUCTION-20261117.md).

The schema-3 backup deliberately excludes **all conversation records**, their
metadata, history and pending push jobs. Only encrypted `cl_policies` and
`cl_push_policies` plus the original 32-byte `archive.key` are exported. This is
not a conversation history backup. Restoring settings creates an empty archive;
the application initializes its event tables and fresh push cursor on startup.

The backup destination, conversation bodies, SQLite WAL/SHM sidecars, temporary
files and live PostgreSQL/Redis data directories are excluded before opening
files; PostgreSQL and Redis are represented by consistent logical/RDB exports.
The degradation detector's generated `artifacts/` subtree is skipped **before**
enumeration so rotation during a backup does not invalidate its file list.
The detector's SQLite database is snapshotted intact, including configuration,
detection history and inline results. Its credential key and model files remain
in the backup. After recovery, old artwork links may point at missing files.
Unrelated services' `artifacts/` trees, logs and maintenance backups are retained.
A second payload check refuses to publish forbidden paths. Financial
databases, native PostgreSQL exports, Redis RDBs, application configuration,
keys, certificates and the actual Sub2API executable remain recoverable.

## Installation

Review `server-config.example.json` against the actual host inventory first.
The reviewed names are checked, and `include_unlisted_containers=true` also
captures any newly added container instead of silently omitting it. Re-running
the installer merges newly added coverage paths into an existing policy without
discarding host-specific roots or container names.

The optional system monitor's deployment directory, host agent state and
executable are covered separately from its Docker data volume. Review these
paths on hosts with a custom install. Agent state includes its identity key:
restore it only when replacing the same monitored host, never to enroll a
second live host with a duplicate identity.

```sh
python3 install.py --config server-config.example.json
python3 /usr/local/libexec/sub2api-online-backup/vps_backup.py plan
python3 /usr/local/libexec/sub2api-online-backup/vps_backup.py health
systemctl list-timers --all sub2api-online-backup.timer
journalctl -u sub2api-online-backup.service
```

The installer enables only `sub2api-online-backup.timer` (03:00 Asia/Shanghai,
no jitter or missed-run catch-up), then removes obsolete standalone QuickEnv
backup jobs from the root crontab without disturbing unrelated jobs. Reinstall
after restoring an old host; never re-add the old backup cron line. Hosts
without cron or a root crontab are supported. The legacy `--no-cron` option
is accepted but no longer needed. Deployment and QuickEnv verification do not
start a full backup. Only run `systemctl start sub2api-online-backup.service`
when an extra manual backup is intended.

`ExecStopPost` checks services and cleans abandoned staging even if
the main process was killed. It can start an unexpectedly stopped required
service; it never restarts a running/unhealthy database or application. Declare
intentional maintenance in `/run/sub2api-backup-maintenance.json` as a JSON array
of container/systemd names. Remove the file when maintenance ends.

PostgreSQL uses consistent online `pg_dump`; SQLite uses its online backup API;
Redis uses BGSAVE. These are per-database snapshots, not a global transaction.
Ordinary files must remain stable during their individual copy. Container
identity/image/start times must remain unchanged during the backup. CPU/IO are
limited by systemd; online backup still consumes shared storage resources.

The space budget includes staging, incompressible output, exports and image
artifacts plus a 10 GiB business reserve. Space is checked during database/file
copy and compression. Failed jobs publish no success report. Seven successful
daily archives and a 40 GiB budget are targets; retention never removes the last
successful recovery point merely to satisfy the budget. Backup failures appear
as a failed systemd unit with structured journal events.

## Archive and verification

`vps-online-*.tar.zst`, `.sha256` and `.report.json` are stored in the Syncthing
backup folder. `images/<image-id>.tar.zst` is saved once per immutable image and
referenced by the daily manifest. **Copy the images directory as well as the
daily archive**. Syncthing already shares their common parent. The manifest
records every container, named volume and explicit database-volume replacement;
the actual updated main binary is separately saved under `runtime/sub2api.binary`.

```sh
python3 /usr/local/libexec/sub2api-online-backup/verify_backup.py ARCHIVE --restore
```

Verification checks archive/file/image hashes, SQLite integrity and forbidden
paths. `--restore` loads both PostgreSQL dumps and Redis RDBs in disposable,
network-isolated containers without host ports, then uses the deployed
operations-center image to decrypt policy-only settings with an empty history.
Only containers with the generated `vps-online-verify-` prefix are removed.

## Disaster recovery

1. Verify the archive and its image artifacts; install matching Docker, Python,
   pysqlite3 (SQLite >= 3.37) and zstd. Preserve the entire source backup folder.
2. Decompress each required `images/<id>.tar.zst` and pipe it into `docker load`.
   The manifest records original image IDs, configured names and repo digests.
3. Extract the archive into a private staging directory. Use its deployment
   files and container mount inventory to create the original named volumes.
   Restore `files/` under their original absolute paths with ownership/modes.
   Live PostgreSQL directories were intentionally not copied.
4. Initialize empty PostgreSQL data directories. Restore the corresponding
   `database/*-globals.private.sql`, create the original databases and restore
   `database/*.dump` with `pg_restore --exit-on-error`. Restore Redis RDB files
   to the original configured data directories before starting Redis.
5. Restore the actual Sub2API binary from `runtime/sub2api.binary` at the recorded
   runtime path. Preserve fork image channels; do not switch to upstream images.
6. Restore conversation settings into a **new empty** conversation directory:

   ```sh
   python3 vps_backup.py restore-conversation-settings \
     --source PAYLOAD/conversation-settings/operations-center \
     --target NEW_OPERATIONS_VOLUME/conversation-logs
   ```

7. Start databases and applications with the original environment, ownership,
   keys and mounts. Reconcile operator jobs against the native financial state;
   do not directly modify balances. Re-run the installer after restoring systemd
   units and cron jobs. Check health, confirm the single timer and verify
   off-host synchronization. Historical conversation bodies and
   their pending delivery jobs are intentionally unavailable from this backup.

Do not run an old-server copy of business jobs concurrently with the recovered
host. An old `.tar.gz` or schema-1 `vps-full-*.tar.zst` requires its legacy
recovery procedure; the new policy-only archive is a different format.

## Tests

```sh
python3 -m unittest discover -s . -p 'test_*.py' -v
```
