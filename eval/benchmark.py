"""Four-way ablation benchmark for the neuro-symbolic paper.

Every arm runs the same five clinical audit queries through the real
pipeline and records the same metrics.

  baseline       : USE_LOCAL_WORKERS=false, USE_NEURO_SYMBOLIC=false
                   all six specialist agents on cloud Gemini
  mosaic         : USE_LOCAL_WORKERS=true,  USE_NEURO_SYMBOLIC=false
                   selective LLM hybrid, local tier on qwen3.5:4b
                   (`mosaic` is the legacy internal CLI flag name for this arm)
  symbolic_only  : the three deterministic rules only
                   (missing results, timeline delay, sponsor track record),
                   no supervisor, no brief, 0 local and 0 cloud LLM calls
  neuro_symbolic : USE_NEURO_SYMBOLIC=true
                   deterministic symbolic tier for missing_results_agent,
                   timeline_agent and track_record_agent (0 LLM calls),
                   cloud Gemini for the other three agents and the supervisor

Every LLM arm runs each query in its own child process, because model
selection is fixed when the agent modules are imported. The symbolic-only
arm also runs in a child, so its pool and timings start cold like the rest.

OUTPUTS
  eval/benchmark_runs.csv     one row per run, including every repeat
  eval/benchmark_results.csv  one row per query and arm (mean over repeats)
  eval/benchmark_summary.md   mean +/- std per arm, plus per-query means

Usage (from the repository root):
    python eval/benchmark.py
    python eval/benchmark.py --modes symbolic_only,neuro_symbolic --repeats 3
    python eval/benchmark.py --modes mosaic,baseline --append --repeats 1
"""

import argparse
import csv
import json
import os
import statistics
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

RESULTS_CSV = Path("eval/benchmark_results.csv")
RUNS_CSV = Path("eval/benchmark_runs.csv")
SUMMARY_MD = Path("eval/benchmark_summary.md")
RESULT_MARKER = "BENCHMARK_RESULT "
MODES = ("baseline", "mosaic", "symbolic_only", "neuro_symbolic")
LLM_MODES = ("baseline", "mosaic", "neuro_symbolic")

# Agents replaced by the deterministic rules. The symbolic-only arm runs
# exactly these three, whatever the query asks for: it measures the ceiling
# and the cost of the symbolic tier by itself.
SYMBOLIC_AGENTS = ("missing_results_agent", "timeline_agent", "track_record_agent")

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

METRIC_KEYS = (
    "local_calls", "cloud_calls", "symbolic_calls", "cloud_calls_saved",
    "duration_sec", "signals_detected", "input_tokens", "output_tokens",
    "estimated_usd", "db_rtt_ms", "rule_eval_ms",
)


def _run_child(
    index: int, mode: str, max_studies: int, timeout: int
) -> dict | None:
    """Runs one query in one arm inside a fresh process and returns metrics."""
    env = os.environ.copy()
    env["USE_LOCAL_WORKERS"] = "false" if mode == "baseline" else "true"
    env["USE_NEURO_SYMBOLIC"] = (
        "true" if mode in ("neuro_symbolic", "symbolic_only") else "false"
    )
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


async def _child_symbolic(index: int, max_studies: int) -> dict:
    """Runs the symbolic-only arm: three rules, no graph, no LLM."""
    from agents.symbolic_rules import (
        close_pool,
        reset_symbolic_timings,
        run_symbolic_agent,
        take_symbolic_timings,
    )

    query = QUERIES[index]
    reset_symbolic_timings()
    started = time.time()
    signals: list[dict] = []
    try:
        for agent_name in SYMBOLIC_AGENTS:
            signals.extend(await run_symbolic_agent(
                agent_name,
                nct_ids=query["nct_ids"],
                max_studies=max_studies,
            ))
    finally:
        await close_pool()
    duration = round(time.time() - started, 2)
    timings = take_symbolic_timings()

    return {
        "query": query["query"],
        "mode": "symbolic_only",
        "agents_activated": list(SYMBOLIC_AGENTS),
        "local_calls": 0,
        "cloud_calls": 0,
        "symbolic_calls": len(SYMBOLIC_AGENTS),
        "cloud_calls_saved": 0,
        "duration_sec": duration,
        "signals_detected": len(signals),
        "input_tokens": 0,
        "output_tokens": 0,
        "estimated_usd": 0.0,
        "db_rtt_ms": round(sum(t["db_rtt_ms"] for t in timings), 2),
        "rule_eval_ms": round(sum(t["rule_eval_ms"] for t in timings), 2),
    }


async def _child_main(index: int, mode: str, max_studies: int) -> None:
    """Runs one query and prints the metrics for the parent process."""
    if mode == "symbolic_only":
        payload = await _child_symbolic(index, max_studies)
        print(RESULT_MARKER + json.dumps(payload))
        return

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
        "input_tokens": metrics["input_tokens"],
        "output_tokens": metrics["output_tokens"],
        "estimated_usd": metrics["estimated_usd"],
        "db_rtt_ms": 0.0,
        "rule_eval_ms": 0.0,
    }
    print(RESULT_MARKER + json.dumps(payload))


def _mean(values: list[float]) -> float:
    return round(statistics.fmean(values), 3) if values else 0.0


def _aggregate(rows: list[dict]) -> list[dict]:
    """Collapse repeats into one row per (query, mode)."""
    buckets: dict[tuple[str, str], list[dict]] = {}
    for row in rows:
        buckets.setdefault((row["query"], row["mode"]), []).append(row)

    aggregated: list[dict] = []
    for (query, mode), group in buckets.items():
        agents: list[str] = []
        for item in group:
            for name in item["agents_activated"]:
                if name not in agents:
                    agents.append(name)
        merged = {
            "query": query,
            "mode": mode,
            "repeats": len(group),
            "agents_activated": agents,
        }
        for key in METRIC_KEYS:
            merged[key] = _mean([float(item[key]) for item in group])
        aggregated.append(merged)

    order = {mode: position for position, mode in enumerate(MODES)}
    aggregated.sort(key=lambda item: (order.get(item["mode"], 99), item["query"]))
    return aggregated


def _fmt(value: float, digits: int = 1) -> str:
    return f"{value:.{digits}f}"


def _summary_markdown(rows: list[dict], max_studies: int) -> str:
    lines = [
        "# MOSAIC+ Benchmark Summary",
        "",
        f"Reference date: {date.today().isoformat()}  ",
        f"Max studies per agent: {max_studies}  ",
        "Queries per arm: 5  ",
        "Cost basis: Gemini 2.5 Flash list price, "
        "$0.30 / 1M input tokens and $2.50 / 1M output tokens.  ",
        "Token counts are reported by the LangChain response metadata.",
        "",
        "`mean ± std` over the runs shown. A repeat count of 1 has no std.",
        "",
        "## Four-arm summary",
        "",
        "| Arm | Runs | Cloud calls | Local calls | Symbolic calls | "
        "Latency (s) | Input tokens | Output tokens | Est. USD | Signals |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]

    for mode in MODES:
        group = [row for row in rows if row["mode"] == mode]
        if not group:
            continue
        run_count = sum(row["repeats"] for row in group) or len(group)
        cells = [f"**{mode}**", str(run_count)]
        for key, digits in (
            ("cloud_calls", 2), ("local_calls", 2), ("symbolic_calls", 2),
            ("duration_sec", 2), ("input_tokens", 0), ("output_tokens", 0),
            ("estimated_usd", 6), ("signals_detected", 2),
        ):
            values = [float(row[key]) for row in group]
            std = statistics.pstdev(values) if len(values) > 1 else 0.0
            cells.append(f"{_fmt(statistics.fmean(values), digits)} ± {_fmt(std, digits)}")
        lines.append("| " + " | ".join(cells) + " |")

    lines += [
        "",
        "## Per-query means",
        "",
        "| Query | Arm | Cloud | Symbolic | Latency (s) | In tokens | "
        "Out tokens | USD | Signals | Repeats |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        lines.append(
            "| {query} | {mode} | {cloud} | {symbolic} | {latency} | "
            "{inp} | {out} | {usd} | {signals} | {repeats} |".format(
                query=row["query"][:55],
                mode=row["mode"],
                cloud=_fmt(row["cloud_calls"], 1),
                symbolic=_fmt(row["symbolic_calls"], 1),
                latency=_fmt(row["duration_sec"], 2),
                inp=_fmt(row["input_tokens"], 0),
                out=_fmt(row["output_tokens"], 0),
                usd=_fmt(row["estimated_usd"], 6),
                signals=_fmt(row["signals_detected"], 1),
                repeats=row["repeats"] or "—",
            )
        )

    lines += [
        "",
        "## Symbolic tier timing",
        "",
        "`db_rtt_ms` is the time inside the Supabase round-trip; "
        "`rule_eval_ms` is the pure Python rule logic. Only the "
        "symbolic-only arm measures these directly.",
        "",
    ]
    symbolic = [row for row in rows if row["mode"] == "symbolic_only"]
    if symbolic:
        db = _mean([row["db_rtt_ms"] for row in symbolic])
        rule = _mean([row["rule_eval_ms"] for row in symbolic])
        lines += [
            f"- Mean db_rtt_ms: {db:.1f}",
            f"- Mean rule_eval_ms: {rule:.1f}",
            "",
        ]
    carried = sorted({row["mode"] for row in rows if row.get("repeats", 0) == 0})
    if carried:
        lines += [
            "Note: rows for " + ", ".join(carried) + " come from the "
            "earlier single-run session. Their cloud calls, latency and "
            "signal counts are real measurements, but they were recorded "
            "before token accounting existed, so their token and USD cells "
            "read 0. A refresh run timed out under the free tier.",
            "",
        ]
    lines.append("")
    return "\n".join(lines)


def _write_csv(path: Path, rows: list[dict]) -> None:
    fieldnames = [
        "query", "mode", "repeats", "agents_activated", "local_calls",
        "cloud_calls", "symbolic_calls", "cloud_calls_saved", "duration_sec",
        "signals_detected", "input_tokens", "output_tokens", "estimated_usd",
        "db_rtt_ms", "rule_eval_ms",
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({
                **{key: row[key] for key in fieldnames if key != "agents_activated"},
                "agents_activated": ";".join(row["agents_activated"]),
            })


def _write_runs_csv(path: Path, rows: list[dict]) -> None:
    fieldnames = [
        "query", "mode", "repeat", "agents_activated", "local_calls",
        "cloud_calls", "symbolic_calls", "cloud_calls_saved", "duration_sec",
        "signals_detected", "input_tokens", "output_tokens", "estimated_usd",
        "db_rtt_ms", "rule_eval_ms", "wall_time",
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({
                **{key: row.get(key, 0) for key in fieldnames if key != "agents_activated"},
                "agents_activated": ";".join(row["agents_activated"]),
            })


def _load_existing(path: Path, drop_modes: list[str]) -> list[dict]:
    """Read an existing results CSV, dropping rows of the modes being rerun."""
    if not path.exists():
        return []
    rows: list[dict] = []
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row.get("mode") in drop_modes:
                continue
            for key in (
                "local_calls", "cloud_calls", "symbolic_calls",
                "cloud_calls_saved", "signals_detected", "input_tokens",
                "output_tokens", "repeats",
            ):
                row[key] = int(float(row.get(key) or 0))
            for key in ("duration_sec", "estimated_usd", "db_rtt_ms", "rule_eval_ms"):
                row[key] = float(row.get(key) or 0)
            row["agents_activated"] = [
                name for name in (row["agents_activated"] or "").split(";") if name
            ]
            rows.append(row)
    return rows


def _print_table(rows: list[dict]) -> None:
    headers = [
        "Query", "Mode", "N", "Cloud", "Symbolic", "Time (s)", "USD", "Signals",
    ]
    print("| " + " | ".join(headers) + " |")
    print("|" + "|".join(["---"] * len(headers)) + "|")
    for row in rows:
        print(
            f"| {row['query'][:55]} | {row['mode']} | {row['repeats']} | "
            f"{_fmt(row['cloud_calls'], 1)} | {_fmt(row['symbolic_calls'], 1)} | "
            f"{_fmt(row['duration_sec'], 2)} | {row['estimated_usd']:.6f} | "
            f"{_fmt(row['signals_detected'], 1)} |"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--query-index", type=int, default=0,
                        help=argparse.SUPPRESS)
    parser.add_argument("--mode", choices=MODES, default="mosaic",
                        help=argparse.SUPPRESS)
    parser.add_argument("--max-studies", type=int, default=2,
                        help="Studies per agent run (default 2).")
    parser.add_argument("--max-queries", type=int, default=len(QUERIES),
                        help="How many of the five queries to run.")
    parser.add_argument("--only", default="",
                        help="Comma-separated 0-based query indexes to run.")
    parser.add_argument("--modes", default=",".join(MODES),
                        help="Comma-separated arms to run (default all four).")
    parser.add_argument("--repeats", type=int, default=1,
                        help="Runs per query and arm (default 1).")
    parser.add_argument("--backoff", type=float, default=1.0,
                        help="Seconds to sleep between repeats (default 1).")
    parser.add_argument("--append", action="store_true",
                        help="Keep rows of existing arms and rerun only the given ones.")
    parser.add_argument("--dry-run", action="store_true",
                        help="Run only the first query, print the table, "
                             "and do not write any file.")
    parser.add_argument("--summarize-only", action="store_true",
                        help="Rebuild benchmark_summary.md from the existing "
                             "results CSV, without running anything.")
    parser.add_argument("--timeout", type=int, default=420,
                        help="Seconds allowed per run (default 420).")
    args = parser.parse_args()

    if args.child:
        import asyncio
        asyncio.run(_child_main(args.query_index, args.mode, args.max_studies))
        return

    if args.summarize_only:
        rows = _load_existing(RESULTS_CSV, [])
        if not rows:
            raise SystemExit(f"{RESULTS_CSV} is empty")
        SUMMARY_MD.write_text(
            _summary_markdown(rows, args.max_studies), encoding="utf-8"
        )
        print(f"Wrote {SUMMARY_MD} from {len(rows)} rows")
        return

    query_count = 1 if args.dry_run else min(args.max_queries, len(QUERIES))
    indexes = list(range(query_count))
    if args.only:
        indexes = [int(item) for item in args.only.split(",") if item.strip()]
    modes = [item.strip() for item in args.modes.split(",") if item.strip()]
    for mode in modes:
        if mode not in MODES:
            raise SystemExit(f"Unknown mode: {mode}")
    if args.repeats < 1:
        raise SystemExit("--repeats must be at least 1")

    new_rows: list[dict] = []
    print(
        f"Running {len(indexes)} queries x {len(modes)} arms x "
        f"{args.repeats} repeats | max_studies={args.max_studies}"
    )
    for index in indexes:
        for mode in modes:
            for repeat in range(1, args.repeats + 1):
                label = (
                    f"[{index + 1}/{query_count}] {mode} "
                    f"run {repeat}/{args.repeats}"
                )
                print(f"{label} | {QUERIES[index]['query'][:55]}")
                payload = _run_child(index, mode, args.max_studies, args.timeout)
                if payload is None:
                    print("  skipped", file=sys.stderr)
                    continue
                payload["repeat"] = repeat
                new_rows.append(payload)
                print(
                    f"  local={payload['local_calls']} "
                    f"cloud={payload['cloud_calls']} "
                    f"symbolic={payload['symbolic_calls']} "
                    f"time={payload['duration_sec']}s "
                    f"tokens={payload['input_tokens']}/"
                    f"{payload['output_tokens']} "
                    f"usd={payload['estimated_usd']:.6f} "
                    f"signals={payload['signals_detected']}"
                )
                if repeat < args.repeats and args.backoff > 0:
                    time.sleep(args.backoff)

    if not new_rows:
        raise SystemExit("No benchmark rows were produced.")

    existing = _load_existing(RESULTS_CSV, modes) if args.append else []
    aggregated = _aggregate(new_rows)
    all_aggregated = existing + aggregated

    print()
    _print_table(all_aggregated)

    if args.dry_run:
        print("\nDry run complete. No files written.")
        return

    RESULTS_CSV.parent.mkdir(parents=True, exist_ok=True)
    _write_csv(RESULTS_CSV, all_aggregated)

    existing_runs = _load_existing(RUNS_CSV, modes) if args.append else []
    runs = existing_runs + new_rows
    _write_runs_csv(RUNS_CSV, runs)

    SUMMARY_MD.write_text(
        _summary_markdown(all_aggregated, args.max_studies),
        encoding="utf-8",
    )
    print(
        f"\nWrote {len(all_aggregated)} rows to {RESULTS_CSV}, "
        f"{len(runs)} runs to {RUNS_CSV} and {SUMMARY_MD}"
    )


if __name__ == "__main__":
    main()
