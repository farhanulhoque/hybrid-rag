# Clustering and Replication

A Tidewater cluster spreads data across nodes for capacity and keeps several copies of it for availability.

## Shards

Each database is divided into shards. A series is assigned to a shard by hashing its measurement name and tags, so all points of one series live together. The number of shards is chosen when the database is created, defaults to 16 and cannot be changed afterwards without rebuilding the database.

## Replication factor

Every shard is stored on several nodes. The replication factor defaults to 3 and can be set per database. One replica of each shard is the leader and receives all writes for it; the others are followers that copy the leader's write-ahead log. Leaders are elected with the Raft consensus protocol, and a new election normally completes within 5 seconds of a leader failure.

## Consistency

A write is acknowledged once a majority of replicas have stored it. With the default factor of 3, a cluster therefore tolerates the loss of one node without losing acknowledged data or availability. Queries are served by any replica by default and may lag the leader by a few hundred milliseconds. Passing `consistency=strong` on a query routes it to shard leaders only, which guarantees read-your-writes at the cost of higher latency.

## Adding and removing nodes

New nodes join with `tw cluster join <address>`. The cluster rebalances shards automatically, moving at most two shards at a time so that the transfer does not saturate the network. To remove a node gracefully, run `tw cluster drain <node-id>` and wait until it holds no shards before shutting it down.

## Cross-region replication

Replicating a database to a second region asynchronously is a feature of the Harbor edition. It ships sealed segments rather than individual writes, so the remote copy typically trails the primary by 10 to 15 minutes.

## Split brain

A node that cannot reach a majority of the cluster stops accepting writes and returns error TW-5030 until connectivity is restored.
