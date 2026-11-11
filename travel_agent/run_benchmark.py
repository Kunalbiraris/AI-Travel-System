import csv
import time
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(__file__))

from dotenv import load_dotenv
load_dotenv()

from agent import TravelAgent
import agent as agent_module

TEST_QUERIES = [
    {'destination': 'Tokyo',  'dates': 'June 2025',     'duration': '7', 'budget': '1500', 'nationality': 'Indian', 'interests': 'Culture and Food'},
    {'destination': 'Paris',  'dates': 'July 2025',     'duration': '5', 'budget': '1200', 'nationality': 'Indian', 'interests': 'Art and History'},
    {'destination': 'Bali',   'dates': 'August 2025',   'duration': '7', 'budget': '1000', 'nationality': 'Indian', 'interests': 'Beaches and Nature'},
    {'destination': 'Berlin', 'dates': 'September 2025','duration': '4', 'budget': '800',  'nationality': 'Indian', 'interests': 'Architecture and Food'},
    {'destination': 'Sydney', 'dates': 'October 2025',  'duration': '6', 'budget': '2000', 'nationality': 'Indian', 'interests': 'Nature and Adventure'},
]

CONFIGURATIONS = [
    {'name': 'LLM_Only',            'use_tavily': False},
    {'name': 'LLM_With_Retrieval',  'use_tavily': True},
    {'name': 'MultiAgent_Revision', 'use_tavily': True},
]

def run_benchmark():
    output_file = os.path.join(os.path.dirname(__file__), 'benchmark_results.csv')
    agent = TravelAgent()

    print("=" * 60)
    print("UNISYS BENCHMARK - MSc Thesis Experiment")
    print(f"Configurations : {len(CONFIGURATIONS)}")
    print(f"Destinations   : {len(TEST_QUERIES)}")
    print(f"Total runs     : {len(CONFIGURATIONS) * len(TEST_QUERIES)}")
    print(f"Output file    : {output_file}")
    print("=" * 60)

    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow([
            'timestamp', 'configuration', 'destination',
            'nationality', 'duration_days', 'budget_eur', 'interests',
            'response_time_s', 'hallucination_score', 'hallucination_issues',
            'constraint_score', 'destination_met', 'duration_met',
            'budget_met', 'interests_met', 'critic_model'
        ])

        run_num = 0
        for config in CONFIGURATIONS:
            print(f"\n[CONFIG] {config['name']}")
            print("-" * 40)

            for query in TEST_QUERIES:
                run_num += 1
                print(f"  [{run_num}/{len(CONFIGURATIONS)*len(TEST_QUERIES)}] {query['destination']}...", end=' ', flush=True)

                answers = [
                    f"{query['destination']} in {query['dates']}",
                    query['duration'],
                    query['budget'],
                    query['nationality'],
                    query['interests']
                ]

                original_tavily = agent_module.tavily_client
                if not config['use_tavily']:
                    agent_module.tavily_client = None

                try:
                    start = time.time()
                    itinerary = agent.plan_trip(answers)
                    elapsed = round(time.time() - start, 2)

                    hallucination = agent.check_hallucination(itinerary)
                    constraints   = agent.check_constraints(
                        itinerary,
                        destination=query['destination'],
                        duration=query['duration'],
                        budget=query['budget'],
                        interests=query['interests']
                    )

                    writer.writerow([
                        datetime.now().isoformat(),
                        config['name'],
                        query['destination'],
                        query['nationality'],
                        query['duration'],
                        query['budget'],
                        query['interests'],
                        elapsed,
                        hallucination['hallucination_score'],
                        hallucination.get('issues', ''),
                        constraints['score'],
                        constraints.get('destination_met', False),
                        constraints.get('duration_met', False),
                        constraints.get('budget_met', False),
                        constraints.get('interests_met', False),
                        hallucination.get('critic_model', 'gemini')
                    ])
                    f.flush()

                    print(f"OK | {elapsed}s | hallucination={hallucination['hallucination_score']} | constraints={constraints['score']}")

                except Exception as e:
                    print(f"ERROR: {e}")
                    writer.writerow([
                        datetime.now().isoformat(), config['name'],
                        query['destination'], query['nationality'],
                        query['duration'], query['budget'], query['interests'],
                        0, 'ERROR', str(e), '0/4',
                        False, False, False, False, 'N/A'
                    ])
                    f.flush()

                finally:
                    agent_module.tavily_client = original_tavily

                time.sleep(5)  # avoid rate limits

    print("\n" + "=" * 60)
    print("BENCHMARK COMPLETE")
    print(f"Results saved to: {output_file}")
    print("Push this file to GitHub as raw experimental evidence.")
    print("=" * 60)

if __name__ == '__main__':
    run_benchmark()