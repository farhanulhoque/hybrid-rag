# Backup and Restore

## Snapshots

A backup in Tidewater is a snapshot: a consistent, point-in-time copy of a database's segments and series index. Taking one does not pause ingestion. The engine flushes the memtable, then creates hard links to the current segment files, so a snapshot on the same filesystem is created in seconds and initially uses no extra disk space.

    tw snapshot create --database metrics --out /backups/metrics-2024-05-20

## Incremental backups

Because segments are immutable, a later snapshot shares most of its files with the previous one. Passing `--since <previous-snapshot>` writes only the segments that are new, which usually amounts to a small fraction of the full size. A chain of incremental snapshots can be restored only if every link in it is present; run `tw snapshot verify` to check a chain for missing or corrupted files. Verification compares each file against a SHA-256 checksum recorded in the snapshot manifest.

## Object storage

Snapshots can be written directly to S3-compatible object storage by using an `s3://` URL as the output. Uploads are parallelised over 8 connections by default. Credentials are read from the standard AWS environment variables.

## Restore

    tw snapshot restore --from /backups/metrics-2024-05-20 --database metrics_restored

Restoring into an existing database name is refused unless `--overwrite` is given. A restore brings back data up to the moment of the snapshot; anything written afterwards is not recovered. To shorten that gap, archive the write-ahead log as well: with `wal.archive_dir` set, closed WAL files are copied there and can be replayed on top of a restored snapshot with `tw wal replay`.

## Scheduling

Tidewater has no built-in scheduler for backups. The usual approach is a cron job or systemd timer that runs a full snapshot weekly and an incremental one every night.
