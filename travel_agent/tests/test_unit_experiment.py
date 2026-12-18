from unittest.mock import MagicMock
from conftest import VALID_ANSWERS, VALID_ITINERARY, make_llm_response

import evaluation

SAMPLE_ITINERARY = """# Trip

## 1. Visa
Apply early.

## 2. Budget Breakdown (Total: Euro 1000)
* **Return International Flights:** Euro 300.0 *(Estimate only)*
* **Accommodation:** Euro 400.0
* **Food:** Euro 200.0
* **Activities:** Euro 100.0
* **Total:** Euro 1000.0

## 3. Day-by-Day Plan
### Day 1: Arrival
### Day 2: City walk
### Day 3: Departure
"""


class TestRuleChecks:
    def test_day_headings_are_counted(self):
        assert evaluation.count_day_headings(SAMPLE_ITINERARY) == 3

    def test_budget_that_adds_up_passes(self):
        result = evaluation.check_budget(SAMPLE_ITINERARY, 1000)
        assert result["budget_sum"] == 1000.0
        assert result["budget_ok"] is True

    def test_flights_line_is_found(self):
        assert evaluation.check_budget(SAMPLE_ITINERARY, 1000)["flights_line_ok"] is True

    def test_budget_that_does_not_add_up_fails(self):
        assert evaluation.check_budget(SAMPLE_ITINERARY, 2000)["budget_ok"] is False

    def test_note_line_is_not_counted(self):
        text = SAMPLE_ITINERARY.replace(
            "## 2. Budget Breakdown (Total: Euro 1000)\n",
            "## 2. Budget Breakdown\n*Note: the budget of Euro 1000 is tight.*\n")
        assert evaluation.check_budget(text, 1000)["budget_sum"] == 1000.0

    def test_missing_flights_line_is_reported(self):
        text = SAMPLE_ITINERARY.replace("Return International Flights", "Transport")
        assert evaluation.check_budget(text, 1000)["flights_line_ok"] is False

    def test_rule_score_counts_passed_checks(self):
        result = evaluation.rule_checks(SAMPLE_ITINERARY, 3, 1000)
        assert result["rule_score"] == "3/3"
        result = evaluation.rule_checks(SAMPLE_ITINERARY, 5, 1000)
        assert result["rule_score"] == "2/3"


class TestVerificationAndRevision:
    def test_verify_returns_list_of_problems(self, travel_agent):
        agent, llm, _ = travel_agent
        llm.invoke.side_effect = lambda m: make_llm_response(
            "PROBLEM: Bar X is closed\n- PROBLEM: date is from 2026")
        problems = agent.verify_itinerary("text", "evidence")
        assert problems == ["Bar X is closed", "date is from 2026"]

    def test_verify_none_gives_empty_list(self, travel_agent):
        agent, llm, _ = travel_agent
        llm.invoke.side_effect = lambda m: make_llm_response("NONE")
        assert agent.verify_itinerary("text", "evidence") == []

    def test_revise_prompt_contains_problems(self, travel_agent):
        agent, llm, _ = travel_agent
        llm.invoke.side_effect = lambda m: make_llm_response("new text")
        result = agent.revise_itinerary("old", ["Bar X is closed"], "evidence")
        assert result == "new text"
        assert "Bar X is closed" in llm.invoke.call_args[0][0][0].content

    def test_plan_trip_revises_when_problems_found(self, travel_agent):
        agent, llm, _ = travel_agent
        original = llm.invoke.side_effect

        def reply(messages):
            if "verification agent" in messages[0].content:
                return make_llm_response("PROBLEM: something wrong")
            return original(messages)

        llm.invoke.side_effect = reply
        text = agent.plan_trip(VALID_ANSWERS)
        assert text.endswith("Revised.")
        assert agent.last_run == {"problems_found": 1, "revised": True}

    def test_plan_trip_without_problems_keeps_draft(self, travel_agent):
        agent, llm, _ = travel_agent
        text = agent.plan_trip(VALID_ANSWERS)
        assert text == VALID_ITINERARY
        assert agent.last_run["revised"] is False

    def test_plan_trip_without_revision_never_verifies(self, travel_agent):
        agent, llm, _ = travel_agent
        agent.plan_trip(VALID_ANSWERS, use_revision=False)
        prompts = [call[0][0][0].content for call in llm.invoke.call_args_list]
        assert not any("verification agent" in p for p in prompts)

    def test_self_check_adds_a_rule_to_the_prompt(self, travel_agent):
        agent, llm, _ = travel_agent
        state = agent.make_state(VALID_ANSWERS)
        agent.generate_itinerary(state, self_check=True)
        assert "check every named venue" in llm.invoke.call_args[0][0][0].content


class TestClaimJudge:
    def test_rates_are_calculated(self, travel_agent):
        agent, llm, _ = travel_agent
        llm.invoke.side_effect = lambda m: make_llm_response(
            "CLAIM | SUPPORTED | a\nCLAIM | SUPPORTED | b\nCLAIM | NOT_FOUND | c\nCLAIM | CONTRADICTED | d")
        result = agent.judge_claims("text", "evidence")
        assert result["claims_total"] == 4
        assert result["factual_accuracy"] == 0.5
        assert result["hallucination_rate"] == 0.5

    def test_no_claims_gives_no_rates(self, travel_agent):
        agent, llm, _ = travel_agent
        llm.invoke.side_effect = lambda m: make_llm_response("nothing useful")
        result = agent.judge_claims("text", "evidence")
        assert result["claims_total"] == 0
        assert result["factual_accuracy"] is None


class TestClaimLabelReader:
    def test_plain_format(self):
        import agent
        assert agent.read_claim_label("CLAIM | SUPPORTED | a bar") == "supported"

    def test_numbered_and_bold_format(self):
        import agent
        assert agent.read_claim_label("1. **Claim** | **NOT_FOUND** | a bar") == "not_found"

    def test_table_format_with_spaces(self):
        import agent
        assert agent.read_claim_label("| CLAIM 3 | Contradicted | a date |") == "contradicted"

    def test_line_without_label_is_ignored(self):
        import agent
        assert agent.read_claim_label("Here are the claims:") is None
        assert agent.read_claim_label("CLAIM | the venue is supported by the page | x") is None


class TestBenchmarkRun:
    def test_four_systems_share_one_search(self, travel_agent):
        import run_benchmark
        agent, llm, tavily = travel_agent
        query = run_benchmark.TEST_QUERIES[0]
        outputs, search_time, evidence = run_benchmark.generate_all_systems(agent, query)
        assert list(outputs.keys()) == run_benchmark.SYSTEMS
        assert tavily.search.call_count == 5

    def test_llm_only_prompt_has_no_search_text(self, travel_agent):
        import run_benchmark
        agent, llm, _ = travel_agent
        run_benchmark.generate_all_systems(agent, run_benchmark.TEST_QUERIES[0])
        prompts = [call[0][0][0].content for call in llm.invoke.call_args_list]
        itinerary_prompts = [p for p in prompts if p.startswith("Create a detailed travel itinerary")]
        assert "Sample search result 1" not in itinerary_prompts[0]
        assert "Sample search result 1" in itinerary_prompts[1]

    def test_csv_row_matches_header_length(self, travel_agent):
        import run_benchmark
        agent, llm, _ = travel_agent
        query = run_benchmark.TEST_QUERIES[0]
        outputs, search_time, evidence = run_benchmark.generate_all_systems(agent, query)
        evidence_text = run_benchmark.make_search_context(evidence, per_category=3)
        output = outputs["LLM_Only"]
        parts = run_benchmark.evaluate(agent, query, output["itinerary"], evidence_text)
        row = run_benchmark.make_row("LLM_Only", query, output, search_time, *parts)
        assert len(row) == len(run_benchmark.CSV_HEADER)


class TestTripDetailChecks:
    def make(self, duration, budget, dates):
        return {"duration": duration, "budget": budget, "dates": dates}

    def test_normal_trip_passes(self):
        from agent import check_trip_details
        assert check_trip_details(self.make(7, 1500.0, "June 2027")) is None

    def test_tiny_budget_is_rejected(self):
        from agent import check_trip_details
        assert check_trip_details(self.make(14, 20.0, "June 2027")) is not None

    def test_budget_below_fifty_per_day_is_rejected(self):
        from agent import check_trip_details
        assert check_trip_details(self.make(120, 300.0, "June 2027")) is not None

    def test_cheap_but_possible_budget_passes(self):
        from agent import check_trip_details
        assert check_trip_details(self.make(21, 1800.0, "November 2027")) is None

    def test_past_year_is_rejected(self):
        from agent import check_trip_details
        assert check_trip_details(self.make(7, 1500.0, "June 2019")) is not None

    def test_guardrail_returns_detail_problem_without_calling_model(self, travel_agent):
        agent, llm, _ = travel_agent
        state = agent.make_state(["Tokyo in June 2027", "14", "20", "Indian", "Food"])
        assert agent.guardrail_check(state) is not None
        llm.invoke.assert_not_called()
