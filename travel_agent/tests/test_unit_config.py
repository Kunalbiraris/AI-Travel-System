"""
Unit tests for config.py — env var loading and question list integrity.
"""
import importlib
import pytest


class TestConfigEnvLoading:
    def test_gemini_key_loaded_from_env(self, monkeypatch):
        monkeypatch.setenv('GEMINI_API_KEY', 'test-gemini-key')
        import config
        importlib.reload(config)
        assert config.GEMINI_API_KEY == 'test-gemini-key'

    def test_tavily_key_loaded_from_env(self, monkeypatch):
        monkeypatch.setenv('TAVILY_API_KEY', 'test-tavily-key')
        import config
        importlib.reload(config)
        assert config.TAVILY_API_KEY == 'test-tavily-key'

    def test_missing_gemini_key_returns_none(self, monkeypatch):
        monkeypatch.delenv('GEMINI_API_KEY', raising=False)
        monkeypatch.setattr('dotenv.load_dotenv', lambda *args, **kwargs: None)
        import config
        importlib.reload(config)
        assert config.GEMINI_API_KEY is None

    def test_missing_tavily_key_returns_none(self, monkeypatch):
        monkeypatch.delenv('TAVILY_API_KEY', raising=False)
        monkeypatch.setattr('dotenv.load_dotenv', lambda *args, **kwargs: None)
        import config
        importlib.reload(config)
        assert config.TAVILY_API_KEY is None

    def test_config_does_not_raise_when_env_missing(self, monkeypatch):
        monkeypatch.delenv('GEMINI_API_KEY', raising=False)
        monkeypatch.delenv('TAVILY_API_KEY', raising=False)
        monkeypatch.setattr('dotenv.load_dotenv', lambda *args, **kwargs: None)
        try:
            import config
            importlib.reload(config)
        except Exception as e:
            pytest.fail(f"config.py raised unexpectedly: {e}")


class TestConfigQuestions:
    def test_questions_list_has_exactly_5_items(self):
        import config
        assert len(config.QUESTIONS) == 5

    def test_questions_are_all_strings(self):
        import config
        for q in config.QUESTIONS:
            assert isinstance(q, str)

    def test_questions_are_non_empty(self):
        import config
        for q in config.QUESTIONS:
            assert len(q.strip()) > 0

    def test_no_typo_in_excluding(self):
        """Regression: 'exclusing' typo must be fixed."""
        import config
        for q in config.QUESTIONS:
            assert 'exclusing' not in q.lower(), f"Typo found in: {q!r}"

    def test_budget_question_mentions_flights(self):
        import config
        budget_q = config.QUESTIONS[2]
        assert 'flight' in budget_q.lower()
