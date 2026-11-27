# Alerting

Tidewater can evaluate alert rules itself, so small installations do not need a separate alerting system.

## Rules

An alert rule is a TQL query plus a condition, an evaluation interval and a duration. The rule below fires when average CPU usage on any host stays above 90 percent for ten minutes:

    tw alert create --name high-cpu \
      --query 'from cpu_usage | range last 5m | group by host | window 5m mean(value)' \
      --condition '> 0.9' --every 1m --for 10m

Rules are evaluated every minute by default. The `--for` duration prevents flapping: the condition has to hold for the whole duration before the alert moves from pending to firing.

## States

An alert is in one of four states. It is `ok` while the condition is false, `pending` once the condition is true but the duration has not elapsed, `firing` after that, and `nodata` when the query returns no series at all. By default `nodata` is treated as a problem and sends a notification after 5 minutes, since a host that stops reporting is often worse than one reporting bad values.

## Notification channels

Notifications are sent through channels. Built-in channel types are email, Slack, PagerDuty and generic webhooks. A webhook receives a JSON document describing the alert and is retried up to 5 times with exponential backoff if the receiver does not answer with a 2xx status.

## Silences and grouping

A silence suppresses notifications for alerts matching a set of tags during a time window, which is useful during planned maintenance. Alerts that fire within 30 seconds of each other and share a rule are grouped into one notification to avoid alert storms.

## Limits

One node evaluates at most 2,000 alert rules. In a cluster, rules are distributed across nodes, and each rule is evaluated by exactly one node at a time; if that node fails, another node takes the rule over within one evaluation interval.
