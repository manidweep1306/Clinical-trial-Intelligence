"""Score the symbolic missing-results rule against the adjudicated gold set.

The gold set is `eval/adjudicated_labels.csv`, built by
`eval/adjudicated_gold.py` from the registry's own results-first-post date.
That date is not a field the rule reads, so a disagreement here is real:
it is the rule's error, not label echo.

The script runs `missing_results_rule` on the same NCT IDs and writes
`eval/adjudicated_eval_results.md`.

`manual_override` wins over the evidence label when a reviewer fills it in.

Usage (from the repository root):
    python eval/adjudicated_eval.py
"""

import asyncio
import csv
from pathlib import Path

LABELS_CSV = Path("eval/adjudicated_labels.csv")
OUT_MD = Path("eval/adjudicated_eval_results.md")


def read_rows(path: Path = LABELS_CSV) -> list[dict]:
    if not path.exists():
        raise SystemExit(
            f"{path} is missing. Run `python eval/adjudicated_gold.py` first."
        )
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def gold_label(row: dict) -> int | None:
    """Manual adjudication first, then the evidence label. None = excluded."""
    for key in ("manual_override", "adjudicated_label"):
        value = (row.get(key) or "").strip()
        if value in {"0", "1"}:
            return int(value)
    return None


def confusion(rows: list[dict], predicted: set[str]) -> dict:
    counts = {"tp": 0, "fp": 0, "fn": 0, "tn": 0}
    for row in rows:
        actual = gold_label(row)
        if actual is None:
            continue
        guess = row["nct_id"] in predicted
        if actual == 1 and guess:
            counts["tp"] += 1
        elif actual == 0 and guess:
            counts["fp"] += 1
        elif actual == 1 and not guess:
            counts["fn"] += 1
        else:
            counts["tn"] += 1
    return counts


def scores(counts: dict) -> dict:
    tp, fp, fn, tn = counts["tp"], counts["fp"], counts["fn"], counts["tn"]
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall
        else 0.0
    )
    accuracy = (tp + tn) / max(1, tp + tn + fp + fn)
    return {
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1, 3),
        "accuracy": round(accuracy, 3),
    }


def symbolic_predictions(nct_ids: list[str]) -> set[str]:
    from agents.symbolic_rules import close_pool, missing_results_rule

    async def run() -> set[str]:
        try:
            signals = await missing_results_rule(
                nct_ids=nct_ids,
                max_studies=len(nct_ids),
            )
        finally:
            await close_pool()
        return {signal["nct_id"] for signal in signals}

    return asyncio.run(run())


def write_report(rows: list[dict], predicted: set[str], counts: dict) -> None:
    metrics = scores(counts)
    scored = [row for row in rows if gold_label(row) is not None]
    overridden = sum(
        1 for row in rows if (row.get("manual_override") or "").strip() in {"0", "1"}
    )

    fn_rows = [row for row in scored if gold_label(row) == 1 and row["nct_id"] not in predicted]
    fp_rows = [row for row in scored if gold_label(row) == 0 and row["nct_id"] in predicted]

    lines = [
        "# Adjudicated Gold Set: Independent Evidence Evaluation",
        "",
        "Labels come from `eval/adjudicated_labels.csv`, built by",
        "`eval/adjudicated_gold.py` from the live ClinicalTrials.gov record's",
        "`resultsFirstPostDate`. The symbolic rule does not read that field, so",
        "this score measures detection accuracy, not rule-to-spec agreement.",
        "",
        f"- Sample: {len(rows)} studies (fixed hash sample of the corpus).",
        f"- Scored rows: {len(scored)} (rows with no parsable completion date "
        "are excluded).",
        f"- Positives: {counts['tp'] + counts['fn']} | "
        f"Negatives: {counts['fp'] + counts['tn']}.",
        f"- Human adjudicated rows (`manual_override` set): {overridden}.",
        "",
        "## Metrics",
        "",
        "| Detector | Evaluated | TP | FP | FN | TN | Precision | Recall | "
        "F1 | Accuracy |",
        "|---|---|---|---|---|---|---|---|---|---|",
        f"| symbolic_only `missing_results_rule` | {len(scored)} | {counts['tp']} | "
        f"{counts['fp']} | {counts['fn']} | {counts['tn']} | "
        f"{metrics['precision']:.3f} | {metrics['recall']:.3f} | "
        f"{metrics['f1']:.3f} | {metrics['accuracy']:.3f} |",
        "",
        "## Reading the numbers",
        "",
        "- Positives mean *late results*, judged from the registry's own",
        "  posting date. The rule only knows whether results exist today, so it",
        "  cannot see a late posting. A false negative is a study that posted",
        "  results after the 365-day deadline, or did not post at all and is",
        "  still under the rule's confidence floor.",
        "- The US rule emits a signal only when `days_overdue` reaches 365, that",
        "  is, about two years after primary completion. A study between 365 and",
        "  730 days late is a true violation under the 365-day statute and",
        "  still a false negative here.",
        "- A false positive means the rule flagged a study that the registry",
        "  posting history says was on time.",
        "- The labels come from the live registry; the rule reads the stored",
        "  corpus snapshot. A label and a snapshot that disagree on a date also",
        "  appear as a disagreement here.",
        "- The evidence label is a deterministic read of the registry record.",
        "  It is not a clinician's judgement. A reviewer can override any row in",
        "  `manual_override` with a written reason in `manual_notes`.",
        "",
    ]

    if fn_rows:
        lines += [
            "## False negatives: late results, not flagged by the rule",
            "",
            "| NCT ID | Completion | First posted | Days to post | Basis |",
            "|---|---|---|---|---|",
        ]
        for row in fn_rows:
            lines.append(
                f"| {row['nct_id']} | {row['completion_date']} | "
                f"{row['results_first_post_date'] or '—'} | "
                f"{row['days_to_post'] or '—'} | {row['adjudication_basis']} |"
            )
        lines.append("")

    if fp_rows:
        lines += [
            "## False positives: flagged, but posting history says on time",
            "",
            "| NCT ID | Completion | First posted | Days to post | Basis |",
            "|---|---|---|---|---|",
        ]
        for row in fp_rows:
            lines.append(
                f"| {row['nct_id']} | {row['completion_date']} | "
                f"{row['results_first_post_date'] or '—'} | "
                f"{row['days_to_post'] or '—'} | {row['adjudication_basis']} |"
            )
        lines.append("")

    lines += [
        "## Row detail",
        "",
        "| NCT ID | Status | Completion | First posted | Evidence label | "
        "Manual | Rule flagged |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        lines.append(
            f"| {row['nct_id']} | {row['status']} | {row['completion_date']} | "
            f"{row['results_first_post_date'] or '—'} | "
            f"{row['adjudicated_label'] or '—'} | "
            f"{row['manual_override'] or '—'} | "
            f"{'yes' if row['nct_id'] in predicted else 'no'} |"
        )
    lines.append("")

    OUT_MD.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    rows = read_rows()
    nct_ids = [row["nct_id"] for row in rows]
    print(f"Adjudicated set: {len(rows)} studies")
    predicted = symbolic_predictions(nct_ids)
    counts = confusion(rows, predicted)
    print("symbolic_only:", counts, scores(counts))
    write_report(rows, predicted, counts)
    print(f"Wrote {OUT_MD}")


if __name__ == "__main__":
    main()
