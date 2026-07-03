"""
API / integration tests for the Flask endpoints.
LLM and Tavily are mocked; HTTP layer is exercised via Flask test client.
"""
import json
import pytest
from unittest.mock import MagicMock, patch
from conftest import VALID_ANSWERS, VALID_ITINERARY, VALID_GUARDRAIL


def _resp(content):
    m = MagicMock()
    m.content = content
    return m


# ── POST /plan — happy path ──────────────────────────────────────────────────

class TestPlanEndpointHappyPath:
    def test_returns_200_for_valid_payload(self, flask_client, mock_llm):
        mock_llm.invoke.side_effect = [_resp(VALID_GUARDRAIL), _resp(VALID_ITINERARY)]
        resp = flask_client.post('/plan', json={'answers': VALID_ANSWERS})
        assert resp.status_code == 200

    def test_response_contains_itinerary_key(self, flask_client, mock_llm):
        mock_llm.invoke.side_effect = [_resp(VALID_GUARDRAIL), _resp(VALID_ITINERARY)]
        resp = flask_client.post('/plan', json={'answers': VALID_ANSWERS})
        body = resp.get_json()
        assert 'itinerary' in body

    def test_itinerary_value_is_string(self, flask_client, mock_llm):
        mock_llm.invoke.side_effect = [_resp(VALID_GUARDRAIL), _resp(VALID_ITINERARY)]
        resp = flask_client.post('/plan', json={'answers': VALID_ANSWERS})
        assert isinstance(resp.get_json()['itinerary'], str)

    def test_itinerary_content_matches_llm_output(self, flask_client, mock_llm):
        mock_llm.invoke.side_effect = [_resp(VALID_GUARDRAIL), _resp(VALID_ITINERARY)]
        resp = flask_client.post('/plan', json={'answers': VALID_ANSWERS})
        assert resp.get_json()['itinerary'] == VALID_ITINERARY

    def test_content_type_is_json(self, flask_client, mock_llm):
        mock_llm.invoke.side_effect = [_resp(VALID_GUARDRAIL), _resp(VALID_ITINERARY)]
        resp = flask_client.post('/plan', json={'answers': VALID_ANSWERS})
        assert 'application/json' in resp.content_type


# ── POST /plan — validation errors ──────────────────────────────────────────

class TestPlanEndpointValidation:
    def test_missing_answers_key_returns_400(self, flask_client):
        resp = flask_client.post('/plan', json={})
        assert resp.status_code == 400

    def test_empty_answers_list_returns_400(self, flask_client):
        resp = flask_client.post('/plan', json={'answers': []})
        assert resp.status_code == 400

    def test_fewer_than_5_answers_returns_400(self, flask_client):
        resp = flask_client.post('/plan', json={'answers': ['Tokyo in June', '7', '1500']})
        assert resp.status_code == 400

    def test_400_response_has_error_key(self, flask_client):
        resp = flask_client.post('/plan', json={'answers': ['too', 'few']})
        assert 'error' in resp.get_json()

    def test_non_json_body_is_handled(self, flask_client):
        resp = flask_client.post('/plan', data="not json", content_type='text/plain')
        # Should not return 500 — either 400 or agent handles gracefully
        assert resp.status_code in (400, 200)

    def test_guardrail_rejection_returned_as_itinerary(self, flask_client, mock_llm):
        """When guardrail rejects, the agent returns an error string; /plan still 200."""
        mock_llm.invoke.return_value = _resp("INVALID: not a real destination")
        resp = flask_client.post('/plan', json={'answers': VALID_ANSWERS})
        assert resp.status_code == 200
        body = resp.get_json()
        assert 'itinerary' in body
        assert 'Invalid input' in body['itinerary']


# ── POST /plan — edge cases ──────────────────────────────────────────────────

class TestPlanEndpointEdgeCases:
    def test_budget_with_euro_symbol_processed(self, flask_client, mock_llm):
        mock_llm.invoke.side_effect = [_resp(VALID_GUARDRAIL), _resp(VALID_ITINERARY)]
        answers = VALID_ANSWERS.copy()
        answers[2] = "€1500"
        resp = flask_client.post('/plan', json={'answers': answers})
        assert resp.status_code == 200

    def test_destination_with_space_in_name(self, flask_client, mock_llm):
        mock_llm.invoke.side_effect = [_resp(VALID_GUARDRAIL), _resp(VALID_ITINERARY)]
        answers = VALID_ANSWERS.copy()
        answers[0] = "New York in December"
        resp = flask_client.post('/plan', json={'answers': answers})
        assert resp.status_code == 200

    def test_extra_answers_beyond_5_are_ignored(self, flask_client, mock_llm):
        mock_llm.invoke.side_effect = [_resp(VALID_GUARDRAIL), _resp(VALID_ITINERARY)]
        answers = VALID_ANSWERS + ["extra answer", "another extra"]
        resp = flask_client.post('/plan', json={'answers': answers})
        assert resp.status_code == 200


# ── GET / ────────────────────────────────────────────────────────────────────

class TestIndexRoute:
    def test_get_index_returns_html(self, flask_client):
        resp = flask_client.get('/')
        assert resp.status_code == 200
        assert b'<!DOCTYPE html>' in resp.data or b'<!doctype html' in resp.data.lower()

    def test_index_contains_travel_planner_title(self, flask_client):
        resp = flask_client.get('/')
        assert b'Travel' in resp.data or b'travel' in resp.data.lower()

    def test_post_to_index_returns_405(self, flask_client):
        resp = flask_client.post('/')
        assert resp.status_code == 405
