import csv
import json
import os
import sys
import time
from copy import deepcopy
from datetime import datetime

sys.path.insert(0, os.path.dirname(__file__))

from dotenv import load_dotenv
load_dotenv()

from agent import TravelAgent, make_search_context
import agent as agent_module
from evaluation import rule_checks

PAUSE_BETWEEN_TRIPS_SECONDS = 5

CSV_HEADER = [
    "timestamp", "system", "destination", "nationality", "duration_days",
    "budget_eur", "interests", "response_time_s", "search_time_s",
    "problems_found", "revised",
    "hallucination_score", "hallucination_issues", "critic_model",
    "claims_total", "claims_supported", "claims_contradicted", "claims_not_found",
    "factual_accuracy", "hallucination_rate", "judge_model",
    "constraint_score", "destination_met", "duration_met", "budget_met", "interests_met",
    "day_count", "duration_ok", "budget_sum", "budget_ok", "flights_line_ok", "rule_score"
]

TEST_QUERIES = [
    {"destination": "Tokyo", "dates": "June 2027", "duration": "7", "budget": "1500",
     "nationality": "Indian", "interests": "Culture and Food"},
    {"destination": "Paris", "dates": "July 2027", "duration": "5", "budget": "1200",
     "nationality": "Indian", "interests": "Art and History"},
    {"destination": "Bali", "dates": "August 2027", "duration": "7", "budget": "1000",
     "nationality": "Indian", "interests": "Beaches and Nature"},
    {"destination": "Berlin", "dates": "September 2027", "duration": "4", "budget": "800",
     "nationality": "Indian", "interests": "Architecture and Food"},
    {"destination": "Sydney", "dates": "October 2027", "duration": "6", "budget": "2000",
     "nationality": "Indian", "interests": "Nature and Adventure"},
    {"destination": "Tbilisi", "dates": "May 2027", "duration": "6", "budget": "500",
     "nationality": "Indian", "interests": "Food and Culture"},
    {"destination": "Thimphu", "dates": "April 2027", "duration": "7", "budget": "1200",
     "nationality": "Indian", "interests": "Nature and Culture"},
    {"destination": "Zanzibar", "dates": "June 2027", "duration": "5", "budget": "600",
     "nationality": "Indian", "interests": "Beaches and Food"},
    {"destination": "Ulaanbaatar", "dates": "July 2027", "duration": "5", "budget": "600",
     "nationality": "Indian", "interests": "Culture and Adventure"},
    {"destination": "Faroe Islands", "dates": "August 2027", "duration": "4", "budget": "700",
     "nationality": "Indian", "interests": "Nature and Adventure"},
]

SYSTEMS = ["LLM_Only", "LLM_With_Retrieval", "Single_Agent", "Verification_Revision"]


def make_answers(query):
    return [
        f"{query['destination']} in {query['dates']}",
        query["duration"],
        query["budget"],
        query["nationality"],
        query["interests"]
    ]


def generate_all_systems(agent, query):
    state = agent.make_state(make_answers(query))

    start = time.time()
    state = agent.search_info(state)
    search_time = round(time.time() - start, 2)
    evidence_results = state["search_results"]
    search_context = make_search_context(evidence_results)

    outputs = {}

    llm_only_state = deepcopy(state)
    llm_only_state["search_results"] = {}
    start = time.time()
    llm_only_state = agent.generate_itinerary(llm_only_state)
    outputs["LLM_Only"] = {
        "itinerary": llm_only_state["itinerary"],
        "time": round(time.time() - start, 2),
        "problems_found": 0,
        "revised": False,
    }

    retrieval_state = deepcopy(state)
    start = time.time()
    retrieval_state = agent.generate_itinerary(retrieval_state)
    retrieval_time = round(time.time() - start, 2)
    outputs["LLM_With_Retrieval"] = {
        "itinerary": retrieval_state["itinerary"],
        "time": search_time + retrieval_time,
        "problems_found": 0,
        "revised": False,
    }

    single_state = deepcopy(state)
    start = time.time()
    single_state = agent.generate_itinerary(single_state, self_check=True)
    outputs["Single_Agent"] = {
        "itinerary": single_state["itinerary"],
        "time": search_time + round(time.time() - start, 2),
        "problems_found": 0,
        "revised": False,
    }

    start = time.time()
    draft = retrieval_state["itinerary"]
    problems = agent.verify_itinerary(draft, search_context)
    final_text = draft
    revised = False
    if problems:
        final_text = agent.revise_itinerary(draft, problems, search_context)
        revised = True
    outputs["Verification_Revision"] = {
        "itinerary": final_text,
        "time": search_time + retrieval_time + round(time.time() - start, 2),
        "problems_found": len(problems),
        "revised": revised,
    }

    return outputs, search_time, evidence_results


def evaluate(agent, query, itinerary, evidence_text):
    hallucination = agent.check_hallucination(itinerary)
    claims = agent.judge_claims(itinerary, evidence_text)
    constraints = agent.check_constraints(
        itinerary,
        destination=query["destination"],
        duration=query["duration"],
        budget=query["budget"],
        interests=query["interests"]
    )
    rules = rule_checks(itinerary, query["duration"], query["budget"])
    return hallucination, claims, constraints, rules


def make_row(system, query, output, search_time, hallucination, claims, constraints, rules):
    return [
        datetime.now().isoformat(), system, query["destination"], query["nationality"],
        query["duration"], query["budget"], query["interests"],
        round(output["time"], 2), search_time,
        output["problems_found"], output["revised"],
        hallucination["hallucination_score"], hallucination.get("issues", ""),
        hallucination.get("critic_model", "gemini"),
        claims["claims_total"], claims["claims_supported"],
        claims["claims_contradicted"], claims["claims_not_found"],
        claims["factual_accuracy"], claims["hallucination_rate"], claims["judge_model"],
        constraints["score"], constraints.get("destination_met", False),
        constraints.get("duration_met", False), constraints.get("budget_met", False),
        constraints.get("interests_met", False),
        rules["day_count"], rules["duration_ok"], rules["budget_sum"],
        rules["budget_ok"], rules["flights_line_ok"], rules["rule_score"]
    ]


def run_benchmark(label, limit):
    if agent_module.tavily_client is None:
        print("Tavily is not available. Check TAVILY_API_KEY in the .env file.")
        return

    output_csv = os.path.join(os.path.dirname(__file__), f"benchmark_{label}.csv")
    output_json = os.path.join(os.path.dirname(__file__), f"benchmark_{label}_itineraries.json")

    agent = TravelAgent()
    queries = TEST_QUERIES[:limit]

    print("=" * 60)
    print("UNISYS BENCHMARK - four systems")
    print(f"Systems      : {', '.join(SYSTEMS)}")
    print(f"Destinations : {len(queries)}")
    print(f"Tavily use   : about {len(queries) * 10} credits")
    print(f"Output       : {output_csv}")
    print("=" * 60)

    saved_itineraries = []

    with open(output_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(CSV_HEADER)

        for number, query in enumerate(queries, start=1):
            print(f"\n[{number}/{len(queries)}] {query['destination']}")
            try:
                outputs, search_time, evidence_results = generate_all_systems(agent, query)
            except Exception as e:
                print(f"  ERROR while generating: {e}")
                continue

            evidence_text = make_search_context(evidence_results, per_category=3)
            if evidence_text == "":
                print("  WARNING: the search returned no results for this trip.")

            for system in SYSTEMS:
                output = outputs[system]
                try:
                    hallucination, claims, constraints, rules = evaluate(
                        agent, query, output["itinerary"], evidence_text
                    )
                    row = make_row(system, query, output, search_time,
                                   hallucination, claims, constraints, rules)
                    writer.writerow(row)
                    f.flush()
                    print(f"  {system:22s} {output['time']:6.1f}s  accuracy={claims['factual_accuracy']}  "
                          f"hallucination_rate={claims['hallucination_rate']}  rules={rules['rule_score']}")
                except Exception as e:
                    print(f"  {system:22s} ERROR while evaluating: {e}")

                saved_itineraries.append({
                    "system": system,
                    "destination": query["destination"],
                    "itinerary": output["itinerary"],
                })

            with open(output_json, "w", encoding="utf-8") as json_file:
                json.dump(saved_itineraries, json_file, ensure_ascii=False, indent=2)

            time.sleep(PAUSE_BETWEEN_TRIPS_SECONDS)

    print("\n" + "=" * 60)
    print("BENCHMARK COMPLETE")
    print(f"Results saved to {output_csv}")
    print("=" * 60)


if __name__ == "__main__":
    label = "main"
    limit = len(TEST_QUERIES)
    if len(sys.argv) > 1:
        label = sys.argv[1]
    if len(sys.argv) > 2:
        limit = int(sys.argv[2])
    run_benchmark(label, limit)
