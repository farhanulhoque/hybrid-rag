# Compaction

Because segments are immutable, Tidewater keeps the number of files under control by merging them in the background. This process is called compaction.

## Levels

Segments are organised into four levels. Freshly flushed segments belong to level 0 and cover roughly ten minutes each. When four segments accumulate in a level, they are merged into one segment in the next level. Level 3 segments are final: each covers one full day and is never rewritten unless a delete touches it.

## What compaction does

Merging is more than concatenation. During a merge the engine sorts points that arrived out of order, removes duplicate points that share a series and a timestamp (the last write wins), applies tombstones so deleted data actually disappears from disk, and re-encodes columns with a larger compression window. A level 3 segment is typically 30 percent smaller than the level 0 segments it was built from.

## Resource limits

Compaction competes with ingestion for disk I/O. Two settings keep it in check. `compaction.max_concurrent` limits the number of merges that run in parallel and defaults to 2. `compaction.io_limit_mb` caps the write rate of all merges combined and defaults to 80 MB per second. If compaction falls behind, the number of level 0 segments grows; once it passes 64, the server starts delaying writes, and the metric `tw_ingest_backpressure_seconds_total` begins to increase.

## Forcing a compaction

A full compaction of one database can be requested manually with `tw compact --database <name> --full`. This rewrites every segment and is mainly useful after a bulk delete, when you want to reclaim disk space without waiting for the background schedule. Expect it to take around one minute per 5 GB of stored data.

## Out-of-order writes

Points older than the out-of-order window, which is 2 hours by default, are rejected with error TW-4012 rather than being accepted and merged later.
