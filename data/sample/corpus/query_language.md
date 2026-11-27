# TQL: The Tidewater Query Language

Queries are written in TQL, a pipeline language in which each stage transforms the output of the stage before it. Stages are separated by the pipe character.

## A first query

    from cpu_usage
    | where host = "web-1" and region = "eu"
    | range last 6h
    | window 1m mean(value)

This selects one series, limits it to the last six hours and returns one averaged point per minute. Every query must contain a `range` stage; a query without a time range is rejected with error TW-2001, because an unbounded scan could read the entire database.

## Selecting series

The `where` stage filters on tags. Besides equality it supports `!=`, regular expression matching with `=~` and negated matching with `!~`. Regular expressions are anchored at both ends, so `host =~ "web"` matches only a host named exactly web; use `"web.*"` to match a prefix.

## Aggregation

`window <interval> <function>` aggregates over fixed time buckets. `group by <tag>` splits the result into one series per tag value before aggregating. The function `rate()` converts a monotonically increasing counter into a per-second rate and handles counter resets automatically.

## Joining results

TQL has no general join. Two pipelines can be combined with `math`, which evaluates an arithmetic expression over series that share the same tags and timestamps, for example to divide an error count by a request count.

## Limits and timeouts

A query is cancelled if it runs longer than 30 seconds; the limit is set by `query.timeout`. A single query may return at most 500,000 points, controlled by `query.max_points`. Queries that would exceed the limit fail with error TW-2040 instead of returning a truncated result.

## Explaining a query

Prefix any query with `explain` to see how many series and segments it would touch without executing it.
