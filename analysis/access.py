"""Summarize each access run against the expectations saved with that run."""

import csv
import json
import re
from pathlib import Path

import yaml


def access_tables(raw, out):
    counts = []
    exceptions = []
    fields = ["run_dir", "mode", "expected", "attempts", "matches", "mismatches"]
    detail_fields = ["run_dir", "case", "policy", "source", "target", "expected", "observed", "detail"]
    for path in sorted(raw.glob("*_access")):
        summary = path / "summary.csv"
        if not summary.exists():
            summary = path / "results.csv"
        with summary.open(newline="") as stream:
            groups = {}
            for row in csv.DictReader(stream):
                expected, observed = row["expected"], row["observed"]
                if expected == "skip":
                    continue
                values = groups.setdefault(expected, [0, 0])
                values[0] += 1
                values[1] += expected == observed
                if expected != observed:
                    exceptions.append([path.name, row.get("id") or row["case_id"],
                                       row.get("policy") or row["matrix_id"], row.get("source") or row["src"],
                                       row.get("target") or row["dst"], expected, observed, row.get("detail", "")])
            for expectation, (n, matches) in sorted(groups.items()):
                counts.append([path.name, path.name.split("_")[1], expectation, n, matches, n - matches])
    for name, header, rows in [("access_counts", fields, counts), ("access_mismatches", detail_fields, exceptions)]:
        with (out / (name + ".csv")).open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(header)
            writer.writerows(rows)


def plot_access(raw, out):
    # Compare runs only if the measured configuration and endpoint images match.
    groups = {}
    for path in sorted(raw.glob("*_access")):
        meta = json.loads((path / "meta.json").read_text())
        if "input_sha256" in meta and "endpoint_images" in meta:
            signature = json.dumps([meta["input_sha256"], meta["endpoint_images"], meta["kernel"], meta["docker"]], sort_keys=True)
            groups.setdefault(signature, {})[meta["mode"]] = path
    complete = [g for g in groups.values() if g.keys() >= {"flat", "segmented"}]
    if complete:
        pair = max(complete, key=lambda g: max(p.name for p in g.values()))
        return integrated_access(pair, out)
    # The archived pair predates input manifests and has a different CSV schema.
    pair = ["20261117T125313_flat_access", "20261117T125327_segmented_access"]
    if not all((raw / name / "results.csv").is_file() for name in pair):
        return
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = []
    for name in pair:
        with (raw / name / "results.csv").open(newline="") as stream:
            rows.append({r["case_id"]: r for r in csv.DictReader(stream)})
    ids = ["A01", "A03", "S01", "D01a", "D02a", "D03a", "D03b", "D04a", "L04"]
    colors = {"http-200": "#c1e3dc", "authenticated": "#c1e3dc", "open": "#c1e3dc",
              "echo-reply": "#c1e3dc", "refused": "#ffdfb8", "timeout": "#dce4f1",
              "permission-denied": "#f3cfda"}
    fig, ax = plt.subplots(figsize=(7.8, 4.7), layout="constrained")
    for col, by_id in enumerate(rows):
        for y, key in enumerate(ids):
            detail = by_id[key]["detail"]
            ax.add_patch(plt.Rectangle((col, y), 1, 1, color=colors[detail], ec="white"))
            ax.text(col + .5, y + .5, detail.replace("-", " "), ha="center", va="center", fontsize=10)
    ax.set(xlim=(0, 2), ylim=(len(ids), 0), xticks=[.5, 1.5], xticklabels=["Flat", "Segmented"],
           yticks=[i+.5 for i in range(len(ids))])
    ax.set_yticklabels([f"{key}   {rows[0][key]['src']} → {rows[0][key]['dst']}  "
                        f"{rows[0][key]['type'].upper()} {rows[0][key]['port']}".strip() for key in ids])
    ax.xaxis.tick_top()
    ax.tick_params(length=0, pad=7)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.set_title("Selected access probes · November 17 SSH/logging policy", loc="left", pad=12)
    fig.supxlabel("Recorded runs   " + "   /   ".join(pair), fontsize=8)
    fig.savefig(out / "access_comparison.png", dpi=160)
    plt.close(fig)

def integrated_access(pair, out):
    modes = ("flat", "segmented")
    data = {}
    for mode in modes:
        with (pair[mode] / "summary.csv").open(newline="") as stream:
            data[mode] = {row["id"]: row for row in csv.DictReader(stream)}
    if data["flat"].keys() != data["segmented"].keys():
        raise ValueError("Access run pair has different case IDs")
    headers = ["case", "policy", "source", "target", "port", "flat_expected", "flat_observed",
               "segmented_expected", "segmented_observed", "flat_run", "segmented_run"]
    with (out / "access_comparison.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(headers)
        for key, row in data["segmented"].items():
            baseline = data["flat"][key]
            writer.writerow([key, row["policy"], row["source"], row["target"], row["port"],
                             baseline["expected"], baseline["observed"], row["expected"], row["observed"],
                             pair["flat"].name, pair["segmented"].name])
    groups = [("Authorized service connections", "success", {"P01", "P02", "P03"}, "success"),
              ("Unauthorized inter-zone probes", "timeout", {"P06"}, "timeout"),
              ("Same-zone isolation objectives", "timeout", {"D03", "D09"}, "timeout")]
    with (out / "access_rates.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["mode", "run", "segmented_policy_category", "counted_outcome", "count", "attempts", "percent"])
        for label, expected, policies, outcome in groups:
            keys = [k for k,r in data["segmented"].items() if r["policy"] in policies and r["expected"] == expected]
            for mode in modes:
                count = sum(data[mode][k]["observed"] == outcome for k in keys)
                writer.writerow([mode, pair[mode].name, label, outcome, count, len(keys),
                                 round(100*count/len(keys), 1) if keys else ""])

    with (pair["segmented"] / "central.log").open() as stream:
        packets = [dict(re.findall(r"\b(SRC|DST|PROTO|DPT)=(\S+)", line))
                   for line in stream if "ZT-DENY " in line]
    addresses = yaml.safe_load((Path(__file__).resolve().parents[1] / "compose/segmented.yml").read_text())["x-hosts"]
    with (out / "deny_log_coverage.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["run", "case", "source_ip", "target_ip", "protocol", "port", "observed", "matching_log_packets"])
        for key, row in data["segmented"].items():
            if row["expected"] != "timeout":
                continue
            source, target = addresses[row["source"]], addresses[row["target"]]
            terms = {"SRC": source, "DST": target, "PROTO": "TCP" if row["port"] else "ICMP"}
            if row["port"]:
                terms["DPT"] = row["port"]
            n = sum(all(packet.get(k) == v for k, v in terms.items()) for packet in packets)
            writer.writerow([pair["segmented"].name, key, source, target, terms["PROTO"], row["port"], row["observed"], n])

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    colors = {"success": "#c1e3dc", "timeout": "#dae3f5", "refused": "#ffdfb8", "denied": "#f3cfda"}
    fig, ax = plt.subplots(figsize=(8.0, 6.1), layout="constrained")
    ids = list(data["segmented"])
    for x, mode in enumerate(modes):
        for y, key in enumerate(ids):
            outcome = data[mode][key]["observed"]
            ax.add_patch(plt.Rectangle((x, y), 1, 1, facecolor=colors.get(outcome, "#e5e5e5"), edgecolor="white"))
            ax.text(x+.5, y+.5, outcome, ha="center", va="center")
    ax.set(xlim=(0,2), ylim=(len(ids),0), xticks=[.5,1.5], xticklabels=["Flat","Segmented"],
           yticks=[y+.5 for y in range(len(ids))], yticklabels=[f"{data['segmented'][k]['policy']}   {k}" for k in ids])
    ax.xaxis.tick_top()
    ax.tick_params(length=0, pad=7)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.set_title("Observed access outcomes by probe", loc="left", pad=12)
    fig.supxlabel("Flat    " + pair["flat"].name + "    /    Segmented    " + pair["segmented"].name, fontsize=8)
    fig.savefig(out / "access_comparison.png", dpi=160)
    plt.close(fig)
