# Adjudicated Gold Set: Independent Evidence Evaluation

Labels come from `eval/adjudicated_labels.csv`, built by
`eval/adjudicated_gold.py` from the live ClinicalTrials.gov record's
`resultsFirstPostDate`. The symbolic rule does not read that field, so
this score measures detection accuracy, not rule-to-spec agreement.

- Sample: 50 studies (fixed hash sample of the corpus).
- Scored rows: 47 (rows with no parsable completion date are excluded).
- Positives: 24 | Negatives: 23.
- Human adjudicated rows (`manual_override` set): 0.

## Metrics

| Detector | Evaluated | TP | FP | FN | TN | Precision | Recall | F1 | Accuracy |
|---|---|---|---|---|---|---|---|---|---|
| symbolic_only `missing_results_rule` | 47 | 22 | 0 | 2 | 23 | 1.000 | 0.917 | 0.957 | 0.957 |

## Reading the numbers

- Positives mean *late results*, judged from the registry's own
  posting date. The rule only knows whether results exist today, so it
  cannot see a late posting. A false negative is a study that posted
  results after the 365-day deadline, or did not post at all and is
  still under the rule's confidence floor.
- The US rule emits a signal only when `days_overdue` reaches 365, that
  is, about two years after primary completion. A study between 365 and
  730 days late is a true violation under the 365-day statute and
  still a false negative here.
- A false positive means the rule flagged a study that the registry
  posting history says was on time.
- The labels come from the live registry; the rule reads the stored
  corpus snapshot. A label and a snapshot that disagree on a date also
  appear as a disagreement here.
- The evidence label is a deterministic read of the registry record.
  It is not a clinician's judgement. A reviewer can override any row in
  `manual_override` with a written reason in `manual_notes`.

## False negatives: late results, not flagged by the rule

| NCT ID | Completion | First posted | Days to post | Basis |
|---|---|---|---|---|
| NCT02774616 | 2017-12 | 2019-03-26 | 480 | Results first posted 2019-03-26, 480 days after primary completion 2017-12; the deadline is completion + 365 days. |
| NCT06829433 | 2025-12-19 | — | — | No results and no first-post date, 367 days after primary completion 2025-12-19. |

## Row detail

| NCT ID | Status | Completion | First posted | Evidence label | Manual | Rule flagged |
|---|---|---|---|---|---|---|
| NCT00074633 | COMPLETED |  | — | — | — | no |
| NCT00114452 | COMPLETED | 2006-10-04 | — | 1 | — | yes |
| NCT00391209 | COMPLETED | 2008-05 | — | 1 | — | yes |
| NCT00835887 | WITHDRAWN |  | — | — | — | no |
| NCT01021163 | COMPLETED |  | — | — | — | no |
| NCT01199393 | COMPLETED | 2014-12 | — | 1 | — | yes |
| NCT01200199 | COMPLETED | 2011-08 | — | 1 | — | yes |
| NCT01331421 | COMPLETED | 2004-07 | — | 1 | — | yes |
| NCT01403714 | WITHDRAWN | 2012-03 | — | 0 | — | no |
| NCT01516593 | COMPLETED | 2013-04 | — | 1 | — | yes |
| NCT01636349 | COMPLETED | 2012-12 | — | 1 | — | yes |
| NCT01936571 | COMPLETED | 2014-02 | — | 1 | — | yes |
| NCT02070393 | TERMINATED | 2015-02 | — | 0 | — | no |
| NCT02231684 | COMPLETED | 2015-01 | — | 1 | — | yes |
| NCT02245633 | UNKNOWN | 2015-02 | — | 0 | — | no |
| NCT02506387 | COMPLETED | 2023-01 | — | 1 | — | yes |
| NCT02774616 | COMPLETED | 2017-12 | 2019-03-26 | 1 | — | no |
| NCT02908087 | COMPLETED | 2021-05 | — | 1 | — | yes |
| NCT03133793 | COMPLETED | 2021-03-12 | 2022-03-03 | 0 | — | no |
| NCT03340038 | COMPLETED | 2019-02-11 | — | 1 | — | yes |
| NCT03349944 | COMPLETED | 2018-12-21 | — | 1 | — | yes |
| NCT03388749 | COMPLETED | 2022-02-08 | — | 1 | — | yes |
| NCT03399487 | UNKNOWN | 2020-05 | — | 0 | — | no |
| NCT03433963 | COMPLETED | 2019-07-04 | — | 1 | — | yes |
| NCT03753087 | COMPLETED | 2021-12-16 | — | 1 | — | yes |
| NCT03917784 | UNKNOWN | 2019-11-30 | — | 0 | — | no |
| NCT03934164 | UNKNOWN | 2024-03 | — | 0 | — | no |
| NCT04306484 | COMPLETED | 2020-12-31 | — | 1 | — | yes |
| NCT04451044 | ACTIVE_NOT_RECRUITING | 2027-12 | — | 0 | — | no |
| NCT04839133 | COMPLETED | 2021-07-30 | — | 1 | — | yes |
| NCT04867785 | COMPLETED | 2022-07-08 | 2023-07-03 | 0 | — | no |
| NCT05136521 | COMPLETED | 2020-07-19 | — | 1 | — | yes |
| NCT05243433 | COMPLETED | 2023-04-05 | — | 1 | — | yes |
| NCT05645484 | UNKNOWN | 2023-08-31 | — | 0 | — | no |
| NCT05744687 | RECRUITING | 2026-05-31 | — | 0 | — | no |
| NCT05807893 | COMPLETED | 2024-03-22 | — | 1 | — | yes |
| NCT05888233 | COMPLETED | 2026-04-30 | — | 0 | — | no |
| NCT06396793 | COMPLETED | 2024-05-15 | — | 1 | — | yes |
| NCT06405321 | RECRUITING | 2026-12-31 | — | 0 | — | no |
| NCT06797999 | RECRUITING | 2029-02-27 | — | 0 | — | no |
| NCT06816771 | RECRUITING | 2025-12-31 | — | 0 | — | no |
| NCT06829433 | COMPLETED | 2025-12-19 | — | 1 | — | no |
| NCT06891898 | RECRUITING | 2027-06 | — | 0 | — | no |
| NCT06999499 | NOT_YET_RECRUITING | 2028-03-01 | — | 0 | — | no |
| NCT07141264 | RECRUITING | 2026-12-30 | — | 0 | — | no |
| NCT07216209 | RECRUITING | 2030-01-15 | — | 0 | — | no |
| NCT07391293 | RECRUITING | 2026-12 | — | 0 | — | no |
| NCT07492693 | RECRUITING | 2026-07-01 | — | 0 | — | no |
| NCT07623733 | COMPLETED | 2026-11-01 | — | 0 | — | no |
| NCT07705815 | COMPLETED | 2025-12-30 | — | 0 | — | no |
