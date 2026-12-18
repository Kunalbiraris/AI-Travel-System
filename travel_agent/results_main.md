# Results for benchmark `main`

## Table 1. Means (standard deviation) over destinations

| System | Factual accuracy (share of claims supported) | Hallucination rate (share of claims not supported) | Hallucination score of the critic (0 to 1) | Response time (seconds) |
|---|---|---|---|---|
| LLM_Only | 0.95 (0.06) | 0.05 (0.06) | 0.11 (0.12) | 5.19 (0.67) |
| LLM_With_Retrieval | 0.97 (0.06) | 0.03 (0.06) | 0.20 (0.05) | 20.35 (4.57) |
| Single_Agent | 0.98 (0.03) | 0.02 (0.03) | 0.21 (0.09) | 19.44 (4.86) |
| Verification_Revision | 0.97 (0.08) | 0.03 (0.08) | 0.16 (0.07) | 24.21 (4.35) |

## Table 2. Constraint satisfaction

| System | Right number of days | Budget lines add up | Flights line present | Interests met (LLM check, mean of 4) |
|---|---|---|---|---|
| LLM_Only | 10 of 10 | 10 of 10 | 10 of 10 | 3.80 |
| LLM_With_Retrieval | 10 of 10 | 10 of 10 | 10 of 10 | 3.90 |
| Single_Agent | 9 of 10 | 7 of 10 | 9 of 10 | 3.70 |
| Verification_Revision | 10 of 10 | 10 of 10 | 10 of 10 | 3.90 |

## Table 3. Paired comparisons (same destination)

| Question | Comparison | Measure | Mean difference | Wilcoxon p | Pairs |
|---|---|---|---|---|---|
| RQ1 | LLM_With_Retrieval minus LLM_Only | Factual accuracy | +0.025 | 0.250 | 10 |
| RQ1 | LLM_With_Retrieval minus LLM_Only | Hallucination rate | -0.025 | 0.250 | 10 |
| RQ2 | Verification_Revision minus Single_Agent | Factual accuracy | -0.008 | 1.000 | 10 |
| RQ2 | Verification_Revision minus Single_Agent | Hallucination rate | +0.008 | 1.000 | 10 |
| RQ2 | Verification_Revision minus LLM_With_Retrieval | Factual accuracy | +0.000 | 1.000 | 10 |
| RQ2 | Verification_Revision minus LLM_With_Retrieval | Hallucination rate | -0.000 | 1.000 | 10 |

The verification agent found at least one problem and revised the itinerary in 8 of 10 trips.
