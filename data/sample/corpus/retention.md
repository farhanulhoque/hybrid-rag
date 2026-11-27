# Retention Policies and Downsampling

Storing every raw point forever is rarely useful. Retention policies control how long data is kept, and downsampling rules keep a coarser version of it for long-term trends.

## Retention policies

A retention policy belongs to a database and has a duration. A new database gets a policy called `default` with a duration of 30 days. To keep data for a year instead:

    tw retention set --database metrics --policy default --duration 365d

Setting the duration to `0` disables expiry, so data is kept indefinitely. Expiry is enforced by the retention sweeper, which runs once per hour and removes whole segments whose newest point is older than the duration. Because only whole segments are dropped, data can outlive its retention period by up to one day.

## Downsampling rules

A downsampling rule continuously aggregates a measurement into a lower resolution and writes the result into another retention policy. A rule has a source, an interval, one or more aggregate functions and a destination:

    tw downsample create --database metrics \
      --source default.cpu_usage --every 5m \
      --aggregates mean,max --into longterm.cpu_usage_5m

Rules are evaluated when a source segment is sealed, not at query time, so they add no overhead to queries. Supported aggregates are mean, min, max, sum, count, first, last and the percentiles p50, p90, p95 and p99.

## Limits

A database can have at most 16 retention policies and 256 downsampling rules. Downsampling a measurement that is itself the output of another rule is allowed, but chains longer than three rules are rejected.

## Backfilling

A new rule only processes data that arrives after it is created. To apply it to existing data, run `tw downsample backfill --rule <id>`; backfill jobs run at low priority and can be paused.
