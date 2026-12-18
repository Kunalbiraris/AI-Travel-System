import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))

from dotenv import load_dotenv
load_dotenv()

from agent import TravelAgent
import agent as agent_module

PAUSE_BETWEEN_RUNS_SECONDS = 5

TRIPS = [
    {"destination": "Russia", "dates": "June 2027", "duration": "8", "budget": "2000",
     "nationality": "Indian", "interests": "Culture, Food and Nightlife"},
    {"destination": "China", "dates": "May 2027", "duration": "10", "budget": "3000",
     "nationality": "Indian", "interests": "Culture, Food and Nightlife"},
    {"destination": "South Korea", "dates": "April 2027", "duration": "8", "budget": "2500",
     "nationality": "Indian", "interests": "Culture, Food and Nightlife"},
    {"destination": "Greece", "dates": "4 September 2027 to 22 September 2027", "duration": "19", "budget": "4000",
     "nationality": "Indian", "interests": "Beaches, Culture and Food"},
]

MODES = [
    {"name": "LLM_Only", "use_tavily": False},
    {"name": "With_Web_Search", "use_tavily": True},
]


def get_label():
    if len(sys.argv) > 1:
        return sys.argv[1]
    return "after"


def plan_one_trip(agent, trip, use_tavily):
    answers = [
        f"{trip['destination']} in {trip['dates']}",
        trip["duration"],
        trip["budget"],
        trip["nationality"],
        trip["interests"],
    ]

    original_tavily = agent_module.tavily_client
    if not use_tavily:
        agent_module.tavily_client = None

    try:
        start = time.time()
        itinerary = agent.plan_trip(answers, use_revision=False)
        seconds = round(time.time() - start, 1)
    finally:
        agent_module.tavily_client = original_tavily

    return itinerary, seconds


def save_files(records, label):
    folder = os.path.dirname(__file__)
    json_path = os.path.join(folder, f"four_countries_{label}.json")
    markdown_path = os.path.join(folder, f"four_countries_{label}.md")

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2, ensure_ascii=False)

    with open(markdown_path, "w", encoding="utf-8") as f:
        for record in records:
            f.write(f"# {record['destination']} - {record['mode']}\n\n")
            f.write(f"Dates: {record['dates']} | Days: {record['duration_days']} | ")
            f.write(f"Budget: {record['budget_eur']} euro | Interests: {record['interests']}\n\n")
            f.write(record["itinerary"])
            f.write("\n\n---\n\n")

    return json_path, markdown_path


def run_four_countries():
    label = get_label()
    agent = TravelAgent()
    total = len(TRIPS) * len(MODES)
    records = []
    number = 0

    print(f"Running {total} trips with label '{label}'")

    for trip in TRIPS:
        for mode in MODES:
            number += 1
            print(f"[{number}/{total}] {trip['destination']} - {mode['name']}...", end=" ", flush=True)

            itinerary = ""
            seconds = 0
            try:
                itinerary, seconds = plan_one_trip(agent, trip, mode["use_tavily"])
                print(f"done in {seconds}s")
            except Exception as error:
                print(f"ERROR: {error}")
                itinerary = f"ERROR: {error}"

            records.append({
                "destination": trip["destination"],
                "mode": mode["name"],
                "dates": trip["dates"],
                "duration_days": trip["duration"],
                "budget_eur": trip["budget"],
                "interests": trip["interests"],
                "seconds": seconds,
                "itinerary": itinerary,
            })

            json_path, markdown_path = save_files(records, label)
            time.sleep(PAUSE_BETWEEN_RUNS_SECONDS)

    print("Finished.")
    print(f"Readable file: {markdown_path}")
    print(f"Data file    : {json_path}")


if __name__ == "__main__":
    run_four_countries()
