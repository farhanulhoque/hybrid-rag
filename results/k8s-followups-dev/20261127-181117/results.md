# Follow-up rewriting: 26 conversations

- Eval set: `data/k8s_followups_dev.jsonl` (hand-written, evidence verified verbatim)  |  index `k8s__structural-300`
- Rewriter: `llama3.1:8b-8k`, temperature 0; rewrite p50 283 ms, p95 353 ms
- Rewrite prompt: `experiments/rewrite_prompts/v3_subject_first.txt`
- Rewrites that changed the question: 24 of 26; context-dependent follow-ups left unresolved (unchanged): 0 of 22; self-contained follow-ups left unchanged: 2 of 4
- Intervals: 95% bootstrap over conversations; `*` = paired interval excludes 0

## hybrid+rerank

| question form | recall@10 | ndcg@10 | hit@1 |
|---|---|---|---|
| raw | 0.385 [0.192, 0.577] | 0.279 [0.129, 0.443] | 0.154 [0.038, 0.308] |
| rewritten | 0.885 [0.731, 1.000] | 0.753 [0.613, 0.871] | 0.577 [0.385, 0.769] |
| ideal | 0.923 [0.808, 1.000] | 0.826 [0.706, 0.931] | 0.692 [0.500, 0.846] |

| comparison | Δ recall@10 | Δ ndcg@10 | Δ hit@1 |
|---|---|---|---|
| rewritten vs raw | +0.500 [+0.308, +0.692] * | +0.475 [+0.297, +0.662] * | +0.423 [+0.231, +0.615] * |
| ideal vs rewritten | +0.038 [+0.000, +0.115] | +0.072 [+0.022, +0.135] * | +0.115 [+0.000, +0.269] |
| ideal vs raw | +0.538 [+0.346, +0.731] * | +0.547 [+0.370, +0.726] * | +0.538 [+0.346, +0.731] * |

## dense

| question form | recall@10 | ndcg@10 | hit@1 |
|---|---|---|---|
| raw | 0.346 [0.154, 0.538] | 0.221 [0.096, 0.352] | 0.077 [0.000, 0.192] |
| rewritten | 0.885 [0.731, 1.000] | 0.622 [0.484, 0.752] | 0.385 [0.192, 0.577] |
| ideal | 0.885 [0.731, 1.000] | 0.734 [0.589, 0.861] | 0.577 [0.385, 0.769] |

| comparison | Δ recall@10 | Δ ndcg@10 | Δ hit@1 |
|---|---|---|---|
| rewritten vs raw | +0.538 [+0.346, +0.731] * | +0.401 [+0.260, +0.554] * | +0.308 [+0.154, +0.500] * |
| ideal vs rewritten | +0.000 [+0.000, +0.000] | +0.111 [+0.032, +0.201] * | +0.192 [+0.038, +0.346] * |
| ideal vs raw | +0.538 [+0.346, +0.731] * | +0.512 [+0.346, +0.683] * | +0.500 [+0.308, +0.692] * |

## Rewrites

| id | type | follow-up | rewritten | ideal |
|---|---|---|---|---|
| d00 | pronoun | How many of them are kept by default? | How many old ReplicaSets are kept by default when a Deployment is updated? | How many old ReplicaSets does a Deployment keep by default? |
| d01 | pronoun | What is its default value? | What is the default value of progressDeadlineSeconds on a Deployment? | What is the default value of a Deployment's progressDeadlineSeconds? |
| d02 | reference | How long is that window when it scales down? | How long is the stabilization window when the HorizontalPodAutoscaler scales down? | How long is the HorizontalPodAutoscaler stabilization window when scaling down? |
| d03 | pronoun | What does it do if I don't set one? | What happens if I don't set a concurrency policy for a CronJob? | What is the default concurrency policy of a CronJob? |
| d04 | pronoun | Which ones are there? | What are the QoS classes assigned by Kubernetes to Pods? | What are the possible Pod QoS classes? |
| d05 | pronoun | Which of them goes first? | Which Pod QoS class is evicted first when a node is under resource pressure? | Which Pod QoS class is evicted first when a node runs out of resources? |
| d06 | ellipsis | And the ones that tolerate it without a time limit? | What happens to Pods that tolerate a NoExecute taint without a time limit? | What happens to Pods that tolerate a NoExecute taint without specifying tolerationSeconds? |
| d07 | reference | What does the drain command actually do to the Pods? | What does the drain command do to the Pods in Kubernetes? | What does kubectl drain do to the Pods on a node? |
| d08 | reference | What does that name look like? | What does the DNS name created by Kubernetes for a Service look like? | What is the form of the DNS name Kubernetes creates for a Service? |
| d09 | ellipsis | Does a bigger number mean more or less important? | Does a bigger number mean a higher or lower priority in a PriorityClass? | Does a higher PriorityClass value mean a higher or a lower priority? |
| d10 | pronoun | What is the largest value it can have? | What is the largest integer priority value that a PriorityClass can have? | What is the largest value a PriorityClass can have? |
| d11 | pronoun | What does the maxSkew field in them mean? | What does the maxSkew field in topology spread constraints mean? | What does maxSkew mean in a topology spread constraint? |
| d12 | reference | What are those helper ones called, and what are they for? | What are the helper containers in a Pod, and what are they for? | What are sidecar containers in a Pod, and what are they used for? |
| d13 | pronoun | How much can it use if I don't give it a size limit? | How much memory can a memory-backed emptyDir volume use if I don't give it a size limit? | How much memory can an emptyDir volume use if no sizeLimit is set? |
| d14 | pronoun | How can I have them removed automatically? | How can I have completed and failed Jobs removed automatically from the cluster? | How can finished Jobs be deleted automatically? |
| d15 | pronoun | What is it set to by default? | What is the default value of a Pod's restartPolicy? | What is the default restartPolicy of a Pod? |
| d16 | pronoun | What is their job? | What is the job of ReplicaSets? | What is the purpose of a ReplicaSet? |
| d17 | pronoun | What is its default? | What is the default value of maxSurge in a Deployment rolling update? | What is the default maxSurge of a Deployment rolling update? |
| d18 | pronoun | Does it fill in values for containers that don't set any? | Does a LimitRange fill in values for containers that don't set any? | Does a LimitRange apply default requests and limits to containers that do not set them? |
| d19 | pronoun | Which kind of Secret stores its token? | Which kind of Secret stores a ServiceAccount token? | Which Secret type stores a ServiceAccount token? |
| d20 | reference | Which field holds that link? | Which field in Kubernetes holds the owner reference to a ReplicaSet? | Which field on a dependent object references its owner? |
| d21 | pronoun | What if several of them are marked as the default? | What happens if multiple StorageClasses are marked as the default? | What happens if more than one StorageClass is marked as the default? |
| d22 | self-contained | What is the default restartPolicy of a Pod? | What is the default restartPolicy of a Pod? | What is the default restartPolicy of a Pod? |
| d23 | self-contained | What does kubectl drain do to the Pods on a node? | What does kubectl drain do to the Pods on a node? | What does kubectl drain do to the Pods on a node? |
| d24 | self-contained | What are the possible Pod QoS classes? | What are the possible Pod Quality of Service classes? | What are the possible Pod QoS classes? |
| d25 | self-contained | How long is the HorizontalPodAutoscaler stabilization window when scaling down? | What is the duration of the HorizontalPodAutoscaler stabilization window when scaling down? | How long is the HorizontalPodAutoscaler stabilization window when scaling down? |
