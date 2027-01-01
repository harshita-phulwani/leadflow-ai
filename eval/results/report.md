# Evaluation report

Mode: **offline**. Evaluated 30 synthetic labelled events per variant. Offline is a deterministic extractor comparison, **not a live LLM prompt/model comparison**. Live mode uses two versioned prompts with the same model and reports provider failures separately.

| Variant | Score accuracy | Hot recall | Field accuracy | Route accuracy | Duplicate accuracy | Mean / p95 ms | Cost/lead USD | Live success/failure |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| v1 | 90.0% | 80.0% | 94.2% | 90.0% | 100.0% | 1.03 / 2.67 | 0.0 | 0/0 |
| v2 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 0.64 / 1.30 | 0.0 | 0/0 |

## Dataset
Category counts: {'hot': 5, 'warm': 5, 'cold': 5, 'ambiguous': 5, 'duplicate': 3, 'adversarial': 4, 'noisy': 3}. Duplicates are retained in the event-level scoring metrics; unique lead count is reported separately. Field accuracy measures the explicitly labelled field checks, not all possible fields.

## v1 confusion matrix (actual rows, predicted columns)

| Actual | Hot | Warm | Cold | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| Hot | 8 | 2 | 0 | 100.0% | 80.0% |
| Warm | 0 | 5 | 1 | 71.4% | 83.3% |
| Cold | 0 | 0 | 14 | 93.3% | 100.0% |

Failure analysis (score, routing, extraction or dedup mismatches):

- **n1** (noisy): expected Hot/book, got Warm/clarify; field mismatches: ['timeline']; dedup correct: True.
- **n2** (noisy): expected Warm/clarify, got Cold/human_review; field mismatches: ['need']; dedup correct: True.
- **n3** (noisy): expected Hot/book, got Warm/clarify; field mismatches: ['need']; dedup correct: True.

## v2 confusion matrix (actual rows, predicted columns)

| Actual | Hot | Warm | Cold | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| Hot | 10 | 0 | 0 | 100.0% | 100.0% |
| Warm | 0 | 6 | 0 | 100.0% | 100.0% |
| Cold | 0 | 0 | 14 | 100.0% | 100.0% |

Failure analysis (score, routing, extraction or dedup mismatches):

- No mismatches on the labelled development dataset.

## Interpretation
V2 extends the offline extractor with typo/Hinglish handling; its live prompt adds evidence grounding and explicit missing-field instructions. Critical guardrails and score thresholds are unchanged. Hot recall is protected by conservative clarification instead of discarding partially qualified prospects. The offline result is reproducible, but this small, development-used dataset is not a holdout. A true live model comparison requires configured credentials; provider failure/fallback results are not proof of model quality. Cost is zero for offline; unknown for live unless current prices are explicitly supplied. Latency is local end-to-end workflow time, not production throughput.
