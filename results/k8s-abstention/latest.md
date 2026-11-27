# Abstention: 200 answerable + 60 unanswerable questions

- Retriever `hybrid+rerank` on `k8s__structural-300`; score = best cross-encoder score of the top 5
- Split 50/50 per class (seed 0). Threshold chosen on dev: highest that skips at most 1% of answerable dev questions -> **ABSTAIN_BELOW = 0.3472** (caught 25/30 unanswerable dev questions)
- Top-score quartiles: answerable 0.924 / 0.972 / 0.991; near-miss 0.024 median; off-topic 0.0013 median

## Test half (Wilson 95% intervals)

| | rate |
|---|---|
| answerable questions wrongly skipped by the gate | 1/100 = 1% [0%, 5%] |
| off-topic caught by the gate | 15/15 = 100% [80%, 100%] |
| near-miss caught by the gate | 14/15 = 93% [70%, 99%] |
| off-topic declined by the model alone (no gate) | 15/15 = 100% [80%, 100%] |
| near-miss declined by the model alone (no gate) | 12/15 = 80% [55%, 93%] |
| off-topic declined by gate or model | 15/15 = 100% [80%, 100%] |
| near-miss declined by gate or model | 15/15 = 100% [80%, 100%] |

## Unanswerable test questions the model answered anyway (no gate)

| category | top score | question | answer (first 200 chars) |
|---|---|---|---|
| near-miss | 0.1146 | Which port does the Docker daemon listen on for unencrypted TCP connections? | The Docker daemon listens on port 2375 for unencrypted TCP connections [5]. |
| near-miss | 0.0008 | How do I turn on automatic mTLS between services with Linkerd? | Unfortunately, the provided sources do not contain information on how to turn on automatic mTLS between services with Linkerd. |
| near-miss | 0.3234 | Which Helm command shows the values of a deployed release? | helm get values [1][3][5] |
