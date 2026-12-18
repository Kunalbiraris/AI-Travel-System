import csv
import json
import os
import random
import sys

FOLDER = os.path.dirname(os.path.abspath(__file__))

PAIRS = [
    ("Russia", "China"),
    ("China", "South Korea"),
    ("South Korea", "Greece"),
    ("Greece", "Russia"),
]
RATERS_PER_PAIR = 2
MODES = ["LLM_Only", "With_Web_Search"]
LABELS = ["A", "B", "C", "D"]
SEED = 2027

QUESTIONS = [
    ("Relevance", "Does the plan match the destination, dates, budget and interests of the traveller?"),
    ("Personalisation", "Does the plan feel written for this traveller and not for anyone?"),
    ("Clarity", "Is the plan easy to read and to follow?"),
    ("Factual reliability", "Pick three named places, prices or dates and check them online. Are they correct and still current?"),
    ("Usefulness", "Could you use this plan to book and take the trip?"),
]


def get_label():
    if len(sys.argv) > 1:
        return sys.argv[1]
    return "final"


def load_records(label):
    path = os.path.join(FOLDER, f"four_countries_{label}.json")
    with open(path, encoding="utf-8") as f:
        records = json.load(f)

    for record in records:
        if record["itinerary"].startswith("ERROR"):
            print(f"Stopping: {record['destination']} {record['mode']} has an error. Run the trips again.")
            sys.exit(1)

    return records


def find_record(records, destination, mode):
    for record in records:
        if record["destination"] == destination and record["mode"] == mode:
            return record
    print(f"Stopping: no itinerary found for {destination} {mode}.")
    sys.exit(1)


def build_rater_text(rater_name, items):
    lines = []
    lines.append(f"# Itinerary rating - {rater_name}")
    lines.append("")
    lines.append("Thank you for helping with this study. You will read 4 travel itineraries written by a computer program and rate each one.")
    lines.append("")
    lines.append("How to rate:")
    lines.append("")
    lines.append("- Use a scale from 1 (very poor) to 5 (excellent) for each question.")
    lines.append("- Read each itinerary before you rate it. Do not compare your scores with other people until you have finished.")
    lines.append("- You do not need to know how the itineraries were made.")
    lines.append("- Write your scores in the table at the end and send the table back.")
    lines.append("")
    lines.append("Questions:")
    lines.append("")
    for number, (name, text) in enumerate(QUESTIONS, start=1):
        lines.append(f"{number}. **{name}**: {text}")
    lines.append("")

    for label, record in items:
        lines.append("---")
        lines.append("")
        lines.append(f"**ITINERARY {label}**")
        lines.append("")
        lines.append(f"Traveller: Indian passport, destination {record['destination']}, dates {record['dates']}, {record['duration_days']} days, budget {record['budget_eur']} euro in total, interests: {record['interests']}.")
        lines.append("")
        lines.append(record["itinerary"].strip())
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("**YOUR RATINGS (1 to 5)**")
    lines.append("")
    header = "| Question | " + " | ".join(label for label, record in items) + " |"
    divider = "| --- | " + " | ".join("---" for item in items) + " |"
    lines.append(header)
    lines.append(divider)
    for name, text in QUESTIONS:
        lines.append(f"| {name} | " + " | ".join(" " for item in items) + " |")
    lines.append("")
    lines.append("Comments (optional):")
    lines.append("")
    return "\n".join(lines)


def make_rating_sets():
    label = get_label()
    records = load_records(label)
    rng = random.Random(SEED)

    output_folder = os.path.join(FOLDER, "rating_sets")
    os.makedirs(output_folder, exist_ok=True)

    key = []
    template_rows = []
    rater_number = 0

    for repeat in range(RATERS_PER_PAIR):
        for pair in PAIRS:
            rater_number += 1
            rater_name = f"R{rater_number}"

            chosen = []
            for destination in pair:
                for mode in MODES:
                    chosen.append(find_record(records, destination, mode))
            rng.shuffle(chosen)

            items = []
            for position, record in enumerate(chosen):
                items.append((LABELS[position], record))
                key.append({
                    "rater": rater_name,
                    "label": LABELS[position],
                    "destination": record["destination"],
                    "mode": record["mode"],
                })
                template_rows.append([rater_name, LABELS[position], "", "", "", "", "", ""])

            text = build_rater_text(rater_name, items)
            with open(os.path.join(output_folder, f"rater_{rater_name}.md"), "w", encoding="utf-8") as f:
                f.write(text)

    with open(os.path.join(FOLDER, "rating_key.json"), "w", encoding="utf-8") as f:
        json.dump(key, f, indent=2, ensure_ascii=False)

    with open(os.path.join(FOLDER, "ratings_template.csv"), "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["rater", "label", "relevance", "personalisation", "clarity", "factual_reliability", "usefulness", "comment"])
        writer.writerows(template_rows)

    print(f"Made {rater_number} rater files in {output_folder}")
    print("Key file     : rating_key.json (do NOT send this to the raters)")
    print("Score sheet  : ratings_template.csv (type the returned scores here)")


if __name__ == "__main__":
    make_rating_sets()
