# Gold-Set Evaluation: Missing Results Detection

Labels come from `eval/gold_labels.csv`, built by `eval/gold_set.py` from the raw ClinicalTrials.gov fields in Supabase. A positive label means: status COMPLETED, no posted results, and more than 365 days since the primary completion date.

- Full gold set: 50 studies, 30 positives.
- LLM subset: 12 studies, 6 positives.
- `neuro_symbolic` uses the same `missing_results_rule` as `symbolic_only`; its predictions are identical by construction, not a second measurement.

- Provider requested: auto; provider that served calls: gemini_key_1 (gemini-2.5-flash).

## Metrics

| Detector | Evaluated | TP | FP | FN | TN | Precision | Recall | F1 | Est. USD | Note |
|---|---|---|---|---|---|---|---|---|---|---|
| symbolic_only | 50 | 29 | 0 | 1 | 20 | 1.00 | 0.97 | 0.98 | 0.000000 | all 50 studies |
| symbolic_only | 12 | 5 | 0 | 1 | 6 | 1.00 | 0.83 | 0.91 | 0.000000 | same 12 studies as the LLM |
| neuro_symbolic | 50 | 29 | 0 | 1 | 20 | 1.00 | 0.97 | 0.98 | 0.000000 | identical to symbolic_only by construction |
| llm (gemini-2.5-flash) | 12 | 6 | 0 | 0 | 6 | 1.00 | 1.00 | 1.00 | 0.030596 | 36 cloud calls, 126.46 s |

## LLM run details

- Subset NCT IDs: NCT00094393, NCT00114452, NCT00117299, NCT00332709, NCT00391209, NCT00699998, NCT01068509, NCT01150487, NCT01199393, NCT01439347, NCT01937598, NCT02070393
- Predicted positives: NCT00094393, NCT00114452, NCT00117299, NCT00391209, NCT01150487, NCT01199393
- Child runs: 3 (studies per run: [4, 4, 4])
- Protocol note: the agent stops after 10 tool iterations, so a single run over all 12 studies returns no finished answer. The 12 studies were split into small runs with `--batch-size`, and the predictions are merged before scoring.
- Tokens: 75385 input / 3192 output
- Estimated cost: $0.030596
- Wall time: 146.73 s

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
| llm (12) | 6 | 0 | 0 | 6 |

- LLM arm model: gemini-2.5-flash via provider `gemini_key_1`.

## Reading the numbers

- The gold labels are computed from the same fields the symbolic rule reads, so symbolic_only should score near-perfect. That shows the rule matches its specification; it does not show that the underlying registry data is complete.
- The LLM arm runs with tools and memory, so a difference can come from the model, from its tool use, or from the small 12-study subset. Treat it as a diagnostic, not a ranking.
- The LLM arm on the 12-study subset scored the same 6 positives as the labels, so it also caught NCT01150487, which the symbolic rule missed at its 365-day threshold floor.
- LLM F1 on the subset: 1.00. Symbolic F1 on the subset: 0.91.
