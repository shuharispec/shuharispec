#!/usr/bin/env python3
"""Critical Path Method (CPM) engine with cycle detection and hybrid date resolution."""

from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Any


class CycleError(ValueError):
    """Raised when objectives.json dependencies contain a directed cycle."""

    def __init__(self, cycle_path: list[str]) -> None:
        self.cycle_path = cycle_path
        super().__init__(f"Dependency cycle detected: {' -> '.join(cycle_path)}")


def node_key(satellite: str, issue_id: int | str) -> str:
    return f"{satellite}#{issue_id}"


def _parse_date(val: Any) -> date | None:
    if not val:
        return None
    try:
        return date.fromisoformat(str(val)[:10])
    except ValueError:
        return None


def _detect_cycle(nodes: list[str], adj: dict[str, list[str]]) -> None:
    state: dict[str, int] = {n: 0 for n in nodes}  # 0=unvisited, 1=visiting, 2=done
    stack: list[str] = []

    def dfs(u: str) -> None:
        state[u] = 1
        stack.append(u)
        for v in adj.get(u, []):
            if state.get(v, 0) == 1:
                idx = stack.index(v)
                raise CycleError(stack[idx:] + [v])
            if state.get(v, 0) == 0:
                dfs(v)
        stack.pop()
        state[u] = 2

    for n in sorted(nodes):
        if state[n] == 0:
            dfs(n)


def compute_cpm(
    objectives_data: dict[str, Any],
    snapshot_data: dict[str, Any],
    reference_date: date | None = None,
) -> dict[str, Any]:
    """Compute DAG, cycle check, hybrid dates, ES/EF/LS/LF/slack, and Critical Path."""
    captured_at = str(snapshot_data.get("capturedAt") or "2026-01-01T00:00:00Z")
    ref_date = reference_date or _parse_date(captured_at) or date(2026, 1, 1)

    satellites_in = snapshot_data.get("satellites", {}) or {}
    objectives = objectives_data.get("objectives", []) or []
    raw_deps = objectives_data.get("dependencies", []) or []

    # Map item -> primary objective (highest weight if referenced by multiple)
    item_obj: dict[str, dict[str, Any]] = {}
    for obj in sorted(objectives, key=lambda o: float(o.get("weight", 0)), reverse=True):
        for ref in obj.get("items", []) or []:
            k = node_key(str(ref["satellite"]), ref["issueId"])
            if k not in item_obj:
                item_obj[k] = obj

    # Collect drift days per item
    drift_by_key: dict[str, int] = {}
    for ch in (snapshot_data.get("drift") or {}).get("changes", []) or []:
        if ch.get("field") == "dueDate" and ch.get("deltaDays") is not None:
            k = node_key(str(ch["satellite"]), ch["issueId"])
            drift_by_key[k] = int(ch["deltaDays"])

    nodes: dict[str, dict[str, Any]] = {}
    for sat_id, sat_data in sorted(satellites_in.items()):
        velocity = sat_data.get("velocitySpPerWeek")
        vel_num = float(velocity) if velocity is not None and float(velocity) > 0 else None
        for issue in sat_data.get("issues", []) or []:
            iid = issue.get("id")
            k = node_key(sat_id, iid)
            sp_base = issue.get("spBaseline")
            sp_rev = issue.get("spRevised")
            eff_sp = sp_rev if sp_rev is not None else sp_base
            eff_sp_num = float(eff_sp) if eff_sp is not None and float(eff_sp) > 0 else None

            ms = issue.get("milestone") or {}
            official_due = _parse_date(issue.get("dueDate")) or _parse_date(ms.get("dueDate"))

            if official_due is not None:
                dur = max(1, int(math.ceil((eff_sp_num / vel_num) * 7))) if (eff_sp_num and vel_num) else 7
                start_d = official_due - timedelta(days=dur - 1)
                date_source = "dated"
                warning = None
            elif eff_sp_num is not None and vel_num is not None:
                dur = max(1, int(math.ceil((eff_sp_num / vel_num) * 7)))
                start_d = None
                date_source = "projected"
                warning = None
            else:
                dur = 0
                start_d = None
                date_source = "unscheduled"
                warning = "Missing dueDate/milestone and SP/velocity for projection"

            obj = item_obj.get(k)
            nodes[k] = {
                "key": k,
                "satellite": sat_id,
                "id": iid,
                "title": issue.get("title", ""),
                "state": issue.get("state", "opened"),
                "stage": issue.get("stage"),
                "priority": issue.get("priority"),
                "spBaseline": sp_base,
                "spRevised": sp_rev,
                "dueDate": official_due.isoformat() if official_due else None,
                "dateSource": date_source,
                "durationDays": dur,
                "startDate": start_d.isoformat() if start_d else None,
                "endDate": official_due.isoformat() if official_due else None,
                "warning": warning,
                "objectiveId": obj.get("id") if obj else None,
                "objectiveWeight": float(obj.get("weight", 0)) if obj else 0.0,
                "canonicalAssignees": list(issue.get("canonicalAssignees") or []),
                "driftDays": drift_by_key.get(k, 0),
                "es": None,
                "ef": None,
                "ls": None,
                "lf": None,
                "slack": None,
                "isCriticalPath": False,
            }

    # Build directed edges: from -> to (blocks)
    edges: list[dict[str, str]] = []
    adj: dict[str, list[str]] = {k: [] for k in nodes}
    preds: dict[str, list[str]] = {k: [] for k in nodes}

    for dep in raw_deps:
        dep_type = str(dep.get("type", "blocks")).lower()
        f_ref = dep.get("from") or {}
        t_ref = dep.get("to") or {}
        f_key = node_key(str(f_ref.get("satellite", "")), f_ref.get("issueId", ""))
        t_key = node_key(str(t_ref.get("satellite", "")), t_ref.get("issueId", ""))
        if dep_type == "depends_on":
            f_key, t_key = t_key, f_key

        for missing_key, ref in ((f_key, f_ref), (t_key, t_ref)):
            if missing_key not in nodes:
                obj = item_obj.get(missing_key)
                nodes[missing_key] = {
                    "key": missing_key,
                    "satellite": str(ref.get("satellite", "")),
                    "id": ref.get("issueId"),
                    "title": f"External {missing_key}",
                    "state": "opened",
                    "stage": None,
                    "priority": None,
                    "spBaseline": None,
                    "spRevised": None,
                    "dueDate": None,
                    "dateSource": "unscheduled",
                    "durationDays": 0,
                    "startDate": None,
                    "endDate": None,
                    "warning": "Referenced in dependencies but missing from snapshot",
                    "objectiveId": obj.get("id") if obj else None,
                    "objectiveWeight": float(obj.get("weight", 0)) if obj else 0.0,
                    "canonicalAssignees": [],
                    "driftDays": 0,
                    "es": None,
                    "ef": None,
                    "ls": None,
                    "lf": None,
                    "slack": None,
                    "isCriticalPath": False,
                }
                adj[missing_key] = []
                preds[missing_key] = []

        if t_key not in adj[f_key]:
            adj[f_key].append(t_key)
            preds[t_key].append(f_key)
        edges.append({"from": f_key, "to": t_key, "type": dep_type, "note": str(dep.get("note", ""))})

    # Fail-fast cycle check on full dependency graph
    _detect_cycle(list(nodes.keys()), adj)

    # Topological sort on scheduled nodes only (dated + projected)
    sched_keys = [k for k, n in sorted(nodes.items()) if n["dateSource"] != "unscheduled"]
    sched_set = set(sched_keys)
    in_deg = {k: sum(1 for p in preds[k] if p in sched_set) for k in sched_keys}
    queue = sorted(k for k in sched_keys if in_deg[k] == 0)
    topo: list[str] = []
    while queue:
        u = queue.pop(0)
        topo.append(u)
        for v in sorted(adj[u]):
            if v in sched_set:
                in_deg[v] -= 1
                if in_deg[v] == 0:
                    queue.append(v)
                    queue.sort()

    # Forward pass
    for u in topo:
        n = nodes[u]
        p_efs = [nodes[p]["ef"] for p in preds[u] if p in sched_set]
        es = max(p_efs) if p_efs else 0
        ef = es + int(n["durationDays"])
        n["es"] = es
        n["ef"] = ef
        if n["dateSource"] == "projected":
            s_d = ref_date + timedelta(days=es)
            e_d = ref_date + timedelta(days=max(es, ef - 1))
            n["startDate"] = s_d.isoformat()
            n["endDate"] = e_d.isoformat()

    project_duration = max((nodes[u]["ef"] for u in topo), default=0)

    # Backward pass
    for u in reversed(topo):
        n = nodes[u]
        s_lss = [nodes[v]["ls"] for v in adj[u] if v in sched_set]
        lf = min(s_lss) if s_lss else project_duration
        ls = lf - int(n["durationDays"])
        slack = ls - int(n["es"])
        n["lf"] = lf
        n["ls"] = ls
        n["slack"] = slack
        n["isCriticalPath"] = project_duration > 0 and slack == 0

    warnings = [
        {"key": n["key"], "message": n["warning"]}
        for n in nodes.values()
        if n["dateSource"] == "unscheduled" and n["warning"]
    ]

    return {
        "capturedAt": captured_at,
        "hub": snapshot_data.get("hub", ""),
        "referenceDate": ref_date.isoformat(),
        "criticalPathDurationDays": project_duration,
        "criticalPathKeys": [k for k in topo if nodes[k]["isCriticalPath"]],
        "items": [nodes[k] for k in sorted(nodes.keys())],
        "dependencies": edges,
        "warnings": warnings,
    }
