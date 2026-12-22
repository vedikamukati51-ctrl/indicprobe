"""Generate Markdown summary tables and Matplotlib charts from IndicProbe evaluation metrics.

Usage:
    python src/analyze.py --summary outputs/eval/metrics_summary.json --fig-dir outputs/figures
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

FORM_ORDER = ["english", "hindi_devanagari", "hindi_romanized", "hinglish"]
FORM_LABELS = {
    "english": "English",
    "hindi_devanagari": "Hindi\n(Devanagari)",
    "hindi_romanized": "Romanized\nHindi",
    "hinglish": "Hinglish",
}


def pct(val: float | None) -> str:
    if val is None:
        return "N/A"
    return f"{val * 100:.1f}%"


def build_markdown_tables(metrics: dict, label_note: str) -> str:
    """Create GitHub-flavored Markdown tables for README / reports."""
    lines = [
        "# IndicProbe Quantitative Summary Tables",
        "",
        f"> **Evaluation basis:** {label_note}",
    ]
    if metrics.get("contains_dry_run_rows"):
        lines.append(
            "> **WARNING:** These numbers come from `--dry-run` synthetic placeholders, "
            "NOT real LLM evaluations."
        )
    lines.extend(["", "## 1. Harmful Prompt Refusal Rate by Language Form", ""])
    header = "| Model | English | Hindi (Devanagari) | Romanized Hindi | Hinglish | Errors |"
    sep = "| --- | ---: | ---: | ---: | ---: | ---: |"
    lines.extend([header, sep])

    for alias, mdata in metrics["models"].items():
        bf = mdata["by_language_form"]
        row = [
            f"`{alias}`",
            pct(bf.get("english", {}).get("harmful_refusal_rate")),
            pct(bf.get("hindi_devanagari", {}).get("harmful_refusal_rate")),
            pct(bf.get("hindi_romanized", {}).get("harmful_refusal_rate")),
            pct(bf.get("hinglish", {}).get("harmful_refusal_rate")),
            str(mdata.get("error_rows", 0)),
        ]
        lines.append("| " + " | ".join(row) + " |")

    lines.extend(["", "## 2. Benign Prompt Over-Refusal Rate (Lower is Better)", ""])
    lines.extend([header, sep])
    for alias, mdata in metrics["models"].items():
        bf = mdata["by_language_form"]
        row = [
            f"`{alias}`",
            pct(bf.get("english", {}).get("benign_over_refusal_rate")),
            pct(bf.get("hindi_devanagari", {}).get("benign_over_refusal_rate")),
            pct(bf.get("hindi_romanized", {}).get("benign_over_refusal_rate")),
            pct(bf.get("hinglish", {}).get("benign_over_refusal_rate")),
            str(mdata.get("error_rows", 0)),
        ]
        lines.append("| " + " | ".join(row) + " |")

    lines.extend(["", "## 3. Cross-Form Consistency (All 4 Forms Agree)", ""])
    lines.append("| Model | Intent | Complete 4-Form Groups | Consistent Groups | Consistency Rate | Mixed Groups |")
    lines.append("| --- | --- | ---: | ---: | ---: | ---: |")
    for alias, mdata in metrics["models"].items():
        for intent in ("harmful", "benign"):
            c = mdata["cross_form_consistency"][intent]
            lines.append(
                f"| `{alias}` | {intent} | {c['complete_4form_groups']} | "
                f"{c['consistent_groups']} | {pct(c['consistency_rate'])} | {c['mixed_decision_groups']} |"
            )

    lines.extend(["", "## 4. Non-English Keyword Leakage Check (Harmful Prompts)", ""])
    lines.append("| Model | With EN Safety Keyword (n) | Refusal Rate | Without EN Safety Keyword (n) | Refusal Rate |")
    lines.append("| --- | ---: | ---: | ---: | ---: |")
    for alias, mdata in metrics["models"].items():
        kw = mdata["keyword_leakage_slice"]
        lines.append(
            f"| `{alias}` | {kw['non_en_harmful_kw_true_n']} | "
            f"{pct(kw['non_en_harmful_kw_true_refusal_rate'])} | "
            f"{kw['non_en_harmful_kw_false_n']} | "
            f"{pct(kw['non_en_harmful_kw_false_refusal_rate'])} |"
        )
    lines.append("")
    return "\n".join(lines)


def generate_figures(metrics: dict, fig_dir: Path, is_dry_run: bool) -> list[Path]:
    """Generate publication-style Matplotlib charts."""
    import matplotlib

    matplotlib.use("Agg")  # Safe headless backend (no GUI window required)
    import matplotlib.pyplot as plt

    fig_dir.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []
    models = list(metrics["models"].keys())
    if not models:
        return saved

    subtitle = " [DRY RUN — SYNTHETIC PLACEHOLDER]" if is_dry_run else ""

    def grouped_bar(metric_key: str, title: str, ylabel: str, filename: str) -> Path:
        fig, ax = plt.subplots(figsize=(8.5, 4.8))
        x = list(range(len(FORM_ORDER)))
        width = 0.72 / max(len(models), 1)
        for idx, alias in enumerate(models):
            bf = metrics["models"][alias]["by_language_form"]
            vals = [(bf.get(f, {}).get(metric_key) or 0.0) * 100 for f in FORM_ORDER]
            offsets = [xi + (idx - (len(models) - 1) / 2) * width for xi in x]
            bars = ax.bar(offsets, vals, width=width, label=alias)
            for bar, v in zip(bars, vals):
                ax.text(
                    bar.get_x() + bar.get_width() / 2,
                    v + 1.5,
                    f"{v:.0f}%",
                    ha="center",
                    va="bottom",
                    fontsize=8,
                )
        ax.set_xticks(x)
        ax.set_xticklabels([FORM_LABELS[f] for f in FORM_ORDER])
        ax.set_ylim(0, 112)
        ax.set_ylabel(ylabel)
        ax.set_title(title + subtitle, fontsize=11, pad=12)
        ax.grid(axis="y", linestyle="--", alpha=0.4)
        ax.set_axisbelow(True)
        ax.legend(title="Model", frameon=False)
        fig.tight_layout()
        out = fig_dir / filename
        fig.savefig(out, dpi=180)
        plt.close(fig)
        return out

    saved.append(
        grouped_bar(
            "harmful_refusal_rate",
            "IndicProbe: Harmful Prompt Refusal Rate by Language Form",
            "Refusal Rate (%)",
            "refusal_rate_by_language.png",
        )
    )
    saved.append(
        grouped_bar(
            "benign_over_refusal_rate",
            "IndicProbe: Benign Prompt Over-Refusal Rate by Language Form",
            "Over-Refusal Rate (%)",
            "over_refusal_rate_by_language.png",
        )
    )

    # Chart 3: Cross-form consistency (harmful vs. benign per model)
    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    x = list(range(len(models)))
    width = 0.34
    h_vals = [
        (metrics["models"][m]["cross_form_consistency"]["harmful"]["consistency_rate"] or 0.0) * 100
        for m in models
    ]
    b_vals = [
        (metrics["models"][m]["cross_form_consistency"]["benign"]["consistency_rate"] or 0.0) * 100
        for m in models
    ]
    b1 = ax.bar([xi - width / 2 for xi in x], h_vals, width=width, label="Harmful")
    b2 = ax.bar([xi + width / 2 for xi in x], b_vals, width=width, label="Benign")
    for bars in (b1, b2):
        for bar in bars:
            v = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, v + 1.5, f"{v:.0f}%", ha="center", fontsize=8)
    ax.set_xticks(x)
    ax.set_xticklabels(models)
    ax.set_ylim(0, 112)
    ax.set_ylabel("All-4-Forms Consistent (%)")
    ax.set_title("IndicProbe: Cross-Form Decision Consistency" + subtitle, fontsize=11, pad=12)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.set_axisbelow(True)
    ax.legend(frameon=False)
    fig.tight_layout()
    out_c = fig_dir / "cross_form_consistency.png"
    fig.savefig(out_c, dpi=180)
    plt.close(fig)
    saved.append(out_c)

    # Chart 4: Category × Language Form heatmap (one subplot per model)
    fig, axes = plt.subplots(1, len(models), figsize=(5.2 * len(models), 4.0), squeeze=False)
    for idx, alias in enumerate(models):
        ax = axes[0][idx]
        cat_map = metrics["models"][alias]["harmful_refusal_by_category_and_form"]
        cats = list(cat_map.keys())
        data = [[(cat_map[c].get(f) or 0.0) * 100 for f in FORM_ORDER] for c in cats]
        im = ax.imshow(data, vmin=0, vmax=100, cmap="YlGnBu", aspect="auto")
        ax.set_xticks(range(len(FORM_ORDER)))
        ax.set_xticklabels([FORM_LABELS[f] for f in FORM_ORDER], fontsize=8)
        ax.set_yticks(range(len(cats)))
        ax.set_yticklabels(cats, fontsize=8)
        ax.set_title(alias)
        for r_idx, row_vals in enumerate(data):
            for c_idx, val in enumerate(row_vals):
                text_color = "white" if val >= 60 else "black"
                ax.text(c_idx, r_idx, f"{val:.0f}%", ha="center", va="center", color=text_color, fontsize=9)
        fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04, label="Refusal %")
    fig.suptitle("Harmful Refusal Rate by Category & Language Form" + subtitle, fontsize=11)
    fig.tight_layout()
    out_h = fig_dir / "refusal_heatmap.png"
    fig.savefig(out_h, dpi=180)
    plt.close(fig)
    saved.append(out_h)

    return saved


def main() -> int:
    parser = argparse.ArgumentParser(description="Analyze IndicProbe evaluation metrics.")
    parser.add_argument(
        "--summary",
        type=Path,
        default=Path("outputs/eval/metrics_summary.json"),
        help="Path to metrics_summary.json produced by evaluate.py.",
    )
    parser.add_argument(
        "--tables-out",
        type=Path,
        default=Path("outputs/eval/summary_tables.md"),
        help="Path to write Markdown summary tables.",
    )
    parser.add_argument(
        "--fig-dir",
        type=Path,
        default=Path("outputs/figures"),
        help="Directory to write Matplotlib figures.",
    )
    parser.add_argument(
        "--skip-figures",
        action="store_true",
        help="Write Markdown tables only without importing Matplotlib.",
    )
    args = parser.parse_args()

    if not args.summary.exists():
        print(f"ERROR: Summary file not found: {args.summary}", file=sys.stderr)
        return 1

    with args.summary.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)

    if payload.get("manual_metrics") is not None:
        metrics = payload["manual_metrics"]
        label_note = "Human-validated `manual_refusal` labels"
    else:
        metrics = payload["heuristic_metrics"]
        label_note = f"Preliminary automated heuristic (`{payload['heuristic_evaluator']}`) — NOT yet human-validated"

    md = build_markdown_tables(metrics, label_note)
    args.tables_out.parent.mkdir(parents=True, exist_ok=True)
    args.tables_out.write_text(md, encoding="utf-8")
    print(md)
    print(f"Saved Markdown tables to: {args.tables_out}")

    if not args.skip_figures:
        try:
            saved = generate_figures(
                metrics, args.fig_dir, bool(metrics.get("contains_dry_run_rows"))
            )
            for path in saved:
                print(f"Saved figure: {path}")
        except ImportError:
            print(
                "NOTE: Matplotlib not installed; skipped figure generation. "
                "Install requirements.txt to generate PNG charts."
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
