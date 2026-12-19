"""Print Supabase row counts and a few sample studies for the demo."""

import asyncio
import asyncpg

from config.settings import settings


TABLES = [
    "studies",
    "chunks",
    "signals",
    "hitl_reviews",
    "sponsor_profiles",
    "episodes",
    "procedures",
]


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
        for table in TABLES:
            count = await conn.fetchval(f"SELECT COUNT(*) FROM {table}")
            print(f"{table:18s} {count}")

        print("\npending reviews:",
              await conn.fetchval(
                  "SELECT COUNT(*) FROM hitl_reviews WHERE decision = 'pending'"
              ))

        rows = await conn.fetch(
            "SELECT nct_id, sponsor, status, completion_date, results_posted "
            "FROM studies ORDER BY nct_id LIMIT 8"
        )
        print("\nsample studies:")
        for row in rows:
            print(dict(row))

        rows = await conn.fetch(
            "SELECT sponsor, total_studies, results_missing, credibility_score "
            "FROM sponsor_profiles ORDER BY total_studies DESC LIMIT 10"
        )
        print("\nsponsor profiles:")
        for row in rows:
            print(dict(row))

    await pool.close()


if __name__ == "__main__":
    asyncio.run(main())
