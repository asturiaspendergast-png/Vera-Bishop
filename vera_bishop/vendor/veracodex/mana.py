"""Visible, bounded operation budgets (mana); not a claim of physical battery telemetry."""
from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any

from .errors import ManaLimitExceeded


@dataclass(frozen=True, slots=True)
class ManaVector:
    compute_units: int = 0
    storage_bytes: int = 0
    time_ms: int = 0
    network_bytes: int = 0

    def __post_init__(self) -> None:
        for field_name in ("compute_units", "storage_bytes", "time_ms", "network_bytes"):
            value = getattr(self, field_name)
            if isinstance(value, bool) or int(value) != value or value < 0:
                raise ValueError(f"{field_name} must be a non-negative integer")

    def to_dict(self) -> dict[str, int]:
        return {
            "compute_units": int(self.compute_units),
            "storage_bytes": int(self.storage_bytes),
            "time_ms": int(self.time_ms),
            "network_bytes": int(self.network_bytes),
        }


@dataclass(frozen=True, slots=True)
class ManaBudget:
    compute_units: int = 75_000
    storage_bytes: int = 10_485_760
    time_ms: int = 15_000
    network_bytes: int = 0

    def violations(self, cost: ManaVector) -> list[str]:
        return [
            f"{name} estimate {getattr(cost, name)} exceeds limit {getattr(self, name)}"
            for name in ("compute_units", "storage_bytes", "time_ms", "network_bytes")
            if getattr(cost, name) > getattr(self, name)
        ]

    def require(self, cost: ManaVector) -> None:
        violations = self.violations(cost)
        if violations:
            raise ManaLimitExceeded(violations)

    def to_dict(self) -> dict[str, int]:
        return {
            "compute_units": self.compute_units,
            "storage_bytes": self.storage_bytes,
            "time_ms": self.time_ms,
            "network_bytes": self.network_bytes,
        }


def mana_status(database: Any, budget: ManaBudget) -> dict[str, Any]:
    with database.connect() as connection:
        rows = connection.execute(
            "SELECT spell_name, COUNT(*) AS calls, SUM(allowed) AS allowed_calls, "
            "SUM(actual_elapsed_ms) AS elapsed_ms, SUM(reported_bytes_written) AS reported_bytes_written, "
            "SUM(records_scanned) AS records_scanned "
            "FROM mana_events GROUP BY spell_name ORDER BY spell_name"
        ).fetchall()
        recent = connection.execute(
            "SELECT spell_name, estimated_json, allowed, actual_elapsed_ms, reported_bytes_written, records_scanned, status, created_at "
            "FROM mana_events ORDER BY mana_id DESC LIMIT 10"
        ).fetchall()
    return {
        "limits_per_operation": budget.to_dict(),
        "usage_by_spell": [
            {
                "spell_name": row["spell_name"],
                "calls": int(row["calls"] or 0),
                "allowed_calls": int(row["allowed_calls"] or 0),
                "elapsed_ms": round(float(row["elapsed_ms"] or 0), 3),
                "reported_bytes_written": int(row["reported_bytes_written"] or 0),
                "records_scanned": int(row["records_scanned"] or 0),
            }
            for row in rows
        ],
        "recent_events": [
            {
                "spell_name": row["spell_name"],
                "estimated": json.loads(row["estimated_json"]),
                "allowed": bool(row["allowed"]),
                "actual_elapsed_ms": round(float(row["actual_elapsed_ms"]), 3),
                "reported_bytes_written": int(row["reported_bytes_written"]),
                "records_scanned": int(row["records_scanned"]),
                "status": row["status"],
                "created_at": row["created_at"],
            }
            for row in recent
        ],
        "telemetry_note": "Compute units and time budgets are estimates/guards. Battery level is unknown unless a device adapter explicitly supplies it; this build makes no battery claim.",
    }
