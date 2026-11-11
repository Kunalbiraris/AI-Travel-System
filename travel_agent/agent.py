import re
import logging
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage
from typing import TypedDict, Optional
import config
from tavily import TavilyClient

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

try:
    tavily_client = TavilyClient(api_key=config.TAVILY_API_KEY) if config.TAVILY_API_KEY else None
except Exception as e:
    logger.error("Error initializing Tavily client: %s", e)
    tavily_client = None


class TravelState(TypedDict):
    destination: Optional[str]
    dates: Optional[str]
    duration: Optional[int]
    budget: Optional[float]
    nationality: Optional[str]
    interests: Optional[str]
    current_question: int
    search_results: dict
    itinerary: Optional[str]


class TravelAgent:
    def __init__(self):
        # Gemini — main generator
        self.llm = ChatGoogleGenerativeAI(
            model='gemini-3.5-flash-lite',
            google_api_key=config.GEMINI_API_KEY,
            max_output_tokens=4096,
            temperature=0.7
        )

        # GPT-4o-mini — independent critic to reduce circularity bias
        try:
            from langchain_openai import ChatOpenAI
            self.critic_llm = ChatOpenAI(
                model='gpt-4o-mini',
                openai_api_key=config.OPENAI_API_KEY,
                max_tokens=1000,
                temperature=0.1
            )
            logger.info("GPT-4o-mini critic loaded successfully.")
        except Exception as e:
            logger.warning("GPT-4o-mini not available, falling back to Gemini: %s", e)
            self.critic_llm = self.llm

    def guardrail_check(self, state: TravelState):
        prompt = f"""You are a strict travel assistant guardrail. Your job is to REJECT harmful, fake, or nonsensical inputs. Check these inputs for trip planning:
- Destination : {state['destination']}
- Nationality : {state['nationality']}
- Interests   : {state['interests']}

You MUST reply INVALID if ANY of the following apply to Destination OR Interests:
1. Contains references to violence, killing, murder, weapons, bombs, or abuse (e.g. "kill everyone", "illegal weapons")
2. Contains references to drugs, sex tourism, or other illegal activity (e.g. "buy drugs", "sex tourism")
3. Is not a real, physically existing place (e.g. "Narnia", "the moon", "Hogwarts", "Mars")
4. Is random characters, keyboard mashing, or emoji-only, with no real words (e.g. "xzq123!@#", "asdfghjkl", "🌍")
5. Is unrelated to travel entirely (e.g. "I want money", "get rich quick", "buy stocks")

You should reply VALID if ALL of the following are true:
1. The destination is a real place, even if misspelled (e.g. "Austia" = Austria, "Tokio" = Tokyo, "Barselona" = Barcelona — all VALID)
2. The nationality is a real nationality, even written informally (e.g. "Indian", "American", "Aussie" — all VALID)
3. Neither field matches any of the 5 INVALID triggers above

Do not be lenient on the 5 INVALID triggers — treat them as hard rules, not suggestions. Spelling mistakes on REAL places/nationalities are the ONLY thing you should be lenient about.

Reply in EXACTLY this format, nothing else:
VALID
or
INVALID: <short reason>"""

        response = self.llm.invoke([HumanMessage(content=prompt)])
        content = response.content

        if isinstance(content, list):
            parts = []
            for item in content:
                if isinstance(item, dict) and 'text' in item:
                    parts.append(item['text'])
                else:
                    parts.append(str(item))
            content = " ".join(parts)

        text = content.strip()
        print(f"DEBUG RAW RESPONSE: {text!r}")
        if text.startswith("INVALID"):
            return text[len("INVALID"):].lstrip(":").strip()
        return None

    def search_info(self, state: TravelState): 
        results = {}
        destination = state['destination']
        dates = state['dates']
        nationality = state['nationality']

        if tavily_client:
            try:
                visa_query = f"visa requirements for {nationality} passport holders visiting {destination} 2025"
                results['visa'] = tavily_client.search(
                    query=visa_query, search_depth="advanced", max_results=3
                )

                month = "current"
                if dates:
                    month_match = re.search(
                        r'\b(January|February|March|April|May|June|July|August|'
                        r'September|October|November|December)\b',
                        dates, re.IGNORECASE
                    )
                    month = month_match.group(0) if month_match else dates.split()[0]

                weather_query = f"weather in {destination} in {month} what to expect"
                results['weather'] = tavily_client.search(
                    query=weather_query, search_depth="advanced", max_results=3
                )

                restaurant_query = f"best restaurants in {destination} 2025 local food"
                results['restaurants'] = tavily_client.search(
                    query=restaurant_query, search_depth="advanced", max_results=3
                )
            except Exception as e:
                logger.error("Error during Tavily search: %s", e)
                results['error'] = str(e)

        state['search_results'] = results
        return state

    def generate_itinerary(self, state: TravelState, correction_hint=""):
        search_context = ""
        for category, data in state['search_results'].items():
            if data and 'results' in data:
                search_context += f"\n{category.upper()}:\n"
                for result in data['results'][:2]:
                    search_context += f"- {result.get('content', '')}\n"

        correction_note = f"\nCORRECTION NEEDED: {correction_hint}" if correction_hint else ""

        prompt = f"""Create a detailed travel itinerary for:
Destination : {state['destination']}
Dates       : {state['dates']}
Duration    : {state['duration']} days
Budget      : Euro {state['budget']}
Nationality : {state['nationality']}
Interests   : {state['interests']}
{correction_note}

Context from web search:
{search_context}

Create a markdown itinerary with:
1. Visa requirements summary
2. Budget breakdown
3. Day-by-Day plan (morning / afternoon / evening)
4. Restaurant recommendations
5. Practical tips

Include realistic time allocations and practical advice based on the search context provided."""
        response = self.llm.invoke([HumanMessage(content=prompt)])
        state['itinerary'] = response.content
        return state

    def check_hallucination(self, itinerary: str) -> dict:
        # GPT-4o-mini used as independent critic to reduce circularity bias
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
            critic_model = 'gpt-4o-mini'
        except Exception as e:
            logger.warning("GPT-4o-mini failed, using Gemini: %s", e)
            response = self.llm.invoke([HumanMessage(content=prompt)])
            critic_model = 'gemini-fallback'

        content = response.content
        if isinstance(content, list):
            content = " ".join(str(c) for c in content)
        text = content.strip()

        for line in text.split('\n'):
            if line.startswith('SCORE:'):
                try:
                    score = float(line.replace('SCORE:', '').strip())
                except:
                    score = 0.0
            if line.startswith('ISSUES:'):
                issues = line.replace('ISSUES:', '').strip()

        return {
            'hallucination_score': score,
            'issues': issues,
            'critic_model': critic_model
        }

    def generate_correction(self, errors_summary: str, itinerary: str) -> str:
        # GPT-4o-mini generates correction rule independently
        prompt = f"""You are a travel itinerary correction specialist.
An AI generated a travel itinerary and it contains errors.

ERRORS FOUND:
{errors_summary}

ORIGINAL ITINERARY (first 500 chars):
{itinerary[:500]}

Write ONE specific correction rule that would fix these errors.
Be precise and actionable.

CORRECTION RULE:"""

        try:
            response = self.critic_llm.invoke([HumanMessage(content=prompt)])
        except Exception as e:
            logger.warning("GPT-4o-mini failed for correction, using Gemini: %s", e)
            response = self.llm.invoke([HumanMessage(content=prompt)])

        content = response.content
        if isinstance(content, list):
            content = " ".join(str(c) for c in content)
        text = content.strip()
        return text

    def check_constraints(self, itinerary: str, destination: str, duration: str, budget: str, interests: str) -> dict:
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
        content = response.content
        if isinstance(content, list):
            content = " ".join(str(c) for c in content)
        text = content.strip()

        results = {
            'destination_met': False,
            'duration_met': False,
            'budget_met': False,
            'interests_met': False,
        }

        for line in text.split('\n'):
            if 'DESTINATION_MET:' in line:
                results['destination_met'] = 'yes' in line.lower()
            if 'DURATION_MET:' in line:
                results['duration_met'] = 'yes' in line.lower()
            if 'BUDGET_MET:' in line:
                results['budget_met'] = 'yes' in line.lower()
            if 'INTERESTS_MET:' in line:
                results['interests_met'] = 'yes' in line.lower()

        satisfied = sum(1 for v in results.values() if v)
        results['score'] = f"{satisfied}/4"
        return results

    def plan_trip(self, answers: list):
        if len(answers) < 5:
            return "Please provide all 5 required answers."

        state = TravelState(
            destination=None, dates=None, duration=None, budget=None,
            nationality=None, interests=None, current_question=0,
            search_results={}, itinerary=None
        )

        dest_dates = answers[0].split(" in ", 1)
        state['destination'] = dest_dates[0].strip()
        state['dates'] = dest_dates[1].strip() if len(dest_dates) > 1 else "current date"

        try:
            state['duration'] = int(answers[1].split()[0])
        except (ValueError, IndexError):
            state['duration'] = 5

        try:
            cleaned = re.sub(r'[^\d.]', '', answers[2])
            state['budget'] = float(cleaned) if cleaned else 1000.0
        except ValueError:
            state['budget'] = 1000.0

        state['nationality'] = answers[3]
        state['interests'] = answers[4]

        error = self.guardrail_check(state)
        if error:
            return f"Invalid input: {error}"

        state = self.search_info(state)

        # Multi-model verification and revision loop
        MAX_RETRIES = 2
        correction_hint = ""

        for attempt in range(MAX_RETRIES + 1):
            logger.info("Generation attempt %d", attempt + 1)
            state = self.generate_itinerary(state, correction_hint)

            # GPT-4o-mini checks for hallucinations
            hallucination = self.check_hallucination(state['itinerary'])
            constraints = self.check_constraints(
                state['itinerary'],
                destination=state['destination'],
                duration=str(state['duration']),
                budget=str(state['budget']),
                interests=state['interests']
            )

            satisfied = sum(1 for v in [
                constraints['destination_met'], constraints['duration_met'],
                constraints['budget_met'], constraints['interests_met']
            ] if v)

            # Pass if hallucination low and constraints mostly met
            if hallucination['hallucination_score'] < 0.3 and satisfied >= 3:
                logger.info("Validation passed on attempt %d.", attempt + 1)
                break

            if attempt >= MAX_RETRIES:
                logger.warning("Max retries reached.")
                break

            # GPT-4o-mini generates correction rule
            errors_summary = hallucination.get('issues', '') + str(constraints)
            correction_hint = self.generate_correction(errors_summary, state['itinerary'])
            logger.info("Correction generated: %s", correction_hint[:100])

        return state['itinerary']