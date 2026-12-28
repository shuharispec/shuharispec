#!/usr/bin/env python3
"""Shared-resource conflict detector over canonical team-map.json user IDs (zero PII)."""

from __future__ import annotations

from datetime import date
from typing import Any


def _to_date(val: str | None) -> date | None:
    if not val:
        return None
    try:
        return date.fromisoformat(val[:10])
    except ValueError:
        return None


def detect_resource_conflicts(
    cpm_result: dict[str, Any],
    project_config: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Detect overlapping cross-satellite assignments per canonical user id."""
    limits = ((project_config or {}).get("portfolio") or {}).get("resourceLimits") or {}
    default_wip = int(limits.get("defaultWipLimit", 2))
    per_user = limits.get("perUser") or {}

    by_user: dict[str, list[dict[str, Any]]] = {}
    for item in cpm_result.get("items", []):
        if item.get("state") == "closed":
            continue
        s_d = _to_date(item.get("startDate"))
        e_d = _to_date(item.get("endDate"))
        if not s_d or not e_d:
            continue
        for uid in item.get("canonicalAssignees") or []:
            by_user.setdefault(str(uid), []).append({**item, "_s": s_d, "_e": e_d})

    conflicts: list[dict[str, Any]] = []
    for uid, items in sorted(by_user.items()):
        user_wip = int((per_user.get(uid) or {}).get("wipLimit", default_wip))
        # Check every date point where a window starts to find max concurrent overlap
        points = sorted({it["_s"] for it in items})
        best_cluster: list[dict[str, Any]] = []
        best_start: date | None = None
        best_end: date | None = None

        for pt in points:
            active = [it for it in items if it["_s"] <= pt <= it["_e"]]
            distinct_sats = {it["satellite"] for it in active}
            if len(distinct_sats) < 2:
                continue
            cp_active = [it for it in active if it.get("isCriticalPath")]
            if len(cp_active) >= 2 or len(active) > user_wip:
                if len(active) > len(best_cluster):
                    best_cluster = active
                    best_start = max(it["_s"] for it in active)
                    best_end = min(it["_e"] for it in active)

        if not best_cluster or not best_start or not best_end:
            continue

        cp_count = sum(1 for it in best_cluster if it.get("isCriticalPath"))
        cp_sats = {it["satellite"] for it in best_cluster if it.get("isCriticalPath")}
        severity = "HIGH" if (cp_count >= 2 and len(cp_sats) >= 2) else "MEDIUM"

        conflicts.append(
            {
                "severity": severity,
                "userId": uid,
                "overlapStart": best_start.isoformat(),
                "overlapEnd": best_end.isoformat(),
                "wipLimit": user_wip,
                "activeCount": len(best_cluster),
                "criticalPathCount": cp_count,
                "items": [
                    {
                        "key": it["key"],
                        "satellite": it["satellite"],
                        "id": it["id"],
                        "title": it["title"],
                        "isCriticalPath": bool(it.get("isCriticalPath")),
                    }
                    for it in sorted(best_cluster, key=lambda x: x["key"])
                ],
            }
        )

    conflicts.sort(key=lambda c: (0 if c["severity"] == "HIGH" else 1, c["userId"]))
    return conflicts
