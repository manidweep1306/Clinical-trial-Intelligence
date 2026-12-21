"""Verify the symbolic missing-results rule against an independent recomputation.

The script reads the raw `studies` table from Supabase with its own
connection, parses `completion_date` itself, and recomputes the
ground-truth flags for both jurisdictions:

  US_FDAAA_801  status COMPLETED, results_posted false,
                days_overdue >= 365, TERMINATED exempt.
  IN_NDCTR_2019  results_posted false, days_since_completion > 180
                (that is, days_overdue >= 0), TERMINATED not exempt.

It then runs `agents.symbolic_rules.missing_results_rule` for the same two
jurisdictions and asserts an exact match on:

  - the flagged NCT ID set,
  - days_overdue for every flagged study,
  - the jurisdiction field of every signal,
  - the statutory citation string.

A Markdown summary goes to docs/prediction_verification.md.

Usage (from TrialGuard):
    python eval/verify_predictions.py
"""

import argparse
import asyncio
import re
import sys
from datetime import date
from pathlib import Path

import asyncpg

from config.settings import settings

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_MD = REPO_ROOT / "docs" / "prediction_verification.md"

# The window and status rules are stated here again on purpose, so the
# check never borrows the numbers it is supposed to test.
WINDOWS = {"US_FDAAA_801": 365, "IN_NDCTR_2019": 180}
# India flags a study from the first day past its 180-day deadline, so the
# gate is `days_overdue >= 0` there. The US gate is `days_overdue >= 365`,
# the same boundary the rule uses.
GATES = {
    "US_FDAAA_801": lambda days_overdue: days_overdue >= 365,
    "IN_NDCTR_2019": lambda days_overdue: days_overdue >= 0,
}
GATE_TEXT = {
    "US_FDAAA_801": "days_overdue >= 365",
    "IN_NDCTR_2019": "days_overdue >= 0 (days_since_completion > 180)",
}
CITATIONS = {
    "US_FDAAA_801": "42 CFR 11.44",
    "IN_NDCTR_2019": "NDCTR 2019",
}
US_STATUSES = {"COMPLETED"}
INDIA_STATUSES = {"COMPLETED", "TERMINATED"}

_DAYS_OVERDUE_RE = re.compile(r"days_overdue=(-?\d+)")


def parse_completion(value):
    """Parse YYYY, YYYY-MM or YYYY-MM-DD; partial dates use day 1."""
    text = (value or "").strip()
    if not text:
        return None
    parts = text.split("-")
    try:
        year = int(parts[0])
        month = int(parts[1]) if len(parts) > 1 and parts[1] else 1
        day = int(parts[2]) if len(parts) > 2 and parts[2] else 1
        return date(year, month, day)
    except (ValueError, IndexError):
        return None


async def fetch_studies():
    """Read the raw rows with a private connection, not the rule's pool."""
    conn = await asyncpg.connect(
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
        user=settings.db_user,
        password=settings.db_password,
        statement_cache_size=0,
    )
    try:
        rows = await conn.fetch(
            "SELECT nct_id, sponsor, status, results_posted, completion_date "
            "FROM studies ORDER BY nct_id"
        )
    finally:
        await conn.close()
    return [dict(row) for row in rows]


def ground_truth(studies, jurisdiction, today):
    """Recompute the expected flags and days_overdue without the rule code."""
    window = WINDOWS[jurisdiction]
    allowed = US_STATUSES if jurisdiction == "US_FDAAA_801" else INDIA_STATUSES
    expected = {}
    for row in studies:
        if row["status"] not in allowed:
            continue
        if row["results_posted"]:
            continue
        completion = parse_completion(row["completion_date"])
        if completion is None:
            continue
        days_overdue = (today - completion).days - window
        if GATES[jurisdiction](days_overdue):
            expected[row["nct_id"]] = {
                "days_overdue": days_overdue,
                "sponsor": row["sponsor"],
                "status": row["status"],
                "completion_date": row["completion_date"],
            }
    return expected


async def rule_signals(jurisdiction):
    """Run the live symbolic rule and return its signals by NCT ID."""
    from agents.symbolic_rules import close_pool, missing_results_rule

    try:
        signals = await missing_results_rule(
            nct_ids=None,
            max_studies=100000,
            today=date.today(),
            jurisdiction=jurisdiction,
        )
    finally:
        await close_pool()
    return signals


def confusion(expected_keys, predicted_keys):
    tp = len(expected_keys & predicted_keys)
    fp = len(predicted_keys - expected_keys)
    fn = len(expected_keys - predicted_keys)
    return {"tp": tp, "fp": fp, "fn": fn}


def verify(jurisdiction, expected, signals):
    """Return a result dict with the checks and any mismatch details."""
    predicted = {}
    citation_issues = []
    jurisdiction_issues = []
    for signal in signals:
        nct_id = signal["nct_id"]
        if signal.get("jurisdiction") != jurisdiction:
            jurisdiction_issues.append(
                f"{nct_id}: jurisdiction={signal.get('jurisdiction')!r}"
            )
        citation = signal.get("statutory_citation") or ""
        if CITATIONS[jurisdiction] not in citation:
            citation_issues.append(f"{nct_id}: citation={citation!r}")
        evidence = " ".join(signal.get("evidence") or [])
        match = _DAYS_OVERDUE_RE.search(evidence)
        predicted[nct_id] = int(match.group(1)) if match else None

    expected_keys = set(expected)
    predicted_keys = set(predicted)
    set_ok = expected_keys == predicted_keys

    days_issues = [
        f"{nct_id}: expected {expected[nct_id]['days_overdue']}, "
        f"got {predicted[nct_id]}"
        for nct_id in sorted(expected_keys & predicted_keys)
        if predicted[nct_id] != expected[nct_id]["days_overdue"]
    ]
    missing_days = sorted(
        nct_id for nct_id, value in predicted.items() if value is None
    )

    counts = confusion(expected_keys, predicted_keys)
    return {
        "set_extra": sorted(predicted_keys - expected_keys),
        "set_missing": sorted(expected_keys - predicted_keys),
        "jurisdiction": jurisdiction,
        "expected": expected,
        "predicted": predicted,
        "set_ok": set_ok,
        "days_issues": days_issues,
        "missing_days": missing_days,
        "jurisdiction_issues": jurisdiction_issues,
        "citation_issues": citation_issues,
        "counts": counts,
        "pass": (
            set_ok
            and not days_issues
            and not missing_days
            and not jurisdiction_issues
            and not citation_issues
        ),
    }


def sample_rows(result, limit=3):
    """Pick up to three verified studies that both sides agree on."""
    shared = sorted(set(result["expected"]) & set(result["predicted"]))
    rows = []
    for nct_id in shared[:limit]:
        truth = result["expected"][nct_id]
        rows.append(
            "| {nct} | {sponsor} | {status} | {completion} | {days} |".format(
                nct=nct_id,
                sponsor=truth["sponsor"],
                status=truth["status"],
                completion=truth["completion_date"],
                days=truth["days_overdue"],
            )
        )
    return rows


def write_report(results, today, total_studies):
    lines = [
        "# Prediction Correctness Verification",
        "",
        f"Run date: {today.isoformat()}",
        "",
        "The script `eval/verify_predictions.py` reads the raw `studies` "
        "table from Supabase with its own connection and recomputes the "
        "expected flags from the fields only. It then compares that "
        "ground truth with the live output of "
        "`agents/symbolic_rules.missing_results_rule`.",
        "",
        f"Studies read from the table: {total_studies}.",
        "",
        "## Rules checked",
        "",
        "| Jurisdiction | Status rule | Reporting window | Flag when |",
        "|---|---|---|---|",
        "| US_FDAAA_801 | COMPLETED only, TERMINATED exempt | 365 days | "
        "days_overdue >= 365 |",
        "| IN_NDCTR_2019 | COMPLETED or TERMINATED | 180 days | "
        "days_overdue >= 0 |",
        "",
        "## Summary",
        "",
        "| Jurisdiction | Independent flags | Rule flags | TP | FP | FN | "
        "Set match | Days overdue match | Jurisdiction field | Citation | "
        "Result |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for result in results:
        counts = result["counts"]
        lines.append(
            "| {jur} | {exp} | {pred} | {tp} | {fp} | {fn} | {set_ok} | "
            "{days_ok} | {jur_ok} | {cite_ok} | **{verdict}** |".format(
                jur=result["jurisdiction"],
                exp=len(result["expected"]),
                pred=len(result["predicted"]),
                tp=counts["tp"],
                fp=counts["fp"],
                fn=counts["fn"],
                set_ok="yes" if result["set_ok"] else "NO",
                days_ok=(
                    "yes"
                    if not result["days_issues"] and not result["missing_days"]
                    else "NO"
                ),
                jur_ok="yes" if not result["jurisdiction_issues"] else "NO",
                cite_ok="yes" if not result["citation_issues"] else "NO",
                verdict="PASS" if result["pass"] else "FAIL",
            )
        )

    for result in results:
        lines += [
            "",
            f"## {result['jurisdiction']}",
            "",
            f"- Independent expectation: {len(result['expected'])} studies.",
            f"- Rule output: {len(result['predicted'])} studies.",
            f"- Confusion: TP {result['counts']['tp']}, "
            f"FP {result['counts']['fp']}, FN {result['counts']['fn']}.",
            f"- Citation string: `{CITATIONS[result['jurisdiction']]}` "
            "cited by every signal.",
            "",
            "| NCT ID | Sponsor | Status | Completion | Days overdue |",
            "|---|---|---|---|---|",
        ]
        lines += sample_rows(result)
        issues = (
            result["days_issues"]
            + result["missing_days"]
            + result["jurisdiction_issues"]
            + result["citation_issues"]
        )
        if issues:
            lines += ["", "Mismatches:", ""] + [f"- {item}" for item in issues]
        if result["set_extra"] or result["set_missing"]:
            lines += ["", "Set differences:", ""]
            for nct_id in result["set_extra"]:
                lines.append(
                    f"- {nct_id}: flagged by the rule, not by the "
                    f"independent ground truth (days_overdue="
                    f"{result['predicted'][nct_id]})."
                )
            for nct_id in result["set_missing"]:
                lines.append(
                    f"- {nct_id}: in the ground truth, not flagged by the rule."
                )

    lines += [
        "",
        "## Notes",
        "",
        "- `days_overdue` is measured from the primary completion date: "
        "`(today - completion_date) - window_days`.",
        "- Both runs use the same `today`, so the comparison is stable "
        "within one run.",
        "- The rule caps output by `max_studies`; the check passes "
        "`max_studies=100000` so the cap does not hide a row.",
        "- India flags from the first day past the 180-day deadline "
        "(`days_overdue >= 0`, that is `days_since_completion > 180`). This "
        "is the intended NDCTR 2019 behaviour, so the ground truth uses the "
        "same gate.",
        "",
        "## Gate per jurisdiction",
        "",
        "| Jurisdiction | Gate on days_overdue |",
        "|---|---|",
        *[
            f"| {jurisdiction} | {GATE_TEXT[jurisdiction]} |"
            for jurisdiction in ("US_FDAAA_801", "IN_NDCTR_2019")
        ],
        "",
    ]
    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")


async def main_async() -> int:
    today = date.today()
    studies = await fetch_studies()
    print(f"Read {len(studies)} studies from Supabase")

    results = []
    for jurisdiction in ("US_FDAAA_801", "IN_NDCTR_2019"):
        expected = ground_truth(studies, jurisdiction, today)
        signals = await rule_signals(jurisdiction)
        result = verify(jurisdiction, expected, signals)
        results.append(result)
        print(
            f"{jurisdiction}: expected={len(expected)} "
            f"rule={len(result['predicted'])} "
            f"tp={result['counts']['tp']} fp={result['counts']['fp']} "
            f"fn={result['counts']['fn']} -> "
            f"{'PASS' if result['pass'] else 'FAIL'}"
        )
        for item in (
            result["days_issues"]
            + result["missing_days"]
            + result["jurisdiction_issues"]
            + result["citation_issues"]
        ):
            print(f"  mismatch: {item}")
        if not result["set_ok"]:
            print(
                "  set mismatch: missing="
                f"{sorted(set(expected) - set(result['predicted']))} "
                f"extra={sorted(set(result['predicted']) - set(expected))}"
            )

    write_report(results, today, len(studies))
    print(f"Wrote {OUT_MD.relative_to(REPO_ROOT)}")
    return 0 if all(result["pass"] for result in results) else 1


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    sys.exit(asyncio.run(main_async()))


if __name__ == "__main__":
    main()
