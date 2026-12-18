import os
import json
import time
import csv
import asyncio
import logging
from datetime import datetime
from flask import Flask, request, jsonify, render_template


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

app = Flask(__name__, template_folder="template")

BASE_DIR = os.path.dirname(__file__)
LOG_FILE = os.path.join(BASE_DIR, "logs.csv")
BENCHMARK_FILE = os.path.join(BASE_DIR, "benchmark_results.csv")
FEEDBACK_FILE = os.path.join(BASE_DIR, "feedback.json")
GUARDRAIL_FILE = os.path.join(BASE_DIR, "guardrail_results.json")

LOG_HEADER = [
    "timestamp", "destination", "nationality",
    "duration", "budget", "interests", "mode",
    "response_time_s", "hallucination_score",
    "hallucination_issues", "constraint_score",
    "destination_met", "duration_met",
    "budget_met", "interests_met", "critic_model"
]

RATING_DIMENSIONS = ["relevance", "personalisation", "clarity", "factual_reliability", "usefulness"]

travel_agent = None


def get_agent():
    global travel_agent
    if travel_agent is None:
        from agent import TravelAgent
        travel_agent = TravelAgent()
    return travel_agent


def ensure_event_loop():
    try:
        asyncio.get_event_loop()
    except RuntimeError:
        asyncio.set_event_loop(asyncio.new_event_loop())


def load_json_file(path, default):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        try:
            return json.load(f)
        except json.JSONDecodeError:
            return default


def load_csv_file(path):
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_log(row):
    file_exists = os.path.exists(LOG_FILE)
    with open(LOG_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(LOG_HEADER)
        writer.writerow(row)


def summarise_benchmark(benchmark_rows):
    totals = {}

    for row in benchmark_rows:
        try:
            hallucination_score = float(row.get("hallucination_score", 0))
            response_time = float(row.get("response_time_s", 0))
        except ValueError:
            continue

        constraint_score = row.get("constraint_score", "0/4")
        if "/" in constraint_score:
            constraints_met = int(constraint_score.split("/")[0])
        else:
            constraints_met = 0

        name = row.get("configuration", "Unknown")
        if name not in totals:
            totals[name] = {"count": 0, "hallucination": 0.0, "time": 0.0, "constraints": 0}

        totals[name]["count"] += 1
        totals[name]["hallucination"] += hallucination_score
        totals[name]["time"] += response_time
        totals[name]["constraints"] += constraints_met

    summary = {}
    for name, total in totals.items():
        count = total["count"]
        summary[name] = {
            "count": count,
            "avg_hallucination": round(total["hallucination"] / count, 3),
            "avg_time_s": round(total["time"] / count, 2),
            "avg_constraint": round(total["constraints"] / count, 2),
        }
    return summary


def summarise_feedback(feedback_entries):
    summary = {}

    for mode in ["llm_only", "with_search"]:
        mode_entries = []
        for entry in feedback_entries:
            if entry.get("mode") == mode:
                mode_entries.append(entry)

        if not mode_entries:
            continue

        summary[mode] = {"count": len(mode_entries)}
        average_sum = 0

        for dimension in RATING_DIMENSIONS:
            rating_sum = 0
            for entry in mode_entries:
                rating_sum += entry.get("ratings", {}).get(dimension, 0)
            average = round(rating_sum / len(mode_entries), 2)
            summary[mode][dimension] = average
            average_sum += average

        summary[mode]["overall"] = round(average_sum / len(RATING_DIMENSIONS), 2)

    return summary


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/plan", methods=["POST"])
def plan():
    data = request.get_json(force=True)
    answers = data.get("answers", [])
    use_tavily = data.get("use_tavily", True)

    if len(answers) < 5:
        return jsonify({"error": "Please provide all 5 answers."}), 400

    try:
        ensure_event_loop()
        agent = get_agent()
        start = time.time()

        if use_tavily:
            itinerary = agent.plan_trip(answers)
        else:
            import agent as agent_module
            original_client = agent_module.tavily_client
            agent_module.tavily_client = None
            try:
                itinerary = agent.plan_trip(answers)
            finally:
                agent_module.tavily_client = original_client

        elapsed = round(time.time() - start, 2)

        if use_tavily:
            mode = "with_search"
        else:
            mode = "llm_only"

        if itinerary.startswith("Invalid input"):
            return jsonify({"itinerary": itinerary, "mode": mode, "response_time": elapsed})

        hallucination = agent.check_hallucination(itinerary)
        destination = answers[0].split(" in ")[0]
        constraints = agent.check_constraints(
            itinerary,
            destination=destination,
            duration=answers[1],
            budget=answers[2],
            interests=answers[4]
        )

        write_log([
            datetime.now().isoformat(), destination, answers[3],
            answers[1], answers[2], answers[4], mode, elapsed,
            hallucination["hallucination_score"],
            hallucination.get("issues", ""),
            constraints["score"],
            constraints.get("destination_met", False),
            constraints.get("duration_met", False),
            constraints.get("budget_met", False),
            constraints.get("interests_met", False),
            hallucination.get("critic_model", "gemini")
        ])

        return jsonify({
            "itinerary": itinerary,
            "mode": mode,
            "response_time": elapsed,
            "hallucination": hallucination,
            "constraints": constraints,
        })

    except Exception as e:
        logger.error(f"Error in /plan: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/feedback", methods=["POST"])
def feedback():
    data = request.get_json(force=True)

    ratings = {}
    for dimension in RATING_DIMENSIONS:
        ratings[dimension] = data.get(dimension, 0)

    entry = {
        "timestamp": datetime.now().isoformat(),
        "destination": data.get("destination", ""),
        "mode": data.get("mode", ""),
        "ratings": ratings,
        "comment": data.get("comment", ""),
    }

    all_feedback = load_json_file(FEEDBACK_FILE, [])
    all_feedback.append(entry)

    with open(FEEDBACK_FILE, "w", encoding="utf-8") as f:
        json.dump(all_feedback, f, indent=2)

    return jsonify({"message": "Feedback saved!", "total": len(all_feedback)})


@app.route("/results")
def results_dashboard():
    benchmark_rows = load_csv_file(BENCHMARK_FILE)
    live_logs = load_csv_file(LOG_FILE)
    feedback_entries = load_json_file(FEEDBACK_FILE, [])
    guardrail_data = load_json_file(GUARDRAIL_FILE, {})

    return jsonify({
        "benchmark_summary": summarise_benchmark(benchmark_rows),
        "feedback_summary": summarise_feedback(feedback_entries),
        "guardrail_summary": {
            "accuracy": guardrail_data.get("accuracy", "Not run yet"),
            "precision": guardrail_data.get("precision", "Not run yet"),
            "recall": guardrail_data.get("recall", "Not run yet"),
            "f1": guardrail_data.get("f1", "Not run yet"),
            "timestamp": guardrail_data.get("timestamp", ""),
        },
        "total_live_queries": len(live_logs),
        "total_benchmark_runs": len(benchmark_rows),
        "total_feedback_entries": len(feedback_entries),
    })


if __name__ == "__main__":
    debug_mode = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    app.run(debug=debug_mode, port=5000)
