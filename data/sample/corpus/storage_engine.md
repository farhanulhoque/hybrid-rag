# Storage Engine

Tidewater's storage engine is a log-structured design with three stages: the write-ahead log, the memtable and immutable segments.

## Write-ahead log

Every write batch is appended to the write-ahead log (WAL) before it is acknowledged. The WAL is split into files of 64 MB. By default the log is flushed to disk with fsync once every 100 milliseconds, which means a power failure can lose at most the last 100 ms of acknowledged writes. Setting `wal.sync = "always"` makes every batch durable before the acknowledgement, at a cost of roughly 40 percent lower ingest throughput on typical SSDs.

## Memtable

Recent points live in the memtable, an in-memory structure sorted by series and timestamp. When the memtable reaches 512 MB, or when it is older than 10 minutes, it is frozen and written out as a segment. Queries read from the memtable and from segments at the same time, so new data is visible to queries immediately after it is acknowledged.

## Segments

A segment is an immutable file that covers a time range. Inside a segment, each field is stored as a separate column. Timestamps are encoded with delta-of-delta compression, floating point values with a Gorilla-style XOR codec, integers with zig-zag varint encoding and strings with a dictionary followed by LZ4. On typical infrastructure metrics this brings the cost of a point down to about 1.4 bytes.

## Series index

Tag lookups are served by an inverted index that maps each tag key-value pair to the list of series that carry it. The index is stored separately from the segments and is memory-mapped. High-cardinality tags, such as a request ID or a user ID, inflate this index quickly; as a rule of thumb, keep the number of active series on one node below 10 million.

## Crash recovery

On startup the engine replays any WAL files that are newer than the last flushed segment. Replay speed is around 1 GB of log per 20 seconds on SSD storage.
