"""Deterministic anomaly leads computed from governed materialized daily series."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date, timedelta
from math import isfinite
from statistics import fmean
from typing import Any, Mapping, Sequence


BASELINE_DAYS = 7
ALGORITHM = "previous_7_complete_day_mean"


@dataclass(frozen=True)
class AnomalyRule:
    warning_change_ratio: float
    critical_change_ratio: float
    minimum_baseline: float


ANOMALY_RULES: dict[str, AnomalyRule] = {
    "dau": AnomalyRule(0.15, 0.30, 100.0),
    "new_users": AnomalyRule(0.25, 0.50, 50.0),
}
DEFAULT_ANOMALY_METRICS = tuple(ANOMALY_RULES)


def detect_anomalies(
    metric_response: Mapping[str, Any],
    *,
    requested_start: str,
    requested_end: str,
) -> list[dict[str, Any]]:
    """Return explainable leads; never label a statistical lead as a root cause."""
    filters = dict((metric_response.get("request") or {}).get("filters") or {})
    signals: list[dict[str, Any]] = []
    for series in metric_response.get("series") or []:
        metric_id = str(series.get("metric_id") or "")
        rule = ANOMALY_RULES.get(metric_id)
        if rule is None:
            continue
        rows = sorted(
            (
                {"date": str(row.get("date"))[:10], "value": row.get("value")}
                for row in (series.get("rows") or [])
                if row.get("date") is not None and row.get("value") is not None and not row.get("partial", False)
            ),
            key=lambda row: row["date"],
        )
        days = [date.fromisoformat(r["date"]) for r in rows]
        if len(set(days)) != len(days):
            raise ValueError("Expected one observation per date")
        for index in range(BASELINE_DAYS, len(rows)):
            if not requested_start <= rows[index]["date"] <= requested_end:
                continue
            if days[index] - days[index - BASELINE_DAYS] != timedelta(days=BASELINE_DAYS):
                continue
            observed = float(rows[index]["value"])
            baseline_rows = rows[index - BASELINE_DAYS:index]
            baseline_values = [float(row["value"]) for row in baseline_rows]
            if not all(isfinite(v) for v in [observed, *baseline_values]):
                continue
            baseline = float(fmean(baseline_values))
            if abs(baseline) < rule.minimum_baseline:
                continue
            delta = observed - baseline
            delta_ratio = delta / abs(baseline)
            change = abs(delta_ratio)
            if change < rule.warning_change_ratio:
                continue
            severity = "critical" if change >= rule.critical_change_ratio else "warning"
            signal_date = rows[index]["date"]
            evidence_start = baseline_rows[0]["date"]
            direction = "up" if delta > 0 else "down"
            payload = {
                "metric_id": metric_id,
                "date": signal_date,
                "filters": filters,
                "version": series.get("version"),
                "algorithm": ALGORITHM,
            }
            signal_id = hashlib.sha256(
                json.dumps(payload, ensure_ascii=True, sort_keys=True).encode("utf-8")
            ).hexdigest()
            threshold_pct = (
                rule.critical_change_ratio if severity == "critical" else rule.warning_change_ratio
            ) * 100
            name = str(series.get("name") or metric_id)
            signals.append(
                {
                    "signal_id": signal_id,
                    "metric_id": metric_id,
                    "name": name,
                    "unit": series.get("unit"),
                    "version": series.get("version"),
                    "status": series.get("status"),
                    "date": signal_date,
                    "observed": observed,
                    "baseline": baseline,
                    "delta_abs": delta,
                    "delta_pct": delta_ratio * 100,
                    "direction": direction,
                    "severity": severity,
                    "algorithm": ALGORITHM,
                    "baseline_days": BASELINE_DAYS,
                    "threshold_pct": threshold_pct,
                    "scope": {"filters": filters},
                    "evidence_query": {
                        "metric_ids": [metric_id],
                        "start_date": evidence_start,
                        "end_date": signal_date,
                        "dimensions": ["date"],
                        "filters": filters,
                        "include_partial": False,
                    },
                    "message_cn": (
                        f"异常线索：{name} 于 {signal_date} 较前 {BASELINE_DAYS} 个完整日均值"
                        f"{'上升' if direction == 'up' else '下降'} {abs(delta_ratio) * 100:.1f}%。"
                    ),
                }
            )
    severity_rank = {"critical": 0, "warning": 1}
    return sorted(
        signals,
        key=lambda item: (
            severity_rank.get(str(item["severity"]), 9),
            str(item["date"]),
            str(item["metric_id"]),
        ),
    )


def validate_anomaly_metrics(metric_ids: Sequence[str] | None) -> tuple[str, ...]:
    requested = tuple(dict.fromkeys(str(item) for item in (metric_ids or DEFAULT_ANOMALY_METRICS)))
    if not requested or any(metric_id not in ANOMALY_RULES for metric_id in requested):
        raise ValueError("only registered anomaly-lead metrics may be queried")
    return requested
