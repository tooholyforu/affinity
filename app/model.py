from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from .schemas import PredictionRequest

ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "models" / "affinity_mlp.joblib"
METRICS_PATH = ROOT / "models" / "metrics.json"

pipeline = joblib.load(MODEL_PATH)
metrics = json.loads(METRICS_PATH.read_text(encoding="utf-8"))

POSITIVE_RATE = float(metrics.get("positive_rate", 0.1885))
CALIBRATED = bool(metrics.get("calibrated", False))


def corrected_probability(raw_probability: float) -> float:
    if CALIBRATED:
        return float(raw_probability)
    odds_ratio = POSITIVE_RATE / (1 - POSITIVE_RATE)
    numerator = raw_probability * odds_ratio
    return float(numerator / (numerator + 1 - raw_probability))


def breakup_probability(frame: pd.DataFrame) -> float:
    return corrected_probability(float(pipeline.predict_proba(frame)[0, 1]))


def feature_frame(payload: PredictionRequest, simulated: bool = True) -> pd.DataFrame:
    quality = float(payload.relationship_quality)
    if simulated:
        habit_mean = np.mean([payload.gratitude, payload.dialogue, payload.phone_free_time, payload.shared_leisure])
        quality = float(np.clip(quality + (habit_mean - 5.5) * 0.16, 1, 5))
    gender = {"woman": 2, "man": 1}.get(payload.gender, np.nan)
    return pd.DataFrame([{
        "age": payload.age,
        "gender": gender,
        "relationship_years": payload.relationship_years,
        "relationship_quality": quality,
        "married": int(payload.married),
        "cohabiting": int(payload.cohabiting),
        "parental_approval": int(payload.parental_approval),
        "age_difference": abs(payload.age - payload.partner_age),
        "education_years": payload.education_years,
        "partner_education_years": payload.partner_education_years,
        "income_level": payload.income_level,
        "children": payload.children,
        "met_online": int(payload.met_online),
    }])


def survival_curve(breakup_probability_6y: float) -> list[dict]:
    annual_survival = max(0.02, 1 - breakup_probability_6y) ** (1 / 6)
    margins = {1: 8, 3: 13, 5: 18, 10: 28}
    points = []
    for year in (1, 3, 5, 10):
        probability = round(100 * annual_survival**year)
        points.append({
            "year": year,
            "probability": probability,
            "lower": max(1, probability - margins[year]),
            "upper": min(99, probability + margins[year]),
        })
    return points


def relationship_profile(payload: PredictionRequest) -> dict:
    values = {
        "Доверие": payload.trust_reliability,
        "Восстановление после конфликтов": payload.conflict_repair,
        "Общие цели": payload.shared_goals,
        "Эмоциональная поддержка": payload.emotional_support,
        "Личные границы": payload.boundaries,
    }
    recommendations_by_key = {
        "Доверие": "Договоритесь, какие обещания особенно важны, и раз в неделю спокойно сверяйте ожидания.",
        "Восстановление после конфликтов": "После спора возвращайтесь к теме в спокойное время и формулируйте одну конкретную просьбу без обвинений.",
        "Общие цели": "Сравните планы на ближайший год: учёба, работа, место жизни, отдых и формат отношений.",
        "Эмоциональная поддержка": "Спросите друг друга: «Тебе сейчас нужен совет, помощь или чтобы я просто выслушал(а)?»",
        "Личные границы": "Назовите по две личные границы каждого и заранее договоритесь, как сообщать о дискомфорте.",
    }
    weakest = sorted(values, key=values.get)[:3]
    return {
        "scores": [{"name": name, "score": score * 20} for name, score in values.items()],
        "recommendations": [recommendations_by_key[name] for name in weakest if values[name] < 5],
    }


def model_explanation(payload: PredictionRequest) -> list[dict]:
    frame = feature_frame(payload, simulated=False)
    base_risk = breakup_probability(frame)
    references = {
        "Возраст": ("age", 35),
        "Разница в возрасте": ("age_difference", 4),
        "Длительность отношений": ("relationship_years", 3),
        "Оценка качества отношений": ("relationship_quality", 3),
    }
    factors = []
    for name, (column, reference) in references.items():
        changed = frame.copy()
        changed.loc[0, column] = reference
        reference_risk = breakup_probability(changed)
        delta = reference_risk - base_risk
        factors.append({
            "name": name,
            "impact_pp": round(abs(delta) * 100, 1),
            "direction": "поддерживает текущую траекторию" if delta > 0 else "повышает оценённый риск",
        })
    return sorted(factors, key=lambda item: item["impact_pp"], reverse=True)


def thirty_day_plan(payload: PredictionRequest) -> list[dict]:
    profile = relationship_profile(payload)
    weakest = [item["name"] for item in sorted(profile["scores"], key=lambda item: item["score"])[:2]]
    focus = " и ".join(weakest).lower()
    tasks = [
        "Обсудите, что каждый считает хорошими отношениями, по 10 минут без перебивания.",
        "Назовите партнёру одну конкретную вещь, за которую вы благодарны сегодня.",
        "Проведите 30 минут вместе без телефонов и фонового видео.",
        "Спросите: «Как я могу поддержать тебя на этой неделе?» — и запишите ответ.",
        "Выберите одну небольшую совместную цель на ближайшие семь дней.",
        "Обсудите одну личную границу каждого без попытки спорить или переубеждать.",
        "После напряжённого момента сформулируйте одну просьбу через «мне важно…».",
        "Запланируйте простой совместный досуг, который нравится обоим.",
        "Сверьте планы на ближайшие три месяца и отметьте одно расхождение.",
        "Подведите итог недели: что стало легче и что стоит попробовать иначе.",
    ]
    return [{"day": day, "task": tasks[(day - 1) % len(tasks)], "focus": focus} for day in range(1, 31)]


def predict(payload: PredictionRequest) -> dict:
    if payload.safety_concern or payload.physical_violence:
        return {"safety_gate": True, "survival": [], "baseline": []}
    if payload.age < 18:
        habit_mean = float(np.mean([payload.gratitude, payload.dialogue, payload.phone_free_time, payload.shared_leisure]))
        wellbeing = round(np.clip(payload.relationship_quality * 12 + habit_mean * 3 + (10 if payload.parental_approval else 0), 20, 100))
        return {
            "safety_gate": False,
            "teen_mode": True,
            "age_mode": "Тинейджеры 14–17",
            "wellbeing_score": wellbeing,
            "recommendations": [
                "Сохраняйте общение с друзьями и близкими вне отношений.",
                "Уважайте границы, право сказать «нет» и личное пространство друг друга.",
                "Если в отношениях страшно или есть контроль — расскажите взрослому, которому доверяете.",
            ],
            "relationship_profile": relationship_profile(payload),
            "plan_30_days": thirty_day_plan(payload),
            "disclaimer": "Подростковый режим не предсказывает срок отношений: взрослая модель HCMST для этого неприменима.",
        }
    age_mode = (
        "Молодые взрослые 18–24" if payload.age <= 24 else
        "Партнёрство 25–34" if payload.age <= 34 else
        "Зрелые отношения 35–49" if payload.age <= 49 else
        "Серебряный возраст 50+"
    )
    age_gap_context = abs(payload.age - payload.partner_age) >= 10
    base_breakup = breakup_probability(feature_frame(payload, simulated=False))
    scenario_breakup = breakup_probability(feature_frame(payload, simulated=True))
    baseline = survival_curve(base_breakup)
    survival = survival_curve(scenario_breakup)
    gain = survival[-1]["probability"] - baseline[-1]["probability"]
    return {
        "safety_gate": False,
        "teen_mode": False,
        "age_mode": age_mode,
        "age_gap_context": age_gap_context,
        "survival": survival,
        "baseline": baseline,
        "scenario_gain_10y": gain,
        "observed_breakup_risk_6y": round(scenario_breakup * 100),
        "model": "HCMST MLPClassifier (32×16)",
        "probability_calibration": metrics.get("calibration_method", "calibrated") if CALIBRATED else "prior-shift (Elkan 2001)",
        "test_roc_auc": metrics["roc_auc"],
        "disclaimer": "Сервис показывает корреляцию на основе похожих пар, а не прямую причинно-следственную связь. Это текущая траектория, если ничего не менять, а не приговор.",
        "relationship_profile": relationship_profile(payload),
        "model_explanation": model_explanation(payload),
        "plan_30_days": thirty_day_plan(payload),
    }
