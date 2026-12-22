"""Score the missing-results detectors against the gold labels.

Gold labels come from eval/gold_labels.csv (built by eval/gold_set.py).
Three detectors are compared:

  symbolic_only   the deterministic missing_results_rule
  neuro_symbolic  the same rule, because in this mode missing_results_agent
                  is wired to the symbolic tier. Its predictions are equal
                  to symbolic_only by construction; the script states this
                  instead of pretending to measure a second run.
  llm             the original Gemini missing_results_agent, run on a
                  12-study subset to stay inside the free-tier quota.

The LLM subset takes 6 gold positives and 6 gold negatives, chosen
deterministically by NCT ID, so precision and recall are comparable
with the symbolic rule on the same 12 studies.

Usage (from the repository root):
    python eval/gold_eval.py
    python eval/gold_eval.py --provider groq --llm-timeout 900
    python eval/gold_eval.py --provider gemini --subset 12 --llm-timeout 420

The provider flag only changes which model the child process may call:
  auto    the router chain as deployed (Gemini keys, then Groq when
          GROQ_API_KEY is set); this is the default.
  gemini  Gemini keys only, no Groq fallback.
  groq    the Groq model only, for when the Gemini free tier is exhausted.
The app code and agents/router.py are not changed. The selection is a pytest
style patch applied inside the evaluation child process only.
"""

import argparse
import asyncio
import csv
import json
import os
import subprocess
import sys
import time
from pathlib import Path

GOLD_CSV = Path("eval/gold_labels.csv")
OUT_MD = Path("eval/gold_eval_results.md")
LLM_MARKER = "GOLD_LLM_RESULT "
PROVIDER_ENV = "GOLD_EVAL_PROVIDER"
PROVIDER_CHOICES = ("auto", "gemini", "groq")


def read_labels(path: Path = GOLD_CSV) -> list[dict]:
    if not path.exists():
        raise SystemExit(
            f"{path} is missing. Run `python eval/gold_set.py` first."
        )
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        row["expected_overdue_violation"] = int(row["expected_overdue_violation"])
    return rows


def pick_subset(rows: list[dict], size: int) -> list[dict]:
    """Take half positives and half negatives, deterministically."""
    ordered = sorted(rows, key=lambda row: row["nct_id"])
    positives = [row for row in ordered if row["expected_overdue_violation"] == 1]
    negatives = [row for row in ordered if row["expected_overdue_violation"] == 0]
    half = max(1, size // 2)
    subset = positives[:half] + negatives[:size - half]
    subset.sort(key=lambda row: row["nct_id"])
    return subset


def confusion(rows: list[dict], predicted: set[str]) -> dict:
    counts = {"tp": 0, "fp": 0, "fn": 0, "tn": 0}
    for row in rows:
        actual = row["expected_overdue_violation"] == 1
        guess = row["nct_id"] in predicted
        if actual and guess:
            counts["tp"] += 1
        elif not actual and guess:
            counts["fp"] += 1
        elif actual and not guess:
            counts["fn"] += 1
        else:
            counts["tn"] += 1
    return counts


def scores(counts: dict) -> dict:
    tp, fp, fn, tn = counts["tp"], counts["fp"], counts["fn"], counts["tn"]
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall
        else 0.0
    )
    accuracy = (tp + tn) / max(1, tp + tn + fp + fn)
    return {
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1, 3),
        "accuracy": round(accuracy, 3),
    }


def symbolic_predictions(rows: list[dict]) -> set[str]:
    """Run the missing-results rule over the given studies."""
    from agents.symbolic_rules import close_pool, missing_results_rule

    async def run() -> set[str]:
        try:
            signals = await missing_results_rule(
                nct_ids=[row["nct_id"] for row in rows],
                max_studies=len(rows),
            )
        finally:
            await close_pool()
        return {signal["nct_id"] for signal in signals}

    return asyncio.run(run())


def llm_predictions(nct_ids: list[str], timeout: int, provider: str = "auto") -> dict:
    """Run the LLM missing-results agent in a fresh process."""
    env = os.environ.copy()
    env["USE_LOCAL_WORKERS"] = "false"
    env["USE_NEURO_SYMBOLIC"] = "false"
    env["PYTHONUNBUFFERED"] = "1"
    env[PROVIDER_ENV] = provider

    command = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--llm-child",
        "--ids", ",".join(nct_ids),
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
        return {"error": f"timed out after {timeout}s", "predicted": []}

    for line in completed.stdout.splitlines():
        if line.startswith(LLM_MARKER):
            try:
                payload = json.loads(line[len(LLM_MARKER):])
            except json.JSONDecodeError as error:
                return {
                    "error": f"unreadable child result: {error}",
                    "predicted": [],
                    "ids": list(nct_ids),
                }
            payload.setdefault("predicted", [])
            payload["ids"] = list(nct_ids)
            payload["wall_time"] = round(time.time() - started, 2)
            return payload

    tail = (completed.stderr or completed.stdout or "").strip().splitlines()[-8:]
    return {
        "error": f"child exited {completed.returncode}",
        "predicted": [],
        "ids": list(nct_ids),
        "tail": tail,
    }


def _select_provider(provider: str) -> None:
    """Force one provider in the router chain, inside this child only.

    agents/router.py is not edited. The router builds its provider chain in
    the module-level generator `_cloud_attempts`; replacing that attribute at
    run time keeps the deployed behaviour untouched while letting the
    evaluation pick a single provider.
    """
    if provider == "auto":
        return

    import agents.router as router
    from config.settings import settings

    if provider == "groq":
        if not settings.groq_api_key:
            raise SystemExit(
                "--provider groq needs GROQ_API_KEY in .env; it is not set."
            )

        def groq_only(llm):
            yield "groq", router._keep_tools(llm, router._build_groq())

        router._cloud_attempts = groq_only
        return

    def gemini_only(llm):
        pool = settings.gemini_key_pool
        for index, key in enumerate(pool):
            yield (
                f"gemini_key_{index + 1}",
                router._keep_tools(llm, router._build_gemini(key)),
            )

    router._cloud_attempts = gemini_only


def _model_label(provider_used: str) -> str:
    """Name the model that actually served the calls."""
    from config.settings import settings

    if provider_used == "groq":
        return settings.groq_model
    if provider_used.startswith("gemini"):
        return settings.gemini_chat_model
    if provider_used == "ollama":
        return settings.ollama_model
    return provider_used or "unknown"


async def _llm_child_main(nct_ids: list[str]) -> None:
    from agents.missing_results_agent import missing_results_node
    from agents.router import (
        begin_routing_run,
        end_routing_run,
        get_routing_metrics,
    )

    provider = os.environ.get(PROVIDER_ENV, "auto")
    _select_provider(provider)

    state = {
        "task": "Find completed clinical trials with missing results",
        "nct_ids": nct_ids,
        "max_studies": len(nct_ids),
        "messages": [],
        "signals": [],
        "agents_activated": [],
        "final_brief": "",
        "run_complete": False,
        "run_id": "gold-eval-llm",
        "error_log": [],
    }
    token = begin_routing_run()
    started = time.time()
    try:
        result = await missing_results_node(state)
    except Exception as error:  # noqa: BLE001 - report, do not crash the child
        duration = round(time.time() - started, 2)
        metrics = get_routing_metrics(duration)
        end_routing_run(token)
        payload = {
            "predicted": [],
            "error_log": [f"{type(error).__name__}: {error}"],
            "error": f"{type(error).__name__}: {error}",
            "duration_sec": duration,
            "provider_used": metrics.get("provider_used", "none"),
            "model": _model_label(metrics.get("provider_used", "")),
            "requested_provider": provider,
            "cloud_calls": metrics.get("cloud_calls", 0),
            "input_tokens": metrics.get("input_tokens", 0),
            "output_tokens": metrics.get("output_tokens", 0),
            "estimated_usd": metrics.get("estimated_usd", 0.0),
        }
        print(LLM_MARKER + json.dumps(payload))
        return
    duration = round(time.time() - started, 2)
    metrics = get_routing_metrics(duration)
    end_routing_run(token)

    provider_used = metrics.get("provider_used", "none")
    payload = {
        "predicted": sorted({
            signal.get("nct_id", "")
            for signal in result.get("signals", [])
            if signal.get("nct_id")
        }),
        "error_log": result.get("error_log", []),
        "duration_sec": duration,
        "provider_used": provider_used,
        "model": _model_label(provider_used),
        "requested_provider": provider,
        "cloud_calls": metrics.get("cloud_calls", 0),
        "input_tokens": metrics.get("input_tokens", 0),
        "output_tokens": metrics.get("output_tokens", 0),
        "estimated_usd": metrics.get("estimated_usd", 0.0),
    }
    print(LLM_MARKER + json.dumps(payload))


def merge_llm_results(results: list[dict]) -> dict:
    """Combine several child runs into one LLM-arm record."""
    predicted = sorted(
        {nct_id for result in results for nct_id in result.get("predicted", [])}
    )
    errors = [result["error"] for result in results if result.get("error")]
    error_log = [
        item for result in results for item in (result.get("error_log") or [])
    ]
    providers: list[str] = []
    for result in results:
        used = result.get("provider_used") or "none"
        if used != "none" and used not in providers:
            providers.append(used)
    merged = {
        "predicted": predicted,
        "error_log": error_log,
        "provider_used": ", ".join(providers) or "none",
        "model": next(
            (result["model"] for result in results if result.get("model")),
            "Gemini",
        ),
        "requested_provider": next(
            (result.get("requested_provider") for result in results), "auto"
        ),
        "cloud_calls": sum(result.get("cloud_calls", 0) for result in results),
        "input_tokens": sum(result.get("input_tokens", 0) for result in results),
        "output_tokens": sum(result.get("output_tokens", 0) for result in results),
        "estimated_usd": sum(
            result.get("estimated_usd", 0.0) or 0.0 for result in results
        ),
        "duration_sec": sum(
            result.get("duration_sec", 0.0) or 0.0 for result in results
        ),
        "wall_time": round(
            sum(result.get("wall_time", 0.0) or 0.0 for result in results), 2
        ),
        "runs": len(results),
        "batch_sizes": [
            len(result.get("ids", [])) for result in results
        ],
    }
    if errors:
        merged["error"] = "; ".join(errors)
    return merged


def _row(label: str, evaluated: int, counts: dict, extra: dict, note: str) -> str:
    metrics = scores(counts)
    return (
        f"| {label} | {evaluated} | {counts['tp']} | {counts['fp']} | "
        f"{counts['fn']} | {counts['tn']} | {metrics['precision']:.2f} | "
        f"{metrics['recall']:.2f} | {metrics['f1']:.2f} | "
        f"{extra.get('usd', 0) or 0:.6f} | {note} |"
    )


def write_report(
    all_rows: list[dict],
    subset: list[dict],
    symbolic_all: dict,
    symbolic_subset: dict,
    llm: dict,
    symbolic_predicted: set[str],
) -> None:
    llm_set = set(llm.get("predicted", []))
    llm_counts = confusion(subset, llm_set)
    llm_scores = scores(llm_counts)
    llm_failed = bool(
        llm.get("error") or llm.get("error_log") or llm.get("cloud_failure")
    )
    llm_label = llm.get("model") or "Gemini"
    llm_provider = llm.get("provider_used") or "none"

    lines = [
        "# Gold-Set Evaluation: Missing Results Detection",
        "",
        "Labels come from `eval/gold_labels.csv`, built by `eval/gold_set.py` "
        "from the raw ClinicalTrials.gov fields in Supabase. "
        "A positive label means: status COMPLETED, no posted results, and "
        "more than 365 days since the primary completion date.",
        "",
        f"- Full gold set: {len(all_rows)} studies, "
        f"{sum(row['expected_overdue_violation'] for row in all_rows)} positives.",
        f"- LLM subset: {len(subset)} studies, "
        f"{sum(row['expected_overdue_violation'] for row in subset)} positives.",
        "- `neuro_symbolic` uses the same `missing_results_rule` as "
        "`symbolic_only`; its predictions are identical by construction, "
        "not a second measurement.",
        "",
        "## Metrics",
        "",
        "| Detector | Evaluated | TP | FP | FN | TN | Precision | Recall | "
        "F1 | Est. USD | Note |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
        _row("symbolic_only", len(all_rows), symbolic_all, {}, "all 50 studies"),
        _row(
            "symbolic_only", len(subset), symbolic_subset, {},
            "same 12 studies as the LLM",
        ),
        _row(
            "neuro_symbolic", len(all_rows), symbolic_all, {},
            "identical to symbolic_only by construction",
        ),
        (
            f"| llm ({llm_label}) | {len(subset)} | — | — | — | — | — | — | — | "
            f"— | not measured: {llm.get('error') or '; '.join(llm.get('error_log') or []) or 'unknown'} |"
            if llm_failed
            else _row(
                f"llm ({llm_label})", len(subset), llm_counts,
                {"usd": llm.get("estimated_usd", 0)},
                f"{llm.get('cloud_calls', 0)} cloud calls, "
                f"{llm.get('duration_sec', 0)} s",
            )
        ),
        "",
        "## LLM run details",
        "",
        f"- Subset NCT IDs: {', '.join(row['nct_id'] for row in subset)}",
        f"- Predicted positives: "
        f"{', '.join(sorted(llm_set)) if llm_set else 'none'}",
    ]
    lines.insert(
        8,
        f"- Provider requested: {llm.get('requested_provider', 'auto')}; "
        f"provider that served calls: {llm_provider} ({llm_label}).",
    )
    lines.insert(9, "")
    if llm.get("runs"):
        lines.append(
            f"- Child runs: {llm.get('runs')} "
            f"(studies per run: {llm.get('batch_sizes')})"
        )
    if (llm.get("runs") or 0) > 1:
        lines.append(
            "- Protocol note: the agent stops after 10 tool iterations, so a "
            "single run over all 12 studies returns no finished answer. The "
            "12 studies were split into small runs with `--batch-size`, and "
            "the predictions are merged before scoring."
        )
    if llm_failed:
        lines += [
            "- **The LLM arm did not produce a usable measurement.** "
            f"Reason: {llm.get('error') or '; '.join(llm.get('error_log') or [])}.",
            "- A zero-prediction quota or provider failure is not a result.",
            "- To finish this arm, re-run `python eval/gold_eval.py` after the "
            "quota resets, with a paid key, or with `--provider groq` when "
            "GROQ_API_KEY is set.",
        ]
    else:
        lines += [
            f"- Tokens: {llm.get('input_tokens', 0)} input / "
            f"{llm.get('output_tokens', 0)} output",
            f"- Estimated cost: ${llm.get('estimated_usd', 0) or 0:.6f}",
            f"- Wall time: {llm.get('wall_time', 0)} s",
        ]
    if llm.get("error"):
        lines.append(f"- Note: {llm.get('error', 'unknown')}")
    if llm.get("tail"):
        lines += ["", "```", *llm["tail"], "```"]

    missed = [
        row for row in all_rows
        if row["expected_overdue_violation"] == 1
        and row["nct_id"] not in symbolic_predicted
    ]
    if missed:
        lines += [
            "",
            "## False negatives of the symbolic rule (full gold set)",
            "",
            "| NCT ID | Status | Completion | Days since completion | Why missed |",
            "|---|---|---|---|---|",
        ]
        for row in missed:
            lines.append(
                f"| {row['nct_id']} | {row['status']} | "
                f"{row['completion_date']} | {row['days_since_completion']} | "
                "`missing_results_rule` only emits a signal when the trial is "
                "at least 365 days past the deadline; here the deadline passed "
                "only a few days ago. The label follows FDAAA 801 (any time "
                "past 365 days since completion). |"
            )
        lines.append(
            "This is a confidence-floor gap in the rule, not a parsing error. "
            "It is left unchanged so the benchmark numbers stay comparable."
        )

    lines += [
        "",
        "## Confusion matrices",
        "",
        "| Detector | TP | FP | FN | TN |",
        "|---|---|---|---|---|",
        f"| symbolic_only (50) | {symbolic_all['tp']} | {symbolic_all['fp']} | "
        f"{symbolic_all['fn']} | {symbolic_all['tn']} |",
        f"| symbolic_only (12) | {symbolic_subset['tp']} | {symbolic_subset['fp']} | "
        f"{symbolic_subset['fn']} | {symbolic_subset['tn']} |",
        (
            "| llm (12) | — | — | — | — | (not measured)"
            if llm_failed
            else f"| llm (12) | {llm_counts['tp']} | {llm_counts['fp']} | "
                 f"{llm_counts['fn']} | {llm_counts['tn']} |"
        ),
    ]
    lines += [
        "",
        f"- LLM arm model: {llm_label} via provider `{llm_provider}`.",
        "",
        "## Reading the numbers",
        "",
        "- The gold labels are computed from the same fields the symbolic "
        "rule reads, so symbolic_only should score near-perfect. That shows "
        "the rule matches its specification; it does not show that the "
        "underlying registry data is complete.",
        "- The LLM arm runs with tools and memory, so a difference can come "
        "from the model, from its tool use, or from the small 12-study "
        "subset. Treat it as a diagnostic, not a ranking.",
        (
            "- LLM F1: not measured (quota). "
            f"Symbolic F1 on the same subset: {scores(symbolic_subset)['f1']:.2f}."
            if llm_failed
            else f"- LLM F1 on the subset: {llm_scores['f1']:.2f}. "
                 f"Symbolic F1 on the subset: {scores(symbolic_subset)['f1']:.2f}."
        ),
        "",
    ]
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--llm-child", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--ids", default="", help=argparse.SUPPRESS)
    parser.add_argument("--subset", type=int, default=12,
                        help="Studies sent to the LLM arm (default 12).")
    parser.add_argument("--llm-timeout", type=int, default=420,
                        help="Seconds allowed for the LLM run (default 420).")
    parser.add_argument("--skip-llm", action="store_true",
                        help="Score the symbolic rule only.")
    parser.add_argument("--provider", choices=PROVIDER_CHOICES, default="auto",
                        help=("Model provider for the LLM arm: auto (router "
                              "chain), gemini, or groq (default auto)."))
    parser.add_argument("--batch-size", type=int, default=0,
                        help=("Studies per LLM child run. 0 sends the whole "
                              "subset in one run (default 0). The agent caps "
                              "itself at 10 tool iterations, so a small batch "
                              "size lets it finish a large subset."))
    args = parser.parse_args()

    if args.llm_child:
        ids = [item for item in args.ids.split(",") if item.strip()]
        asyncio.run(_llm_child_main(ids))
        return

    rows = read_labels()
    subset = pick_subset(rows, args.subset)

    print(f"Gold set: {len(rows)} studies")
    predicted = symbolic_predictions(rows)
    symbolic_all = confusion(rows, predicted)
    print("symbolic_only (50):", symbolic_all, scores(symbolic_all))

    subset_ids = {row["nct_id"] for row in subset}
    subset_symbolic = {
        nct_id for nct_id in predicted if nct_id in subset_ids
    }
    symbolic_subset = confusion(subset, subset_symbolic)
    print("symbolic_only (subset):", symbolic_subset, scores(symbolic_subset))

    if args.skip_llm:
        llm = {
            "predicted": [],
            "error": "LLM arm skipped with --skip-llm",
            "requested_provider": args.provider,
        }
    else:
        subset_ids = [row["nct_id"] for row in subset]
        size = args.batch_size if args.batch_size > 0 else len(subset_ids)
        batches = [
            subset_ids[start:start + size]
            for start in range(0, len(subset_ids), size)
        ]
        print(
            f"Running LLM arm on {len(subset_ids)} studies "
            f"in {len(batches)} run(s) of up to {size} "
            f"(provider={args.provider}) ..."
        )
        results = [
            llm_predictions(batch, args.llm_timeout, args.provider)
            for batch in batches
        ]
        llm = merge_llm_results(results)
        llm.setdefault("requested_provider", args.provider)
        print(
            f"llm: provider={llm.get('provider_used', 'none')} "
            f"model={llm.get('model', 'unknown')} "
            f"predicted={llm.get('predicted')} "
            f"cloud={llm.get('cloud_calls', 0)} "
            f"usd={llm.get('estimated_usd', 0) or 0:.6f} "
            f"error={llm.get('error', '')}"
        )

    write_report(rows, subset, symbolic_all, symbolic_subset, llm, predicted)
    print(f"Wrote {OUT_MD}")


if __name__ == "__main__":
    main()
