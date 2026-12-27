"""Versioned retention semantics shared by Web, MCP, and materializers."""
from __future__ import annotations

from typing import Any


CONTRACT_VERSION = "1.0.0"
OBSERVED_RETENTION_DAYS = (1, 3, 7)
PREDICTED_RETENTION_DAY = 14


def observed_retention_metadata() -> dict[str, Any]:
    return {
        "contract_version": CONTRACT_VERSION,
        "metric_kind": "observed_exact_day_retention",
        "primary_days": list(OBSERVED_RETENTION_DAYS),
        "cohort_grain": "registration_date",
        "numerator": "same scoped registration cohort active on exact T+N natural day",
        "denominator": "same scoped registration cohort users",
        "t14_prediction_separate": True,
    }
