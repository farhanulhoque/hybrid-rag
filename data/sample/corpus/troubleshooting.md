# Troubleshooting

## Writes are rejected with TW-4012

Error TW-4012 means a point's timestamp is older than the out-of-order window. This usually happens when an agent buffers data during a network outage and then sends it hours later, or when a client's clock is wrong. Either raise `ingest.out_of_order_window` (the default is 2 hours) or fix the sender's clock. Raising the window increases memory use, because the engine has to keep more recent segments open for merging.

## Queries fail with TW-2040

The query would return more than `query.max_points` points. Add a `window` stage to aggregate the data, narrow the time range or filter on more tags. Raising the limit is possible but shifts the problem to the client, which then has to hold the whole result in memory.

## The server uses too much memory

The most common cause is series cardinality. Check `tw_series_active`; if it is in the tens of millions, find the offending tag with `tw inspect cardinality --database <name>`, which lists the tag keys with the most distinct values. Typical culprits are tags that contain request IDs, session IDs or full URLs. Such values belong in fields, not tags.

## Disk usage does not go down after a delete

Deletes write tombstones; the space is reclaimed only when the affected segments are compacted. Run a full compaction if you need the space back immediately.

## A node will not start after a crash

If startup stops with error TW-1007, the last WAL file is truncated or corrupt, usually after a power loss. Start the server once with `--wal-repair`; it discards the damaged tail of the log and keeps everything before it. At most the final 100 milliseconds of writes are lost in the default sync mode.

## Clock skew warnings in a cluster

Cluster nodes compare clocks every 30 seconds and log a warning when the difference exceeds 500 milliseconds. Skew above 5 seconds causes a node to be marked unhealthy. Run NTP or chrony on every node.

## Getting help

Attach the output of `tw support bundle` to bug reports. The bundle contains configuration, recent logs and metrics, with tokens and passwords removed.
