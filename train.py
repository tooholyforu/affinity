from __future__ import annotations

import json
import urllib.request
import zipfile
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.metrics import accuracy_score, average_precision_score, brier_score_loss, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
MODELS = ROOT / "models"
BASE_URL = "https://eecs280staff.github.io/stats/data/HCMST_ver_3.04.tsv"
W5_URL = "https://stacks.stanford.edu/file/druid:ns183dp7831/HCMST_wave_5_supplement_ver_1.zip"

FEATURES = [
    "age", "gender", "relationship_years", "relationship_quality", "married",
    "cohabiting", "parental_approval", "age_difference", "education_years",
    "partner_education_years", "income_level", "children", "met_online",
]
CATEGORICAL = ["gender"]
NUMERIC = [column for column in FEATURES if column not in CATEGORICAL]


def download(url: str, target: Path) -> None:
    if target.exists():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {url}")
    urllib.request.urlretrieve(url, target)


def numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series.replace(r"^\s*$", np.nan, regex=True), errors="coerce")


def load_training_frame() -> tuple[pd.DataFrame, pd.Series]:
    base_path = RAW / "hcmst_2009.tsv"
    wave5_zip = RAW / "hcmst_wave5.zip"
    wave5_path = RAW / "HCMST_wave_5_supplement_ver_1.dta"
    download(BASE_URL, base_path)
    download(W5_URL, wave5_zip)
    if not wave5_path.exists():
        with zipfile.ZipFile(wave5_zip) as archive:
            archive.extractall(RAW)

    base = pd.read_csv(base_path, sep="\t", low_memory=False)
    wave5 = pd.read_stata(wave5_path, convert_categoricals=False)
    frame = base.merge(wave5[["caseid_new", "w2345_combo_breakup"]], on="caseid_new", how="inner")
    frame = frame[frame["w2345_combo_breakup"].notna()].copy()

    x = pd.DataFrame({
        "age": numeric(frame["ppage"]),
        "gender": numeric(frame["ppgender"]),
        "relationship_years": numeric(frame["how_long_relationship"]),
        "relationship_quality": numeric(frame["relationship_quality"]),
        "married": numeric(frame["married"]),
        "cohabiting": numeric(frame["coresident"]),
        "parental_approval": numeric(frame["parental_approval"]),
        "age_difference": numeric(frame["age_difference"]),
        "education_years": numeric(frame["respondent_yrsed"]),
        "partner_education_years": numeric(frame["partner_yrsed"]),
        "income_level": numeric(frame["ppincimp"]),
        "children": numeric(frame["children_in_hh"]),
        "met_online": numeric(frame["either_internet_adjusted"]).replace(-1, np.nan),
    })
    y = numeric(frame["w2345_combo_breakup"]).astype(int)
    return x, y


def expected_calibration_error(y_true: np.ndarray, probability: np.ndarray, bins: int = 10) -> float:
    edges = np.linspace(0, 1, bins + 1)
    error = 0.0
    for low, high in zip(edges[:-1], edges[1:]):
        mask = (probability >= low) & (probability < high if high < 1 else probability <= high)
        if mask.sum() == 0:
            continue
        error += mask.mean() * abs(probability[mask].mean() - y_true[mask].mean())
    return float(error)


def train() -> None:
    x, y = load_training_frame()
    x_train, x_test, y_train, y_test = train_test_split(
        x, y, test_size=0.25, random_state=42, stratify=y
    )
    preprocess = ColumnTransformer([
        ("numeric", Pipeline([
            ("imputer", SimpleImputer(strategy="median", add_indicator=True)),
            ("scale", StandardScaler()),
        ]), NUMERIC),
        ("gender", Pipeline([
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(handle_unknown="ignore")),
        ]), CATEGORICAL),
    ])
    base_model = MLPClassifier(
        hidden_layer_sizes=(32, 16), activation="relu", solver="adam", alpha=0.015,
        batch_size=64, learning_rate_init=0.001, max_iter=500, early_stopping=True,
        validation_fraction=0.18, n_iter_no_change=35, random_state=42,
    )
    model = CalibratedClassifierCV(estimator=base_model, method="sigmoid", cv=5)
    pipeline = Pipeline([("preprocess", preprocess), ("model", model)])
    pipeline.fit(x_train, y_train)
    probability = pipeline.predict_proba(x_test)[:, 1]
    prediction = (probability >= 0.5).astype(int)

    metrics = {
        "dataset": "How Couples Meet and Stay Together (HCMST) 2009, waves through 2015",
        "source_url": "https://data.stanford.edu/hcmst",
        "target": "observed breakup by wave 5",
        "rows_total": int(len(x)), "rows_train": int(len(x_train)), "rows_test": int(len(x_test)),
        "positive_rate": round(float(y.mean()), 4),
        "roc_auc": round(float(roc_auc_score(y_test, probability)), 4),
        "pr_auc": round(float(average_precision_score(y_test, probability)), 4),
        "brier_score": round(float(brier_score_loss(y_test, probability)), 4),
        "accuracy_at_0_5": round(float(accuracy_score(y_test, prediction)), 4),
        "expected_calibration_error": round(expected_calibration_error(y_test.to_numpy(), probability), 4),
        "calibrated": True,
        "calibration_method": "sigmoid (Platt), 5-fold CV",
        "random_state": 42,
        "features": FEATURES,
        "limitations": [
            "Наблюдательные данные из США не доказывают причинность и могут плохо переноситься на другие страны.",
            "Целевая переменная — расставание к 2015 году; горизонт 10 лет является экстраполяцией.",
            "Модель не предназначена для жизненно важных решений и не заменяет психолога.",
        ],
    }
    MODELS.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipeline, MODELS / "affinity_mlp.joblib")
    (MODELS / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(metrics, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    train()
