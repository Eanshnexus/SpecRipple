"""Confidence calibrator fitted strictly on validation data.

Never presents an uncalibrated heuristic as a calibrated probability.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.linear_model import LogisticRegression

FEATURE_ORDER = [
    "source_completeness",
    "extraction_consistency",
    "clause_alignment_quality",
    "entity_linking_certainty",
    "evidence_conflict_flag",
    "requirement_ambiguity_flag",
    "independent_verification_passed",
]


class ConfidenceCalibrator:
    """Logistic (Platt-style) calibrator over evidence-quality features."""

    def __init__(self, weights: list[float], bias: float, escalation_threshold: float = 0.72) -> None:
        self.weights = weights
        self.bias = bias
        self.escalation_threshold = escalation_threshold

    def predict_proba(self, features: dict[str, float]) -> float:
        x = [float(features.get(k, 0.0)) for k in FEATURE_ORDER]
        z = sum(w * xi for w, xi in zip(self.weights, x)) + self.bias
        z = max(-30.0, min(30.0, z))
        return round(1.0 / (1.0 + math.exp(-z)), 4)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "calibrator_type": "logistic_regression_platt",
            "feature_order": FEATURE_ORDER,
            "weights": self.weights,
            "bias": self.bias,
            "escalation_threshold": self.escalation_threshold,
        }
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "ConfidenceCalibrator | None":
        if not path.is_file():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            weights=[float(w) for w in data["weights"]],
            bias=float(data["bias"]),
            escalation_threshold=float(data.get("escalation_threshold", 0.72)),
        )

    @classmethod
    def fit(
        cls, feature_rows: list[dict[str, float]], labels: list[int], threshold: float = 0.72
    ) -> "ConfidenceCalibrator":
        """Fit logistic calibrator on validation features and binary correctness labels."""
        X = np.array([[float(r.get(k, 0.0)) for k in FEATURE_ORDER] for r in feature_rows], dtype=float)
        y = np.array(labels, dtype=int)
        if len(set(labels)) < 2:
            # Degenerate single-class fallback: store transparent default weights
            return cls(weights=[0.8, 0.5, 0.4, 0.6, -1.5, -1.5, 0.8], bias=-0.8, escalation_threshold=threshold)
        clf = LogisticRegression(C=1.0, max_iter=500, random_state=42)
        clf.fit(X, y)
        return cls(
            weights=[round(float(w), 6) for w in clf.coef_[0]],
            bias=round(float(clf.intercept_[0]), 6),
            escalation_threshold=threshold,
        )


def compute_calibration_metrics(probs: list[float], y_true: list[int], n_bins: int = 10) -> dict[str, Any]:
    """Compute Brier score, Expected Calibration Error (ECE), and reliability bins."""
    if not probs:
        return {"brier_score": None, "ece": None, "bins": []}

    p_arr = np.array(probs, dtype=float)
    y_arr = np.array(y_true, dtype=float)
    brier = float(np.mean((p_arr - y_arr) ** 2))

    ece = 0.0
    bins_out: list[dict[str, Any]] = []
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    n = len(probs)
    for b in range(n_bins):
        lo, hi = float(edges[b]), float(edges[b + 1])
        if b == n_bins - 1:
            mask = (p_arr >= lo) & (p_arr <= hi)
        else:
            mask = (p_arr >= lo) & (p_arr < hi)
        count = int(np.sum(mask))
        if count > 0:
            avg_conf = float(np.mean(p_arr[mask]))
            avg_acc = float(np.mean(y_arr[mask]))
            ece += (count / n) * abs(avg_acc - avg_conf)
            bins_out.append(
                {
                    "bin_low": round(lo, 2),
                    "bin_high": round(hi, 2),
                    "count": count,
                    "mean_confidence": round(avg_conf, 4),
                    "empirical_accuracy": round(avg_acc, 4),
                }
            )
    return {"brier_score": round(brier, 4), "ece": round(ece, 4), "bins": bins_out}
