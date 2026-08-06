"""The demo catalogue and the proof that the engine actually discriminates."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import ErrorCode
from app.domain.enums import AnalysisStage
from app.domain.services.demo_service import get_demo_scenarios
from app.schemas.demo import DemoScenario
from tests.fixtures.api_helpers import (
    API_PREFIX,
    assert_error_envelope,
    poll_until_terminal,
    read_result,
)

EXPECTED_SCENARIO_COUNT = 3


def _run_scenario(client: TestClient, scenario_id: str) -> dict[str, Any]:
    created = client.post(f"{API_PREFIX}/demo-scenarios/{scenario_id}/analyses")
    assert created.status_code == 202, created.text
    analysis_id = created.json()["analysis_id"]
    status = poll_until_terminal(client, analysis_id)
    assert status["stage"] == AnalysisStage.COMPLETED.value, status
    return read_result(client, analysis_id)


# ---------------------------------------------------------------- catalogue
def test_the_catalogue_lists_three_scenarios(client: TestClient) -> None:
    response = client.get(f"{API_PREFIX}/demo-scenarios")

    assert response.status_code == 200
    scenarios = [DemoScenario.model_validate(item) for item in response.json()["scenarios"]]
    assert len(scenarios) == EXPECTED_SCENARIO_COUNT
    assert [item.expected_band for item in scenarios] == ["strong", "moderate", "weak"]
    assert len({item.id for item in scenarios}) == EXPECTED_SCENARIO_COUNT
    for scenario in scenarios:
        assert scenario.title_tr and scenario.title_en
        assert scenario.description_tr and scenario.description_en
        assert scenario.role
        assert scenario.highlights


def test_the_catalogue_never_exposes_the_scenario_documents(client: TestClient) -> None:
    response = client.get(f"{API_PREFIX}/demo-scenarios")

    body = response.text
    assert "cv_text" not in body
    assert "job_text" not in body
    for data in get_demo_scenarios():
        assert data.cv_text[:60] not in body


def test_an_unknown_scenario_is_a_not_found_envelope(client: TestClient) -> None:
    response = client.post(f"{API_PREFIX}/demo-scenarios/does-not-exist/analyses")

    assert_error_envelope(response, code=ErrorCode.DEMO_SCENARIO_NOT_FOUND.value, status=404)


def test_a_malformed_scenario_id_is_rejected_by_the_path_validator(
    client: TestClient,
) -> None:
    response = client.post(f"{API_PREFIX}/demo-scenarios/Not_A_Slug/analyses")

    assert_error_envelope(response, code=ErrorCode.VALIDATION_ERROR.value, status=422)


# ------------------------------------------------------------------ running
@pytest.mark.parametrize("scenario_id", [data.scenario.id for data in get_demo_scenarios()])
def test_every_scenario_runs_through_the_real_pipeline(
    client: TestClient, scenario_id: str
) -> None:
    result = _run_scenario(client, scenario_id)

    assert result["metadata"]["demo_scenario_id"] == scenario_id
    assert 0.0 <= result["score"]["overall_score"] <= 100.0
    assert len(result["score"]["sub_scores"]) == 7
    assert result["explanation"]["summary"]
    # Nothing is pre-computed: the run produced its own model attribution.
    assert result["metadata"]["model_info"]["scoring_version"] == "1.0"
    assert result["metadata"]["duration_ms"] is not None


def test_the_three_scenarios_produce_three_different_scores(client: TestClient) -> None:
    scores = {
        data.scenario.expected_band: _run_scenario(client, data.scenario.id)["score"][
            "overall_score"
        ]
        for data in get_demo_scenarios()
    }

    assert len(set(scores.values())) == EXPECTED_SCENARIO_COUNT, scores
    assert scores["strong"] > scores["moderate"] > scores["weak"], (
        f"the demo scenarios must be ordered by design intent, got {scores}"
    )
    # A meaningful gap, not three values that happen to differ in the decimals.
    assert scores["strong"] - scores["weak"] > 20.0, scores


def test_the_weak_scenario_reports_the_gaps_that_cost_it_the_points(
    client: TestClient,
) -> None:
    weak = next(data for data in get_demo_scenarios() if data.scenario.expected_band == "weak")

    result = _run_scenario(client, weak.scenario.id)

    assert result["skills"]["missing_required"]
    assert result["explanation"]["gaps"]
    assert result["recommendations"]["items"]
    assert result["recommendations"]["critical_count"] > 0


def test_the_strong_scenario_reports_verified_required_skills(
    client: TestClient,
) -> None:
    strong = next(data for data in get_demo_scenarios() if data.scenario.expected_band == "strong")

    result = _run_scenario(client, strong.scenario.id)

    assert result["skills"]["matched_required"]
    assert len(result["skills"]["matched_required"]) > len(result["skills"]["missing_required"])
    assert result["explanation"]["strengths"]


def test_running_the_same_scenario_twice_gives_the_same_score(
    client: TestClient,
) -> None:
    scenario_id = get_demo_scenarios()[0].scenario.id

    first = _run_scenario(client, scenario_id)
    second = _run_scenario(client, scenario_id)

    assert first["score"]["overall_score"] == second["score"]["overall_score"]
    assert first["score"]["weights_used"] == second["score"]["weights_used"]
    assert [item["id"] for item in first["recommendations"]["items"]] == [
        item["id"] for item in second["recommendations"]["items"]
    ]
