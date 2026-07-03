"""
Smoke tests — verify the app starts, routes respond, and nothing blows up
at the outermost layer. These intentionally cover no business logic.
"""
import json
import pytest
from unittest.mock import patch, MagicMock
from conftest import VALID_ANSWERS, VALID_ITINERARY, VALID_GUARDRAIL


class TestFlaskStartup:
    def test_app_module_imports_without_error(self):
        """The Flask app module must import cleanly (no crash on missing key etc.)."""
        import importlib
        import app  # noqa: F401 — just checking the import
        assert app.app is not None

    def test_agent_module_imports_without_error(self):
        import agent  # noqa
        assert hasattr(agent, 'TravelAgent')

    def test_config_module_imports_without_error(self):
        import config  # noqa
        assert hasattr(config, 'GEMINI_API_KEY')
        assert hasattr(config, 'TAVILY_API_KEY')


class TestRouteSmoke:
    def test_get_root_returns_200(self, flask_client):
        """GET / must return 200 and serve the HTML page."""
        resp = flask_client.get('/')
        assert resp.status_code == 200

    def test_get_root_content_type_html(self, flask_client):
        resp = flask_client.get('/')
        assert 'text/html' in resp.content_type

    def test_plan_endpoint_exists(self, flask_client, mock_llm):
        """POST /plan with valid payload must not return 404 or 405."""
        mock_llm.invoke.side_effect = [
            _make_response(VALID_GUARDRAIL),
            _make_response(VALID_ITINERARY),
        ]
        resp = flask_client.post(
            '/plan',
            data=json.dumps({'answers': VALID_ANSWERS}),
            content_type='application/json',
        )
        assert resp.status_code not in (404, 405)

    def test_plan_with_valid_payload_returns_200(self, flask_client, mock_llm):
        mock_llm.invoke.side_effect = [
            _make_response(VALID_GUARDRAIL),
            _make_response(VALID_ITINERARY),
        ]
        resp = flask_client.post(
            '/plan',
            data=json.dumps({'answers': VALID_ANSWERS}),
            content_type='application/json',
        )
        assert resp.status_code == 200

    def test_plan_response_is_json(self, flask_client, mock_llm):
        mock_llm.invoke.side_effect = [
            _make_response(VALID_GUARDRAIL),
            _make_response(VALID_ITINERARY),
        ]
        resp = flask_client.post(
            '/plan',
            data=json.dumps({'answers': VALID_ANSWERS}),
            content_type='application/json',
        )
        assert resp.is_json

    def test_unknown_route_returns_404(self, flask_client):
        resp = flask_client.get('/does-not-exist')
        assert resp.status_code == 404


def _make_response(content):
    m = MagicMock()
    m.content = content
    return m
