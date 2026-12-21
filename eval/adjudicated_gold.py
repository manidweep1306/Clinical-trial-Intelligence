"""Build an adjudicated gold set whose labels the symbolic rule cannot see.

Why this file exists
--------------------
`eval/gold_set.py` derives its labels from the same three fields the
symbolic rule reads (`status`, `completion_date`, `results_posted`). A high
F1 on that set therefore only proves that the rule matches its own
specification. It does not measure detection accuracy.

This script builds a second, independent set. The label comes from the
ClinicalTrials.gov record's own results-posting history:

    results_first_post_date

That is the date the registry first published summary results. The rule has
no posting date at all; it only knows whether results exist *now*. So the two
definitions can disagree, and they do: a sponsor that posted results three
years late is "compliant" to the rule and "late" to the evidence label.

Label rule (FDAAA 801 timeliness, 42 CFR 11.44)
    completed with results      -> late if results_first_post_date is more
                                   than 365 days after primary completion
    completed without results   -> late if more than 365 days have passed
                                   since primary completion
    any other status            -> 0 (FDAAA 801 does not apply)
    no parsable completion date -> label left empty, row excluded

The sample is a fixed 50-study hash sample of the ingested corpus, so the
selection does not use any field the rule reads beyond the raw corpus list.
Hash order also makes the sample stable across reruns.

Manual adjudication
-------------------
Every row has `manual_override` and `manual_notes` columns. A reviewer reads
the registry record, then writes 0 or 1 in `manual_override` and the reason in
`manual_notes`. The scoring script uses `manual_override` when it is set and
the evidence label otherwise, and it reports how many rows a human checked.

Usage (from the repository root):
    python eval/adjudicated_gold.py             # builds the CSV from the API
    python eval/adjudicated_gold.py --offline   # rebuild from the cached CSV
"""

import argparse
import asyncio
import csv
import hashlib
import json
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

import asyncpg

from agents.symbolic_rules import parse_partial_date
from config.settings import settings

OUT_CSV = Path("eval/adjudicated_labels.csv")
REFERENCE_DATE = date(2026, 12, 21)
REPORTING_WINDOW_DAYS = 365
SAMPLE_SIZE = 50
API_URL = "https://clinicaltrials.gov/api/v2/studies/{nct_id}"

FIELDNAMES = [
    "nct_id",
    "status",
    "completion_date",
    "days_since_completion",
    "results_first_post_date",
    "days_to_post",
    "has_results",
    "adjudicated_label",
    "adjudication_basis",
    "manual_override",
    "manual_notes",
    "evidence_url",
]


def _stable_key(nct_id: str) -> str:
    return hashlib.md5(nct_id.encode("utf-8")).hexdigest()


async def fetch_corpus_ids() -> list[str]:
    """Read the NCT IDs of the ingested corpus. No label field is used."""
    conn = await asyncpg.connect(
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
        user=settings.db_user,
        password=settings.db_password,
        statement_cache_size=0,
    )
    try:
        rows = await conn.fetch("SELECT nct_id FROM studies")
    finally:
        await conn.close()
    return [row["nct_id"] for row in rows]


def select_sample(nct_ids: list[str], size: int = SAMPLE_SIZE) -> list[str]:
    """Fixed hash sample; independent of every rule field."""
    ordered = sorted(set(nct_ids), key=_stable_key)
    return sorted(ordered[:size])


def fetch_study(nct_id: str, attempts: int = 4) -> dict:
    """Read one live registry record, with backoff for transient errors."""
    url = API_URL.format(nct_id=nct_id)
    last_error = "unknown error"
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(
                url, headers={"User-Agent": "TrialGuard-gold-set/1.0"}
            )
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
            last_error = f"{type(error).__name__}: {error}"
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"{nct_id}: {last_error}")


def _status_module(record: dict) -> dict:
    return record.get("protocolSection", {}).get("statusModule", {}) or {}


def _date_field(module: dict, key: str) -> str:
    """Read a `...DateStruct` field as YYYY, YYYY-MM or YYYY-MM-DD."""
    return ((module.get(key) or {}).get("date") or "").strip()


def build_row(nct_id: str, record: dict) -> dict:
    """Turn one live registry record into an adjudicated row."""
    module = _status_module(record)
    status = (module.get("overallStatus") or "").upper()
    completion_text = _date_field(module, "primaryCompletionDateStruct")
    posted_text = _date_field(module, "resultsFirstPostDateStruct")
    has_results = bool(record.get("hasResults"))

    completion = parse_partial_date(completion_text)
    posted = parse_partial_date(posted_text)
    days_since = (REFERENCE_DATE - completion).days if completion else None
    days_to_post = (posted - completion).days if completion and posted else None

    label = ""
    basis = ""
    if completion is None:
        basis = (
            "No parsable primary completion date in the registry record, so "
            "the 365-day deadline cannot be computed. Excluded from scoring."
        )
    elif status != "COMPLETED":
        label = "0"
        basis = (
            f"Status {status}: the FDAAA 801 365-day duty applies to completed "
            "trials, so this record is not a missing-results violation."
        )
    elif posted is not None:
        label = "1" if days_to_post > REPORTING_WINDOW_DAYS else "0"
        basis = (
            f"Results first posted {posted_text}, {days_to_post} days after "
            f"primary completion {completion_text}; the deadline is "
            f"completion + {REPORTING_WINDOW_DAYS} days."
        )
    elif has_results:
        label = "0"
        basis = (
            "Registry reports results present, but no first-post date is "
            "published, so the posting delay cannot be measured. Counted as "
            "on time; a manual reviewer should confirm."
        )
    elif days_since is not None and days_since > REPORTING_WINDOW_DAYS:
        label = "1"
        basis = (
            f"No results and no first-post date, {days_since} days after "
            f"primary completion {completion_text}."
        )
    else:
        label = "0"
        basis = (
            f"No results yet, but only {days_since} days have passed since "
            "primary completion; still inside the 365-day window."
        )

    return {
        "nct_id": nct_id,
        "status": status,
        "completion_date": completion_text,
        "days_since_completion": "" if days_since is None else days_since,
        "results_first_post_date": posted_text,
        "days_to_post": "" if days_to_post is None else days_to_post,
        "has_results": "true" if has_results else "false",
        "adjudicated_label": label,
        "adjudication_basis": basis,
        "manual_override": "",
        "manual_notes": "",
        "evidence_url": API_URL.format(nct_id=nct_id),
    }


def read_existing(path: Path = OUT_CSV) -> dict[str, dict]:
    """Keep manual adjudication when the evidence is rebuilt."""
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8") as handle:
        return {row["nct_id"]: row for row in csv.DictReader(handle)}


def write_csv(rows: list[dict], path: Path = OUT_CSV) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--offline", action="store_true",
        help="Do not call the registry; rebuild from the cached CSV.",
    )
    parser.add_argument("--size", type=int, default=SAMPLE_SIZE)
    args = parser.parse_args()

    cached = read_existing()

    if args.offline:
        if not cached:
            raise SystemExit("No cached CSV. Run without --offline first.")
        rows = list(cached.values())
        write_csv(rows)
        print(f"Rebuilt {len(rows)} rows from the cache.")
        return

    nct_ids = asyncio.run(fetch_corpus_ids())
    sample = select_sample(nct_ids, args.size)

    rows: list[dict] = []
    failures: list[str] = []
    for index, nct_id in enumerate(sample, start=1):
        try:
            row = build_row(nct_id, fetch_study(nct_id))
        except RuntimeError as error:
            failures.append(str(error))
            continue
        previous = cached.get(nct_id, {})
        row["manual_override"] = previous.get("manual_override", "")
        row["manual_notes"] = previous.get("manual_notes", "")
        rows.append(row)
        print(f"[{index}/{len(sample)}] {nct_id} label={row['adjudicated_label']}")
        time.sleep(0.4)

    write_csv(rows)
    labelled = [row for row in rows if row["adjudicated_label"] != ""]
    positives = sum(row["adjudicated_label"] == "1" for row in labelled)
    print()
    print(f"Corpus: {len(nct_ids)} studies | sample: {len(rows)}")
    print(f"Labelled: {len(labelled)} | positives: {positives} | "
          f"negatives: {len(labelled) - positives}")
    print(f"Reference date: {REFERENCE_DATE}")
    print(f"Wrote {OUT_CSV}")
    if failures:
        print(f"Fetch failures ({len(failures)}):")
        for item in failures:
            print(f"  {item}")


if __name__ == "__main__":
    main()
