# Unisys: AI Travel Itinerary Planner

MSc thesis project. A Flask web application that plans a full trip for you. You enter a destination, dates, budget, number of travellers and interests, and it returns a day by day itinerary with visa rules, weather, restaurants, events and a budget that includes the return flights.

I built it because I love travelling and I wanted everything in one place. It is also how I am learning machine learning, large language models and retrieval, and I plan to grow it into a full website and an app.

## How it works

1. A guardrail rejects harmful, fake, irrelevant or contradictory requests.
2. Tavily searches the web for current visa, weather, restaurant, event and interest information.
3. Gemini writes the itinerary from that information.
4. A separate verification agent checks the itinerary against the search results.
5. A revision step corrects the problems the verifier found.

## Thesis research questions

| Question | What was tested |
|---|---|
| RQ1 | Real-time web retrieval compared with an LLM-only system |
| RQ2 | A verification and revision agent compared with a single-agent system |
| RQ3 | Guardrail accuracy on invalid, harmful, irrelevant and contradictory requests |
| RQ4 | Human evaluation of relevance, personalisation, clarity, reliability and usefulness |

## Main results

- Four systems were compared on 10 destinations. Factual accuracy was between 0.95 and 0.98 for every system, and the differences were not statistically significant (paired Wilcoxon tests). The honest conclusion is that this experiment found no measurable gain from retrieval or from verification. The README in `travel_agent` explains why, including the ceiling effect and the small sample.
- The guardrail classified 45 of 46 test cases correctly (accuracy 97.8%, precision 96.0%, recall 100%, F1 98.0%).

## Where everything is

The full documentation, the file table, the experiment instructions, the tables and the limitations are in **[travel_agent/README.md](travel_agent/README.md)**. All the code is in the `travel_agent` folder.

## Run it

From the `travel_agent` folder, with a `.env` file that holds your own Gemini and Tavily keys:

```
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe app.py
```

The `.env` file is never uploaded. Never commit your keys.
