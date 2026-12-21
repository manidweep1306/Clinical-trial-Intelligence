"""Build sponsor_profiles rows from the demo corpus.

The Track Record agent reads these profiles. It usually creates them
during a live analysis, but a fresh demo corpus needs seed rows so the
sponsor dashboard and the agent both have data immediately.

Run from the repository root:
    python tools/seed_sponsor_profiles.py
"""

import argparse
import asyncio
from datetime import date
from pathlib import Path

from config.logging_config import setup_logging
from ingestion.document_parser import ParsedStudy
from ingestion.local_store import LocalStore
from memory.semantic_store import SemanticStore

logger = setup_logging(__name__)

NCT_ID_FILE = Path("data/raw/demo_corpus_nct_ids.txt")


def _days_since(value: str) -> int:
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


async def main(ids_file: Path) -> None:
    store = LocalStore()
    semantic = SemanticStore()

    nct_ids = [
        line.strip()
        for line in ids_file.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    created = 0
    studies: list[ParsedStudy] = []
    for nct_id in nct_ids:
        study = await store.load_parsed_study(nct_id)
        if study:
            studies.append(study)

    for study in studies:
        if await semantic.sponsor_exists(study.sponsor):
            logger.info(f"Sponsor already profiled | sponsor={study.sponsor}")
            continue
        delay = 0 if study.results_posted else _days_since(study.completion_date)
        await semantic.update_sponsor_knowledge(
            sponsor=study.sponsor,
            results_posted=study.results_posted,
            had_broken_promise=False,
            delay_days=delay,
        )
        created += 1

    await semantic.close()
    print(f"Profiles created: {created} | corpus studies: {len(studies)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed sponsor profiles")
    parser.add_argument("--ids-file", default=str(NCT_ID_FILE))
    args = parser.parse_args()
    asyncio.run(main(Path(args.ids_file)))
