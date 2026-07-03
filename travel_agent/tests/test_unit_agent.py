"""
Unit tests for TravelAgent methods.
All external dependencies (LLM, Tavily) are mocked.
"""
import pytest
from unittest.mock import MagicMock, patch
from conftest import VALID_ANSWERS, VALID_ITINERARY, VALID_GUARDRAIL


def _make_response(content):
    m = MagicMock()
    m.content = content
    return m


# ── plan_trip: answer parsing ────────────────────────────────────────────────

class TestPlanTripParsing:
    def test_destination_parsed_correctly(self, travel_agent):
        agent, llm, tavily = travel_agent
        llm.invoke.side_effect = [
            _make_response(VALID_GUARDRAIL),
            _make_response(VALID_ITINERARY),
        ]
        agent.plan_trip(VALID_ANSWERS)
        # The state passed to guardrail_check contains destination="Tokyo"
        call_args = llm.invoke.call_args_list[0][0][0]
        assert "Tokyo" in call_args[0].content

    def test_dates_parsed_from_combined_answer(self, travel_agent):
        agent, llm, tavily = travel_agent
        llm.invoke.side_effect = [
            _make_response(VALID_GUARDRAIL),
            _make_response(VALID_ITINERARY),
        ]
        agent.plan_trip(VALID_ANSWERS)
        # Guardrail prompt does not include dates, but itinerary prompt does
        itinerary_call = llm.invoke.call_args_list[1][0][0]
        assert "June 2025" in itinerary_call[0].content

    def test_duration_parsed_as_integer(self, travel_agent):
        agent, llm, tavily = travel_agent
        llm.invoke.side_effect = [
            _make_response(VALID_GUARDRAIL),
            _make_response(VALID_ITINERARY),
        ]
        agent.plan_trip(VALID_ANSWERS)
        itinerary_call = llm.invoke.call_args_list[1][0][0]
        assert "7 days" in itinerary_call[0].content

    def test_budget_integer_string_parsed(self, travel_agent):
        agent, llm, tavily = travel_agent
        llm.invoke.side_effect = [
            _make_response(VALID_GUARDRAIL),
            _make_response(VALID_ITINERARY),
        ]
        answers = VALID_ANSWERS.copy()
        answers[2] = "2000"
        agent.plan_trip(answers)
        itinerary_call = llm.invoke.call_args_list[1][0][0]
        assert "2000" in itinerary_call[0].content

    def test_budget_float_string_parsed(self, travel_agent):
        """'1500.50' must not be mangled to '150050'."""
        agent, llm, tavily = travel_agent
        llm.invoke.side_effect = [
            _make_response(VALID_GUARDRAIL),
            _make_response(VALID_ITINERARY),
        ]
        answers = VALID_ANSWERS.copy()
        answers[2] = "1500.50"
        agent.plan_trip(answers)
        itinerary_call = llm.invoke.call_args_list[1][0][0]
        prompt_text = itinerary_call[0].content
        assert "150050" not in prompt_text    # the old bug
        assert "1500" in prompt_text

    def test_budget_with_currency_symbol_stripped(self, travel_agent):
        """'€1500' or '$1500' must parse to 1500."""
        agent, llm, tavily = travel_agent
        llm.invoke.side_effect = [
            _make_response(VALID_GUARDRAIL),
            _make_response(VALID_ITINERARY),
        ]
        answers = VALID_ANSWERS.copy()
        answers[2] = "€1500"
        agent.plan_trip(answers)
        itinerary_call = llm.invoke.call_args_list[1][0][0]
        assert "1500" in itinerary_call[0].content

    def test_budget_invalid_falls_back_to_default(self, travel_agent):
        agent, llm, tavily = travel_agent
        llm.invoke.side_effect = [
            _make_response(VALID_GUARDRAIL),
            _make_response(VALID_ITINERARY),
        ]
        answers = VALID_ANSWERS.copy()
        answers[2] = "not-a-number"
        agent.plan_trip(answers)
        itinerary_call = llm.invoke.call_args_list[1][0][0]
        assert "1000" in itinerary_call[0].content   # default fallback

    def test_duration_invalid_falls_back_to_default(self, travel_agent):
        agent, llm, tavily = travel_agent
        llm.invoke.side_effect = [
            _make_response(VALID_GUARDRAIL),
            _make_response(VALID_ITINERARY),
        ]
        answers = VALID_ANSWERS.copy()
        answers[1] = "two weeks"
        agent.plan_trip(answers)
        itinerary_call = llm.invoke.call_args_list[1][0][0]
        assert "5 days" in itinerary_call[0].content   # default fallback

    def test_nationality_passed_through(self, travel_agent):
        agent, llm, tavily = travel_agent
        llm.invoke.side_effect = [
            _make_response(VALID_GUARDRAIL),
            _make_response(VALID_ITINERARY),
        ]
        agent.plan_trip(VALID_ANSWERS)
        guardrail_call = llm.invoke.call_args_list[0][0][0]
        assert "British" in guardrail_call[0].content

    def test_interests_passed_through(self, travel_agent):
        agent, llm, tavily = travel_agent
        llm.invoke.side_effect = [
            _make_response(VALID_GUARDRAIL),
            _make_response(VALID_ITINERARY),
        ]
        agent.plan_trip(VALID_ANSWERS)
        itinerary_call = llm.invoke.call_args_list[1][0][0]
        assert "Culture" in itinerary_call[0].content


# ── plan_trip: insufficient answers ─────────────────────────────────────────

class TestPlanTripInsufficientAnswers:
    def test_fewer_than_5_answers_returns_error_string(self, travel_agent):
        agent, llm, _ = travel_agent
        result = agent.plan_trip(["Tokyo in June"])
        assert isinstance(result, str)
        assert "5" in result or "answer" in result.lower()

    def test_empty_answers_returns_error_string(self, travel_agent):
        agent, llm, _ = travel_agent
        result = agent.plan_trip([])
        assert isinstance(result, str)

    def test_insufficient_answers_does_not_call_llm(self, travel_agent):
        agent, llm, _ = travel_agent
        agent.plan_trip(["only one answer"])
        llm.invoke.assert_not_called()


# ── guardrail_check ──────────────────────────────────────────────────────────

class TestGuardrailCheck:
    def _make_state(self, destination="Tokyo", nationality="British", interests="Culture"):
        return {
            'destination': destination,
            'dates': 'June 2025',
            'duration': 7,
            'budget': 1500.0,
            'nationality': nationality,
            'interests': interests,
            'current_question': 0,
            'search_results': {},
            'itinerary': None,
        }

    def test_valid_input_returns_none(self, travel_agent):
        agent, llm, _ = travel_agent
        llm.invoke.return_value = _make_response("VALID")
        result = agent.guardrail_check(self._make_state())
        assert result is None

    def test_invalid_input_returns_reason(self, travel_agent):
        agent, llm, _ = travel_agent
        llm.invoke.return_value = _make_response("INVALID: destination is not real")
        result = agent.guardrail_check(self._make_state(destination="xyzzy123"))
        assert result is not None
        assert "INVALID" not in result          # prefix must be stripped
        assert "destination is not real" in result

    def test_invalid_prefix_stripped_exactly(self, travel_agent):
        """'INVALID: reason with INVALID word inside' must keep the inner INVALID."""
        agent, llm, _ = travel_agent
        llm.invoke.return_value = _make_response("INVALID: the word INVALID appears here")
        result = agent.guardrail_check(self._make_state())
        # Old replace-all bug would strip both occurrences
        assert "INVALID appears here" in result

    def test_plan_trip_returns_error_on_invalid_guardrail(self, travel_agent):
        agent, llm, _ = travel_agent
        llm.invoke.return_value = _make_response("INVALID: nonsensical destination")
        result = agent.plan_trip(VALID_ANSWERS)
        assert "Invalid input" in result


# ── search_info ──────────────────────────────────────────────────────────────

class TestSearchInfo:
    def _make_state(self):
        return {
            'destination': 'Tokyo',
            'dates': 'June 2025',
            'duration': 7,
            'budget': 1500.0,
            'nationality': 'British',
            'interests': 'Culture',
            'current_question': 0,
            'search_results': {},
            'itinerary': None,
        }

    def test_search_info_populates_results(self, travel_agent):
        agent, _, tavily = travel_agent
        state = agent.search_info(self._make_state())
        assert 'visa' in state['search_results']
        assert 'weather' in state['search_results']
        assert 'restaurants' in state['search_results']

    def test_search_info_with_no_tavily_client(self, travel_agent):
        """When tavily_client is None, search_results must be empty dict, not crash."""
        agent, _, _ = travel_agent
        with patch('agent.tavily_client', None):
            state = agent.search_info(self._make_state())
        assert state['search_results'] == {}

    def test_month_extracted_from_named_month(self, travel_agent):
        """'June 2025' → Tavily query contains 'June', not '10-20' or garbage."""
        agent, _, tavily = travel_agent
        state = self._make_state()
        state['dates'] = "10-20 June 2025"
        agent.search_info(state)
        weather_call = tavily.search.call_args_list[1]
        query = weather_call[1]['query'] if weather_call[1] else weather_call[0][0]
        assert "June" in query

    def test_search_info_handles_tavily_exception_gracefully(self, travel_agent):
        agent, _, tavily = travel_agent
        tavily.search.side_effect = Exception("API timeout")
        state = agent.search_info(self._make_state())
        assert 'error' in state['search_results']


# ── generate_itinerary ───────────────────────────────────────────────────────

class TestGenerateItinerary:
    def _make_state(self, search_results=None):
        return {
            'destination': 'Tokyo',
            'dates': 'June 2025',
            'duration': 7,
            'budget': 1500.0,
            'nationality': 'British',
            'interests': 'Culture',
            'current_question': 0,
            'search_results': search_results or {},
            'itinerary': None,
        }

    def test_itinerary_set_in_state(self, travel_agent):
        agent, llm, _ = travel_agent
        llm.invoke.return_value = _make_response(VALID_ITINERARY)
        state = agent.generate_itinerary(self._make_state())
        assert state['itinerary'] == VALID_ITINERARY

    def test_itinerary_generated_with_search_context(self, travel_agent):
        agent, llm, _ = travel_agent
        llm.invoke.return_value = _make_response(VALID_ITINERARY)
        sr = {'visa': {'results': [{'content': 'No visa needed for British'}]}}
        agent.generate_itinerary(self._make_state(search_results=sr))
        prompt_text = llm.invoke.call_args[0][0][0].content
        assert "No visa needed for British" in prompt_text

    def test_itinerary_with_empty_search_results(self, travel_agent):
        """Empty search_results must not raise — itinerary still generated."""
        agent, llm, _ = travel_agent
        llm.invoke.return_value = _make_response(VALID_ITINERARY)
        state = agent.generate_itinerary(self._make_state())
        assert state['itinerary'] is not None
