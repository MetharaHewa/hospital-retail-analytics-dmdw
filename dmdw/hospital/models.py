"""Readmission-risk prediction models.

Three scikit-learn models are always available and trained on the same
pre-processing pipeline:

* Logistic Regression   - interpretable baseline
* Random Forest         - bagged trees, robust to non-linearities
* Gradient Boosting     - ``HistGradientBoostingClassifier``

A deep-learning tabular model, **TabNet** (``pytorch-tabnet``), is supported
as an optional extra; it is only offered when the package is installed.

All models use class weighting because readmissions are the minority class,
and are evaluated with ROC-AUC, precision, recall and F1 (accuracy alone is
misleading on imbalanced data).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

from dmdw import config

TARGET = "readmitted"
NUMERIC_FEATURES = ["age", "length_of_stay", "comorbidities", "bill_amount"]
ORDINAL_FEATURES = ["severity"]
CATEGORICAL_FEATURES = ["department", "patient_type", "gender", "insurance", "followup_required"]
FEATURES = NUMERIC_FEATURES + ORDINAL_FEATURES + CATEGORICAL_FEATURES


# --------------------------------------------------------------------------
# Optional deep-learning model
# --------------------------------------------------------------------------
def tabnet_available() -> bool:
    try:
        import pytorch_tabnet  # noqa: F401
    except Exception:  # noqa: BLE001
        return False
    return True


class TabNetModel(BaseEstimator, ClassifierMixin):
    """Minimal scikit-learn wrapper around ``pytorch_tabnet.TabNetClassifier``."""

    def __init__(self, max_epochs: int = 60, patience: int = 10, seed: int = config.RANDOM_SEED):
        self.max_epochs = max_epochs
        self.patience = patience
        self.seed = seed

    def fit(self, X, y):
        from pytorch_tabnet.tab_model import TabNetClassifier

        X = np.asarray(X, dtype=np.float32)
        y = np.asarray(y)
        X_tr, X_val, y_tr, y_val = train_test_split(X, y, test_size=0.15, stratify=y, random_state=self.seed)
        self.model_ = TabNetClassifier(n_d=8, n_a=8, n_steps=3, seed=self.seed, verbose=0)
        self.model_.fit(
            X_tr, y_tr,
            eval_set=[(X_val, y_val)],
            eval_metric=["auc"],
            max_epochs=self.max_epochs,
            patience=self.patience,
            batch_size=256,
            virtual_batch_size=64,
            weights=1,  # inverse-frequency class weighting
        )
        self.classes_ = np.unique(y)
        return self

    def predict_proba(self, X):
        return self.model_.predict_proba(np.asarray(X, dtype=np.float32))

    def predict(self, X):
        return self.classes_[self.predict_proba(X).argmax(axis=1)]


# --------------------------------------------------------------------------
# Pipelines
# --------------------------------------------------------------------------
def build_preprocessor() -> ColumnTransformer:
    return ColumnTransformer(
        [
            ("num", StandardScaler(), NUMERIC_FEATURES),
            ("sev", OrdinalEncoder(categories=[config.SEVERITY_LEVELS]), ORDINAL_FEATURES),
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL_FEATURES),
        ]
    )


def model_zoo(include_tabnet: bool = False) -> dict[str, object]:
    seed = config.RANDOM_SEED
    zoo: dict[str, object] = {
        "Logistic Regression": LogisticRegression(max_iter=2000, class_weight="balanced"),
        "Random Forest": RandomForestClassifier(
            n_estimators=200, min_samples_leaf=5, class_weight="balanced_subsample", n_jobs=-1, random_state=seed
        ),
        "Gradient Boosting": HistGradientBoostingClassifier(
            max_iter=250, learning_rate=0.05, max_leaf_nodes=15, class_weight="balanced", random_state=seed
        ),
    }
    if include_tabnet and tabnet_available():
        zoo["TabNet (deep learning)"] = TabNetModel()
    return zoo


# --------------------------------------------------------------------------
# Training & evaluation
# --------------------------------------------------------------------------
@dataclass
class ModelReport:
    name: str
    pipeline: Pipeline
    accuracy: float
    precision: float
    recall: float
    f1: float
    roc_auc: float
    confusion: np.ndarray
    roc_points: pd.DataFrame

    def metrics_row(self) -> dict[str, float | str]:
        return {
            "Model": self.name,
            "ROC-AUC": self.roc_auc,
            "Accuracy": self.accuracy,
            "Precision": self.precision,
            "Recall": self.recall,
            "F1": self.f1,
        }


@dataclass
class TrainingResult:
    reports: dict[str, ModelReport]
    X_test: pd.DataFrame
    y_test: pd.Series
    base_rate: float
    feature_importance: pd.DataFrame = field(default_factory=pd.DataFrame)

    @property
    def best_name(self) -> str:
        return max(self.reports.values(), key=lambda r: r.roc_auc).name

    @property
    def best(self) -> ModelReport:
        return self.reports[self.best_name]

    def metrics_table(self) -> pd.DataFrame:
        table = pd.DataFrame([r.metrics_row() for r in self.reports.values()])
        return table.sort_values("ROC-AUC", ascending=False).reset_index(drop=True)


def _evaluate(name: str, pipe: Pipeline, X_test: pd.DataFrame, y_test: pd.Series) -> ModelReport:
    proba = pipe.predict_proba(X_test)[:, 1]
    pred = (proba >= 0.5).astype(int)
    fpr, tpr, _ = roc_curve(y_test, proba)
    return ModelReport(
        name=name,
        pipeline=pipe,
        accuracy=accuracy_score(y_test, pred),
        precision=precision_score(y_test, pred, zero_division=0),
        recall=recall_score(y_test, pred, zero_division=0),
        f1=f1_score(y_test, pred, zero_division=0),
        roc_auc=roc_auc_score(y_test, proba),
        confusion=confusion_matrix(y_test, pred, labels=[0, 1]),
        roc_points=pd.DataFrame({"fpr": fpr, "tpr": tpr}),
    )


def train_models(
    df: pd.DataFrame,
    include_tabnet: bool = False,
    compute_importance: bool = True,
    seed: int = config.RANDOM_SEED,
) -> TrainingResult:
    """Train every model in the zoo on an 80/20 stratified split and evaluate it."""
    X = df[FEATURES].copy()
    X["severity"] = X["severity"].astype(str)
    y = df[TARGET].astype(int)
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=config.TEST_SIZE, stratify=y, random_state=seed
    )

    reports: dict[str, ModelReport] = {}
    for name, estimator in model_zoo(include_tabnet).items():
        pipe = Pipeline([("prep", build_preprocessor()), ("model", estimator)])
        pipe.fit(X_train, y_train)
        reports[name] = _evaluate(name, pipe, X_test, y_test)

    result = TrainingResult(reports, X_test, y_test, base_rate=float(y.mean()))
    if compute_importance:
        result.feature_importance = feature_importance(result.best.pipeline, X_test, y_test, seed)
    return result


def feature_importance(pipe: Pipeline, X_test: pd.DataFrame, y_test: pd.Series, seed: int) -> pd.DataFrame:
    """Permutation importance (drop in ROC-AUC) on the *original* input columns."""
    imp = permutation_importance(pipe, X_test, y_test, scoring="roc_auc", n_repeats=5, random_state=seed, n_jobs=1)
    out = pd.DataFrame({"feature": X_test.columns, "importance": imp.importances_mean, "std": imp.importances_std})
    return out.sort_values("importance", ascending=False).reset_index(drop=True)


# --------------------------------------------------------------------------
# Inference
# --------------------------------------------------------------------------
def risk_band(probability_pct: float) -> str:
    for band, (lo, hi) in config.RISK_BANDS.items():
        if lo <= probability_pct < hi:
            return band
    return "High"


def predict_risk(pipe: Pipeline, patients: pd.DataFrame) -> pd.DataFrame:
    """Score one or many patients. Returns probability (%) and risk band per row."""
    X = patients[FEATURES].copy()
    X["severity"] = X["severity"].astype(str)
    proba = pipe.predict_proba(X)[:, 1] * 100
    return pd.DataFrame(
        {"readmission_risk_pct": proba.round(1), "risk_band": [risk_band(p) for p in proba]},
        index=patients.index,
    )
