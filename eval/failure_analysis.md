# Zero-Signal Failure Analysis

This note looks at the two benchmark queries where `mosaic` and
`neuro_symbolic` returned zero signals:

| Query | Sampled study | Signs | Cloud calls | Signals |
|---|---|---|---|---|
| Q4. Broken promises and outcome switching | NCT03340038 | 0 | 3 (mosaic), 5 (neuro_symbolic) | 0 |
| Q5. Safety signals and adverse events reporting | NCT05517538 | 0 | 5 (mosaic), 5 (neuro_symbolic) | 0 |

The question for each case: was the empty result **correct** (no violation
exists in the evidence), or a **missed detection**?

## Q4: Broken promises / outcome switching, NCT03340038

Registry record in Supabase:

- status COMPLETED, primary completion 2019-02-11
- `results_posted = false`, sponsor University of California, Davis
- primary outcome: "Length of Stay"

Live check through the agent's own tool (`get_study_amendments`):

```json
{"nct_id": "NCT03340038", "found": true,
 "primary_outcome": "Length of Stay",
 "amendments": [], "amendment_count": 0}
```

**Verdict: true negative for the broken-promises question.** The protocol
history shows no amendment and the primary outcome is the same one the
trial registered. There is nothing to compare, so a switch cannot be
shown. The trial does have a separate problem: no results nine years after
completion. The `missing_results` rule reports that (and the
`symbolic_only` arm finds it), but that is a different signal type from
the one Q4 asks about.

## Q5: Safety signals, NCT05517538

Registry record in Supabase:

- status COMPLETED, primary completion 2021-12-02
- `results_posted = false`, sponsor Mohamed Hayder Oleish Salih

Live check through the agent's own tool (`fetch_papers_for_trial`):

```json
{"nct_id": "NCT05517538", "papers": [], "count": 0}
```

**Verdict: true negative, but a weak one.** The safety check compares the
registry/filing text with published papers. This trial has no indexed
publication, so there is no paper side to compare. The agent cannot claim
a mismatch, and returning no signal is correct for the data it has. It
also cannot claim the trial is safe: an unreported adverse event would
stay invisible. This is a "no evidence available" negative, not proof of
compliance.

## What the two cases have in common

Both zero-signal results are **expected** given the corpus:

- The repository stores no protocol amendment history. The amendment tool
  asks ClinicalTrials.gov live and this trial has none.
- The repository stores no publications table. PubMed is queried live and
  returns nothing for this trial.
- Neither Q4 nor Q5 routes to a symbolic-tier agent, so the deterministic
  rules do not run in `neuro_symbolic` for these queries. The zero comes
  from the LLM agents, not from the symbolic layer.

The `symbolic_only` arm does report 4 signals on each of these queries,
because it always runs the three rules regardless of the query text. That
is a routing choice, not a detection difference: those signals are
missing-results and timeline findings, not broken promises or safety
mismatches.

## Boundary case: NCT01150487 (sole false negative on the 50-study gold set)

This case is not one of the two zero-signal queries. It is the single row in
`eval/gold_labels.csv` where the symbolic rule and the label disagree.

- Registry record: COMPLETED, primary completion date 2025-12-15,
  `results_posted = false`. At the 2026-12-19 label date, 369 days had passed.
- Gold label: positive (violation). FDAAA 801 sets a 365-day window, so the
  study was 4 days past its deadline.
- Rule output: no signal. `days_overdue` is measured from the deadline:
  `369 - 365 = 4`. `_missing_confidence` returns `0.0` while
  `days_overdue < 365`, and `missing_results_rule` skips any row with
  confidence `0.0`. The rule needs a study to be 365 days past its deadline
  before it emits at confidence 0.80.
- Why it is left unchanged: the rule is not edited, so the 169-study
  verification (71 US flags, 83 India flags) and the 4-arm ablation stay
  consistent with the published numbers. The miss is a transparent threshold
  choice, not a parsing or date error. The label follows the statute (any day
  past 365 days since completion). The rule fires later, and we report the
  miss instead of widening the threshold.
- Scope: the same floor hides the independent-set case NCT06829433 (367 days
  since completion). A study is not reported until it is more than a year past
  its own deadline. That is the cost of the zero-false-positive operating
  point.

## Threats to Validity

1. **Small samples.** The failure analysis covers 2 studies. The benchmark
   covers 5 queries. The gold set covers 50 of 169 studies. Results show
   direction, not population-level rates.
2. **Circular gold labels.** `eval/gold_labels.csv` is derived from the
   same three fields (`status`, `completion_date`, `results_posted`) that
   `missing_results_rule` reads. A near-perfect symbolic score therefore
   measures rule-specification agreement, not ground truth about the real
   world.
3. **Derived data fields.** The corpus has no results-posting date and no
   `has_results` column. "Posted" is a boolean, so a posted result is
   treated as on time and an unposted result is measured against today.
   This can only overstate delays for old trials, never understate them.
4. **Partial dates.** Completion dates like `2024-03` or `2021` are read
   as the first day of the period, which can shift a label by up to 364
   days near the 365-day boundary.
5. **LLM arm scope.** The LLM gold-set run covers 12 studies, not 50, to
   stay inside the free-tier quota. Precision and recall move in steps of
   about 0.17 on that subset.
6. **Unequal repeats.** The symbolic arms use 3 repeats per query. The
   baseline and mosaic arms use 1 repeat, because one baseline query costs
   about 44 cloud calls and the local model needed 389 s on one mosaic
   query. Their standard deviation is therefore not estimated.
7. **Quota exhaustion.** The Gemini free tier hit its daily limit (HTTP
   429, RESOURCE_EXHAUSTED) during this session. A fresh baseline run timed
   out on all five queries, so the baseline rows come from the earlier
   session and carry no token counts. The LLM gold-set arm was measured on
   2026-12-22, after the quota reset (F1 1.00 on 12 studies, three batches of
   four). The baseline token counts still need a rerun after the quota resets,
   or a paid key.
8. **Latency sources.** Each benchmark run starts a fresh process, so the
   first symbolic rule includes the Supabase pool connect. The hosted
   database round-trip (about 0.6–1.0 s per rule) is part of
   `db_rtt_ms`, not `rule_eval_ms`.
9. **Cost model.** USD values use Gemini 2.5 Flash list prices of
   $0.30 / 1M input tokens and $2.50 / 1M output tokens. The project runs
   on the free tier, so the real spend is zero. Local Ollama tokens are
   priced at zero.
10. **Model drift.** The model name is the moving alias `gemini-2.5-flash`,
   not a pinned snapshot, and the agent temperature is 0.1, so repeated
   LLM runs can differ.
11. **Single snapshot.** All numbers come from one 169-study corpus read
    on 2026-12-19. Registry updates change the labels over time.
