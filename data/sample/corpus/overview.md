# Tidewater Overview

Tidewater is an open-source time-series database built for infrastructure metrics and sensor telemetry. It stores timestamped measurements in a columnar format and is written in Rust. The first public release, version 0.1, shipped in March 2021 under the Apache 2.0 license.

## Design goals

Tidewater was designed around three goals. First, ingestion must never block on queries: writes land in an in-memory buffer and an append-only log before they are indexed. Second, storage cost should scale with the amount of information rather than the number of points, which is why every column is compressed with a codec chosen for its data type. Third, a single node should be useful on its own. Clustering is optional, and a laptop install uses the same binary as a production cluster.

## Data model

Data is organised into databases, and each database contains series. A series is identified by a measurement name plus a set of key-value tags, for example `cpu_usage{host="web-1",region="eu"}`. Each point in a series has a nanosecond-precision timestamp and one or more typed fields. Supported field types are float64, int64, boolean and string. Tags are always strings and are indexed; fields are not indexed.

## When not to use it

Tidewater is a poor fit for workloads that update or delete individual points frequently, because stored segments are immutable and a delete is recorded as a tombstone that is only applied during compaction. It is also not a general-purpose relational database: there are no joins across measurements and no transactions spanning more than one write batch.

## Editions

The community edition contains every feature described in this documentation except cross-region replication, which is part of the commercial Harbor edition.
