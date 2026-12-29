#!/usr/bin/env python3
"""Strategic prioritization engine with dry-run & 1 OK Gate cross-repo apply."""

from __future__ import annotations

import subprocess
from typing import Any


def _recommended_priority(score: float, is_cp: bool) -> str:
    if is_cp or score >= 100.0:
        return "prio:high"
    if score >= 50.0:
        return "prio:medium"
    return "prio:low"


def compute_prioritization(
    cpm_result: dict[str, Any],
    project_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Rank open items by Objective weight * Critical Path boost and build exact glab commands."""
    sat_projects: dict[str, str] = {}
    for sat in ((project_config or {}).get("portfolio") or {}).get("satellites", []) or []:
        kanban = sat.get("kanban") or {}
        if kanban.get("project"):
            sat_projects[str(sat["id"])] = str(kanban["project"])

    ranked: list[dict[str, Any]] = []
    mutations: list[dict[str, Any]] = []

    for item in cpm_result.get("items", []):
        if item.get("state") == "closed" or item.get("isPaused"):
            continue
        weight = float(item.get("objectiveWeight", 0.0))
        is_cp = bool(item.get("isCriticalPath"))
        base = weight if weight > 0 else 20.0
        boost = 1.5 if is_cp else (0.75 if item.get("dateSource") == "unscheduled" else 1.0)
        score = round(base * boost, 1)
        rec = _recommended_priority(score, is_cp)
        cur = item.get("priority") or "prio:low"

        row = {
            "key": item["key"],
            "satellite": item["satellite"],
            "id": item["id"],
            "title": item["title"],
            "objectiveId": item.get("objectiveId") or "—",
            "objectiveWeight": weight,
            "isCriticalPath": is_cp,
            "rankScore": score,
            "currentPriority": cur,
            "recommendedPriority": rec,
            "needsChange": cur != rec,
        }
        ranked.append(row)

        if cur != rec:
            repo_slug = sat_projects.get(str(item["satellite"]), f"shuharispec/{item['satellite']}")
            iid = item["id"]
            note = (
                f"[Hub] Strategic priority recommendation: {cur} -> {rec} "
                f"(Objective {row['objectiveId']}, rank={score}, CP={'yes' if is_cp else 'no'})."
            )
            update_cmd = [
                "glab", "issue", "update", str(iid),
                "-R", repo_slug,
                "--unlabel", str(cur),
                "--label", rec,
            ]
            note_cmd = ["glab", "issue", "note", str(iid), "-R", repo_slug, "-m", note]
            mutations.append(
                {
                    "key": item["key"],
                    "project": repo_slug,
                    "from": cur,
                    "to": rec,
                    "updateCmd": update_cmd,
                    "noteCmd": note_cmd,
                    "commandText": " ".join(update_cmd),
                }
            )

    ranked.sort(key=lambda r: (-r["rankScore"], r["key"]))
    return {
        "ranked": ranked,
        "mutations": mutations,
        "mutationCount": len(mutations),
    }


def apply_prioritization(plan: dict[str, Any], confirmed: bool = False) -> dict[str, Any]:
    """Execute cross-repo glab mutations only when confirmed=True (1 OK Gate)."""
    if not confirmed:
        return {
            "applied": False,
            "reason": "1 OK Gate required: pass confirmed=True / --yes after reviewing dry-run.",
            "mutationCount": plan["mutationCount"],
        }

    results: list[dict[str, Any]] = []
    for m in plan["mutations"]:
        r1 = subprocess.run(m["updateCmd"], capture_output=True, text=True, check=False)
        r2 = subprocess.run(m["noteCmd"], capture_output=True, text=True, check=False)
        results.append(
            {
                "key": m["key"],
                "ok": r1.returncode == 0 and r2.returncode == 0,
                "updateRc": r1.returncode,
                "noteRc": r2.returncode,
                "stderr": (r1.stderr or r2.stderr).strip(),
            }
        )
    return {
        "applied": True,
        "mutationCount": len(results),
        "results": results,
    }
