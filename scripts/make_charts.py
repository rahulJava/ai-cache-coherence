#!/usr/bin/env python3
"""Figure 4 (benchmark) and Figure 5 (sensitivity) from results/*.csv.

Charts read only the aggregate/sensitivity CSVs produced by
run_benchmark.py; no number is hardcoded here. Requires matplotlib
(the simulator and benchmark themselves are standard-library only).
Outputs PNG (300 dpi) and SVG into docs/figures/.
"""
import csv
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIGDIR = os.path.join(ROOT, "docs", "figures")

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
except ImportError as exc:  # pragma: no cover
    sys.exit("make_charts.py requires matplotlib: %s" % exc)

STRATEGIES = ["ttl_only", "short_ttl", "event_invalidation",
              "invalidation_plus_validation"]
LABELS = {"ttl_only": "TTL only", "short_ttl": "Short TTL",
          "event_invalidation": "Event invalidation",
          "invalidation_plus_validation": "Invalidation + validation"}
SHORT_LABELS = {"ttl_only": "TTL\nonly", "short_ttl": "Short\nTTL",
                "event_invalidation": "Event\ninvalidation",
                "invalidation_plus_validation": "Invalidation +\nvalidation"}
COLORS = {"ttl_only": "#b03a2e", "short_ttl": "#e67e22",
          "event_invalidation": "#2471a3",
          "invalidation_plus_validation": "#1e8449"}


def read_csv(name):
    with open(os.path.join(ROOT, "results", name)) as fh:
        return list(csv.DictReader(fh))


def figure4():
    rows = {r["strategy"]: r for r in read_csv("aggregate_main.csv")}
    fig, axes = plt.subplots(1, 3, figsize=(11, 4.0),
                             gridspec_kw={"width_ratios": [1.5, 1.0, 1.0]})
    # A: issue breakdown, pooled % of served, log scale (zeros labelled).
    cats = [("stale", "pooled_stale_rate_of_served_pct"),
            ("deleted", "pooled_deleted_rate_of_served_pct"),
            ("model/prompt\nmismatch",
             "pooled_model_prompt_mismatch_rate_of_served_pct"),
            ("KV deployment\nmismatch",
             "pooled_kv_deployment_mismatch_rate_of_served_pct")]
    x = np.arange(len(cats))
    width = 0.19
    for i, s in enumerate(STRATEGIES):
        vals = [float(rows[s][key]) for _name, key in cats]
        plot_vals = [v if v > 0 else 0.0015 for v in vals]
        axes[0].bar(x + (i - 1.5) * width, plot_vals, width,
                    label=LABELS[s].replace("\n", " "), color=COLORS[s])
        for xi, v in zip(x + (i - 1.5) * width, vals):
            axes[0].annotate("%.3g%%" % v if v else "0",
                             (xi, max(v, 0.0015)), ha="center", va="bottom",
                             fontsize=6, rotation=90)
    axes[0].set_yscale("log")
    axes[0].set_ylim(0.001, 80)
    axes[0].set_xticks(x)
    axes[0].set_xticklabels([c[0] for c in cats], fontsize=8)
    axes[0].set_ylabel("% of served requests (pooled, log scale)", fontsize=8)
    axes[0].set_title("A. Served issue breakdown\n(unauthorized served = 0 in all)",
                      fontsize=9)
    axes[0].legend(fontsize=7, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2)
    axes[0].grid(axis="y", alpha=0.3)

    # B: cache serving rates, mean across seeds with 95% CI.
    x = np.arange(len(STRATEGIES))
    for j, (key, label, alpha) in enumerate([
            ("served_any_cache_rate_of_requests_pct", "any layer served", 1.0),
            ("served_full_cache_rate_of_requests_pct", "fully from cache", 0.45)]):
        means = [float(rows[s][key + "_mean"]) for s in STRATEGIES]
        lo = [float(rows[s][key + "_mean"]) - float(rows[s][key + "_ci95_low"])
              for s in STRATEGIES]
        hi = [float(rows[s][key + "_ci95_high"]) - float(rows[s][key + "_mean"])
              for s in STRATEGIES]
        axes[1].bar(x + (j - 0.5) * 0.38, means, 0.38, label=label,
                    color=[COLORS[s] for s in STRATEGIES], alpha=alpha,
                    yerr=[lo, hi], capsize=3)
    axes[1].set_xticks(x)
    axes[1].set_xticklabels([SHORT_LABELS[s] for s in STRATEGIES], fontsize=7)
    axes[1].set_ylabel("% of all requests (mean of 10 seeds)", fontsize=8)
    axes[1].set_title("B. Served from cache", fontsize=9)
    axes[1].legend(fontsize=7, frameon=False)
    axes[1].grid(axis="y", alpha=0.3)

    # C: mean cost units per request with CI; latency annotated.
    means = [float(rows[s]["mean_cost_units_per_request_mean"]) for s in STRATEGIES]
    lo = [float(rows[s]["mean_cost_units_per_request_mean"])
          - float(rows[s]["mean_cost_units_per_request_ci95_low"]) for s in STRATEGIES]
    hi = [float(rows[s]["mean_cost_units_per_request_ci95_high"])
          - float(rows[s]["mean_cost_units_per_request_mean"]) for s in STRATEGIES]
    axes[2].bar(x, means, 0.6, color=[COLORS[s] for s in STRATEGIES],
                yerr=[lo, hi], capsize=3)
    for xi, s in zip(x, STRATEGIES):
        axes[2].annotate("lat %.0f" % float(
            rows[s]["mean_latency_units_per_request_mean"]),
            (xi, float(rows[s]["mean_cost_units_per_request_mean"])),
            ha="center", va="bottom", fontsize=7)
    axes[2].set_xticks(x)
    axes[2].set_xticklabels([SHORT_LABELS[s] for s in STRATEGIES], fontsize=7)
    axes[2].set_ylabel("mean cost units / request", fontsize=8)
    axes[2].set_title("C. Cost (latency units annotated)", fontsize=9)
    axes[2].grid(axis="y", alpha=0.3)

    fig.suptitle("Figure 4. Four strategies replaying identical traces "
                 "(10 seeds x 15,000 requests, 98% dependency coverage)",
                 fontsize=10)
    fig.tight_layout(rect=[0, 0, 1, 0.92])
    save(fig, "figure4-benchmark")


def _line_panel(ax, rows, xkey, title, xlabel, reverse=False):
    for s in ["event_invalidation", "invalidation_plus_validation"]:
        pts = sorted([r for r in rows if r["strategy"] == s],
                     key=lambda r: float(r[xkey]))
        xs = [float(r[xkey]) for r in pts]
        ys = [float(r["any_content_issue_rate_mean_pct"]) for r in pts]
        lo = [float(r["any_content_issue_rate_ci95_low_pct"]) for r in pts]
        hi = [float(r["any_content_issue_rate_ci95_high_pct"]) for r in pts]
        ax.plot(xs, ys, marker="o", label=LABELS[s].replace("\n", " "),
                color=COLORS[s])
        ax.fill_between(xs, lo, hi, color=COLORS[s], alpha=0.18)
        offset = 8 if s == "event_invalidation" else -14
        for xi, yi in zip(xs, ys):
            ax.annotate("%.3g%%" % yi, (xi, yi), fontsize=7,
                        textcoords="offset points", xytext=(0, 6 if yi == 0 else offset),
                        ha="center")
    ax.set_title(title, fontsize=9)
    ax.set_xlabel(xlabel, fontsize=8)
    ax.grid(alpha=0.3)
    if reverse:
        ax.invert_xaxis()


def figure5():
    cov = read_csv("sensitivity_coverage.csv")
    delay_avail = read_csv("sensitivity_delay_availability.csv")
    delay = [r for r in delay_avail if r["sweep"] == "propagation_delay"]
    avail = [r for r in delay_avail if r["sweep"] == "registry_availability"]
    main = {r["strategy"]: r for r in read_csv("aggregate_main.csv")}

    fig, axes = plt.subplots(1, 3, figsize=(11, 4.0), sharey=True)
    _line_panel(axes[0], cov, "coverage_pct",
                "A. Dependency coverage", "captured dependencies (%)",
                reverse=True)
    # TTL references: invariant to coverage/delay for served content.
    # (Availability now affects commit refusal in every strategy; the
    # availability panel plots served content issues for the two
    # event/validation strategies, as before.)
    y_short = float(main["short_ttl"]["any_content_issue_rate_of_served_pct_mean"])
    axes[0].axhline(y_short, linestyle="--", color=COLORS["short_ttl"],
                    alpha=0.8, label="Short TTL reference (%.3g%%)" % y_short)
    y_ttl = float(main["ttl_only"]["any_content_issue_rate_of_served_pct_mean"])
    axes[0].annotate("TTL only reference %.3g%% (off scale)" % y_ttl,
                     xy=(0.98, 0.94), xycoords="axes fraction", ha="right",
                     fontsize=7, color=COLORS["ttl_only"])
    axes[0].set_ylabel("content issues, % of served\n(mean of 10 seeds, 95% CI band)",
                       fontsize=8)
    axes[0].legend(fontsize=7, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2)

    _line_panel(axes[1], delay, "delay_multiplier",
                "B. Propagation delay", "delay multiplier (x trace delay)")
    axes[1].set_xticks([0, 1, 5])
    _line_panel(axes[2], avail, "availability_pct",
                "C. Registry availability", "registry availability (%)",
                reverse=True)
    axes[2].set_xticks([100, 99, 95])
    for ax in axes:
        ax.set_ylim(0, 0.58)
    fig.suptitle("Figure 5. Sensitivity: coverage, propagation delay, and "
                 "registry availability (same 10 traces throughout)",
                 fontsize=10)
    fig.tight_layout(rect=[0, 0, 1, 0.92])
    save(fig, "figure5-sensitivity")


def save(fig, name):
    os.makedirs(FIGDIR, exist_ok=True)
    for ext, kwargs in [("png", {"dpi": 300}), ("svg", {})]:
        path = os.path.join(FIGDIR, "%s.%s" % (name, ext))
        fig.savefig(path, bbox_inches="tight", **kwargs)
        print("wrote", os.path.relpath(path, ROOT))
    plt.close(fig)


if __name__ == "__main__":
    figure4()
    figure5()
