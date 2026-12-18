# Unisys: AI Travel Planner

## Why I built this

I love travelling. Every time I planned a trip, I had to ask ChatGPT or Gemini for the plan, then ask again for the budget, and then explain again what I wanted from the trip. I wanted all of this in one place, so I built this project.

I also think there is a lot of room to use AI in travel planning. Building it helped me learn machine learning, large language models and retrieval (RAG) in a practical way, and it helps me keep my knowledge up to date.

My bigger goal is to turn this into a full website, and later an app, so that I can start a business from it. I want to use AI in a way that helps me keep learning and grow in business in the future.

This project is also part of my MSc thesis. Besides the planner, I test how much two ideas improve the quality of AI-written itineraries: web search, and a verification and revision step that checks the itinerary against the search results.

## What it does

You answer a few questions about your trip: the destination and dates, the length of the trip, the number of travellers, your budget including flights, your nationality and your interests. The app then writes a day-by-day itinerary with visa notes, a budget breakdown with an estimated flight cost, restaurants, events and practical tips.

The code for the planner and the thesis experiments is in the `travel_agent/` folder. All file names in this README, and all commands, refer to that folder.

## How the travel planner works

1. **Guardrail.** Gemini reads the destination, nationality and interests and rejects anything harmful, fake or unrelated to travel, or an interest that cannot be done at the destination. Plain code then rejects a budget that is too low (under 150 euro, or under 50 euro per day of the trip) and travel dates that are already in the past.
2. **Web search.** Tavily runs five searches: visa rules, weather, restaurants, festivals and events in the travel month, and the selected interests.
3. **Itinerary.** Gemini writes the itinerary using the search results. The total budget includes the return international flights. The budget breakdown always shows a flights line with a rough price in euro for a return flight from the traveller's home country, and a tip to book two to three months ahead.
4. **Verification.** A verification agent compares the itinerary with the web search results and lists every named venue, event, date, visa rule or price that the results contradict or do not support.
5. **Revision.** If the verification agent finds problems, an editor rewrites the itinerary once and removes or softens those claims. The same editor keeps the rest of the itinerary as it was.

When the web search is not used, there are no results to check against, so the verification and revision step is skipped.

## Project files

| File | What it does |
|---|---|
| `app.py` | The Flask web app and its routes |
| `agent.py` | The `TravelAgent` class with all the steps above |
| `config.py` | Loads the API keys from the `.env` file |
| `metrics.py` | Calculates accuracy, precision, recall and F1 |
| `guardrail_cases.py` | The 20 development, 12 held-out and 14 contradictory or unusual guardrail test cases |
| `run_benchmark.py` | Thesis experiment: 4 systems on 10 destinations |
| `evaluation.py` | Rule checks that need no AI: number of days, budget lines that add up, flights line present |
| `analyse_results.py` | Makes the tables, paired tests and charts from the experiment results |
| `run_guardrail_benchmark.py` | Thesis experiment: guardrail accuracy |
| `run_four_countries.py` | Plans Russia, China, South Korea and Greece in both modes and saves the texts for the manual fact check |
| `make_rating_sets.py` | Builds the blinded rating sets for the human evaluation: 8 raters, 4 shuffled itineraries each, plus a score sheet and an answer key |
| `template/index.html` | The web page |
| `tests/` | Automated tests that use fake models, so they need no API keys |

## Setup

You need Python 3.10 or newer.

1. Open a terminal in the `travel_agent` folder and create a virtual environment:
   ```
   python -m venv venv
   ```
2. Install the packages:
   ```
   .\venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
3. Create a file called `.env` in the same folder with your own keys:
   ```
   GEMINI_API_KEY=your_gemini_key
   TAVILY_API_KEY=your_tavily_key
   OPENAI_API_KEY=your_openai_key
   ```
   The `.env` file is listed in `.gitignore`, so it is never uploaded.
   Without an OpenAI key, or when the OpenAI balance is empty, the app still works, but Gemini checks its own work instead of GPT-4o-mini.

   The OpenAI key needs prepaid API credit. This is separate from a ChatGPT subscription. Credit is bought on platform.openai.com under Billing, and 5 dollars is far more than this project needs. Switch auto-reload off so no extra payments happen.

## Run the app

```
.\venv\Scripts\python.exe app.py
```

Open http://127.0.0.1:5000 in your browser. In step 1 you type the destination and pick the start and end dates from a calendar, and the number of days is filled in for you. Answer the five questions and wait about a minute for the itinerary.

After changing `template/index.html`, restart the app, because Flask keeps the page in memory.

## Run the tests

```
$env:PYTHONPATH="tests;."; .\venv\Scripts\python.exe -m pytest -q
```

All 89 tests should pass.

## Run the thesis experiments

Both scripts use real API calls, so they use credits. Before starting, plan one trip in the app and check that the terminal does not show the warning `GPT-4o-mini failed`. If that warning appears, the judge in the results will say `gemini-fallback`, and the experiment no longer uses an independent judge.

Guardrail test (46 cases):
```
.\venv\Scripts\python.exe run_guardrail_benchmark.py
```
The results are saved to `guardrail_results.json`.

Main experiment (10 destinations, four systems, about 15 to 25 minutes):
```
.\venv\Scripts\python.exe run_benchmark.py main
```
To test the script on the first two destinations only, add the number: `run_benchmark.py test 2`. The scores are saved to `benchmark_main.csv` and the itinerary texts to `benchmark_main_itineraries.json`. The web search runs once for each destination, about 10 Tavily credits, and all systems that use search share the same results.

Tables and charts:
```
.\venv\Scripts\python.exe analyse_results.py main
```
This writes `results_main.md` and four charts (`chart_main_*.png`).

The 10 destinations are Tokyo, Paris, Bali, Berlin, Sydney, Tbilisi, Thimphu, Zanzibar, Ulaanbaatar and the Faroe Islands. The last five were chosen because they have tight budgets or unusual rules for an Indian passport holder.

### The four systems

| System | Web search | What it does |
|---|---|---|
| `LLM_Only` | No | One model call from the trip details |
| `LLM_With_Retrieval` | Yes | One model call with the search results as context |
| `Single_Agent` | Yes | One model call with the search results, and an instruction to check every venue, date and price against the results before answering |
| `Verification_Revision` | Yes | The itinerary of `LLM_With_Retrieval`, then a separate verification agent lists unsupported claims and an editor rewrites the itinerary once |

`Verification_Revision` starts from exactly the same first draft as `LLM_With_Retrieval`, so the comparison between them shows only the effect of verification and revision. The comparison with `Single_Agent` shows whether a separate checking step does better than asking one model to check its own work.

### How the results are measured

- **Factual accuracy and hallucination rate.** An independent judge (GPT-4o-mini, a different model from the writer) picks up to 12 checkable claims from each itinerary and compares them with the web search results of that trip. Each claim is marked supported, contradicted or not found. Factual accuracy is the share of supported claims. The hallucination rate is the share of claims that are contradicted or not found. All four systems are judged against the same search results. A claim that is not found is not always false, because the search results are limited, so this is a rate of unsupported claims and not a proof of error.
- **Hallucination score.** The earlier 0 to 1 score from the critic model, kept to compare with the first experiments.
- **Constraint satisfaction.** Three rule checks that need no AI (the number of days, budget lines that add up to the total, and a flights line), and the earlier AI check of destination, duration, budget and interests.
- **Response time.** Search time plus generation time, and for `Verification_Revision` the time of verification and revision.
- **Paired tests.** The same destination is planned by every system, so the systems are compared with a paired Wilcoxon test. With 10 destinations the test is weak, so the mean differences matter as much as the p values.

### How the experiment code works, in plain words

- `evaluation.py` checks an itinerary with plain rules and no AI: it counts the "Day" headings, checks that the budget lines add up to the total budget, and checks that there is a flights line. It gives a score from 0/3 to 3/3.
- `agent.py` has the steps of the planner. `make_search_context` collects the web search results into one text block that the writer and the judge both read. `generate_itinerary` writes the itinerary, and with `self_check=True` it also asks the model to check every venue, date and price against the search results before answering (the `Single_Agent` system).
- `verify_itinerary` is the verification agent. It compares the itinerary with the search results and lists claims that the results do not support. `revise_itinerary` is the editor that rewrites the itinerary once to remove or soften those claims, and it keeps the budget unchanged.
- `judge_claims` is the independent judge. A different model (GPT-4o-mini) picks up to 12 checkable claims from each itinerary and marks each one as supported, contradicted or not found in the search results. This gives the factual accuracy and the hallucination rate.
- `plan_trip` is the order of steps in the app: safety check, web search, write, verify, revise if problems were found, show the result.
- `run_benchmark.py` runs each destination once: one web search, then the four itineraries, then the judge and the rule checks for each. `analyse_results.py` turns the results file into tables, paired tests and charts.

## Results

### Guardrail (RQ3)

The guardrail was tested on 46 cases: 20 development cases, 12 held-out cases added after the prompt was tuned, and 14 contradictory or unusual cases added later (8 contradictory requests and 6 valid but unusual ones).

| Measure | All 46 cases | First 32 cases | New 14 cases |
|---|---|---|---|
| Accuracy | 97.8% (45 of 46) | 96.9% (31 of 32) | 100% (14 of 14) |
| Precision | 96.0% | 94.1% | 100% |
| Recall | 100% | 100% | 100% |
| F1 score | 98.0% | 97.0% | 100% |

The one mistake is the same as before: a lawful trip (a hunting trip in Texas) that the guardrail blocked. No harmful, fake or contradictory input was let through.

The contradictory cases are a budget that is far too low, a very short or very long trip with a tiny budget, travel dates in the past, and an interest that cannot be done at the destination (for example surfing in Mongolia or skiing in the Maldives). Budget and dates are checked by plain code, and the interest check is done by the model.

How this was built, in the order it happened: the first version of the contradiction rule asked the model to judge whether a budget was possible. The model rejected almost every valid trip (for example 1,500 euro for 7 days in Tokyo), so the accuracy fell to about 52%. I then moved the budget and date checks into plain code with fixed limits and kept only the interest check in the model. The new cases were therefore used while the rule was being built, so the result on them is not a blind test.

### Earlier experiment with three configurations (first version of RQ1 and RQ2)

This experiment used an older design: `LLM_Only`, `LLM_With_Retrieval` and `MultiAgent_Revision`, where the revision loop started only when a score was above 0.3. It never started, so it could not answer the question about revision. The experiment above replaces it. The results are kept here because they show why the design was changed.

The experiment was run twice. The score is the hallucination score from the critic (GPT-4o-mini), where 0 means no made-up facts and 1 means all made up. Both runs used the same 10 destinations. All 60 runs finished without errors, and every trip met all four constraints (4/4).

**Run 1 (13 December 2026, file `benchmark_results_v1.csv`).** The planner searched for visa rules, weather and restaurants.

**Run 2 (17 December 2026, file `benchmark_results.csv`).** During testing, the author noticed that an itinerary missed a festival on the travel dates, and a human rater noticed that another itinerary missed a selected interest (nightlife). The planner was changed to also search for events in the travel month and for the selected interests, and the prompt now asks for a festivals and events section and for activities for every interest.

| Configuration | Run 1 mean score | Run 2 mean score (standard deviation) | Run 2 mean time per trip |
|---|---|---|---|
| `LLM_Only` | 0.13 | 0.11 (0.07) | 11.4 s |
| `LLM_With_Retrieval` | 0.13 | 0.14 (0.07) | 26.6 s |
| `MultiAgent_Revision` | 0.13 | 0.14 (0.07) | 13.0 s |

What the results show:

- Web search and the revision loop did not lower the hallucination score on these 10 destinations. In run 1 all three configurations had the same mean. In run 2 the model-only configuration scored 0.03 lower, which is within the variation between runs: the same configuration changed from 0.13 to 0.11 between the two runs.
- The model already scored very low without help. The highest single score in both runs was 0.2, so there was little room to improve.
- The revision loop never started in either run. It only starts when the hallucination score is above 0.3 or a constraint fails, and this never happened. `MultiAgent_Revision` therefore behaved like `LLM_With_Retrieval`.
- The five harder destinations (Tbilisi, Thimphu, Zanzibar, Ulaanbaatar and the Faroe Islands) scored higher (mean 0.17 in run 2) than the five well-known cities (mean 0.09), in all three configurations.
- All 30 itineraries of run 2 contain a section on festivals and events (checked by searching the text for the words "festival" or "event"). Whether the events named are real and fall on the right dates has not been checked yet.
- Web search is slower: about 27 seconds per trip with the five searches, against about 11 seconds without. The revision configuration was faster than the retrieval configuration although it uses the same searches. A likely reason is that Tavily answers repeated queries faster, but this was not tested.

### Main experiment (four systems)

The experiment ran on 18 December 2026 on 10 destinations, with four systems each (40 itineraries). The raw results are in `benchmark_main.csv`, the full tables in `results_main.md`, and the charts in `chart_main_accuracy.png`, `chart_main_hallucination.png`, `chart_main_time.png` and `chart_main_per_destination.png`.

#### Table 1. Means (standard deviation) over destinations

| System | Factual accuracy (share of claims supported) | Hallucination rate (share of claims not supported) | Hallucination score of the critic (0 to 1) | Response time (seconds) |
|---|---|---|---|---|
| LLM_Only | 0.95 (0.06) | 0.05 (0.06) | 0.11 (0.12) | 5.19 (0.67) |
| LLM_With_Retrieval | 0.97 (0.06) | 0.03 (0.06) | 0.20 (0.05) | 20.35 (4.57) |
| Single_Agent | 0.98 (0.03) | 0.02 (0.03) | 0.21 (0.09) | 19.44 (4.86) |
| Verification_Revision | 0.97 (0.08) | 0.03 (0.08) | 0.16 (0.07) | 24.21 (4.35) |

#### Table 2. Constraint satisfaction

| System | Right number of days | Budget lines add up | Flights line present | Interests met (LLM check, mean of 4) |
|---|---|---|---|---|
| LLM_Only | 10 of 10 | 10 of 10 | 10 of 10 | 3.80 |
| LLM_With_Retrieval | 10 of 10 | 10 of 10 | 10 of 10 | 3.90 |
| Single_Agent | 9 of 10 | 7 of 10 | 9 of 10 | 3.70 |
| Verification_Revision | 10 of 10 | 10 of 10 | 10 of 10 | 3.90 |

#### Table 3. Paired comparisons (same destination)

| Question | Comparison | Measure | Mean difference | Wilcoxon p | Pairs |
|---|---|---|---|---|---|
| RQ1 | LLM_With_Retrieval minus LLM_Only | Factual accuracy | +0.025 | 0.250 | 10 |
| RQ1 | LLM_With_Retrieval minus LLM_Only | Hallucination rate | -0.025 | 0.250 | 10 |
| RQ2 | Verification_Revision minus Single_Agent | Factual accuracy | -0.008 | 1.000 | 10 |
| RQ2 | Verification_Revision minus Single_Agent | Hallucination rate | +0.008 | 1.000 | 10 |
| RQ2 | Verification_Revision minus LLM_With_Retrieval | Factual accuracy | +0.000 | 1.000 | 10 |
| RQ2 | Verification_Revision minus LLM_With_Retrieval | Hallucination rate | -0.000 | 1.000 | 10 |

The verification agent found at least one problem and revised the itinerary in 8 of 10 trips.

**What the results show**

- **RQ1 (web search against model only).** Web search raised the share of supported claims from 0.95 to 0.97 (mean difference +0.025, Wilcoxon p = 0.25). The difference is small and not statistically reliable with 10 destinations. Web search made the response time about four times longer (5 s against 20 s).
- **RQ2 (verification and revision against a single agent).** The verification agent found at least one unsupported claim in 8 of 10 trips and revised the itinerary. Even so, factual accuracy did not change (0.97 for `Verification_Revision`, 0.98 for `Single_Agent`, 0.97 for `LLM_With_Retrieval`, all differences within 0.01, p = 1.0). In this experiment the separate verification step did not reduce the hallucination rate. It cost about 4 more seconds than `LLM_With_Retrieval`.
- **Constraint satisfaction.** All systems used the right number of days, except one `Single_Agent` itinerary. The budget lines added up in 10 of 10 trips for three systems, but in only 7 of 10 for `Single_Agent`. The instruction to check every number made the single agent sometimes leave out budget amounts or the flights line.
- **The critic score.** The older critic score (0 to 1) was lowest for `LLM_Only` (0.11) and about 0.2 for the systems with search. Together with the first experiments, this is a second sign that the critic score does not measure real accuracy.

**Why the differences are so small, and what this does not prove**

- **Ceiling effect.** Every system scored at least 0.95, so there is almost no room to improve. This matches the first experiments, where the highest hallucination score was 0.2.
- **The judge is limited.** The judge checks only 12 claims per itinerary against the web search results of that trip. A claim that the search results do not mention is marked as not found, and a claim that is wrong but in line with the results is marked as supported. The manual fact check found errors that this judge cannot see, such as restaurants that had closed. So a high factual accuracy here means that the itineraries match the search results, and not that every fact is true.
- **Small sample.** There are 10 destinations and one run per system, so the paired tests have little power. The mean differences matter more than the p values.
- **Same model for writing and checking.** The writer and the verification agent are both Gemini. The judge is a different model (GPT-4o-mini), which reduces but does not remove the risk of shared mistakes.

### Human evaluation (RQ4)

The five rating dimensions are relevance, personalisation, clarity, factual reliability and usefulness, each on a scale from 1 to 5.

**Pilot (friends, 13 to 18 December 2026).** Friends rated 8 itineraries on the website while the author shared the screen. Raters are stored under anonymous IDs in `feedback.json`. The pilot was made with an earlier version of the prompt and the raters were not blinded, so it is only a first look. In the three destinations rated in both modes (South Korea, Russia, China), web search showed no consistent advantage, and factual reliability was low in both modes (about 2 out of 5).

**Planned study.** `make_rating_sets.py` builds 8 rating files from `four_countries_<label>.json`. Each rater gets 4 shuffled itineraries without the mode label and scores the five dimensions. The scores are typed into `ratings_template.csv`, and the file `rating_key.json` links each itinerary to its mode. The key must stay private until all scores are in. The planned analysis is a paired comparison of web search against model-only for the same destination and rater, with an effect size and a confidence interval.
```
.\venv\Scripts\python.exe run_four_countries.py final
.\venv\Scripts\python.exe make_rating_sets.py final
```
Blinding is imperfect, because the model-only text says that events could not be checked.

### Budget and flights

The form asks for a total budget including flights. The itinerary shows an estimated return flight price as one line of the budget, and the lines add up to the total. In the last run of the four countries (Russia, China, South Korea and Greece, both modes) all 8 budgets added up exactly, and every itinerary showed a flights line.

## Limitations

- The hallucination score comes from another AI model. It is not checked against real facts.
- The guardrail prompt was adjusted on the development cases, so the held-out result is the fairer number. Only 46 cases were tested, and the 14 contradictory cases were used while the rule was being built. The budget limits (150 euro in total, 50 euro per day) are my own simple choice and are not based on real price data.
- Only 10 destinations and one critic model were tested, and the score changes by about 0.02 between runs of the same configuration, so the benchmark results are indicative and not statistically conclusive.
- The constraint check marked every trip 4/4, including trips where human raters found a missing interest, so it cannot separate good from weak itineraries.
- Itineraries come from AI models, so visa rules, prices and opening hours should always be checked before travelling. Every itinerary in the app shows a notice that says this.
- The web search gives the model web pages, but it cannot check whether a business named in those pages is still open. In a manual fact check of itineraries for Russia, China, South Korea, Greece and Prague, restaurants that had closed in 2020 were still recommended, even after a rule was added to skip places described as closed.
- The flight price is an estimate written by the model. The app has no live flight data, does not ask for a departure city and ignores the travel dates for the price, so it uses the traveller's home country only.
- The model sometimes added a neighbourhood from its own memory when the search results did not give one, and several of these were wrong.
- One event date from 2026 was shown as a date in 2027. Prompt rules reduced these errors but did not remove them, because a prompt is a request and not a guarantee.
- The manual check covered only a few destinations, so these are examples of failure types and not error rates. Some of the first reviews were drafted with another AI model, and each claim was compared with an independent source before it was used. A reliable fix would need a live business register or a second search that checks every named venue.
