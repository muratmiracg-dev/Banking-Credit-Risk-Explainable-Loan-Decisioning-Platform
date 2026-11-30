"""Exact additive Linear SHAP explanations for the logistic champion."""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.pipeline import Pipeline

from credit_risk.data import CATEGORICAL_FEATURES, NUMERIC_FEATURES


@dataclass
class LinearShapResult:
    """Global and local explanation artifacts."""

    global_importance: pd.DataFrame
    local_reasons: pd.DataFrame
    expected_log_odds: float
    max_additivity_error: float


def _friendly_name(transformed_name: str) -> str:
    name = transformed_name.replace("num__", "").replace("cat__", "")
    for feature in sorted(CATEGORICAL_FEATURES, key=len, reverse=True):
        prefix = f"{feature}_"
        if name.startswith(prefix):
            value = name[len(prefix) :]
            return f"{feature} = {value}"
    return name


def _reason_code(name: str, direction: str) -> str:
    cleaned = re.sub(r"[^A-Z0-9]+", "_", name.upper()).strip("_")[:36]
    return f"{direction}_{cleaned}"


def input_feature(transformed_name: str) -> str:
    """Return the application field a transformed (scaled or one-hot) column comes from."""
    name = transformed_name.replace("num__", "", 1).replace("cat__", "", 1)
    if transformed_name.startswith("cat__"):
        for feature in sorted(CATEGORICAL_FEATURES, key=len, reverse=True):
            if name.startswith(f"{feature}_"):
                return feature
    return name


def group_by_input_feature(
    feature_names: np.ndarray | list[str], shap_values: np.ndarray
) -> tuple[list[str], np.ndarray]:
    """Sum transformed-column SHAP values into one value per application field.

    One-hot columns of a categorical field share its contribution. Ranking them
    separately produced reasons such as "income_verified = Verified, RISK_UP" for an
    unverified applicant (the column the applicant does *not* have, versus its mean).
    The sum over a field's columns is still an exact, additive Linear SHAP value.
    """
    values = np.atleast_2d(np.asarray(shap_values, dtype=float))
    groups = [input_feature(str(name)) for name in feature_names]
    if len(groups) != values.shape[1]:
        raise ValueError("One feature name is required per SHAP column")
    order = list(dict.fromkeys(groups))
    index = {name: position for position, name in enumerate(order)}
    grouped = np.zeros((values.shape[0], len(order)))
    for column, name in enumerate(groups):
        grouped[:, index[name]] += values[:, column]
    return order, grouped


def reason_label(feature: str, application: pd.Series | dict[str, object]) -> str:
    """Name a reason after the applicant's own value for categorical fields."""
    if feature in CATEGORICAL_FEATURES:
        value = application.get(feature)
        shown = "missing" if value is None or pd.isna(value) else str(value)
        return f"{feature} = {shown}"
    return feature


def top_reason_indices(contributions: np.ndarray, top_n: int) -> list[int]:
    """Risk-increasing contributions first, padded with the next largest ones."""
    order = [int(index) for index in np.argsort(contributions, kind="stable")[::-1]]
    chosen = [index for index in order if contributions[index] > 0][:top_n]
    chosen.extend([index for index in order if index not in chosen][: top_n - len(chosen)])
    return chosen


def explain_logistic(
    model: Pipeline,
    development_frame: pd.DataFrame,
    scored_frame: pd.DataFrame,
    probability: np.ndarray,
    top_n: int = 4,
) -> LinearShapResult:
    """Compute exact interventional Linear SHAP values in log-odds space.

    For a linear model under the feature-independence assumption:
    phi_j = beta_j * (x_j - E[x_j]).
    """
    features = NUMERIC_FEATURES + CATEGORICAL_FEATURES
    preprocess = model.named_steps["preprocess"]
    classifier = model.named_steps["classifier"]
    background = np.asarray(preprocess.transform(development_frame[features]), dtype=float)
    transformed = np.asarray(preprocess.transform(scored_frame[features]), dtype=float)
    feature_names = preprocess.get_feature_names_out()
    coefficients = classifier.coef_[0]
    background_mean = background.mean(axis=0)
    shap_values = (transformed - background_mean) * coefficients
    expected_log_odds = float(classifier.intercept_[0] + background_mean @ coefficients)
    reconstructed = expected_log_odds + shap_values.sum(axis=1)
    clipped = np.clip(probability, 1e-8, 1 - 1e-8)
    model_log_odds = np.log(clipped / (1 - clipped))
    max_error = float(np.max(np.abs(reconstructed - model_log_odds)))

    global_importance = (
        pd.DataFrame(
            {
                "transformed_feature": feature_names,
                "feature": [_friendly_name(name) for name in feature_names],
                "mean_abs_shap_log_odds": np.abs(shap_values).mean(axis=0),
                "mean_shap_log_odds": shap_values.mean(axis=0),
                "coefficient": coefficients,
            }
        )
        .sort_values("mean_abs_shap_log_odds", ascending=False)
        .reset_index(drop=True)
    )
    groups, grouped_values = group_by_input_feature(feature_names, shap_values)
    rows: list[dict[str, object]] = []
    records = scored_frame[features].to_dict("records")
    for row_position, (application_id, pd_value) in enumerate(
        zip(scored_frame["application_id"], probability, strict=True)
    ):
        contributions = grouped_values[row_position]
        for rank, index in enumerate(top_reason_indices(contributions, top_n), start=1):
            feature = reason_label(groups[index], records[row_position])
            value = float(contributions[index])
            direction = "RISK_UP" if value >= 0 else "RISK_DOWN"
            rows.append(
                {
                    "application_id": application_id,
                    "predicted_pd": float(pd_value),
                    "reason_rank": rank,
                    "reason_code": _reason_code(feature, direction),
                    "feature": feature,
                    "shap_log_odds": value,
                    "direction": direction,
                    "explanation_scope": "Model contribution; not a legally sufficient adverse-action notice",
                }
            )
    return LinearShapResult(
        global_importance=global_importance,
        local_reasons=pd.DataFrame(rows),
        expected_log_odds=expected_log_odds,
        max_additivity_error=max_error,
    )
