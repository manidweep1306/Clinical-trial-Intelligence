import asyncio
import json
from pathlib import Path
from typing import Any

from config.logging_config import setup_logging
from ingestion.document_parser import ParsedPaper, ParsedStudy

logger = setup_logging(__name__)

LOCAL_STORAGE_ROOT = Path("data/raw")

PREFIX_RAW_STUDIES = "studies"
PREFIX_RAW_PAPERS = "papers"
PREFIX_PROCESSED_STUDIES = "processed/studies"
PREFIX_PROCESSED_PAPERS = "processed/papers"


def _local_path(path: str) -> Path:
    relative_path = Path(path)
    if relative_path.is_absolute() or ".." in relative_path.parts:
        raise ValueError(f"Storage path must remain under {LOCAL_STORAGE_ROOT}: {path}")

    root = LOCAL_STORAGE_ROOT.resolve()
    local_path = (LOCAL_STORAGE_ROOT / relative_path).resolve()
    try:
        local_path.relative_to(root)
    except ValueError as exc:
        raise ValueError(
            f"Storage path must remain under {LOCAL_STORAGE_ROOT}: {path}"
        ) from exc
    return local_path


class LocalStore:
    """Local JSON-file storage using the existing LocalStore interface."""

    def __init__(self):
        logger.info("LocalStore initialised | root=%s", LOCAL_STORAGE_ROOT)

    async def save_raw_study(self, nct_id: str, data: dict[str, Any]) -> str:
        path = f"{PREFIX_RAW_STUDIES}/{nct_id}.json"
        local_path = _local_path(path)
        await self._upload_json(path=path, data=data)
        logger.info("Saved raw study | nct_id=%s | path=%s", nct_id, local_path)
        return str(local_path)

    async def save_raw_paper(self, pmid: str, data: dict[str, Any]) -> str:
        path = f"{PREFIX_RAW_PAPERS}/{pmid}.json"
        local_path = _local_path(path)
        await self._upload_json(path=path, data=data)
        logger.info("Saved raw paper | pmid=%s | path=%s", pmid, local_path)
        return str(local_path)

    async def save_parsed_study(self, study: ParsedStudy) -> str:
        path = f"{PREFIX_PROCESSED_STUDIES}/{study.nct_id}.json"
        local_path = _local_path(path)
        await self._upload_json(path=path, data=study.model_dump())
        logger.info(
            "Saved parsed study | nct_id=%s | path=%s",
            study.nct_id,
            local_path,
        )
        return str(local_path)

    async def save_parsed_paper(self, paper: ParsedPaper) -> str:
        path = f"{PREFIX_PROCESSED_PAPERS}/{paper.pmid}.json"
        local_path = _local_path(path)
        await self._upload_json(path=path, data=paper.model_dump())
        logger.info(
            "Saved parsed paper | pmid=%s | path=%s",
            paper.pmid,
            local_path,
        )
        return str(local_path)

    async def load_parsed_study(self, nct_id: str) -> ParsedStudy | None:
        path = f"{PREFIX_PROCESSED_STUDIES}/{nct_id}.json"
        data = await self._download_json(path=path)
        if not data:
            return None
        return ParsedStudy(**data)

    async def list_processed_studies(self) -> list[str]:
        directory = _local_path(PREFIX_PROCESSED_STUDIES)
        files = await asyncio.to_thread(
            lambda: sorted(directory.glob("*.json"), key=lambda file: file.name)
        )
        nct_ids = [file.stem for file in files if file.is_file()]
        logger.info(
            "Listed processed studies | directory=%s | count=%s",
            directory,
            len(nct_ids),
        )
        return nct_ids

    async def _upload_json(
        self,
        path: str,
        data: dict[str, Any],
    ) -> None:
        local_path = _local_path(path)
        local_path.parent.mkdir(parents=True, exist_ok=True)
        json_text = json.dumps(data, indent=2, default=str)
        await asyncio.to_thread(
            local_path.write_text,
            json_text,
            encoding="utf-8",
        )
        logger.info("Saved local JSON file | path=%s", local_path)

    async def _download_json(
        self,
        path: str,
    ) -> dict[str, Any] | None:
        local_path = _local_path(path)
        exists = await asyncio.to_thread(local_path.is_file)
        if not exists:
            logger.warning("Local file not found | path=%s", local_path)
            return None

        try:
            json_text = await asyncio.to_thread(
                local_path.read_text,
                encoding="utf-8",
            )
        except FileNotFoundError:
            logger.warning("Local file not found | path=%s", local_path)
            return None
        except OSError as exc:
            logger.error("Failed to read local file | path=%s | error=%s", local_path, exc)
            raise

        try:
            return json.loads(json_text)
        except json.JSONDecodeError as exc:
            logger.error("Invalid JSON file | path=%s | error=%s", local_path, exc)
            raise
