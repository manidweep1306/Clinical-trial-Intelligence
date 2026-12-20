"""Build a 50-study gold-standard set with deterministic FDAAA 801 labels.

The labels come straight from the raw ClinicalTrials.gov fields that are
stored in Supabase: `status`, `completion_date` and `results_posted`.
No LLM and no judgement are involved, so a human can check the CSV in a
couple of minutes.

Label rule (FDAAA 801):
  expected_overdue_violation = 1 only when
      status == COMPLETED
      and results_posted is false
      and the primary completion date is more than 365 days before the
      reference date.

  TERMINATED trials are labelled 0. FDAAA 801 does not require results
  for them, and the symbolic rule skips them on purpose.

Stratified sample (50 of 169 studies):
  overdue_completed   30  COMPLETED, no results, more than 365 days old
  posted_completed    10  COMPLETED with results posted
  other_statuses      10  TERMINATED, WITHDRAWN, ACTIVE_* and the rest

The sample is stable: studies are ordered by md5(nct_id), so a rerun on
the same corpus returns the same 50 NCT IDs.

Usage (from the repository root):
    python eval/gold_set.py            # writes eval/gold_labels.csv
    python eval/gold_set.py --print    # also prints the 50 rows
"""

import argparse
import asyncio
import csv
import hashlib
from datetime import date
from pathlib import Path

import asyncpg

from config.settings import settings

GOLD_CSV = Path("eval/gold_labels.csv")
GOLD_REFERENCE_DATE = date(2026, 12, 19)
REPORTING_WINDOW_DAYS = 365
SAMPLE_SIZE = 50

STRATA = {
    "overdue_completed": 30,
    "posted_completed": 10,
    "other_statuses": 10,
}

FIELDNAMES = [
    "nct_id",
    "status",
    "completion_date",
    "results_posted",
    "days_since_completion",
    "expected_overdue_violation",
    "label_rationale",
]


def parse_partial_date(value: str | None) -> date | None:
    """Parse YYYY, YYYY-MM or YYYY-MM-DD; a partial date uses day 1."""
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


def _stable_key(nct_id: str) -> str:
    """Deterministic, corpus-independent ordering key."""
    return hashlib.md5(nct_id.encode("utf-8")).hexdigest()


def _days_since(completion: date | None) -> int | None:
    if completion is None:
        return None
    return (GOLD_REFERENCE_DATE - completion).days


def label_study(row: dict) -> dict:
    """Turn one raw study row into a gold-set record with a written rationale."""
    status = (row["status"] or "").upper()
    posted = bool(row["results_posted"])
    completion_text = row["completion_date"]
    completion = parse_partial_date(completion_text)
    days = _days_since(completion)

    if status == "TERMINATED":
        violation = 0
        rationale = (
            "TERMINATED trial: FDAAA 801 does not require results for this "
            "status, so the missing-results check is not a violation."
        )
    elif status != "COMPLETED":
        violation = 0
        rationale = (
            f"Status {status}: the FDAAA 801 365-day clock applies to "
            "COMPLETED trials, so no violation can be due yet."
        )
    elif posted:
        violation = 0
        rationale = (
            "Results reported as posted (results_posted=true); the 365-day "
            "reporting duty is met."
        )
    elif completion is None:
        violation = 0
        rationale = (
            "Completed trial with no parsable primary completion date, so the "
            "365-day deadline cannot be computed."
        )
    elif days is not None and days > REPORTING_WINDOW_DAYS:
        violation = 1
        rationale = (
            f"Completed {completion_text}, no results posted after "
            f"{days} days; deadline was completion + 365 days."
        )
    else:
        violation = 0
        rationale = (
            f"Completed {completion_text}, no results yet, but only "
            f"{days} days have passed; still inside the 365-day window."
        )

    return {
        "nct_id": row["nct_id"],
        "status": status,
        "completion_date": completion_text or "",
        "results_posted": "true" if posted else "false",
        "days_since_completion": "" if days is None else days,
        "expected_overdue_violation": violation,
        "label_rationale": rationale,
    }


def _stratum(row: dict) -> str:
    status = (row["status"] or "").upper()
    if status != "COMPLETED":
        return "other_statuses"
    if row["results_posted"]:
        return "posted_completed"
    completion = parse_partial_date(row["completion_date"])
    days = _days_since(completion)
    if days is not None and days > REPORTING_WINDOW_DAYS:
        return "overdue_completed"
    return "other_statuses"


async def fetch_studies() -> list[dict]:
    """Read the raw fields the labels need, straight from Supabase."""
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
            "SELECT nct_id, status, completion_date, results_posted FROM studies"
        )
    finally:
        await conn.close()
    return [dict(row) for row in rows]


def select_sample(studies: list[dict]) -> list[dict]:
    """Take the fixed quota from each stratum, ordered by md5(nct_id)."""
    ordered = sorted(studies, key=lambda row: _stable_key(row["nct_id"]))
    buckets: dict[str, list[dict]] = {name: [] for name in STRATA}
    for row in ordered:
        buckets[_stratum(row)].append(row)

    # The third stratum must include TERMINATED trials, so the FDAAA 801
    # exemption is actually tested. They are taken first, then the rest.
    other = buckets["other_statuses"]
    terminated = [row for row in other if (row["status"] or "").upper() == "TERMINATED"]
    rest = [row for row in other if (row["status"] or "").upper() != "TERMINATED"]
    buckets["other_statuses"] = terminated[:4] + rest

    sample: list[dict] = []
    for name, quota in STRATA.items():
        sample.extend(buckets[name][:quota])
    sample.sort(key=lambda row: row["nct_id"])
    return sample


def write_csv(records: list[dict], path: Path = GOLD_CSV) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(records)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--print", action="store_true",
                        help="Print the 50 labelled rows.")
    args = parser.parse_args()

    studies = asyncio.run(fetch_studies())
    sample = select_sample(studies)
    records = [label_study(row) for row in sample]
    write_csv(records)

    positives = sum(record["expected_overdue_violation"] for record in records)
    print(f"Corpus: {len(studies)} studies")
    print(f"Sample: {len(records)} studies | positives: {positives} | "
          f"negatives: {len(records) - positives}")
    print(f"Reference date: {GOLD_REFERENCE_DATE}")
    print(f"Wrote {GOLD_CSV}")

    if args.print:
        print()
        for record in records:
            print(
                f"{record['nct_id']} | {record['status']:<22} | "
                f"{record['completion_date']:<10} | posted="
                f"{record['results_posted']:<5} | label="
                f"{record['expected_overdue_violation']}"
            )


if __name__ == "__main__":
    main()
