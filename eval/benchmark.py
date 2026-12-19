"""Three-way ablation benchmark for the neuro-symbolic paper.

Every mode runs the same five clinical audit queries through the real
LangGraph pipeline and records the same metrics.

  baseline       : USE_LOCAL_WORKERS=false, USE_NEURO_SYMBOLIC=false
                   all six specialist agents on cloud Gemini
  mosaic         : USE_LOCAL_WORKERS=true,  USE_NEURO_SYMBOLIC=false
                   selective LLM hybrid, local tier on qwen3.5:4b
  neuro_symbolic : USE_NEURO_SYMBOLIC=true
                   deterministic symbolic tier for missing_results_agent,
                   timeline_agent and track_record_agent (0 LLM calls),
                   cloud Gemini for the other three agents and the supervisor

Each run happens in its own child process, because model selection is
fixed when the agent modules are imported.

Usage (from the repository root):
    python eval/benchmark.py
    python eval/benchmark.py --modes neuro_symbolic --max-studies 2 --append
    python eval/benchmark.py --modes baseline,mosaic,neuro_symbolic
"""

import argparse
import csv
import json
import os
import subprocess
import sys
import time
from pathlib import Path

RESULTS_CSV = Path("eval/benchmark_results.csv")
RESULT_MARKER = "BENCHMARK_RESULT "
ALL_AGENTS = [
    "missing_results_agent",
    "broken_promises_agent",
    "track_record_agent",
    "pattern_finder_agent",
    "side_effect_agent",
    "timeline_agent",
]

QUERIES = [
    {
        "query": (
            "Find completed clinical trials with missing results that are "
            "overdue for reporting"
        ),
        "nct_ids": ["NCT03345693", "NCT02908087"],
    },
    {
        "query": (
            "Detect timeline delays in completed trials where the completion "
            "date has passed and no amendment was filed"
        ),
        "nct_ids": ["NCT04372693", "NCT05171933"],
    },
    {
        "query": (
            "Evaluate sponsor track record and credibility for sponsors "
            "with missing results"
        ),
        "nct_ids": [],
    },
    {
        "query": (
            "Check for broken promises and outcome switching in completed "
            "trials"
        ),
        "nct_ids": ["NCT03340038"],
    },
    {
        "query": (
            "Check safety signals and adverse events reporting in completed "
            "trials"
        ),
        "nct_ids": ["NCT05517538"],
    },
]


def _run_child(index: int, mode: str, max_studies: int, timeout: int) -> dict | None:
    """Runs one query in one mode inside a fresh process and returns its metrics."""
    env = os.environ.copy()
    env["USE_LOCAL_WORKERS"] = "false" if mode == "baseline" else "true"
    env["USE_NEURO_SYMBOLIC"] = "true" if mode == "neuro_symbolic" else "false"
    env["PYTHONUNBUFFERED"] = "1"

    command = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--child",
        "--query-index", str(index),
        "--mode", mode,
        "--max-studies", str(max_studies),
    ]

    started = time.time()
    try:
        completed = subprocess.run(
            command,
            cwd=str(Path(__file__).resolve().parent.parent),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        print(f"  ! timed out after {timeout}s", file=sys.stderr)
        return None

    for line in completed.stdout.splitlines():
        if line.startswith(RESULT_MARKER):
            payload = json.loads(line[len(RESULT_MARKER):])
            payload["wall_time"] = round(time.time() - started, 2)
            return payload

    print(
        f"  ! no result from child (exit {completed.returncode})",
        file=sys.stderr,
    )
    tail = (completed.stderr or completed.stdout or "").strip().splitlines()[-5:]
    for line in tail:
        print(f"    {line}", file=sys.stderr)
    return None


async def _child_main(index: int, mode: str, max_studies: int) -> None:
    """Runs one query and prints the metrics for the parent process."""
    query = QUERIES[index]

    from graph.graph_builder import mosaic_graph
    from agents.router import (
        begin_routing_run,
        end_routing_run,
        get_routing_metrics,
    )

    initial_state = {
        "task": query["query"],
        "nct_ids": query["nct_ids"],
        "max_studies": max_studies,
        "messages": [],
        "signals": [],
        "agents_activated": [],
        "agents_to_run": list(ALL_AGENTS) if mode == "baseline" else [],
        "final_brief": "",
        "run_complete": False,
        "run_id": f"benchmark-{mode}-{index}",
        "error_log": [],
    }

    token = begin_routing_run()
    started = time.time()
    try:
        result = await mosaic_graph.ainvoke(initial_state)
        duration = round(time.time() - started, 2)
        metrics = get_routing_metrics(duration)
    finally:
        end_routing_run(token)

    payload = {
        "query": query["query"],
        "mode": mode,
        "agents_activated": list(dict.fromkeys(result.get("agents_activated", []))),
        "local_calls": metrics["local_calls"],
        "cloud_calls": metrics["cloud_calls"],
        "symbolic_calls": metrics["symbolic_calls"],
        "cloud_calls_saved": metrics["estimated_cloud_calls_saved"],
        "duration_sec": duration,
        "signals_detected": len(result.get("signals", [])),
    }
    print(RESULT_MARKER + json.dumps(payload))


def _print_table(rows: list[dict]) -> None:
    headers = [
        "Query", "Mode", "Agents", "Local", "Cloud", "Symbolic", "Saved",
        "Time (s)", "Signals",
    ]
    print("| " + " | ".join(headers) + " |")
    print("|" + "|".join(["---"] * len(headers)) + "|")
    for row in rows:
        print(
            "| {query} | {mode} | {agents} | {local_calls} | {cloud_calls} | "
            "{symbolic_calls} | {cloud_calls_saved} | {duration_sec} | "
            "{signals_detected} |".format(
                query=row["query"][:60],
                mode=row["mode"],
                agents=len(row["agents_activated"]),
                **{key: row[key] for key in (
                    "local_calls", "cloud_calls", "symbolic_calls",
                    "cloud_calls_saved", "duration_sec", "signals_detected",
                )},
            )
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--query-index", type=int, default=0,
                        help=argparse.SUPPRESS)
    parser.add_argument("--mode",
                        choices=["baseline", "mosaic", "neuro_symbolic"],
                        default="mosaic", help=argparse.SUPPRESS)
    parser.add_argument("--max-studies", type=int, default=2,
                        help="Studies per agent run (default 2).")
    parser.add_argument("--max-queries", type=int, default=len(QUERIES),
                        help="How many of the five queries to run.")
    parser.add_argument("--only", default="",
                        help="Comma-separated 0-based query indexes to run.")
    parser.add_argument("--modes", default="baseline,mosaic,neuro_symbolic",
                        help="Comma-separated modes to run (default all three).")
    parser.add_argument("--append", action="store_true",
                        help="Append rows to an existing CSV instead of rewriting it.")
    parser.add_argument("--dry-run", action="store_true",
                        help="Run only the first query, print the table, "
                             "and do not write the CSV.")
    parser.add_argument("--timeout", type=int, default=420,
                        help="Seconds allowed per run (default 420).")
    args = parser.parse_args()

    if args.child:
        import asyncio
        asyncio.run(_child_main(args.query_index, args.mode, args.max_studies))
        return

    query_count = 1 if args.dry_run else min(args.max_queries, len(QUERIES))
    indexes = list(range(query_count))
    if args.only:
        indexes = [int(item) for item in args.only.split(",") if item.strip()]
    modes = [item.strip() for item in args.modes.split(",") if item.strip()]
    for mode in modes:
        if mode not in ("baseline", "mosaic", "neuro_symbolic"):
            raise SystemExit(f"Unknown mode: {mode}")
    rows: list[dict] = []

    if args.append and RESULTS_CSV.exists():
        import csv as _csv
        with RESULTS_CSV.open(newline="", encoding="utf-8") as handle:
            for row in _csv.DictReader(handle):
                if row.get("mode") in modes:
                    # Rerunning a mode replaces its old rows; merge keeps the rest.
                    continue
                for key in ("local_calls", "cloud_calls", "symbolic_calls",
                            "cloud_calls_saved", "signals_detected"):
                    row[key] = int(row.get(key) or 0)
                row["duration_sec"] = float(row["duration_sec"])
                row["agents_activated"] = [
                    name for name in row["agents_activated"].split(";") if name
                ]
                rows.append(row)

    print(f"Running {len(indexes)} queries in {len(modes)} modes | "
          f"max_studies={args.max_studies}")
    for index in indexes:
        for mode in modes:
            print(f"[{index + 1}/{query_count}] {mode} | {QUERIES[index]['query'][:60]}")
            payload = _run_child(index, mode, args.max_studies, args.timeout)
            if payload is None:
                print("  skipped", file=sys.stderr)
                continue
            rows.append(payload)
            print(
                f"  agents={len(payload['agents_activated'])} "
                f"local={payload['local_calls']} cloud={payload['cloud_calls']} "
                f"symbolic={payload['symbolic_calls']} "
                f"saved={payload['cloud_calls_saved']} "
                f"time={payload['duration_sec']}s signals={payload['signals_detected']}"
            )

    if not rows:
        raise SystemExit("No benchmark rows were produced.")

    print()
    _print_table(rows)

    if args.dry_run:
        print("\nDry run complete. CSV not written.")
        return

    RESULTS_CSV.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "query", "mode", "agents_activated", "local_calls", "cloud_calls",
        "symbolic_calls", "cloud_calls_saved", "duration_sec",
        "signals_detected",
    ]
    with RESULTS_CSV.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({
                **{key: row[key] for key in fieldnames if key != "agents_activated"},
                "agents_activated": ";".join(row["agents_activated"]),
            })
    print(f"\nWrote {len(rows)} rows to {RESULTS_CSV}")


if __name__ == "__main__":
    main()
