# Correctness-judge audit: 20 of 144 verdicts (seed 0)

Source: `results/sample-ladder/20261127-112154/answers.jsonl` (sample corpus, judge `qwen2.5:14b-8k`). Each item: question, reference answer, generated answer, judge verdict.

Auditor: Claude Opus 5.5 (an AI model), 2026-11-27. Not a human annotation.

## 1. row `hybrid+rerank`, query s13

**Q:** What is the default value of compaction.io_limit_mb?

**Reference:** 80 MB per second.

**Answer:** 80 MB per second [1]

**Judge:** correct

## 2. row `hybrid+rerank + enforce`, query s17

**Q:** Which percentiles are supported as downsampling aggregates?

**Reference:** p50, p90, p95 and p99.

**Answer:** The supported aggregates for downsampling are mean, min, max, sum, count, first, last and the percentiles p50, p90, p95 and p99 [1].

**Judge:** partial

## 3. row `dense`, query s05

**Q:** What is port 8429 used for?

**Reference:** Communication between cluster nodes.

**Answer:** Port 8429 is used for cluster nodes to talk to each other [1].

**Judge:** correct

## 4. row `dense`, query s33

**Q:** Which endpoint should a load balancer probe to know a node can actually serve traffic?

**Reference:** /readyz

**Answer:** /readyz [4]

**Judge:** correct

## 5. row `hybrid+rerank`, query s29

**Q:** Does taking a backup interrupt incoming writes?

**Reference:** No, taking a snapshot does not pause ingestion.

**Answer:** Taking a backup in Tidewater does not pause ingestion [1]. The engine flushes the memtable, then creates hard links to the current segment files, so a snapshot on the same filesystem is created in seconds and initially uses no extra disk space [1].

**Judge:** partial

## 6. row `hybrid+rerank`, query s26

**Q:** How many machines can fail without losing confirmed data in a standard cluster setup?

**Reference:** One node, with the default replication factor of 3.

**Answer:** A write is acknowledged once a majority of replicas have stored it. With the default factor of 3, a cluster therefore tolerates the loss of one node without losing acknowledged data or availability [1].

**Judge:** correct

## 7. row `hybrid+rerank + enforce`, query s15

**Q:** How long is data kept in a freshly created database if I change nothing?

**Reference:** 30 days.

**Answer:** A new database gets a policy called `default` with a duration of 30 days [1].

**Judge:** partial

## 8. row `hybrid+rerank + enforce`, query s02

**Q:** Can numeric measurement values be looked up through an index?

**Reference:** No. Only tags are indexed; fields are not.

**Answer:** I don't know based on the provided sources.

**Judge:** incorrect

## 9. row `hybrid+rerank`, query s25

**Q:** Is it safe for a client to resend a batch after it timed out?

**Reference:** Yes. Identical points overwrite each other, so retries are safe.

**Answer:** Yes, writing the same point twice is harmless [1]. Points with an identical series and timestamp overwrite each other [1]. Clients can safely retry a batch after a timeout [1].

**Judge:** correct

## 10. row `hybrid+rerank + enforce`, query s09

**Q:** What triggers the in-memory buffer of recent points to be written out to a file?

**Reference:** When it reaches 512 MB or is older than 10 minutes.

**Answer:** It is also written out when it is older than 10 minutes [4].

**Judge:** partial

## 11. row `dense + enforce`, query s27

**Q:** How can I make sure a read reflects what I just wrote?

**Reference:** Pass consistency=strong on the query.

**Answer:** By default, this happens once every 100 milliseconds [4].

**Judge:** partial

## 12. row `hybrid+rerank + enforce`, query s28

**Q:** When is error TW-5030 returned?

**Reference:** When a node cannot reach a majority of the cluster.

**Answer:** A node that cannot reach a majority of the cluster stops accepting writes and returns error TW-5030 until connectivity is restored [1].

**Judge:** correct

## 13. row `dense + enforce`, query s17

**Q:** Which percentiles are supported as downsampling aggregates?

**Reference:** p50, p90, p95 and p99.

**Answer:** The supported aggregates for downsampling are mean, min, max, sum, count, first, last and the percentiles p50, p90, p95 and p99 [1].

**Judge:** partial

## 14. row `hybrid+rerank`, query s00

**Q:** Which programming language is the database implemented in?

**Reference:** Rust

**Answer:** Tidewater is written in Rust [1].

**Judge:** partial

## 15. row `dense`, query s12

**Q:** When two points have the same series and time, which one survives merging?

**Reference:** The last write wins.

**Answer:** The last write wins [1].

**Judge:** correct

## 16. row `dense`, query s32

**Q:** Which role is required for creating databases?

**Reference:** superadmin

**Answer:** The admin role is required for creating databases, as it can manage retention policies, downsampling rules, snapshots and other [1].

**Judge:** incorrect

## 17. row `hybrid+rerank`, query s32

**Q:** Which role is required for creating databases?

**Reference:** superadmin

**Answer:** There is one cluster-wide role, `superadmin`, which is required for creating databases [1].

**Judge:** correct

## 18. row `dense + enforce`, query s18

**Q:** Does a newly added rollup rule get applied to history that is already stored?

**Reference:** No, only to data arriving after creation; use backfill for existing data.

**Answer:** No, a new rule only processes data that arrives after it is created [2].

**Judge:** correct

## 19. row `hybrid+rerank + enforce`, query s03

**Q:** What does the Harbor edition add over the community edition?

**Reference:** Cross-region replication.

**Answer:** It also includes the feature of shipping sealed segments rather than individual writes, which allows the remote copy to typically trail the primary by 10 to 15 minutes [2].

**Judge:** partial

## 20. row `dense + enforce`, query s12

**Q:** When two points have the same series and time, which one survives merging?

**Reference:** The last write wins.

**Answer:** The last write wins [1].

**Judge:** correct

## Verdicts

| # | judge | auditor | note |
|---|---|---|---|
| 1 | correct | correct |  |
| 2 | partial | correct | extra correct aggregates listed; rubric: extra correct detail is fine |
| 3 | correct | correct |  |
| 4 | correct | correct |  |
| 5 | partial | correct | 'does not pause ingestion' answers the yes/no question |
| 6 | correct | correct |  |
| 7 | partial | correct | 'a duration of 30 days' is the reference answer |
| 8 | incorrect | incorrect | abstention; rubric scores declining as incorrect |
| 9 | correct | correct |  |
| 10 | partial | partial | one of two triggers (missing 512 MB) |
| 11 | partial | incorrect | answer is unrelated to the question; judge too lenient |
| 12 | correct | correct |  |
| 13 | partial | correct | same as #2 |
| 14 | partial | correct | 'written in Rust' = 'Rust' |
| 15 | correct | correct |  |
| 16 | incorrect | incorrect | admin vs superadmin |
| 17 | correct | correct |  |
| 18 | correct | correct | key fact present; backfill hint is extra |
| 19 | partial | partial | borderline: describes the replication mechanism without naming cross-region |
| 20 | correct | correct |  |

Agreement 14/20 = 70% (Wilson 95% CI 48% to 85%). By judge verdict: correct 10/10, partial 2/8, incorrect 2/2.

Pattern: 5 of 6 disagreements are correct answers scored 'partial' (0.5), so absolute correctness is under-estimated.
