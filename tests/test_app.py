from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

PAYLOAD = {
    "age": 30, "gender": "woman", "partner_age": 31,
    "relationship_years": 3, "relationship_quality": 4,
    "married": False, "cohabiting": True, "parental_approval": True,
    "education_years": 16, "partner_education_years": 16,
    "income_level": 10, "children": 0,
    "met_online": True, "safety_concern": False, "physical_violence": False,
    "gratitude": 5, "dialogue": 5, "phone_free_time": 5, "shared_leisure": 5,
    "trust_reliability": 4, "conflict_repair": 3, "shared_goals": 4,
    "emotional_support": 4, "boundaries": 5,
}


def test_health_and_home():
    assert client.get("/health").json() == {"status": "ok", "model_loaded": True}
    response = client.get("/")
    assert response.status_code == 200
    assert "Affinity" in response.text
    assert "Вопрос 1 из 8" in response.text
    assert "Личный кабинет" in response.text
    assert "Какой уровень дохода у вашей семьи?" not in response.text


def test_prediction_is_deterministic_and_monotonic():
    first = client.post("/api/predict", json=PAYLOAD).json()
    second = client.post("/api/predict", json=PAYLOAD).json()
    assert first == second
    probabilities = [point["probability"] for point in first["survival"]]
    assert probabilities == sorted(probabilities, reverse=True)
    assert all(point["lower"] <= point["probability"] <= point["upper"] for point in first["survival"])


def test_safety_gate_hides_prediction():
    response = client.post("/api/predict", json={**PAYLOAD, "safety_concern": True}).json()
    assert response["safety_gate"] is True
    assert response["survival"] == []


def test_physical_violence_hides_prediction():
    response = client.post("/api/predict", json={**PAYLOAD, "physical_violence": True}).json()
    assert response["safety_gate"] is True


def test_adult_minor_pair_is_rejected():
    mixed = client.post("/api/predict", json={**PAYLOAD, "partner_age": 17})
    assert mixed.status_code == 422


def test_teen_mode_avoids_adult_survival_prediction():
    teen = client.post("/api/predict", json={**PAYLOAD, "age": 16, "partner_age": 17}).json()
    assert teen["teen_mode"] is True
    assert "survival" not in teen
    assert 0 <= teen["wellbeing_score"] <= 100


def test_adult_age_modes():
    assert client.post("/api/predict", json={**PAYLOAD, "age": 22, "partner_age": 23}).json()["age_mode"] == "Молодые взрослые 18–24"
    assert client.post("/api/predict", json={**PAYLOAD, "age": 55, "partner_age": 58}).json()["age_mode"] == "Серебряный возраст 50+"


def test_large_age_gap_changes_context_not_model_contract():
    result = client.post("/api/predict", json={**PAYLOAD, "age": 28, "partner_age": 42}).json()
    assert result["age_gap_context"] is True
    assert len(result["survival"]) == 4


def test_relationship_profile_is_deterministic_and_has_five_dimensions():
    result = client.post("/api/predict", json=PAYLOAD).json()
    profile = result["relationship_profile"]
    assert len(profile["scores"]) == 5
    assert all(20 <= item["score"] <= 100 for item in profile["scores"])
    assert profile == client.post("/api/predict", json=PAYLOAD).json()["relationship_profile"]
    assert len(result["model_explanation"]) == 4
    assert len(result["plan_30_days"]) == 30


def test_probabilities_are_prior_corrected():
    result = client.post("/api/predict", json=PAYLOAD).json()
    assert result["probability_calibration"]
    reference = client.post("/api/predict", json={**PAYLOAD, "relationship_quality": 2}).json()
    assert reference["observed_breakup_risk_6y"] != client.post(
        "/api/predict", json={**PAYLOAD, "relationship_quality": 4}
    ).json()["observed_breakup_risk_6y"]
    happy = {**PAYLOAD, "relationship_quality": 5, "married": True, "relationship_years": 8}
    happy_result = client.post("/api/predict", json=happy).json()
    assert happy_result["observed_breakup_risk_6y"] <= 35


def test_perception_gaps_in_comparison():
    owner_answers = {**PAYLOAD, "own_engagement": 9, "perceived_partner_engagement": 4}
    created = client.post("/api/invites", json={"owner_name": "Алекс", "answers": owner_answers})
    token = created.json()["token"]
    partner_answers = {**PAYLOAD, "own_engagement": 8, "perceived_partner_engagement": 5}
    response = client.post(f"/api/invites/{token}/respond", json={"answers": partner_answers}).json()
    gaps = response["comparison"]["perception_gaps"]
    assert len(gaps) == 2
    by_view = {gap["view"]: gap for gap in gaps}
    assert by_view["Вы о партнёре"]["perceived"] == 4
    assert by_view["Вы о партнёре"]["actual"] == 8
    assert by_view["Вы о партнёре"]["gap"] == -4
    assert by_view["Партнёр о вас"]["gap"] == 5 - 9


def test_anonymous_partner_invite_and_comparison():
    created = client.post("/api/invites", json={"owner_name": "Алекс", "answers": PAYLOAD})
    assert created.status_code == 200
    token = created.json()["token"]
    status = client.get(f"/api/invites/{token}").json()
    assert status["owner_name"] == "Алекс"
    assert status["answered"] is False
    partner = {**PAYLOAD, "trust_reliability": 1, "shared_goals": 1}
    response = client.post(f"/api/invites/{token}/respond", json={"answers": partner})
    assert response.status_code == 200
    assert response.json()["comparison"]["blind_spots"]
    assert client.get(f"/api/invites/{token}/comparison").json()["ready"] is True
