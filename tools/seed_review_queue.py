"""Put three real agent signals in the HITL review queue for the demo.

The agents currently report confidence of 0.8 or higher, so the gate
saves every signal directly and the review queue stays empty. This
fixture copies the three lowest-confidence approved signals through the
real HITLGate review path, so the dashboard has pending items to
approve or reject during the live demo.

Run from the repository root:
    python tools/seed_review_queue.py
"""

import asyncio
import json

import asyncpg

from config.settings import settings
from graph.hitl import HITLGate


async def main() -> None:
    pool = await asyncpg.create_pool(
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
        user=settings.db_user,
        password=settings.db_password,
        min_size=1,
        max_size=2,
        statement_cache_size=0,
    )

    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT nct_id, agent, signal_type, summary, evidence, confidence
            FROM signals
            WHERE status = 'approved'
            ORDER BY confidence ASC, created_at DESC
            LIMIT 3
            """
        )

    await pool.close()

    if not rows:
        raise SystemExit("No approved signals found. Run an analysis first.")

    gate = HITLGate()
    await gate._ensure_pool()
    for row in rows:
        signal = {
            "nct_id": row["nct_id"],
            "agent": row["agent"],
            "signal_type": row["signal_type"],
            "summary": row["summary"],
            "evidence": json.loads(row["evidence"]) if row["evidence"] else [],
            "confidence": float(row["confidence"]),
        }
        queue_id = await gate._send_to_review_queue(signal)
        print(f"Queued {row['agent']} / {row['nct_id']} | review_id={queue_id}")

    queue = await gate.get_review_queue()
    print(f"Pending reviews: {len(queue)}")
    await gate.close()


if __name__ == "__main__":
    asyncio.run(main())
