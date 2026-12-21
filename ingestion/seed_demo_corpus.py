"""Seed the TrialGuard demo corpus with real completed trials from 2019-2023.

Fetches completed studies from ClinicalTrials.gov, keeps the ones whose
primary completion date falls inside 2019-2023, favours studies without
posted results, spreads the picks across different sponsors, and saves
them with the normal LocalStore. Then it writes the chosen NCT IDs to a
text file so the processing step can process only this new batch.

Run from the repository root:
    python ingestion/seed_demo_corpus.py
    python ingestion/seed_demo_corpus.py --target 22 --fetch 300
"""

import argparse
import asyncio
from datetime import date
from pathlib import Path

from config.logging_config import setup_logging
from ingestion.clinical_trials_client import ClinicalTrialsClient
from ingestion.document_parser import DocumentParser, ParsedStudy
from ingestion.local_store import LocalStore

logger = setup_logging(__name__)

DEFAULT_FROM = "2019-01-01"
DEFAULT_TO = "2023-12-31"
DEFAULT_IDS_FILE = Path("data/raw/demo_corpus_nct_ids.txt")


def _date_filter(start: str, end: str) -> str:
    return f"AREA[PrimaryCompletionDate]RANGE[{start},{end}]"


def _days_since(value: str) -> int:
    """Returns days between a YYYY-MM or YYYY-MM-DD date and today."""
    if not value:
        return 0
    try:
        if len(value) == 7:
            year, month = (int(part) for part in value.split("-"))
            started = date(year, month, 1)
        else:
            year, month, day = (int(part) for part in value.split("-")[:3])
            started = date(year, month, day)
    except (ValueError, TypeError):
        return 0
    return max((date.today() - started).days, 0)


def _select_studies(
    studies: list[ParsedStudy],
    target: int,
    with_results: int,
) -> list[ParsedStudy]:
    """Picks target studies, one per sponsor where possible."""
    missing: list[ParsedStudy] = []
    posted: list[ParsedStudy] = []
    used_sponsors: set[str] = set()

    for study in studies:
        if study.sponsor in used_sponsors:
            continue
        bucket = posted if study.results_posted else missing
        wanted = with_results if study.results_posted else target - with_results
        if len(bucket) >= wanted:
            continue
        bucket.append(study)
        used_sponsors.add(study.sponsor)
        if len(missing) + len(posted) >= target:
            break

    selected = missing + posted
    # Fill any remaining slots from sponsors we skipped earlier.
    if len(selected) < target:
        chosen = {study.nct_id for study in selected}
        for study in studies:
            if study.nct_id in chosen:
                continue
            selected.append(study)
            chosen.add(study.nct_id)
            if len(selected) >= target:
                break

    return selected[:target]


async def seed(
    target: int,
    fetch: int,
    with_results: int,
    from_date: str,
    to_date: str,
    ids_file: Path,
) -> None:
    parser = DocumentParser()
    store = LocalStore()

    async with ClinicalTrialsClient() as client:
        raw_studies = await client.search_studies(
            status=["COMPLETED"],
            advanced_filter=_date_filter(from_date, to_date),
            max_results=fetch,
        )

    logger.info(
        f"Fetched {len(raw_studies)} completed studies | "
        f"completion {from_date}..{to_date}"
    )
    parsed: list[ParsedStudy] = []
    for raw in raw_studies:
        study = parser.parse_study(raw)
        if study is not None:
            parsed.append(study)

    logger.info(f"Parsed {len(parsed)} studies successfully")
    if not parsed:
        raise SystemExit(
            "No studies parsed. Check your network connection and the "
            "ClinicalTrials.gov filter syntax."
        )

    selected = _select_studies(parsed, target, with_results)
    logger.info(
        f"Selected {len(selected)} studies | "
        f"missing_results={sum(not s.results_posted for s in selected)} | "
        f"results_posted={sum(s.results_posted for s in selected)}"
    )

    for study in selected:
        raw_match = next(
            (
                raw for raw in raw_studies
                if raw.get("protocolSection", {})
                .get("identificationModule", {})
                .get("nctId") == study.nct_id
            ),
            None,
        )
        if raw_match:
            await store.save_raw_study(nct_id=study.nct_id, data=raw_match)
        await store.save_parsed_study(study)
        delay = 0 if study.results_posted else _days_since(study.completion_date)
        logger.info(
            f"Saved | nct_id={study.nct_id} | sponsor={study.sponsor} | "
            f"completed={study.completion_date} | "
            f"results_posted={study.results_posted} | days_since={delay}"
        )

    ids_file.parent.mkdir(parents=True, exist_ok=True)
    ids_file.write_text(
        "\n".join(study.nct_id for study in selected) + "\n",
        encoding="utf-8",
    )
    logger.info(f"Wrote {len(selected)} NCT IDs to {ids_file}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=int, default=22,
                        help="How many studies to keep (default 22).")
    parser.add_argument("--fetch", type=int, default=300,
                        help="How many candidates to fetch (default 300).")
    parser.add_argument("--with-results", type=int, default=4,
                        help="How many studies should have posted results.")
    parser.add_argument("--from-date", default=DEFAULT_FROM,
                        help="Earliest primary completion date (YYYY-MM-DD).")
    parser.add_argument("--to-date", default=DEFAULT_TO,
                        help="Latest primary completion date (YYYY-MM-DD).")
    parser.add_argument("--ids-file", default=str(DEFAULT_IDS_FILE),
                        help="Where to write the selected NCT IDs.")
    args = parser.parse_args()
    asyncio.run(seed(
        args.target,
        args.fetch,
        args.with_results,
        args.from_date,
        args.to_date,
        Path(args.ids_file),
    ))


if __name__ == "__main__":
    main()
