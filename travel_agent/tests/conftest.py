"""
Shared pytest fixtures for the travel agent test suite.
All LLM and Tavily calls are mocked so tests run without real API keys.
"""
import sys
import os
import pytest
from unittest.mock import MagicMock, patch

# Make sure the parent package is importable when running pytest from any directory
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))


# ── Fake LLM response helpers ────────────────────────────────────────────────

def make_llm_response(content: str):
    """Return a mock object that looks like a LangChain AIMessage."""
    msg = MagicMock()
    msg.content = content
    return msg


VALID_ITINERARY = """# Tokyo 7-Day Itinerary\n\n## Visa Requirements\nNo visa needed for UK citizens up to 90 days.\n\n## Day 1\n**Morning**: Arrive, check in.\n"""
VALID_GUARDRAIL = "VALID"
VALID_HALLUCINATION_CHECK = "SCORE: 0.1\nISSUES: None"
VALID_CONSTRAINT_CHECK = (
    "DESTINATION_MET: yes\nDURATION_MET: yes\nBUDGET_MET: yes\nINTERESTS_MET: yes"
)
INVALID_GUARDRAIL = "INVALID: destination is not a real place"


def reply_by_prompt(messages):
    prompt = messages[0].content
    if "guardrail" in prompt:
        return make_llm_response(VALID_GUARDRAIL)
    if "fact-checker" in prompt:
        return make_llm_response(VALID_HALLUCINATION_CHECK)
    if "itinerary checker" in prompt:
        return make_llm_response(VALID_CONSTRAINT_CHECK)
    if "verification agent" in prompt:
        return make_llm_response("NONE")
    if "independent evaluator" in prompt:
        return make_llm_response("CLAIM | SUPPORTED | visa rule\nCLAIM | NOT_FOUND | a bar name")
    if "itinerary editor" in prompt:
        return make_llm_response(VALID_ITINERARY + "\nRevised.")
    return make_llm_response(VALID_ITINERARY)


# ── App-level fixture ────────────────────────────────────────────────────────

@pytest.fixture()
def mock_llm():
    """Patch ChatGoogleGenerativeAI so no real API call is made."""
    with patch('agent.ChatGoogleGenerativeAI') as MockLLM:
        instance = MagicMock()
        instance.invoke.side_effect = reply_by_prompt
        MockLLM.return_value = instance
        yield instance


@pytest.fixture()
def mock_tavily():
    """Patch TavilyClient so no real search is made."""
    with patch('agent.TavilyClient') as MockTavily:
        instance = MagicMock()
        instance.search.return_value = {
            'results': [
                {'content': 'Sample search result 1', 'url': 'https://example.com/1'},
                {'content': 'Sample search result 2', 'url': 'https://example.com/2'},
            ]
        }
        MockTavily.return_value = instance
        yield instance


@pytest.fixture()
def travel_agent(mock_llm, mock_tavily):
    """Return a TravelAgent with mocked LLM and Tavily."""
    # Also patch the module-level tavily_client
    with patch('agent.tavily_client', mock_tavily):
        from agent import TravelAgent
        agent = TravelAgent()
        agent.llm = mock_llm
        agent.critic_llm = mock_llm
        yield agent, mock_llm, mock_tavily


@pytest.fixture()
def flask_client(mock_llm, mock_tavily):
    """Return a Flask test client with mocked dependencies."""
    with patch('agent.tavily_client', mock_tavily):
        import app as flask_app
        flask_app.app.config['TESTING'] = True
        # Reset lazy agent so it uses the mocked LLM
        flask_app.travel_agent = None
        with patch('agent.ChatGoogleGenerativeAI') as MockLLM, \
                patch('langchain_openai.ChatOpenAI', return_value=mock_llm):
            MockLLM.return_value = mock_llm
            with flask_app.app.test_client() as client:
                yield client


VALID_ANSWERS = [
    "Tokyo in June 2027",
    "7",
    "1500",
    "British",
    "Culture & History, Food & Cuisine",
]
