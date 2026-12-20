# Gold-Set Evaluation: Missing Results Detection

Labels come from `eval/gold_labels.csv`, built by `eval/gold_set.py` from the raw ClinicalTrials.gov fields in Supabase. A positive label means: status COMPLETED, no posted results, and more than 365 days since the primary completion date.

- Full gold set: 50 studies, 30 positives.
- LLM subset: 12 studies, 6 positives.
- `neuro_symbolic` uses the same `missing_results_rule` as `symbolic_only`; its predictions are identical by construction, not a second measurement.

## Metrics

| Detector | Evaluated | TP | FP | FN | TN | Precision | Recall | F1 | Est. USD | Note |
|---|---|---|---|---|---|---|---|---|---|---|
| symbolic_only | 50 | 29 | 0 | 1 | 20 | 1.00 | 0.97 | 0.98 | 0.000000 | all 50 studies |
| symbolic_only | 12 | 5 | 0 | 1 | 6 | 1.00 | 0.83 | 0.91 | 0.000000 | same 12 studies as the LLM |
| neuro_symbolic | 50 | 29 | 0 | 1 | 20 | 1.00 | 0.97 | 0.98 | 0.000000 | identical to symbolic_only by construction |
| llm (Gemini) | 12 | — | — | — | — | — | — | — | — | not measured: Gemini free-tier daily quota exhausted (HTTP 429 RESOURCE_EXHAUSTED); retry after the quota resets |

## LLM run details

- Subset NCT IDs: NCT00094393, NCT00114452, NCT00117299, NCT00332709, NCT00391209, NCT00699998, NCT01068509, NCT01150487, NCT01199393, NCT01439347, NCT01937598, NCT02070393
- Predicted positives: none
- **The LLM arm did not produce a usable measurement.** The Gemini free-tier daily quota was exhausted (HTTP 429, RESOURCE_EXHAUSTED), so the agent made no successful call. The zero predictions above are a quota failure, not a result.
- To finish this arm, re-run `python eval/gold_eval.py` after the quota resets, or with a paid API key.
- Note: Gemini free-tier daily quota exhausted (HTTP 429 RESOURCE_EXHAUSTED); retry after the quota resets

## False negatives of the symbolic rule (full gold set)

| NCT ID | Status | Completion | Days since completion | Why missed |
|---|---|---|---|---|
| NCT01150487 | COMPLETED | 2025-12-15 | 369 | `missing_results_rule` only emits a signal when the trial is at least 365 days past the deadline; here the deadline passed only a few days ago. The label follows FDAAA 801 (any time past 365 days since completion). |
This is a confidence-floor gap in the rule, not a parsing error. It is left unchanged so the benchmark numbers stay comparable.

## Confusion matrices

| Detector | TP | FP | FN | TN |
|---|---|---|---|---|
| symbolic_only (50) | 29 | 0 | 1 | 20 |
| symbolic_only (12) | 5 | 0 | 1 | 6 |
| llm (12) | — | — | — | — | (not measured)

## Reading the numbers

- The gold labels are computed from the same fields the symbolic rule reads, so symbolic_only should score near-perfect. That shows the rule matches its specification; it does not show that the underlying registry data is complete.
- The LLM arm runs with tools and memory, so a difference can come from the model, from its tool use, or from the small 12-study subset. Treat it as a diagnostic, not a ranking.
- LLM F1: not measured (quota). Symbolic F1 on the same subset: 0.91.
