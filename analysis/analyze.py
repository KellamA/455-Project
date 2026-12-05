#!/usr/bin/env python3
"""Turn results/raw/ into tables and graphs in results/processed/.

Reads only; never modifies anything in results/raw/.
Everything in results/processed/ can be deleted and regenerated with
`make analyze`.

Outputs
  experiment_index.csv   one row per run directory in results/raw (every test
                         type, not just perf): when, mode, test, commit,
                         whether it completed. This is the experiment log.
  perf_stats.csv         per perf run and metric: n, failures, median, p95,
                         mean, stdev, min, max (measured iterations only;
                         warm-ups are excluded)
  perf_comparison.csv    flat vs. segmented for each metric, using one perf
  perf_comparison.md     run per mode (latest completed by default)
  perf_<metric>.png      box plot per metric, flat vs. segmented
                         (needs matplotlib; tables are made without it)

Statistics
  median and p95 use linear interpolation between closest ranks (the same
  definition as numpy.percentile's default), so the numbers can be checked by
  hand or in a spreadsheet. Failed samples are never included in statistics;
  they are counted in the "failed" column so they stay visible.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
import sys
from pathlib import Path

from access import access_tables, plot_access

REPO = Path(__file__).resolve().parents[1]
RAW = REPO / "results" / "raw"
OUT = REPO / "results" / "processed"

# Metric display order and labels. "higher_is_better" decides the wording of
# the overhead column, not the numbers.
METRICS = {
    "rtt_ms": ("ICMP round-trip time", "ms", False),
    "tcp_connect_ms": ("TCP connect time", "ms", False),
    "tls_handshake_ms": ("TLS handshake time", "ms", False),
    "https_ttfb_ms": ("HTTPS time to first byte", "ms", False),
    "https_total_ms": ("HTTPS request total time", "ms", False),
    "throughput_mbps": ("TCP throughput (iperf3)", "Mbit/s", True),
    "retransmits": ("TCP retransmits per iperf3 run", "count", False),
}

# Use the same colors for each network mode in all performance figures.
COLORS = {"flat": "#2a78d6", "segmented": "#eb6834"}
INK = "#0b0b0b"
INK_2 = "#52514e"
GRID = "#e4e3df"


# ---------------------------------------------------------------- statistics


def percentile(xs: list[float], p: float) -> float:
    s = sorted(xs)
    if not s:
        return math.nan
    k = (len(s) - 1) * p / 100
    lo = math.floor(k)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def describe(xs: list[float]) -> dict:
    if not xs:
        return dict(n=0, median="", p95="", mean="", stdev="", min="", max="")
    return dict(
        n=len(xs),
        median=percentile(xs, 50),
        p95=percentile(xs, 95),
        mean=statistics.fmean(xs),
        stdev=statistics.stdev(xs) if len(xs) > 1 else 0.0,
        min=min(xs),
        max=max(xs),
    )


def fmt(v, digits: int = 3) -> str:
    if v == "" or v is None or (isinstance(v, float) and math.isnan(v)):
        return ""
    if isinstance(v, float):
        return f"{v:.{digits}f}"
    return str(v)


# ---------------------------------------------------------------- loading


def load_meta(d: Path) -> dict:
    p = d / "meta.json"
    if not p.is_file():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"_error": "meta.json is not valid JSON"}


def meta_commit(m: dict) -> str:
    # Different scripts write the commit in different places; accept both.
    git = m.get("git")
    if isinstance(git, dict) and git.get("commit"):
        return git["commit"]
    return m.get("commit") or ""


def experiment_index() -> list[dict]:
    rows = []
    if not RAW.is_dir():
        return rows
    for d in sorted(p for p in RAW.iterdir() if p.is_dir()):
        m = load_meta(d)
        name_parts = d.name.split("_")
        rows.append({
            "run_dir": d.name,
            "timestamp": m.get("timestamp", name_parts[0]),
            "mode": m.get("mode", name_parts[1] if len(name_parts) > 1 else ""),
            "test": m.get("test", "_".join(name_parts[2:])),
            "commit": meta_commit(m)[:12],
            "run_count": m.get("run_count", ""),
            "completed": m.get("completed", ""),
            "has_meta": bool(m),
            "files": sum(1 for _ in d.rglob("*") if _.is_file()),
        })
    return rows


def perf_runs() -> list[Path]:
    if not RAW.is_dir():
        return []
    return sorted(d for d in RAW.iterdir() if d.is_dir() and d.name.endswith("_perf")
                  and (d / "summary.csv").is_file())


def load_samples(run: Path) -> dict[str, dict]:
    """metric -> {"ok": [values], "failed": n, "reasons": set} for measured rows."""
    out: dict[str, dict] = {}
    with (run / "summary.csv").open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["phase"] != "measured":
                continue
            slot = out.setdefault(r["metric"], {"ok": [], "failed": 0, "reasons": set()})
            if r["status"] == "ok" and r["value"] != "":
                slot["ok"].append(float(r["value"]))
            else:
                slot["failed"] += 1
                slot["reasons"].add(r["detail"] or "unknown")
    return out


def pick_run(runs: list[Path], mode: str, explicit: str | None) -> Path | None:
    if explicit:
        p = Path(explicit)
        p = p if p.is_absolute() else (RAW / p if (RAW / p).is_dir() else REPO / p)
        if not (p / "summary.csv").is_file():
            sys.exit(f"{explicit}: no summary.csv there")
        m = load_meta(p)
        if m.get("mode") != mode or not m.get("completed") or m.get("test") != "perf":
            sys.exit(f"{explicit}: need a completed {mode} performance run")
        return p
    for d in reversed(runs):
        m = load_meta(d)
        if m.get("mode") == mode and m.get("completed"):
            return d
    return None



def check_conditions(flat_run: Path, seg_run: Path) -> None:
    """Require the two selected runs to have comparable tools, images and host."""
    flat, seg = load_meta(flat_run), load_meta(seg_run)
    fields = ("run_count", "warmup", "tools", "iperf_time_s", "iperf_port", "input_sha256",
              "runtime_description", "tool_versions")
    mismatch = [field for field in fields if flat.get(field) != seg.get(field)]
    for field in ("docker_version", "docker_kernel", "docker_ncpu", "docker_mem_bytes", "host_machine"):
        if flat.get("host", {}).get(field) != seg.get("host", {}).get(field):
            mismatch.append(field)
    expected_hosts = ("client", "admin", "web", "ssh", "logger")
    for name in expected_hosts:
        a, b = (m.get("lab_images", {}).get(name) for m in (flat, seg))
        if not a or a != b:
            mismatch.append(f"{name} image")
    if mismatch:
        sys.exit("Selected performance runs differ in " + ", ".join(mismatch)
                 + ". Select a comparable pair with --flat and --segmented.")


# ---------------------------------------------------------------- output


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: fmt(r.get(k, "")) for k in fields})


def comparison_rows(flat: dict, seg: dict) -> list[dict]:
    rows = []
    for metric, (label, unit, higher_better) in METRICS.items():
        if metric not in flat and metric not in seg:
            continue
        a = describe(flat.get(metric, {}).get("ok", []))
        b = describe(seg.get(metric, {}).get("ok", []))
        row = {
            "metric": metric, "label": label, "unit": unit,
            "flat_n": a["n"], "flat_failed": flat.get(metric, {}).get("failed", ""),
            "flat_median": a["median"], "flat_p95": a["p95"],
            "seg_n": b["n"], "seg_failed": seg.get(metric, {}).get("failed", ""),
            "seg_median": b["median"], "seg_p95": b["p95"],
            "median_diff": "", "median_diff_pct": "",
            "seg_fail_reasons": ", ".join(sorted(seg.get(metric, {}).get("reasons", set()))),
        }
        if a["n"] and b["n"]:
            row["median_diff"] = b["median"] - a["median"]
            if a["median"]:
                row["median_diff_pct"] = 100 * (b["median"] - a["median"]) / a["median"]
        rows.append(row)
    return rows


def comparison_markdown(rows: list[dict], flat_run: Path, seg_run: Path) -> str:
    lines = [
        "# Flat vs. segmented: performance (client -> web)",
        "",
        f"- flat run: `{flat_run.name}`",
        f"- segmented run: `{seg_run.name}`",
        "- Measured iterations only (warm-ups excluded). n = successful samples.",
        "- Generated by `make analyze` from results/raw. Do not edit by hand.",
        "",
        "| Metric | Unit | Flat median | Flat p95 | Seg. median | Seg. p95 | Median diff | Diff % | n flat / seg | Failed flat / seg |",
        "|---|---|---:|---:|---:|---:|---:|---:|---|---|",
    ]
    for r in rows:
        # Counts and big throughput numbers don't need 3 decimals in the report table.
        d = 1 if r["unit"] in ("count", "Mbit/s") else 3
        lines.append(
            f"| {r['label']} | {r['unit']} | {fmt(r['flat_median'], d)} | {fmt(r['flat_p95'], d)} | "
            f"{fmt(r['seg_median'], d)} | {fmt(r['seg_p95'], d)} | {fmt(r['median_diff'], d)} | "
            f"{fmt(r['median_diff_pct'], 1)} | {r['flat_n']} / {r['seg_n']} | "
            f"{fmt(r['flat_failed'])} / {fmt(r['seg_failed'])} |"
        )
    failed = [r for r in rows if r["seg_fail_reasons"]]
    if failed:
        lines += ["", "Segmented-mode failures (recorded, not hidden):", ""]
        lines += [f"- {r['label']}: {r['seg_fail_reasons']}" for r in failed]
    return "\n".join(lines) + "\n"


def num(v: float) -> str:
    """Readable number for labels: no scientific notation."""
    if abs(v) >= 100:
        return f"{v:,.0f}"
    if abs(v) >= 1:
        return f"{v:.2f}"
    return f"{v:.3f}"


def plot(rows_by_metric: dict[str, dict[str, dict]], out: Path) -> list[Path]:
    """rows_by_metric: metric -> {"flat": samples, "segmented": samples}."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed; skipping graphs (pip install -r analysis/requirements.txt)")
        return []

    written = []
    for metric, by_mode in rows_by_metric.items():
        label, unit, _ = METRICS.get(metric, (metric, "", False))
        modes = ["flat", "segmented"]
        if not any(by_mode.get(m, {}).get("ok") for m in modes):
            continue
        fig, ax = plt.subplots(figsize=(5.2, 3.6), dpi=150)
        fig.patch.set_facecolor("#fcfcfb")
        ax.set_facecolor("#fcfcfb")
        # Both modes always get a slot. A mode with no successful samples
        # stays on the axis with the failure reason, so it isn't silently dropped.
        positions = [i for i, m in enumerate(modes, start=1) if by_mode.get(m, {}).get("ok")]
        data = [(m, by_mode[m]["ok"]) for m in modes if by_mode.get(m, {}).get("ok")]
        bp = ax.boxplot(
            [xs for _, xs in data], positions=positions, widths=0.45, patch_artist=True, showfliers=True,
            whis=(5, 95),  # whiskers at p5/p95 so the p95 we report is visible
            medianprops=dict(color=INK, linewidth=2),
            whiskerprops=dict(color=INK_2, linewidth=1.2),
            capprops=dict(color=INK_2, linewidth=1.2),
            flierprops=dict(marker="o", markersize=3, markerfacecolor=INK_2,
                            markeredgecolor="none", alpha=0.6),
        )
        for patch, (mode, _) in zip(bp["boxes"], data):
            patch.set_facecolor(COLORS[mode])
            patch.set_edgecolor("#fcfcfb")
            patch.set_linewidth(2)
            patch.set_alpha(0.9)
        ax.set_xticks([1, 2])
        ax.set_xticklabels([f"{m}\n(n={len(by_mode.get(m, {}).get('ok', []))})" for m in modes], color=INK)
        for i, (_, xs) in zip(positions, data):
            med = percentile(xs, 50)
            ax.annotate(f"median {num(med)}", xy=(i + 0.26, med), va="center",
                        fontsize=8, color=INK_2)
        lo, hi = ax.get_ylim()
        for i, m in enumerate(modes, start=1):
            s = by_mode.get(m, {})
            if not s.get("ok"):
                why = ", ".join(sorted(s.get("reasons", set()))) or "not measured"
                ax.text(i, (lo + hi) / 2, f"no successful samples\n{s.get('failed', 0)} failed: {why}",
                        ha="center", va="center", fontsize=8, color=INK_2)
        ax.set_title(label, color=INK, fontsize=11, loc="left")
        ax.set_ylabel(unit, color=INK_2)
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(GRID)
        ax.tick_params(colors=INK_2)
        ax.set_xlim(0.5, 2.9)
        fig.text(0.01, 0.01, "box = IQR, line = median, whiskers = p5-p95",
                 fontsize=7, color=INK_2)
        fig.tight_layout(rect=(0, 0.03, 1, 1))
        path = out / f"perf_{metric}.png"
        fig.savefig(path, facecolor=fig.get_facecolor())
        plt.close(fig)
        written.append(path)
    return written


# ---------------------------------------------------------------- main


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--flat", help="perf run dir to use for flat (default: latest completed)")
    ap.add_argument("--segmented", help="perf run dir to use for segmented (default: latest completed)")
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)

    index = experiment_index()
    write_csv(OUT / "experiment_index.csv", index,
              ["run_dir", "timestamp", "mode", "test", "commit", "run_count", "completed", "has_meta", "files"])
    print(f"experiment_index.csv: {len(index)} run(s)")

    access_tables(RAW, OUT)
    try:
        plot_access(RAW, OUT)
    except ImportError:
        print("Install analysis/requirements.txt for the access figure.")

    runs = perf_runs()
    stats_rows = []
    samples = {}
    for run in runs:
        samples[run] = load_samples(run)
        meta = load_meta(run)
        for metric, s in samples[run].items():
            stats_rows.append({"run_dir": run.name, "mode": meta.get("mode", ""),
                               "completed": meta.get("completed", ""), "metric": metric,
                               "failed": s["failed"], "fail_reasons": ", ".join(sorted(s["reasons"])),
                               **describe(s["ok"])})
    write_csv(OUT / "perf_stats.csv", stats_rows,
              ["run_dir", "mode", "completed", "metric", "n", "failed", "fail_reasons",
               "median", "p95", "mean", "stdev", "min", "max"])
    print(f"perf_stats.csv: {len(runs)} perf run(s)")

    flat_run = pick_run(runs, "flat", args.flat)
    seg_run = pick_run(runs, "segmented", args.segmented)
    if not (flat_run and seg_run):
        print("No comparison yet: need one completed perf run in each mode "
              "(make test-perf MODE=flat and MODE=segmented).")
        return 0

    check_conditions(flat_run, seg_run)
    flat, seg = load_samples(flat_run), load_samples(seg_run)
    comp = comparison_rows(flat, seg)
    write_csv(OUT / "perf_comparison.csv", comp,
              ["metric", "label", "unit", "flat_n", "flat_failed", "flat_median", "flat_p95",
               "seg_n", "seg_failed", "seg_median", "seg_p95", "median_diff", "median_diff_pct",
               "seg_fail_reasons"])
    (OUT / "perf_comparison.md").write_text(comparison_markdown(comp, flat_run, seg_run), encoding="utf-8")
    print(f"perf_comparison: flat={flat_run.name} segmented={seg_run.name}")

    graphs = plot({m: {"flat": flat.get(m, {}), "segmented": seg.get(m, {})}
                   for m in METRICS if m in flat or m in seg}, OUT)
    for g in graphs:
        print(f"  {g.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
