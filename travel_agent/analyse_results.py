import csv
import os
import statistics
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.stats import wilcoxon

SYSTEMS = ["LLM_Only", "LLM_With_Retrieval", "Single_Agent", "Verification_Revision"]

COMPARISONS = [
    ("RQ1", "LLM_Only", "LLM_With_Retrieval"),
    ("RQ2", "Single_Agent", "Verification_Revision"),
    ("RQ2", "LLM_With_Retrieval", "Verification_Revision"),
]

MEASURES = [
    ("factual_accuracy", "Factual accuracy (share of claims supported)"),
    ("hallucination_rate", "Hallucination rate (share of claims not supported)"),
    ("hallucination_score", "Hallucination score of the critic (0 to 1)"),
    ("response_time_s", "Response time (seconds)"),
]


def to_number(text):
    if text in ("", None, "None"):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def to_flag(text):
    return 1.0 if str(text).strip().lower() == "true" else 0.0


def read_rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def values_by_destination(rows, system, column, as_flag=False):
    result = {}
    for row in rows:
        if row["system"] != system:
            continue
        if as_flag:
            value = to_flag(row[column])
        else:
            value = to_number(row[column])
        if value is not None:
            result[row["destination"]] = value
    return result


def mean_and_sd(values):
    if not values:
        return None, None
    if len(values) == 1:
        return values[0], 0.0
    return statistics.mean(values), statistics.stdev(values)


def format_number(value, digits=2):
    if value is None:
        return "n/a"
    return f"{value:.{digits}f}"


def make_summary_table(rows):
    lines = ["| System | " + " | ".join(label for _, label in MEASURES) + " |",
             "|---|" + "---|" * len(MEASURES)]
    for system in SYSTEMS:
        cells = []
        for column, _ in MEASURES:
            values = list(values_by_destination(rows, system, column).values())
            mean, sd = mean_and_sd(values)
            cells.append(f"{format_number(mean)} ({format_number(sd)})")
        lines.append(f"| {system} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def make_rule_table(rows):
    columns = [
        ("duration_ok", "Right number of days"),
        ("budget_ok", "Budget lines add up"),
        ("flights_line_ok", "Flights line present"),
    ]
    lines = ["| System | " + " | ".join(label for _, label in columns) + " | Interests met (LLM check, mean of 4) |",
             "|---|" + "---|" * (len(columns) + 1)]
    for system in SYSTEMS:
        cells = []
        for column, _ in columns:
            values = list(values_by_destination(rows, system, column, as_flag=True).values())
            if values:
                cells.append(f"{int(sum(values))} of {len(values)}")
            else:
                cells.append("n/a")
        scores = []
        for row in rows:
            if row["system"] == system and "/" in row["constraint_score"]:
                scores.append(float(row["constraint_score"].split("/")[0]))
        cells.append(format_number(statistics.mean(scores)) if scores else "n/a")
        lines.append(f"| {system} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def make_comparison_table(rows):
    lines = ["| Question | Comparison | Measure | Mean difference | Wilcoxon p | Pairs |",
             "|---|---|---|---|---|---|"]
    for question, first, second in COMPARISONS:
        for column, label in MEASURES[:2]:
            a = values_by_destination(rows, first, column)
            b = values_by_destination(rows, second, column)
            shared = [d for d in a if d in b]
            differences = [b[d] - a[d] for d in shared]
            if not differences:
                continue
            mean_difference = statistics.mean(differences)
            if all(d == 0 for d in differences):
                p_text = "1.00 (no difference)"
            else:
                try:
                    p_text = f"{wilcoxon(differences).pvalue:.3f}"
                except ValueError:
                    p_text = "n/a"
            lines.append(f"| {question} | {second} minus {first} | {label.split(' (')[0]} | "
                         f"{mean_difference:+.3f} | {p_text} | {len(differences)} |")
    return "\n".join(lines)


def make_bar_chart(rows, column, title, ylabel, filename):
    means = []
    sds = []
    for system in SYSTEMS:
        values = list(values_by_destination(rows, system, column).values())
        mean, sd = mean_and_sd(values)
        means.append(mean or 0)
        sds.append(sd or 0)

    figure, axis = plt.subplots(figsize=(7, 4))
    axis.bar(SYSTEMS, means, yerr=sds, capsize=4, color=["#9ca3af", "#60a5fa", "#34d399", "#f59e0b"])
    axis.set_title(title)
    axis.set_ylabel(ylabel)
    axis.set_ylim(bottom=0)
    axis.tick_params(axis="x", labelrotation=15)
    figure.tight_layout()
    figure.savefig(filename, dpi=150)
    plt.close(figure)


def make_per_destination_chart(rows, column, title, ylabel, filename):
    destinations = []
    for row in rows:
        if row["destination"] not in destinations:
            destinations.append(row["destination"])

    figure, axis = plt.subplots(figsize=(10, 4))
    width = 0.2
    for index, system in enumerate(SYSTEMS):
        values = values_by_destination(rows, system, column)
        heights = [values.get(d, 0) for d in destinations]
        positions = [i + index * width for i in range(len(destinations))]
        axis.bar(positions, heights, width=width, label=system)
    axis.set_xticks([i + 1.5 * width for i in range(len(destinations))])
    axis.set_xticklabels(destinations, rotation=30)
    axis.set_title(title)
    axis.set_ylabel(ylabel)
    axis.legend(fontsize=8)
    figure.tight_layout()
    figure.savefig(filename, dpi=150)
    plt.close(figure)


def main(label):
    folder = os.path.dirname(__file__)
    csv_path = os.path.join(folder, f"benchmark_{label}.csv")
    rows = read_rows(csv_path)
    if not rows:
        print("The results file is empty.")
        return

    revised_count = sum(1 for r in rows if r["system"] == "Verification_Revision" and to_flag(r["revised"]))
    verification_rows = sum(1 for r in rows if r["system"] == "Verification_Revision")

    report = []
    report.append(f"# Results for benchmark `{label}`\n")
    report.append("## Table 1. Means (standard deviation) over destinations\n")
    report.append(make_summary_table(rows))
    report.append("\n## Table 2. Constraint satisfaction\n")
    report.append(make_rule_table(rows))
    report.append("\n## Table 3. Paired comparisons (same destination)\n")
    report.append(make_comparison_table(rows))
    report.append(f"\nThe verification agent found at least one problem and revised the itinerary in "
                  f"{revised_count} of {verification_rows} trips.\n")
    text = "\n".join(report)

    with open(os.path.join(folder, f"results_{label}.md"), "w", encoding="utf-8") as f:
        f.write(text)

    make_bar_chart(rows, "factual_accuracy", "Factual accuracy by system",
                   "Share of claims supported", os.path.join(folder, f"chart_{label}_accuracy.png"))
    make_bar_chart(rows, "hallucination_rate", "Hallucination rate by system",
                   "Share of claims not supported", os.path.join(folder, f"chart_{label}_hallucination.png"))
    make_bar_chart(rows, "response_time_s", "Response time by system",
                   "Seconds", os.path.join(folder, f"chart_{label}_time.png"))
    make_per_destination_chart(rows, "hallucination_rate", "Hallucination rate for each destination",
                               "Share of claims not supported",
                               os.path.join(folder, f"chart_{label}_per_destination.png"))

    print(text)
    print(f"\nSaved results_{label}.md and four charts (chart_{label}_*.png).")


if __name__ == "__main__":
    label = "main"
    if len(sys.argv) > 1:
        label = sys.argv[1]
    main(label)
