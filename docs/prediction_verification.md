# Prediction Correctness Verification

Run date: 2026-12-21

The script `eval/verify_predictions.py` reads the raw `studies` table from Supabase with its own connection and recomputes the expected flags from the fields only. It then compares that ground truth with the live output of `agents/symbolic_rules.missing_results_rule`.

Studies read from the table: 169.

## Rules checked

| Jurisdiction | Status rule | Reporting window | Flag when |
|---|---|---|---|
| US_FDAAA_801 | COMPLETED only, TERMINATED exempt | 365 days | days_overdue >= 365 |
| IN_NDCTR_2019 | COMPLETED or TERMINATED | 180 days | days_overdue >= 0 |

## Summary

| Jurisdiction | Independent flags | Rule flags | TP | FP | FN | Set match | Days overdue match | Jurisdiction field | Citation | Result |
|---|---|---|---|---|---|---|---|---|---|---|
| US_FDAAA_801 | 71 | 71 | 71 | 0 | 0 | yes | yes | yes | yes | **PASS** |
| IN_NDCTR_2019 | 83 | 83 | 83 | 0 | 0 | yes | yes | yes | yes | **PASS** |

## US_FDAAA_801

- Independent expectation: 71 studies.
- Rule output: 71 studies.
- Confusion: TP 71, FP 0, FN 0.
- Citation string: `42 CFR 11.44` cited by every signal.

| NCT ID | Sponsor | Status | Completion | Days overdue |
|---|---|---|---|---|
| NCT00018252 | US Department of Veterans Affairs | COMPLETED | 2000-03 | 9426 |
| NCT00094393 | National Human Genome Research Institute (NHGRI) | COMPLETED | 2018-05-22 | 2770 |
| NCT00114452 | Mesoblast, Inc. | COMPLETED | 2006-10-04 | 7018 |

## IN_NDCTR_2019

- Independent expectation: 83 studies.
- Rule output: 83 studies.
- Confusion: TP 83, FP 0, FN 0.
- Citation string: `NDCTR 2019` cited by every signal.

| NCT ID | Sponsor | Status | Completion | Days overdue |
|---|---|---|---|---|
| NCT00018252 | US Department of Veterans Affairs | COMPLETED | 2000-03 | 9611 |
| NCT00094393 | National Human Genome Research Institute (NHGRI) | COMPLETED | 2018-05-22 | 2955 |
| NCT00114452 | Mesoblast, Inc. | COMPLETED | 2006-10-04 | 7203 |

## Notes

- `days_overdue` is measured from the primary completion date: `(today - completion_date) - window_days`.
- Both runs use the same `today`, so the comparison is stable within one run.
- The rule caps output by `max_studies`; the check passes `max_studies=100000` so the cap does not hide a row.
- India flags from the first day past the 180-day deadline (`days_overdue >= 0`, that is `days_since_completion > 180`). This is the intended NDCTR 2019 behaviour, so the ground truth uses the same gate.

## Gate per jurisdiction

| Jurisdiction | Gate on days_overdue |
|---|---|
| US_FDAAA_801 | days_overdue >= 365 |
| IN_NDCTR_2019 | days_overdue >= 0 (days_since_completion > 180) |
