##############################################################################
# agents/symbolic_rules.py
#
# PURPOSE:
#   The Symbolic Compliance Layer. A deterministic rule engine that replaces
#   the LLM reasoning of three specialist agents:
#       missing_results_agent  -> missing_results_rule
#       timeline_agent         -> timeline_delay_rule
#       track_record_agent     -> track_record_rule
#
# WHY:
#   These three checks are exact arithmetic and SQL lookups, not judgement
#   calls. A deterministic tier gives the same answer every run, costs zero
#   LLM calls, and runs in well under 100 ms. This is the "symbolic" half of
#   the neuro-symbolic architecture.
#
# CONTRACT:
#   Every rule returns the same signal dict the LLM agents return:
#       {agent, signal_type, nct_id, summary, evidence, confidence}
#   so the HITL gate, API schemas and frontend need no change.
#
# DATA NOTES:
#   studies.completion_date holds the ClinicalTrials.gov primary completion
#   date as TEXT. It can be "YYYY", "YYYY-MM" or "YYYY-MM-DD". Partial dates
#   are read as the first day of that month/year.
#   studies.results_posted is a boolean. The corpus stores no posting date,
#   so a posted result counts as on time and an unposted result is measured
#   against today.
#
# THRESHOLDS:
#   FDAAA 801: results due 365 days after primary completion.
#   Timeline "silent delay" threshold matches timeline_agent: 180 days.
##############################################################################

import asyncio
import time
from datetime import date

import asyncpg

from config.settings import settings
from config.logging_config import setup_logging

logger = setup_logging(__name__)

MISSING_RESULTS_AGENT = "missing_results_agent"
TIMELINE_AGENT = "timeline_agent"
TRACK_RECORD_AGENT = "track_record_agent"

SYMBOLIC_AGENT_MAP = {
    MISSING_RESULTS_AGENT: "missing_results_rule",
    TIMELINE_AGENT: "timeline_delay_rule",
    TRACK_RECORD_AGENT: "track_record_rule",
}

SIGNAL_TYPES = {
    MISSING_RESULTS_AGENT: "missing_results",
    TIMELINE_AGENT: "timeline_delay",
    TRACK_RECORD_AGENT: "low_credibility",
}

FDAAA_REPORTING_WINDOW_DAYS = 365
TIMELINE_SILENCE_THRESHOLD_DAYS = 180

# ── JURISDICTIONS ────────────────────────────────────────────────────────
# Two statutory regimes the rule engine can apply. US_FDAAA_801 is the
# default and keeps the original behaviour exactly: 365-day window and
# TERMINATED trials skipped. IN_NDCTR_2019 is stricter: a 180-day window,
# TERMINATED trials are not exempt, and the first day past the deadline
# already raises a signal.
DEFAULT_JURISDICTION = "US_FDAAA_801"
JURISDICTIONS: dict[str, dict] = {
    "US_FDAAA_801": {
        "label": "US FDA — FDAAA 801 (42 CFR Part 11)",
        "short": "FDAAA 801",
        "citation": "42 CFR 11.44 (FDAAA 801) — results due 365 days after primary completion",
        "reporting_window_days": FDAAA_REPORTING_WINDOW_DAYS,
        "include_terminated": False,
    },
    "IN_NDCTR_2019": {
        "label": "India CDSCO — NDCTR 2019 / CTRI",
        "short": "NDCTR 2019",
        "citation": (
            "NDCTR 2019, Rule 35 and Third Schedule (CDSCO); ICMR CTRI "
            "disclosure policy — results summary due 180 days after completion"
        ),
        "reporting_window_days": 180,
        "include_terminated": True,
    },
}

# Sponsor-name hints for India-linked trials. The studies table has no
# country column, so this tag is best effort and never filters a row out.
_INDIA_SPONSOR_HINTS = (
    "india", "icmr", "aiims", "cdsco", "ctri", "tata memorial",
    "pgimer", "jipmer", "vellore", "sanjay gandhi", "postgraduate institute",
)


def jurisdiction_config(jurisdiction: str | None) -> dict:
    """Return the rule parameters for a jurisdiction, defaulting to US FDAAA 801."""
    return JURISDICTIONS.get(jurisdiction or DEFAULT_JURISDICTION,
                             JURISDICTIONS[DEFAULT_JURISDICTION])


def jurisdiction_label(jurisdiction: str | None) -> str:
    """Human-readable name of the applied statutory framework."""
    return jurisdiction_config(jurisdiction)["label"]


def is_india_linked(sponsor: str | None) -> bool:
    """Best-effort tag from the sponsor name; no country data in the corpus."""
    text = (sponsor or "").lower()
    return any(hint in text for hint in _INDIA_SPONSOR_HINTS)

# Repeat-offender thresholds for the sponsor rule.
REPEAT_OFFENDER_MIN_MISSING = 2
REPEAT_OFFENDER_MIN_RATE = 0.25
REPEAT_OFFENDER_MAX_CREDIBILITY = 0.6

_pool: asyncpg.Pool | None = None
_pool_lock = asyncio.Lock()

# Per-call timing records. db_rtt_ms is the time inside the Supabase query
# (connect + acquire + fetch); rule_eval_ms is the pure Python that turns
# rows into signals. The benchmark reads these to separate network cost
# from rule cost.
_timings: list[dict] = []


def reset_symbolic_timings() -> None:
    """Clear the timing buffer before a measured run."""
    _timings.clear()


def take_symbolic_timings() -> list[dict]:
    """Return a copy of the timing records collected so far."""
    return list(_timings)


def record_timing(rule_name: str, db_ms: float, eval_ms: float) -> None:
    """Log one measured rule call and keep it for the benchmark."""
    entry = {
        "rule": rule_name,
        "db_rtt_ms": round(db_ms, 2),
        "rule_eval_ms": round(eval_ms, 2),
        "total_ms": round(db_ms + eval_ms, 2),
    }
    _timings.append(entry)
    logger.info(
        f"symbolic_timing | {rule_name} | db_rtt_ms={entry['db_rtt_ms']} "
        f"rule_eval_ms={entry['rule_eval_ms']} total_ms={entry['total_ms']}"
    )


async def _get_pool() -> asyncpg.Pool:
    """Return the shared Supabase pool (statement cache off, as Supabase needs)."""
    global _pool
    async with _pool_lock:
        if _pool is None or _pool._closed:
            _pool = await asyncpg.create_pool(
                host=settings.db_host,
                port=settings.db_port,
                database=settings.db_name,
                user=settings.db_user,
                password=settings.db_password,
                min_size=1,
                max_size=2,
                statement_cache_size=0,
            )
    return _pool


async def close_pool() -> None:
    """Close the pool at shutdown."""
    global _pool
    if _pool is not None and not _pool._closed:
        await _pool.close()
    _pool = None


# ── DATE HELPERS ─────────────────────────────────────────────────────────

def parse_partial_date(value: str | None) -> date | None:
    """Parse YYYY, YYYY-MM or YYYY-MM-DD into a date; partial dates use day 1."""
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


def days_between(start: date, end: date) -> int:
    return (end - start).days


def _missing_confidence(
    days_overdue: int,
    jurisdiction: str = DEFAULT_JURISDICTION,
) -> float:
    if jurisdiction == "IN_NDCTR_2019":
        # Stricter Indian profile: the first day past the 180-day deadline
        # is already a reportable failure.
        if days_overdue >= 730:
            return 0.95
        if days_overdue >= 365:
            return 0.90
        if days_overdue >= 180:
            return 0.85
        if days_overdue >= 0:
            return 0.80
        return 0.0
    # US FDAAA 801: unchanged from the original rule.
    if days_overdue >= 1825:
        return 0.95
    if days_overdue >= 730:
        return 0.90
    if days_overdue >= 365:
        return 0.80
    return 0.0


def _timeline_confidence(days_overdue: int) -> float:
    if days_overdue >= 1095:
        return 0.90
    if days_overdue >= 730:
        return 0.85
    if days_overdue >= 365:
        return 0.80
    if days_overdue > TIMELINE_SILENCE_THRESHOLD_DAYS:
        return 0.70
    return 0.0


def _credibility_confidence(credibility: float, missing: int) -> float:
    if credibility < 0.4 and missing >= 2:
        return 0.90
    if credibility < 0.5:
        return 0.85
    if credibility < 0.6:
        return 0.75
    return 0.0


# SQL expression: parse the TEXT primary completion date (YYYY, YYYY-MM,
# YYYY-MM-DD) into a real date. NULL when the field is empty or malformed.
_COMPLETION_TS = """(CASE
        WHEN s.completion_date ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
            THEN to_date(s.completion_date, 'YYYY-MM-DD')
        WHEN s.completion_date ~ '^[0-9]{4}-[0-9]{2}$'
            THEN to_date(s.completion_date, 'YYYY-MM')
        WHEN s.completion_date ~ '^[0-9]{4}$'
            THEN to_date(s.completion_date, 'YYYY')
    END)"""


def _signal(
    agent: str,
    nct_id: str,
    summary: str,
    evidence: list[str],
    confidence: float,
    jurisdiction: str = DEFAULT_JURISDICTION,
    india_linked: bool = False,
) -> dict:
    """Build a signal in the exact schema every agent already returns.

    The statutory framework is written into the evidence list and kept in
    two extra keys, so the API and the dossier export can cite it.
    """
    config = jurisdiction_config(jurisdiction)
    evidence_block = list(evidence) + [
        f"jurisdiction={jurisdiction}",
        f"statutory_framework={config['label']}",
        f"statutory_citation={config['citation']}",
    ]
    if config["include_terminated"]:
        evidence_block.append(
            "india_linked=" + ("true" if india_linked else "false")
            + " (sponsor-name tag; the corpus has no country field)"
        )
    return {
        "agent": agent,
        "signal_type": SIGNAL_TYPES[agent],
        "nct_id": nct_id,
        "summary": summary,
        "evidence": evidence_block,
        "confidence": round(float(confidence), 2),
        "jurisdiction": jurisdiction,
        "statutory_citation": config["citation"],
    }


# ── RULE 1: MISSING RESULTS (FDAAA 801 12-month rule) ────────────────────

async def missing_results_rule(
    nct_ids: list[str] | None = None,
    max_studies: int = 2,
    today: date | None = None,
    jurisdiction: str = DEFAULT_JURISDICTION,
) -> list[dict]:
    """Flag studies with no results after the reporting deadline.

    US_FDAAA_801 (default): COMPLETED only, 365 days, TERMINATED exempt.
    IN_NDCTR_2019: 180 days, and TERMINATED trials are not exempt.
    """
    config = jurisdiction_config(jurisdiction)
    window_days = int(config["reporting_window_days"])
    status_filter = (
        "('COMPLETED', 'TERMINATED')"
        if config["include_terminated"] else "('COMPLETED')"
    )
    today = today or date.today()
    started = time.perf_counter()
    pool = await _get_pool()

    query = f"""
        SELECT s.nct_id, s.sponsor, s.status, s.completion_date,
               (($2::date - {_COMPLETION_TS}) - $3::int) AS days_overdue
        FROM studies s
        WHERE s.status IN {status_filter}
          AND s.results_posted = FALSE
          AND {_COMPLETION_TS} IS NOT NULL
          AND (($2::date - {_COMPLETION_TS}) - $3::int) >= 0
          AND ($1::text[] IS NULL OR s.nct_id = ANY($1::text[]))
        ORDER BY days_overdue DESC
        LIMIT $4::int
    """
    params: list = [nct_ids or None, today, window_days, max_studies]

    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch(query, *params)
    finally:
        db_ms = (time.perf_counter() - started) * 1000

    signals: list[dict] = []
    for row in rows:
        status_note = ""
        if row["status"] != "COMPLETED":
            # US keeps the FDAAA exemption. The India profile counts a
            # terminated trial as a disclosure failure instead of skipping it.
            if not config["include_terminated"]:
                continue
            status_note = f" Status is {row['status']}, not exempt under NDCTR 2019."
        days_overdue = int(row["days_overdue"])
        confidence = _missing_confidence(days_overdue, jurisdiction)
        if confidence == 0.0:
            continue
        if config["include_terminated"]:
            summary = (
                f"{row['nct_id']} completed on {row['completion_date']} and "
                f"still has no posted results: {days_overdue} days past the "
                f"NDCTR 2019 {window_days}-day deadline. Sponsor: "
                f"{row['sponsor']}.{status_note}"
            )
            evidence_status = (
                f"status={row['status']}, results_posted=false"
            )
        else:
            summary = (
                f"{row['nct_id']} completed on {row['completion_date']} and "
                f"still has no posted results: {days_overdue} days past the "
                f"FDAAA 801 365-day deadline. Sponsor: {row['sponsor']}."
            )
            evidence_status = "status=COMPLETED, results_posted=false"
        signals.append(_signal(
            agent=MISSING_RESULTS_AGENT,
            nct_id=row["nct_id"],
            summary=summary,
            evidence=[
                evidence_status,
                f"primary_completion_date={row['completion_date']}",
                f"days_overdue={days_overdue} (deadline = completion + "
                f"{window_days} days)",
                f"sponsor={row['sponsor']}",
            ],
            confidence=confidence,
            jurisdiction=jurisdiction,
            india_linked=is_india_linked(row["sponsor"]),
        ))

    record_timing(
        "missing_results_rule", db_ms,
        (time.perf_counter() - started) * 1000 - db_ms,
    )
    logger.info(
        f"symbolic_rule | missing_results_rule | rows={len(rows)} "
        f"signals={len(signals)}"
    )
    return signals


# ── RULE 2: TIMELINE DELAY (exact date deltas) ───────────────────────────

async def timeline_delay_rule(
    nct_ids: list[str] | None = None,
    max_studies: int = 2,
    today: date | None = None,
    jurisdiction: str = DEFAULT_JURISDICTION,
) -> list[dict]:
    """Report exact days_overdue between primary completion and results.

    An unposted result is measured against today. A posted result counts as
    on time (the corpus stores no posting date). Flags anything more than
    the 180-day silence threshold past the reporting deadline (365 days for
    FDAAA 801, 180 days for NDCTR 2019).
    """
    config = jurisdiction_config(jurisdiction)
    window_days = int(config["reporting_window_days"])
    status_filter = (
        "('COMPLETED', 'TERMINATED')"
        if config["include_terminated"] else "('COMPLETED')"
    )
    today = today or date.today()
    started = time.perf_counter()
    pool = await _get_pool()

    query = f"""
        SELECT s.nct_id, s.sponsor, s.status, s.completion_date,
               s.results_posted,
               ($2::date - {_COMPLETION_TS}) AS days_elapsed,
               (($2::date - {_COMPLETION_TS}) - $3::int) AS days_overdue
        FROM studies s
        WHERE s.status IN {status_filter}
          AND s.results_posted = FALSE
          AND {_COMPLETION_TS} IS NOT NULL
          AND (($2::date - {_COMPLETION_TS}) - $3::int) > $4::int
          AND ($1::text[] IS NULL OR s.nct_id = ANY($1::text[]))
        ORDER BY days_overdue DESC
        LIMIT $5::int
    """
    params: list = [nct_ids or None, today, window_days,
                    TIMELINE_SILENCE_THRESHOLD_DAYS, max_studies]

    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch(query, *params)
    finally:
        db_ms = (time.perf_counter() - started) * 1000

    signals: list[dict] = []
    for row in rows:
        elapsed = int(row["days_elapsed"])
        days_overdue = int(row["days_overdue"])
        confidence = _timeline_confidence(days_overdue)
        if confidence == 0.0:
            continue
        reference = today
        posting = "today (results still not posted)"
        framework_note = (
            f" Framework: NDCTR 2019 {window_days}-day reporting deadline."
            if config["include_terminated"] else ""
        )
        signals.append(_signal(
            agent=TIMELINE_AGENT,
            nct_id=row["nct_id"],
            summary=(
                f"{row['nct_id']} reporting window is {days_overdue} days "
                f"overdue. Completed {row['completion_date']}, results "
                f"reference {reference.isoformat()} ({posting})."
                f"{framework_note}"
            ),
            evidence=[
                f"primary_completion_date={row['completion_date']}",
                f"reference_date={reference.isoformat()}",
                f"days_elapsed={elapsed}",
                f"days_overdue={days_overdue} (deadline = completion + "
                f"{window_days} days)",
                f"results_posted={'true' if row['results_posted'] else 'false'}",
            ],
            confidence=confidence,
            jurisdiction=jurisdiction,
            india_linked=is_india_linked(row["sponsor"]),
        ))

    record_timing(
        "timeline_delay_rule", db_ms,
        (time.perf_counter() - started) * 1000 - db_ms,
    )
    logger.info(
        f"symbolic_rule | timeline_delay_rule | rows={len(rows)} "
        f"signals={len(signals)}"
    )
    return signals


# ── RULE 3: SPONSOR TRACK RECORD (per-sponsor aggregates) ────────────────

async def track_record_rule(
    nct_ids: list[str] | None = None,
    max_studies: int = 2,
    today: date | None = None,
    jurisdiction: str = DEFAULT_JURISDICTION,
) -> list[dict]:
    """Aggregate sponsor compliance straight from studies and profiles.

    A repeat offender has 2+ missing results, a missing rate of 25% or more,
    and credibility below 0.60. Every number comes from SQL, not an LLM.
    """
    today = today or date.today()
    started = time.perf_counter()
    pool = await _get_pool()

    query = f"""
        SELECT
            s.sponsor,
            COUNT(*)                                            AS total_studies,
            COUNT(*) FILTER (WHERE s.results_posted)            AS posted_results,
            COUNT(*) FILTER (WHERE NOT s.results_posted)        AS missing_results,
            ROUND(AVG(
                CASE WHEN NOT s.results_posted
                     THEN ($2::date - {_COMPLETION_TS})
                END
            ))                                                  AS avg_delay_days,
            p.credibility_score
        FROM studies s
        LEFT JOIN sponsor_profiles p ON p.sponsor = s.sponsor
        GROUP BY s.sponsor, p.credibility_score
                    HAVING COUNT(*) FILTER (WHERE NOT s.results_posted) >= $1::int
        ORDER BY missing_results DESC, s.sponsor ASC
    """
    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch(query, REPEAT_OFFENDER_MIN_MISSING, today)
    finally:
        db_ms = (time.perf_counter() - started) * 1000

    signals: list[dict] = []
    for row in rows:
        total = int(row["total_studies"])
        missing = int(row["missing_results"])
        posted = int(row["posted_results"])
        if total == 0:
            continue
        missing_rate = missing / total
        credibility = (
            float(row["credibility_score"])
            if row["credibility_score"] is not None else 0.5
        )
        if missing_rate < REPEAT_OFFENDER_MIN_RATE:
            continue
        if credibility > REPEAT_OFFENDER_MAX_CREDIBILITY:
            continue
        confidence = _credibility_confidence(credibility, missing)
        if confidence == 0.0:
            continue

        avg_delay = int(row["avg_delay_days"] or 0)

        signals.append(_signal(
            agent=TRACK_RECORD_AGENT,
            nct_id="N/A",
            summary=(
                f"Repeat offender sponsor {row['sponsor']}: {missing} of "
                f"{total} studies ({missing_rate:.0%}) have no results, "
                f"average delay {avg_delay} days, credibility "
                f"{credibility:.2f}."
            ),
            evidence=[
                f"total_studies={total}",
                f"posted_results={posted}",
                f"missing_results={missing}",
                f"missing_rate={missing_rate:.2f}",
                f"avg_delay_days={avg_delay}",
                f"credibility_score={credibility:.2f}",
            ],
            confidence=confidence,
            jurisdiction=jurisdiction,
            india_linked=is_india_linked(row["sponsor"]),
        ))

    signals.sort(key=lambda item: item["confidence"], reverse=True)
    signals = signals[:max_studies]
    record_timing(
        "track_record_rule", db_ms,
        (time.perf_counter() - started) * 1000 - db_ms,
    )
    logger.info(
        f"symbolic_rule | track_record_rule | sponsors={len(rows)} "
        f"signals={len(signals)}"
    )
    return signals


# ── DISPATCH ─────────────────────────────────────────────────────────────

_RULES = {
    MISSING_RESULTS_AGENT: missing_results_rule,
    TIMELINE_AGENT: timeline_delay_rule,
    TRACK_RECORD_AGENT: track_record_rule,
}


async def run_symbolic_agent(
    agent_name: str,
    nct_ids: list[str] | None = None,
    max_studies: int = 2,
    jurisdiction: str = DEFAULT_JURISDICTION,
) -> list[dict]:
    """Run the deterministic rule that replaces one specialist agent."""
    rule = _RULES.get(agent_name)
    if rule is None:
        raise ValueError(f"No symbolic rule for agent: {agent_name}")
    return await rule(
        nct_ids=nct_ids,
        max_studies=max_studies,
        jurisdiction=jurisdiction,
    )
