# Write API

Tidewater accepts writes over HTTP on port 8428.

## Line format

The native format is one point per line:

    cpu_usage,host=web-1,region=eu value=0.64,throttled=false 1716200000000000000

A line consists of the measurement name, comma-separated tags, a space, comma-separated fields, another space and a timestamp. If the timestamp is omitted, the server assigns its own receive time. Timestamps are interpreted as nanoseconds unless the request sets the `precision` parameter to `s`, `ms` or `us`.

## Sending a batch

    curl -X POST "http://localhost:8428/api/v2/write?db=metrics&precision=ms" \
      -H "Authorization: Bearer $TW_TOKEN" --data-binary @points.txt

A successful write returns HTTP 204 with an empty body. The recommended batch size is between 5,000 and 10,000 points; the request body may be compressed with gzip or zstd. Bodies larger than 32 MB after decompression are rejected with HTTP 413.

## Partial failures

By default a batch is all-or-nothing: if any line fails to parse, nothing is written and the response is HTTP 400 with the number of the first bad line. Adding `partial=true` to the query string changes this, so that valid lines are written and the response lists the rejected ones.

## Type conflicts

The type of a field is fixed by the first point that writes it. Writing a string into a field that was created as a float fails with error TW-4003. The only way to change a field's type is to write to a new field name.

## Other protocols

Tidewater can also ingest Prometheus remote-write on `/api/v1/prom/write` and OpenTelemetry metrics over OTLP/HTTP on `/v1/metrics`. Both are translated into the native data model: label sets become tags and the sample value is stored in a field called `value`.

## Idempotency

Writing the same point twice is harmless. Points with an identical series and timestamp overwrite each other, so clients can safely retry a batch after a timeout.
