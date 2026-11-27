# Configuration Reference

Tidewater reads its configuration from a TOML file, by default `/etc/tidewater/tidewater.toml`. Every setting can also be supplied as an environment variable: take the setting's path, replace dots with underscores, convert it to upper case and add the prefix `TW_`. For example, `query.timeout` becomes `TW_QUERY_TIMEOUT`. Environment variables take precedence over the file.

## Server

`server.listen` is the address of the HTTP API and defaults to `0.0.0.0:8428`. `server.data_dir` is where segments, the series index and the write-ahead log are stored. `server.max_connections` limits concurrent client connections and defaults to 4096.

## Ingestion

`ingest.max_body_mb` is the largest accepted request body after decompression (default 32). `ingest.out_of_order_window` is how far in the past a point may be and still be accepted (default `2h`). `wal.sync` selects the durability mode: `interval` (the default) or `always`.

## Queries

`query.timeout` (default `30s`) and `query.max_points` (default 500000) bound a single query. `query.max_concurrent` limits how many queries run at once; it defaults to twice the number of CPU cores, and additional queries wait in a queue for up to 10 seconds before failing with error TW-2050.

## Memory

`memory.limit` sets a ceiling for the process and defaults to 80 percent of system memory. When usage reaches the limit, the engine flushes the memtable early and then starts rejecting the most expensive queries. `cache.block_mb` sizes the cache of decompressed column blocks and defaults to one quarter of the memory limit.

## Reloading

Settings under `query`, `compaction` and `log` can be changed without downtime: edit the file and send SIGHUP to the process, or run `tw admin reload`. Changes to `server`, `wal` and `tls` settings require a restart.

## Validation

Run `tw config check` before restarting. It parses the file, reports unknown keys and warns about combinations that are legal but risky, such as a memory limit above 90 percent.
