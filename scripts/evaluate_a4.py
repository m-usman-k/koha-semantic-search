"""Assignment 4 evaluation script: compares V0 (Traditional), V1 (A3), and V2 (A4)."""

import csv
import json
from pathlib import Path
import sqlite3
import statistics
import time

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from koha_ai.catalog import Catalog
from koha_ai.config import Settings
from koha_ai.orchestrator import SearchOrchestrator
from koha_ai.semantic.adapter import SemanticSearchAdapter
from koha_ai.semantic.providers import LocalOnnxProvider

BASE_DIR = Path(__file__).resolve().parent.parent


def compute_metrics(top5: list[int], relevant: list[int], is_off_topic: bool, status: str) -> tuple[str, float, float]:
    """Compute Pass/Fail, Precision@5, and MRR@5 under the pre-registered A4 pass rule."""
    if is_off_topic:
        if status == "keyword_only":
            passed = len(top5) == 0
        else:
            passed = status in ("low_confidence", "fallback")
        return ("PASS" if passed else "FAIL", 0.0, 0.0)

    rel_set = set(relevant)
    hits_in_top5 = [1 if bib in rel_set else 0 for bib in top5[:5]]
    passed = any(hits_in_top5)
    p_at_5 = sum(hits_in_top5) / 5.0
    mrr = 0.0
    for rank, hit in enumerate(hits_in_top5, start=1):
        if hit:
            mrr = 1.0 / rank
            break
    return ("PASS" if passed else "FAIL", round(p_at_5, 4), round(mrr, 4))


def run_evaluation() -> dict:
    s = Settings.from_env()
    test_set_path = BASE_DIR / "data" / "test_set_a4.json"
    cases = json.loads(test_set_path.read_text(encoding="utf-8"))

    def conn_factory() -> sqlite3.Connection:
        con = sqlite3.connect(str(s.db_path), timeout=10.0)
        con.row_factory = sqlite3.Row
        return con

    catalog = Catalog(conn_factory)
    provider = LocalOnnxProvider(s.model_dir)
    adapter = SemanticSearchAdapter(conn_factory, provider, timeout_s=s.timeout_s)

    # Warm up ONNX session & vector index cache once before timing
    adapter.search("library information retrieval", 10)

    rows: list[dict] = []

    # V0: Traditional Keyword OR (1 deterministic run)
    s_v0 = Settings(db_path=s.db_path, semantic_enabled=False, merge_mode="v1")
    orch_v0 = SearchOrchestrator(s_v0, catalog, None, None)
    for tc in cases:
        t0 = time.perf_counter()
        out = orch_v0.search(tc["query"], raw_limit=5, mode="keyword")
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        top5 = out.ranked_ids[:5]
        pf, p5, mrr5 = compute_metrics(top5, tc["relevant_ids"], tc["is_off_topic"], out.status)
        rows.append({
            "test_case_id": tc["id"],
            "category": tc["category"],
            "subtype": tc["subtype"],
            "query": tc["query"],
            "version": "V0",
            "run_number": 1,
            "top5_ids": ";".join(str(x) for x in top5),
            "relevant_ids": ";".join(str(x) for x in tc["relevant_ids"]),
            "pass_fail": pf,
            "precision_at_5": p5,
            "mrr_at_5": mrr5,
            "confidence": "",
            "fallback_used": "NA",
            "response_time_ms": elapsed_ms,
        })

    # V1 (A3) and V2 (A4): 3 runs each with identical settings
    for version, merge_mode in [("V1", "v1"), ("V2", "v2")]:
        cfg = Settings(
            db_path=s.db_path,
            model_dir=s.model_dir,
            timeout_s=s.timeout_s,
            semantic_weight=0.50,
            confidence_threshold=0.39,
            semantic_enabled=True,
            merge_mode=merge_mode,
            lead_ratio_threshold=1.35,
        )
        orch = SearchOrchestrator(cfg, catalog, adapter, None)
        for run_num in (1, 2, 3):
            for tc in cases:
                t0 = time.perf_counter()
                out = orch.search(tc["query"], raw_limit=5, mode="hybrid")
                elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
                top5 = out.ranked_ids[:5]
                pf, p5, mrr5 = compute_metrics(top5, tc["relevant_ids"], tc["is_off_topic"], out.status)
                fb = "Yes" if out.status in ("fallback", "low_confidence") else "No"
                rows.append({
                    "test_case_id": tc["id"],
                    "category": tc["category"],
                    "subtype": tc["subtype"],
                    "query": tc["query"],
                    "version": version,
                    "run_number": run_num,
                    "top5_ids": ";".join(str(x) for x in top5),
                    "relevant_ids": ";".join(str(x) for x in tc["relevant_ids"]),
                    "pass_fail": pf,
                    "precision_at_5": p5,
                    "mrr_at_5": mrr5,
                    "confidence": round(out.confidence, 4) if out.confidence is not None else "",
                    "fallback_used": fb,
                    "response_time_ms": elapsed_ms,
                })

    csv_path = BASE_DIR / "results" / "results_a4.csv"
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "test_case_id", "category", "subtype", "query", "version", "run_number",
        "top5_ids", "relevant_ids", "pass_fail", "precision_at_5", "mrr_at_5",
        "confidence", "fallback_used", "response_time_ms",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    summary = summarize(rows, cases)
    summary_path = BASE_DIR / "results" / "summary_a4.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    generate_charts(summary)
    return summary


def summarize(rows: list[dict], cases: list[dict]) -> dict:
    """Compute exact summary statistics from the measured CSV rows."""
    by_ver_run: dict[tuple[str, int], list[dict]] = {}
    for r in rows:
        by_ver_run.setdefault((r["version"], int(r["run_number"])), []).append(r)

    summary: dict = {"versions": {}, "comparisons": {}, "case_lists": {}}
    n_total = len(cases)
    n_ontopic = sum(1 for c in cases if not c["is_off_topic"])

    for ver in ("V0", "V1", "V2"):
        runs = [1] if ver == "V0" else [1, 2, 3]
        run_passes = {}
        for rn in runs:
            rset = by_ver_run[(ver, rn)]
            p_cnt = sum(1 for r in rset if r["pass_fail"] == "PASS")
            run_passes[str(rn)] = {"passed": p_cnt, "total": n_total, "pct": round(100.0 * p_cnt / n_total, 2)}

        r1 = by_ver_run[(ver, 1)]
        cat_stats = {}
        for cat in ("common", "rare", "difficult"):
            sub = [r for r in r1 if r["category"] == cat]
            pc = sum(1 for r in sub if r["pass_fail"] == "PASS")
            cat_stats[cat] = {"passed": pc, "total": len(sub), "pct": round(100.0 * pc / len(sub), 2)}

        ontopic_r1 = [r for r in r1 if r["subtype"] != "off_topic"]
        mean_p5 = round(sum(float(r["precision_at_5"]) for r in ontopic_r1) / n_ontopic, 4)
        mean_mrr5 = round(sum(float(r["mrr_at_5"]) for r in ontopic_r1) / n_ontopic, 4)
        latencies = [float(r["response_time_ms"]) for r in r1]
        fb_count = sum(1 for r in r1 if r["fallback_used"] == "Yes")

        consistent = n_total
        if ver in ("V1", "V2"):
            consistent = 0
            for tc in cases:
                tid = tc["id"]
                outcomes = [
                    next(r["pass_fail"] for r in by_ver_run[(ver, rn)] if r["test_case_id"] == tid)
                    for rn in (1, 2, 3)
                ]
                if len(set(outcomes)) == 1:
                    consistent += 1

        summary["versions"][ver] = {
            "runs": run_passes,
            "by_category_run1": cat_stats,
            "precision_at_5_ontopic": mean_p5,
            "mrr_at_5_ontopic": mean_mrr5,
            "consistency_3_runs": f"{consistent}/{n_total} ({round(100.0 * consistent / n_total, 1)}%)",
            "fallback_count_run1": fb_count,
            "median_ms_run1": round(statistics.median(latencies), 2),
            "max_ms_run1": round(max(latencies), 2),
        }

    # 2x2 comparisons (Run 1)
    r1_map = {
        ver: {r["test_case_id"]: r for r in by_ver_run[(ver, 1)]}
        for ver in ("V0", "V1", "V2")
    }
    for base in ("V0", "V1"):
        pp = pf = fp = ff = 0
        for tc in cases:
            tid = tc["id"]
            v2_ok = r1_map["V2"][tid]["pass_fail"] == "PASS"
            b_ok = r1_map[base][tid]["pass_fail"] == "PASS"
            if v2_ok and b_ok:
                pp += 1
            elif v2_ok and not b_ok:
                pf += 1
            elif not v2_ok and b_ok:
                fp += 1
            else:
                ff += 1
        summary["comparisons"][f"V2_vs_{base}"] = {
            "V2_pass_base_pass": pp,
            "V2_pass_base_fail": pf,
            "V2_fail_base_pass": fp,
            "V2_fail_base_fail": ff,
        }

    # Case lists for Q3(c)
    v2_wins_v0, v0_wins_v2, both_fail = [], [], []
    for tc in cases:
        tid = tc["id"]
        v0_ok = r1_map["V0"][tid]["pass_fail"] == "PASS"
        v2_ok = r1_map["V2"][tid]["pass_fail"] == "PASS"
        entry = {
            "id": tid,
            "category": tc["category"],
            "subtype": tc["subtype"],
            "query": tc["query"],
            "V0": r1_map["V0"][tid]["pass_fail"],
            "V1": r1_map["V1"][tid]["pass_fail"],
            "V2": r1_map["V2"][tid]["pass_fail"],
            "V0_top5": r1_map["V0"][tid]["top5_ids"],
            "V1_top5": r1_map["V1"][tid]["top5_ids"],
            "V2_top5": r1_map["V2"][tid]["top5_ids"],
            "relevant": r1_map["V2"][tid]["relevant_ids"],
            "V2_conf": r1_map["V2"][tid]["confidence"],
        }
        if v2_ok and not v0_ok:
            v2_wins_v0.append(entry)
        elif v0_ok and not v2_ok:
            v0_wins_v2.append(entry)
        elif not v0_ok and not v2_ok:
            both_fail.append(entry)

    summary["case_lists"] = {
        "V2_passed_V0_failed": v2_wins_v0,
        "V0_passed_V2_failed": v0_wins_v2,
        "both_failed": both_fail,
    }
    return summary


def generate_charts(summary: dict) -> None:
    """Create 4 high-DPI PNG charts from measured evaluation results."""
    charts_dir = BASE_DIR / "results" / "charts"
    charts_dir.mkdir(parents=True, exist_ok=True)
    plt.rcParams["font.family"] = "DejaVu Sans"

    # 1. Pass rate comparison (Overall + Categories)
    labels = ["All (36)", "Common (18)", "Rare (12)", "Difficult (6)"]
    v0_vals = [
        summary["versions"]["V0"]["runs"]["1"]["pct"],
        summary["versions"]["V0"]["by_category_run1"]["common"]["pct"],
        summary["versions"]["V0"]["by_category_run1"]["rare"]["pct"],
        summary["versions"]["V0"]["by_category_run1"]["difficult"]["pct"],
    ]
    v1_vals = [
        summary["versions"]["V1"]["runs"]["1"]["pct"],
        summary["versions"]["V1"]["by_category_run1"]["common"]["pct"],
        summary["versions"]["V1"]["by_category_run1"]["rare"]["pct"],
        summary["versions"]["V1"]["by_category_run1"]["difficult"]["pct"],
    ]
    v2_vals = [
        summary["versions"]["V2"]["runs"]["1"]["pct"],
        summary["versions"]["V2"]["by_category_run1"]["common"]["pct"],
        summary["versions"]["V2"]["by_category_run1"]["rare"]["pct"],
        summary["versions"]["V2"]["by_category_run1"]["difficult"]["pct"],
    ]
    x = np.arange(len(labels))
    w = 0.25
    fig, ax = plt.subplots(figsize=(8.2, 4.4))
    b0 = ax.bar(x - w, v0_vals, w, label="V0 Traditional (BM25 OR)", color="#64748b")
    b1 = ax.bar(x, v1_vals, w, label="V1 AI (A3 Linear Merge)", color="#d97706")
    b2 = ax.bar(x + w, v2_vals, w, label="V2 AI (A4 Title/Lead Guarded)", color="#0f766e")
    ax.set_ylabel("Pass Rate (Hit@5 %)")
    ax.set_title("Pass Rate Across Unseen 36-Case Test Set (Run 1)")
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylim(0, 128)
    ax.legend(loc="upper center", ncol=3, fontsize=8.5, frameon=True)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    for bars in (b0, b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax.annotate(f"{h:.1f}%", xy=(bar.get_x() + bar.get_width() / 2, h),
                        xytext=(0, 3), textcoords="offset points", ha="center", fontsize=8)
    fig.tight_layout()
    fig.savefig(charts_dir / "pass_rate_comparison.png", dpi=300)
    plt.close(fig)

    # 2. Precision@5 and MRR@5
    fig, ax = plt.subplots(figsize=(6.8, 4.0))
    vers = ["V0 Traditional", "V1 AI (A3)", "V2 AI (A4)"]
    p5_vals = [summary["versions"][v]["precision_at_5_ontopic"] for v in ("V0", "V1", "V2")]
    mrr_vals = [summary["versions"][v]["mrr_at_5_ontopic"] for v in ("V0", "V1", "V2")]
    x2 = np.arange(len(vers))
    b_p = ax.bar(x2 - 0.18, p5_vals, 0.36, label="Precision@5", color="#2563eb")
    b_m = ax.bar(x2 + 0.18, mrr_vals, 0.36, label="MRR@5", color="#0f766e")
    ax.set_ylabel("Score (0.0 - 1.0)")
    ax.set_title("Ranking Quality on 35 On-Topic Unseen Queries")
    ax.set_xticks(x2)
    ax.set_xticklabels(vers)
    ax.set_ylim(0, 1.05)
    ax.legend(frameon=True)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    for bars in (b_p, b_m):
        for bar in bars:
            h = bar.get_height()
            ax.annotate(f"{h:.3f}", xy=(bar.get_x() + bar.get_width() / 2, h),
                        xytext=(0, 3), textcoords="offset points", ha="center", fontsize=8.5)
    fig.tight_layout()
    fig.savefig(charts_dir / "precision_mrr_comparison.png", dpi=300)
    plt.close(fig)

    # 3. Latency comparison
    fig, ax = plt.subplots(figsize=(6.8, 4.0))
    med_vals = [summary["versions"][v]["median_ms_run1"] for v in ("V0", "V1", "V2")]
    max_vals = [summary["versions"][v]["max_ms_run1"] for v in ("V0", "V1", "V2")]
    b_med = ax.bar(x2 - 0.18, med_vals, 0.36, label="Median Latency (ms)", color="#0284c7")
    b_max = ax.bar(x2 + 0.18, max_vals, 0.36, label="Slowest / Max Latency (ms)", color="#e11d48")
    ax.axhline(1500, color="#16a34a", linestyle="--", linewidth=1.3, label="NFR-01 Target (1,500 ms)")
    ax.set_ylabel("Response Time (ms)")
    ax.set_title("Response Time Comparison (Median vs Slowest)")
    ax.set_xticks(x2)
    ax.set_xticklabels(vers)
    ax.set_ylim(0, max(max(max_vals) * 1.25, 200))
    ax.legend(frameon=True)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    for bars in (b_med, b_max):
        for bar in bars:
            h = bar.get_height()
            ax.annotate(f"{h:.1f} ms", xy=(bar.get_x() + bar.get_width() / 2, h),
                        xytext=(0, 3), textcoords="offset points", ha="center", fontsize=8)
    fig.tight_layout()
    fig.savefig(charts_dir / "latency_comparison.png", dpi=300)
    plt.close(fig)

    # 4. 2x2 Case Comparison Matrices
    fig, axes = plt.subplots(1, 2, figsize=(8.2, 3.6))
    for ax, (key, title, col_labels) in zip(
        axes,
        [
            ("V2_vs_V0", "V2 vs V0 (Traditional)", ["V0 Passed", "V0 Failed"]),
            ("V2_vs_V1", "V2 vs V1 (A3 AI)", ["V1 Passed", "V1 Failed"]),
        ],
    ):
        d = summary["comparisons"][key]
        mat = np.array([
            [d["V2_pass_base_pass"], d["V2_pass_base_fail"]],
            [d["V2_fail_base_pass"], d["V2_fail_base_fail"]],
        ])
        ax.imshow(mat, cmap="Blues", vmin=0, vmax=36)
        ax.set_xticks([0, 1])
        ax.set_yticks([0, 1])
        ax.set_xticklabels(col_labels)
        ax.set_yticklabels(["V2 Passed", "V2 Failed"])
        ax.set_title(title)
        for i in range(2):
            for j in range(2):
                val = int(mat[i, j])
                ax.text(j, i, f"{val} cases", ha="center", va="center",
                        color="white" if val > 18 else "black", fontweight="bold", fontsize=11)
    fig.tight_layout()
    fig.savefig(charts_dir / "case_comparison_matrix.png", dpi=300)
    plt.close(fig)


if __name__ == "__main__":
    res = run_evaluation()
    print(json.dumps(res, indent=2))
