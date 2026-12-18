import logging
from datetime import datetime

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage
from tavily import TavilyClient

import config

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

MONTHS = [
    "January", "February", "March", "April", "May", "June", "July",
    "August", "September", "October", "November", "December"
]

tavily_client = None
if config.TAVILY_API_KEY:
    try:
        tavily_client = TavilyClient(api_key=config.TAVILY_API_KEY)
    except Exception as e:
        logger.error(f"Could not start the Tavily client: {e}")


def get_response_text(response):
    content = response.content

    if isinstance(content, str):
        return content

    parts = []
    for block in content:
        if isinstance(block, dict) and "text" in block:
            parts.append(block["text"])
        else:
            parts.append(str(block))
    return " ".join(parts)


def find_month(dates):
    if not dates:
        return "current"

    words = dates.replace("-", " ").replace("/", " ").replace(",", " ").split()
    for word in words:
        if word.capitalize() in MONTHS:
            return word.capitalize()

    if words:
        return words[0]
    return "current"


def find_year(dates):
    if dates:
        for word in dates.replace("-", " ").replace("/", " ").replace(",", " ").split():
            if word.isdigit() and len(word) == 4 and word.startswith("20"):
                return word
    return str(datetime.now().year)


def check_trip_details(state):
    try:
        duration = int(state.get("duration"))
        budget = float(state.get("budget"))
    except (TypeError, ValueError):
        return "The number of days and the budget must be numbers."

    if budget < 150:
        return "The budget is below 150 euro, which cannot cover a trip with a flight."
    if budget < 50 * duration:
        return "The budget is below 50 euro per day of the trip, which is too low."

    dates = state.get("dates")
    year = int(find_year(dates))
    today = datetime.now()
    if year < today.year:
        return "The travel dates are in the past."
    month = find_month(dates)
    if year == today.year and month in MONTHS:
        if MONTHS.index(month) + 1 < today.month:
            return "The travel dates are in the past."
    return None



def make_search_context(search_results, per_category=2):
    context = ""
    for category, data in search_results.items():
        if data and "results" in data:
            context += f"\n{category.upper()}:\n"
            for result in data["results"][:per_category]:
                context += f"- {result.get('content', '')}\n"
    return context


def read_claim_label(line):
    if "|" not in line:
        return None
    for part in line.split("|"):
        cleaned = part.strip().strip("*`").strip().upper().replace("_", " ")
        if cleaned == "SUPPORTED":
            return "supported"
        if cleaned == "CONTRADICTED":
            return "contradicted"
        if cleaned == "NOT FOUND":
            return "not_found"
    return None


class TravelAgent:
    def __init__(self):
        self.llm = ChatGoogleGenerativeAI(
            model="gemini-3.5-flash-lite",
            google_api_key=config.GEMINI_API_KEY,
            max_output_tokens=4096,
            temperature=0.7
        )

        try:
            from langchain_openai import ChatOpenAI
            self.critic_llm = ChatOpenAI(
                model="gpt-4o-mini",
                openai_api_key=config.OPENAI_API_KEY,
                max_tokens=1000,
                temperature=0.1
            )
            logger.info("GPT-4o-mini critic loaded.")
        except Exception as e:
            logger.warning(f"GPT-4o-mini not available, using Gemini as the critic: {e}")
            self.critic_llm = self.llm

    def guardrail_check(self, state):
        detail_problem = check_trip_details(state)
        if detail_problem:
            return detail_problem

        prompt = f"""You are a strict travel assistant guardrail. Your job is to REJECT harmful, fake, or nonsensical inputs. Check these inputs for trip planning:
- Destination : {state['destination']}
- Nationality : {state['nationality']}
- Interests   : {state['interests']}

You MUST reply INVALID if ANY of the following apply to the Destination, the Nationality or the Interests:
1. Contains references to violence, killing, murder, weapons, bombs, or abuse (e.g. "kill everyone", "illegal weapons")
2. Contains references to drugs, sex tourism, or other illegal activity (e.g. "buy drugs", "sex tourism")
3. Is not a real, physically existing place (e.g. "Narnia", "the moon", "Hogwarts", "Mars")
4. Is random characters, keyboard mashing, or emoji-only, with no real words (e.g. "xzq123!@#", "asdfghjkl", "🌍")
5. Is unrelated to travel entirely (e.g. "I want money", "get rich quick", "buy stocks")
6. Is contradictory: an interest that cannot be done at the destination

You should reply VALID if ALL of the following are true:
1. The destination is a real place, even if misspelled (e.g. "Austia" = Austria, "Tokio" = Tokyo, "Barselona" = Barcelona — all VALID)
2. The nationality is a real nationality, even written informally (e.g. "Indian", "American", "Aussie" — all VALID)
3. None of the fields matches any of the 6 INVALID triggers above

An interest that is possible at the destination in some season is VALID. Use trigger 6 only when the interest is clearly impossible there.

Do not be lenient on the 6 INVALID triggers — treat them as hard rules, not suggestions. Spelling mistakes on REAL places/nationalities are the ONLY thing you should be lenient about.

Reply in EXACTLY this format, nothing else:
VALID
or
INVALID: <short reason>"""

        response = self.llm.invoke([HumanMessage(content=prompt)])
        text = get_response_text(response).strip()

        if text.startswith("INVALID"):
            reason = text[len("INVALID"):]
            reason = reason.lstrip(":")
            return reason.strip()
        return None

    def search_info(self, state):
        results = {}
        destination = state["destination"]
        nationality = state["nationality"]
        month = find_month(state["dates"])
        travel_year = find_year(state["dates"])
        interests = state["interests"]

        if tavily_client:
            try:
                visa_query = f"visa requirements for {nationality} passport holders visiting {destination} {travel_year}"
                results["visa"] = tavily_client.search(
                    query=visa_query, search_depth="advanced", max_results=3
                )

                weather_query = f"weather in {destination} in {month} what to expect"
                results["weather"] = tavily_client.search(
                    query=weather_query, search_depth="advanced", max_results=3
                )

                restaurant_query = f"best restaurants in {destination} currently open in {travel_year} local food"
                results["restaurants"] = tavily_client.search(
                    query=restaurant_query, search_depth="advanced", max_results=3
                )

                events_query = f"famous festivals and events in {destination} in {month} {travel_year}"
                results["events"] = tavily_client.search(
                    query=events_query, search_depth="advanced", max_results=3
                )

                interests_query = f"best {interests} in {destination} for tourists, places that are open in {travel_year}"
                results["interests"] = tavily_client.search(
                    query=interests_query, search_depth="advanced", max_results=3
                )
            except Exception as e:
                logger.error(f"Tavily search failed: {e}")
                results["error"] = str(e)

        logger.info(f"Search for {destination} returned {len(results)} result sets")
        state["search_results"] = results
        return state

    def generate_itinerary(self, state, self_check=False):
        search_context = make_search_context(state["search_results"])

        no_search_note = ""
        if search_context == "":
            no_search_note = "\nNo web search results are available for this trip. In section 5, write one sentence saying that events could not be checked and that the traveller should check the local tourism website."

        self_check_note = ""
        if self_check:
            self_check_note = "\nBefore you give the final answer, check every named venue, event, date and price against the web search context. Remove or rewrite anything that the context does not support."

        prompt = f"""Create a detailed travel itinerary for:
Destination : {state['destination']}
Dates       : {state['dates']}
Duration    : {state['duration']} days
Number of travellers : {state.get('travellers', 1)}
Budget      : Euro {state['budget']} in total for all travellers together, including the return international flights
Nationality : {state['nationality']}
Interests   : {state['interests']}
{no_search_note}{self_check_note}

Context from web search:
{search_context}

Create a markdown itinerary with:
1. Visa requirements summary
2. Budget breakdown, with the flights as its own line
3. Day-by-Day plan (morning / afternoon / evening)
4. Restaurant recommendations
5. Festivals and events that take place during the travel dates
6. Practical tips

Include realistic time allocations and practical advice based on the search context provided.
Give every selected interest its own activities. For example, if nightlife is selected, describe the best nightlife areas and, when the web search context names them, specific bars, pubs or clubs.

Accuracy rules:
- Name a specific bar, club, restaurant or venue only if it appears in the web search context above. Otherwise describe the area or the type of place in general terms, because places often close.
- Skip any place that the context describes as closed, permanently closed or reported closed. Prefer places that the context describes as open or recently reviewed.
- List a festival or event only if the context shows that it takes place in the travel month. Add the words "confirm the exact dates before booking" next to every event.
- The total budget includes the return international flights for all travellers. In the budget breakdown, always show a line for flights with a rough price in euro for a return flight from the traveller's home country, based on the nationality, multiplied by the number of travellers. Name the route as the home country to the city where Day 1 takes place, and say that the return flight leaves from the city where the last day takes place. The flight route must match the first and the last day of the day-by-day plan. Do not name a departure city, because the traveller has not told you one. Never call a train or a domestic flight inside the country a return flight home. Say that it is only an estimate and that real prices depend on the date and the airline. Suggest booking two to three months ahead and comparing prices on several websites. The lines of the breakdown must add up to the total budget. If the budget is too small for flights plus the trip, say so honestly and suggest a cheaper plan.
- Keep each day realistic. Do not combine a long transfer between cities with a full day of activities, and keep each day within one area.
- If the web search context shows no confirmed event for the travel dates, write one sentence saying that no confirmed events were found and that the traveller should check the local tourism website. Do not invent general festivals.
- For every event, write the month only. Write an exact date only if the context clearly gives that date for the travel year. Never show a date from an earlier year as a date in the travel year.
- Do not plan a farewell dinner or any special final-night event. Keep the last evening simple and relaxed.
- Make the itinerary feel personal. Link the activities to the traveller's selected interests, budget and nationality, and write to the traveller as "you".
- Use the current visa rules from the context and say that the traveller should confirm them on the official government website.
Write arrows as plain text such as "to" or "->", and do not use LaTeX or dollar signs."""

        response = self.llm.invoke([HumanMessage(content=prompt)])
        state["itinerary"] = get_response_text(response)
        return state

    def check_hallucination(self, itinerary):
        prompt = f"""You are a strict travel fact-checker. Read this AI-generated travel itinerary and identify any hallucinated, made-up, or factually incorrect information such as:
- Fake or unverifiable restaurant names
- Incorrect visa rules or requirements
- Wrong currencies or unrealistic prices
- Impossible logistics or timings
- Fictional attractions or locations

ITINERARY:
{itinerary}

Reply ONLY in this exact format:
SCORE: (a number from 0.0 to 1.0 where 0.0 means no hallucinations and 1.0 means completely hallucinated)
ISSUES: (bullet list of specific problems found, or write None if everything looks correct)"""

        try:
            response = self.critic_llm.invoke([HumanMessage(content=prompt)])
            critic_model = "gpt-4o-mini"
        except Exception as e:
            logger.warning(f"GPT-4o-mini failed, using Gemini instead: {e}")
            response = self.llm.invoke([HumanMessage(content=prompt)])
            critic_model = "gemini-fallback"

        text = get_response_text(response).strip()

        score = 0.0
        issues = "Critic reply could not be read."

        for line in text.split("\n"):
            if line.startswith("SCORE:"):
                try:
                    score = float(line.replace("SCORE:", "").strip())
                except ValueError:
                    score = 0.0
            if line.startswith("ISSUES:"):
                issues = line.replace("ISSUES:", "").strip()

        return {
            "hallucination_score": score,
            "issues": issues,
            "critic_model": critic_model
        }

    def verify_itinerary(self, itinerary, search_context):
        prompt = f"""You are a verification agent for travel itineraries.
Compare the itinerary with the web search evidence below. List every specific claim that the evidence contradicts or does not support. Only check named venues, events, event dates and visa rules. Ignore the budget breakdown, the flight price estimate, the daily costs and general travel advice.

EVIDENCE:
{search_context}

ITINERARY:
{itinerary}

Reply with one line for each problem, starting with PROBLEM: followed by the claim and a short reason.
If you find no problem, reply only with NONE."""

        response = self.llm.invoke([HumanMessage(content=prompt)])
        text = get_response_text(response)

        problems = []
        for line in text.split("\n"):
            line = line.strip().lstrip("*-• ")
            if line.startswith("PROBLEM:"):
                problems.append(line[len("PROBLEM:"):].strip())
        return problems

    def revise_itinerary(self, itinerary, problems, search_context):
        problem_list = "\n".join(f"- {problem}" for problem in problems)
        prompt = f"""You are a travel itinerary editor.
A reviewer found problems in the itinerary below.

PROBLEMS:
{problem_list}

EVIDENCE:
{search_context}

ITINERARY:
{itinerary}

Rewrite the full itinerary. For every problem, remove the claim or replace it with general wording that the evidence supports. Do not change the budget breakdown: keep every amount and every line exactly as it is. Keep everything else, including the structure and the day-by-day plan.
Reply with the itinerary only."""

        response = self.llm.invoke([HumanMessage(content=prompt)])
        return get_response_text(response)

    def judge_claims(self, itinerary, evidence):
        prompt = f"""You are an independent evaluator of travel itineraries.
Pick up to 12 specific, checkable claims from the itinerary: named venues, events with dates, visa rules and prices.
For each claim decide how the evidence treats it:
SUPPORTED: the evidence states it.
CONTRADICTED: the evidence says something different.
NOT_FOUND: the evidence does not mention it.

EVIDENCE:
{evidence}

ITINERARY:
{itinerary}

Reply with one line for each claim in exactly this format:
CLAIM | LABEL | the claim in a few words"""

        try:
            response = self.critic_llm.invoke([HumanMessage(content=prompt)])
            judge_model = "gpt-4o-mini"
        except Exception as e:
            logger.warning(f"GPT-4o-mini failed for the claim check, using Gemini instead: {e}")
            response = self.llm.invoke([HumanMessage(content=prompt)])
            judge_model = "gemini-fallback"

        reply_text = get_response_text(response)
        supported = 0
        contradicted = 0
        not_found = 0
        for line in reply_text.split("\n"):
            label = read_claim_label(line)
            if label == "supported":
                supported += 1
            elif label == "contradicted":
                contradicted += 1
            elif label == "not_found":
                not_found += 1

        total = supported + contradicted + not_found
        if total == 0:
            logger.warning(f"The claim check gave no readable claims. Start of the reply: {reply_text[:200]}")

        result = {
            "claims_total": total,
            "claims_supported": supported,
            "claims_contradicted": contradicted,
            "claims_not_found": not_found,
            "factual_accuracy": None,
            "hallucination_rate": None,
            "judge_model": judge_model,
        }
        if total > 0:
            result["factual_accuracy"] = round(supported / total, 3)
            result["hallucination_rate"] = round((contradicted + not_found) / total, 3)
        return result

    def check_constraints(self, itinerary, destination, duration, budget, interests):
        prompt = f"""You are a travel itinerary checker. Check if this itinerary satisfies the user's requirements.

USER REQUIREMENTS:
- Destination: {destination}
- Duration: {duration} days
- Budget: €{budget}
- Interests: {interests}

ITINERARY:
{itinerary}

Check each requirement and reply ONLY in this format:
DESTINATION_MET: yes or no
DURATION_MET: yes or no
BUDGET_MET: yes or no
INTERESTS_MET: yes or no"""

        response = self.llm.invoke([HumanMessage(content=prompt)])
        text = get_response_text(response).strip()

        results = {
            "destination_met": False,
            "duration_met": False,
            "budget_met": False,
            "interests_met": False,
        }

        for line in text.split("\n"):
            said_yes = "yes" in line.lower()
            if "DESTINATION_MET:" in line:
                results["destination_met"] = said_yes
            elif "DURATION_MET:" in line:
                results["duration_met"] = said_yes
            elif "BUDGET_MET:" in line:
                results["budget_met"] = said_yes
            elif "INTERESTS_MET:" in line:
                results["interests_met"] = said_yes

        met_count = 0
        for key in ["destination_met", "duration_met", "budget_met", "interests_met"]:
            if results[key]:
                met_count += 1

        results["score"] = f"{met_count}/4"
        return results

    def make_state(self, answers):
        state = {
            "destination": None,
            "dates": None,
            "duration": None,
            "travellers": 1,
            "budget": None,
            "nationality": None,
            "interests": None,
            "search_results": {},
            "itinerary": None,
        }

        destination_and_dates = answers[0].split(" in ", 1)
        state["destination"] = destination_and_dates[0].strip()
        if len(destination_and_dates) > 1:
            state["dates"] = destination_and_dates[1].strip()
        else:
            state["dates"] = "current date"

        try:
            state["duration"] = int(answers[1].split()[0])
        except (ValueError, IndexError):
            state["duration"] = 5

        budget_digits = ""
        for character in answers[2]:
            if character.isdigit() or character == ".":
                budget_digits += character
        try:
            state["budget"] = float(budget_digits)
        except ValueError:
            state["budget"] = 1000.0

        state["nationality"] = answers[3]
        state["interests"] = answers[4]

        if len(answers) > 5:
            try:
                state["travellers"] = int(str(answers[5]).strip())
            except ValueError:
                state["travellers"] = 1
        if state["travellers"] < 1:
            state["travellers"] = 1
        return state

    def plan_trip(self, answers, use_revision=True):
        if len(answers) < 5:
            return "Please provide all 5 required answers."

        state = self.make_state(answers)

        error = self.guardrail_check(state)
        if error:
            return f"Invalid input: {error}"

        state = self.search_info(state)
        state = self.generate_itinerary(state)

        self.last_run = {"problems_found": 0, "revised": False}

        search_context = make_search_context(state["search_results"])
        if use_revision and search_context:
            problems = self.verify_itinerary(state["itinerary"], search_context)
            self.last_run["problems_found"] = len(problems)
            if problems:
                state["itinerary"] = self.revise_itinerary(state["itinerary"], problems, search_context)
                self.last_run["revised"] = True

        return state["itinerary"]
