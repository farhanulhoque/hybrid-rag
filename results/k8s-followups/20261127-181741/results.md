# Follow-up rewriting: 22 conversations

- Eval set: `data/k8s_followups.jsonl` (hand-written, evidence verified verbatim)  |  index `k8s__structural-300`
- Rewriter: `llama3.1:8b-8k`, temperature 0; rewrite p50 191 ms, p95 261 ms
- Rewrite prompt: `built-in (generate/prompts.py)`
- Rewrites that changed the question: 18 of 22; context-dependent follow-ups left unresolved (unchanged): 2 of 20; self-contained follow-ups left unchanged: 2 of 2
- Intervals: 95% bootstrap over conversations; `*` = paired interval excludes 0

## dense

| question form | recall@10 | ndcg@10 | hit@1 |
|---|---|---|---|
| raw | 0.432 [0.227, 0.636] | 0.343 [0.176, 0.520] | 0.273 [0.091, 0.455] |
| rewritten | 0.841 [0.705, 0.955] | 0.566 [0.433, 0.697] | 0.409 [0.227, 0.591] |
| ideal | 0.773 [0.614, 0.932] | 0.696 [0.525, 0.848] | 0.682 [0.499, 0.864] |

| comparison | Δ recall@10 | Δ ndcg@10 | Δ hit@1 |
|---|---|---|---|
| rewritten vs raw | +0.409 [+0.227, +0.614] * | +0.223 [+0.071, +0.390] * | +0.136 [-0.045, +0.318] |
| ideal vs rewritten | -0.068 [-0.182, +0.000] | +0.129 [+0.023, +0.247] * | +0.273 [+0.091, +0.455] * |
| ideal vs raw | +0.341 [+0.159, +0.545] * | +0.352 [+0.175, +0.540] * | +0.409 [+0.182, +0.636] * |

## hybrid+rerank

| question form | recall@10 | ndcg@10 | hit@1 |
|---|---|---|---|
| raw | 0.727 [0.568, 0.886] | 0.603 [0.445, 0.763] | 0.455 [0.227, 0.682] |
| rewritten | 0.864 [0.727, 0.977] | 0.771 [0.628, 0.900] | 0.682 [0.500, 0.864] |
| ideal | 0.932 [0.818, 1.000] | 0.857 [0.737, 0.956] | 0.773 [0.591, 0.955] |

| comparison | Δ recall@10 | Δ ndcg@10 | Δ hit@1 |
|---|---|---|---|
| rewritten vs raw | +0.136 [+0.023, +0.273] * | +0.168 [+0.056, +0.297] * | +0.227 [+0.045, +0.409] * |
| ideal vs rewritten | +0.068 [+0.000, +0.182] | +0.086 [+0.019, +0.171] * | +0.091 [+0.000, +0.227] |
| ideal vs raw | +0.205 [+0.068, +0.364] * | +0.254 [+0.124, +0.398] * | +0.318 [+0.136, +0.500] * |

## Rewrites

| id | type | follow-up | rewritten | ideal |
|---|---|---|---|---|
| f00 | pronoun | Is there a limit on how much data it can hold? | What is the limit on the amount of data a ConfigMap can hold? | Is there a limit on how much data a ConfigMap can hold? |
| f01 | pronoun | What happens if the container goes over it? | What happens if the container goes over the memory limit set in the container spec? | What happens if a container uses more memory than its memory limit? |
| f02 | pronoun | How many times does it retry by default before giving up? | What is the default number of retries for a Kubernetes Job? | How many times does a Kubernetes Job retry by default before it is marked as failed? |
| f03 | pronoun | Are they encrypted by default? | Are Kubernetes Secrets encrypted by default? | Are Kubernetes Secrets encrypted by default? |
| f04 | pronoun | Which type does it get if I don't set one? | What type of Service does Kubernetes get if I don't set one? | What is the default type of a Kubernetes Service? |
| f05 | pronoun | What can happen to it once its claim is released? | What can happen to a PersistentVolume once its claim is released? | What can happen to a PersistentVolume after its claim is released? |
| f06 | pronoun | Which ones exist when a cluster starts? | What are the namespaces that exist when a Kubernetes cluster starts? | Which namespaces exist when a Kubernetes cluster starts? |
| f07 | pronoun | Do they all run at the same time? | Do all init containers run at the same time? | Do the init containers of a Pod run at the same time? |
| f08 | reference | How long is that grace period by default? | How long is that grace period by default? | How long is the default termination grace period for a Pod? |
| f09 | ellipsis | And a readiness probe? | And a readiness probe? | What does a readiness probe do? |
| f10 | reference | How do I undo that if the new version is broken? | How do I undo a rollout of a Deployment that was started with kubectl set image? | How do I roll back a Deployment to its previous revision? |
| f11 | pronoun | In what order are its Pods created? | What is the order in which the Pods of a StatefulSet are created? | In what order are the Pods of a StatefulSet created? |
| f12 | pronoun | Can I make it run only on some nodes? | Can I make a DaemonSet run only on some nodes? | How can I make a DaemonSet run Pods only on some nodes? |
| f13 | reference | Which time zone does the schedule use if I don't set one? | What is the time zone used by the schedule of a CronJob if no time zone is set? | Which time zone does a CronJob schedule use when no time zone is specified? |
| f14 | pronoun | How often does it check those metrics? | How often does the HorizontalPodAutoscaler check the metrics? | How often does the HorizontalPodAutoscaler check metrics? |
| f15 | pronoun | What happens to a request that would go over it? | What happens to a request that would go over the total resource consumption in a namespace? | What happens when a request would exceed a ResourceQuota? |
| f16 | pronoun | Does it work on any cluster? | Does a NetworkPolicy work on any cluster? | Do NetworkPolicies work on any Kubernetes cluster, or do they need a particular network plugin? |
| f17 | pronoun | Is creating one enough for it to work? | Is creating an Ingress enough for it to work? | Is creating an Ingress resource enough for it to work? |
| f18 | pronoun | What does it default to if I leave it out and use the latest tag? | What is the default value of imagePullPolicy if I leave it out and use the latest tag? | What is imagePullPolicy set to when it is omitted and the image tag is :latest? |
| f19 | ellipsis | How long can a value be? | What is the maximum length of a value in Kubernetes labels? | How long can a Kubernetes label value be? |
| f20 | self-contained | What is the default terminationGracePeriodSeconds for a Pod? | What is the default terminationGracePeriodSeconds for a Pod? | What is the default terminationGracePeriodSeconds for a Pod? |
| f21 | self-contained | Are Kubernetes Secrets encrypted by default? | Are Kubernetes Secrets encrypted by default? | Are Kubernetes Secrets encrypted by default? |
