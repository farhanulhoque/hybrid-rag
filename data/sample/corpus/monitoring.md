# Monitoring Tidewater

Tidewater exposes its own health in Prometheus format at `/metrics` on port 8428. The endpoint does not require authentication unless `metrics.require_auth` is enabled.

## Metrics worth alerting on

`tw_ingest_points_total` counts accepted points; its rate is your ingest throughput. `tw_ingest_backpressure_seconds_total` increases whenever writers are being slowed down because compaction cannot keep up, and any sustained growth deserves attention.

`tw_wal_pending_bytes` is the amount of write-ahead log not yet flushed into segments. It normally stays below 1 GB. A value that keeps climbing means flushes are failing, most often because the disk is full.

`tw_series_active` is the number of series that received a point in the last hour. Watch it for sudden jumps: a deploy that adds a high-cardinality tag can multiply it within minutes.

`tw_query_duration_seconds` is a histogram of query latency. Alert on the 99th percentile rather than the mean, since a few slow dashboards can hide behind a healthy average.

## Health endpoints

`/healthz` returns 200 as soon as the process is running. `/readyz` returns 200 only after WAL replay has finished and the node can serve queries; use it for load balancer checks and Kubernetes readiness probes.

## Logs

The server logs to standard error in JSON. The log level defaults to `info` and can be changed at runtime, without a restart, by sending `tw admin log-level debug`. Any query that takes longer than 5 seconds is written to the slow query log together with its text and the number of series it scanned.

## Dashboards

A ready-made Grafana dashboard is published with ID 18274. It covers ingestion, compaction, queries and cluster state.

## Capacity planning

Plan for roughly 2 KB of memory per active series for the series index, plus the memtable. Disk usage can be estimated as points per day multiplied by 1.4 bytes, multiplied by the retention period in days.
