import json
from typing import Any

PUBMED_TOOLS = {
    "fetch_papers_for_trial",
    "compare_filing_vs_papers",
    "search_pubmed_by_query",
}

NO_PUBMED_NOTE = "No PubMed articles indexed — literature check skipped"


def pubmed_result_is_empty(tool_name: str, tool_result: str) -> bool:
    """True when a PubMed tool returned a result with no papers."""
    if tool_name not in PUBMED_TOOLS:
        return False
    try:
        payload = json.loads(tool_result)
    except (TypeError, ValueError):
        return False
    if not isinstance(payload, dict):
        return False
    papers = payload.get("papers")
    return isinstance(papers, list) and len(papers) == 0


def extract_text(content: Any) -> str:
    if isinstance(content, str):
        return content

    if isinstance(content, list):
        blocks = []
        for block in content:
            if isinstance(block, str):
                blocks.append(block)
            elif isinstance(block, dict) and isinstance(block.get("text"), str):
                blocks.append(block["text"])
        return "\n".join(blocks)

    return ""
