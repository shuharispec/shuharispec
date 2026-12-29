#!/usr/bin/env python3
"""Queue-based capacity scheduler (RCPSP) + CPM engine with cycle detection and guardrails."""

from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Any


class CycleError(ValueError):
    """Raised when objectives.json dependencies contain a directed cycle."""

    def __init__(self, cycle_path: list[str]) -> None:
        self.cycle_path = cycle_path
        super().__init__(f"Dependency cycle detected: {' -> '.join(cycle_path)}")


POST_DEV_STAGES: set[str] = {
    "PreProdValidation",
    "StagingValidation",
    "Done",
    "QA",
    "PreProdBacklog",
    "StagingBacklog",
    "QABacklog",
}

ACTIVE_STAGE_RANK: dict[str, tuple[int, int]] = {
    "PreProdValidation": (0, 80),
    "StagingValidation": (0, 70),
    "Done": (0, 65),
    "QA": (0, 60),
    "PreProdBacklog": (0, 58),
    "StagingBacklog": (0, 56),
    "QABacklog": (0, 54),
    "Development": (0, 50),
    "Prototype": (0, 40),
    "Refin": (1, 20),
    "DevBacklog": (1, 10),
    "ProtBacklog": (1, 10),
    "RefinBacklog": (1, 10),
    "Open": (1, 0),
}

PRIO_RANK: dict[str, int] = {
    "prio:high": 3,
    "prio:alta": 3,
    "prio:medium": 2,
    "prio:media": 2,
    "prio:low": 1,
    "prio:baixa": 1,
}


def node_key(satellite: str, issue_id: int | str) -> str:
    return f"{satellite}#{issue_id}"


def _parse_date(val: Any) -> date | None:
    if not val:
        return None
    try:
        return date.fromisoformat(str(val)[:10])
    except ValueError:
        return None


def _snap_to_workday(d: date, workdays_only: bool) -> date:
    if not workdays_only:
        return d
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def _build_calendar(start_d: date, total_slots: int, workdays_only: bool) -> list[date]:
    dates: list[date] = []
    cur = _snap_to_workday(start_d, workdays_only)
    while len(dates) < max(total_slots, 1):
        if not workdays_only or cur.weekday() < 5:
            dates.append(cur)
        cur += timedelta(days=1)
    return dates


def _resolve_scheduling_config(project_config: dict[str, Any] | None) -> dict[str, Any]:
    raw = ((project_config or {}).get("portfolio") or {}).get("scheduling") or {}
    mode = str(raw.get("mode") or "serial").lower()
    if mode not in ("serial", "per-assignee"):
        mode = "serial"
    workdays_only = bool(raw.get("workdaysOnly", True))
    default_days = max(1, int(raw.get("defaultDays", 3)))
    bug_slot_days = max(1, int(raw.get("bugSlotDays", 1)))
    start_date = raw.get("startDate")
    return {
        "mode": mode,
        "workdaysOnly": workdays_only,
        "defaultDays": default_days,
        "bugSlotDays": bug_slot_days,
        "startDate": str(start_date)[:10] if start_date else None,
    }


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


def _resolve_effort_and_duration(
    issue: dict[str, Any],
    vel_num: float | None,
    sched_cfg: dict[str, Any],
) -> tuple[int, str, str, str, bool]:
    """Return (duration_workdays, date_source, effort_source, bar_style, is_est_fallback)."""
    issue_type = issue.get("issueType")
    if issue_type == "bug":
        return int(sched_cfg["bugSlotDays"]), "bug", "bug", "solid", False

    sp_rev = issue.get("spRevised")
    sp_base = issue.get("spBaseline")
    sp_draft = issue.get("spDraft")
    sp_label = issue.get("spLabel")
    eff_sp = issue.get("spEffective")
    eff_src = issue.get("spSource")

    if eff_sp is None:
        if sp_rev is not None:
            eff_sp, eff_src = sp_rev, "revised"
        elif sp_base is not None:
            eff_sp, eff_src = sp_base, "baseline"
        elif sp_draft is not None:
            eff_sp, eff_src = sp_draft, "draft"
        elif sp_label is not None:
            eff_sp, eff_src = sp_label, "label"
    elif eff_src is None:
        if sp_rev is not None:
            eff_src = "revised"
        elif sp_base is not None:
            eff_src = "baseline"
        elif sp_draft is not None:
            eff_src = "draft"
        elif sp_label is not None:
            eff_src = "label"

    eff_sp_num = float(eff_sp) if eff_sp is not None and float(eff_sp) > 0 else None
    if eff_sp_num is not None and vel_num is not None:
        days_per_week = 5 if sched_cfg["workdaysOnly"] else 7
        dur = max(1, int(math.ceil((eff_sp_num / vel_num) * days_per_week)))
        src = str(eff_src or "baseline")
        if src == "draft":
            return dur, "draft", "draft", "dashed", False
        return dur, "projected", src, "solid", False

    return int(sched_cfg["defaultDays"]), "estimated", "default_est", "dashed", True


def _build_guardrails(
    node: dict[str, Any],
    end_d: date,
    objective: dict[str, Any] | None,
    milestone: dict[str, Any] | None,
    raw_due: date | None,
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    guardrails: list[dict[str, Any]] = []
    if raw_due is not None:
        guardrails.append(
            {
                "kind": "issue",
                "label": "Due",
                "targetDate": raw_due.isoformat(),
                "varianceDays": (end_d - raw_due).days,
            }
        )
    ms_due = _parse_date((milestone or {}).get("dueDate"))
    if ms_due is not None:
        guardrails.append(
            {
                "kind": "milestone",
                "label": str((milestone or {}).get("title") or "Milestone"),
                "targetDate": ms_due.isoformat(),
                "varianceDays": (end_d - ms_due).days,
            }
        )
    obj_due = _parse_date((objective or {}).get("targetDate"))
    if obj_due is not None:
        guardrails.append(
            {
                "kind": "objective",
                "label": str((objective or {}).get("id") or "Objective"),
                "targetDate": obj_due.isoformat(),
                "varianceDays": (end_d - obj_due).days,
            }
        )

    guardrails.sort(key=lambda g: (g["targetDate"], -g["varianceDays"], g["kind"]))
    tightest = guardrails[0] if guardrails else None
    return guardrails, tightest


def compute_cpm(
    objectives_data: dict[str, Any],
    snapshot_data: dict[str, Any],
    reference_date: date | None = None,
    project_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute DAG, cycle check, workday capacity-leveled schedule, guardrails, and Critical Path."""
    sched_cfg = _resolve_scheduling_config(project_config)
    captured_at = str(snapshot_data.get("capturedAt") or "2026-01-01T00:00:00Z")
    cfg_start = _parse_date(sched_cfg.get("startDate"))
    ref_date = reference_date or cfg_start or _parse_date(captured_at) or date(2026, 1, 1)
    ref_date = _snap_to_workday(ref_date, sched_cfg["workdaysOnly"])

    satellites_in = snapshot_data.get("satellites", {}) or {}
    objectives = objectives_data.get("objectives", []) or []
    raw_deps = objectives_data.get("dependencies", []) or []
    raw_order = objectives_data.get("schedulingOrder", []) or []
    manual_order = {
        node_key(str(ref["satellite"]), ref["issueId"]): idx
        for idx, ref in enumerate(raw_order)
        if isinstance(ref, dict) and ref.get("satellite") and ref.get("issueId") is not None
    }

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
    raw_meta: dict[str, tuple[dict[str, Any] | None, dict[str, Any] | None, date | None]] = {}

    paused_sats: set[str] = {
        str(s.get("id"))
        for s in ((project_config or {}).get("portfolio") or {}).get("satellites", []) or []
        if str(s.get("status") or "").lower() == "paused"
    }

    for sat_id, sat_data in sorted(satellites_in.items()):
        velocity = sat_data.get("velocitySpPerWeek")
        vel_num = float(velocity) if velocity is not None and float(velocity) > 0 else None
        for issue in sat_data.get("issues", []) or []:
            iid = issue.get("id")
            k = node_key(sat_id, iid)
            ms = issue.get("milestone") if isinstance(issue.get("milestone"), dict) else None
            raw_due = _parse_date(issue.get("dueDate"))
            obj = item_obj.get(k)
            stage = issue.get("stage")
            prio = issue.get("priority")
            is_paused = (sat_id in paused_sats) or (str((obj or {}).get("status") or "").lower() == "paused")

            if is_paused:
                dur, date_source, effort_source, bar_style, is_est = 0, "unscheduled", "paused", "dashed", False
                active_group, stage_rank = 2, 0
            elif str(stage or "") in POST_DEV_STAGES:
                dur, date_source, effort_source, bar_style, is_est = 0, "post_dev", "post_dev", "solid", False
                active_group, stage_rank = ACTIVE_STAGE_RANK.get(str(stage or ""), (0, 55))
            else:
                dur, date_source, effort_source, bar_style, is_est = _resolve_effort_and_duration(
                    issue, vel_num, sched_cfg
                )
                active_group, stage_rank = ACTIVE_STAGE_RANK.get(str(stage or ""), (1, 0))
            prio_rank = PRIO_RANK.get(str(prio or "").strip().lower(), 0)

            nodes[k] = {
                "key": k,
                "satellite": sat_id,
                "id": iid,
                "title": issue.get("title", ""),
                "state": issue.get("state", "opened"),
                "issueType": issue.get("issueType"),
                "stage": stage,
                "priority": prio,
                "isPaused": is_paused,
                "spDraft": issue.get("spDraft"),
                "spBaseline": issue.get("spBaseline"),
                "spRevised": issue.get("spRevised"),
                "spLabel": issue.get("spLabel"),
                "spEffective": issue.get("spEffective"),
                "spSource": issue.get("spSource"),
                "dueDate": raw_due.isoformat() if raw_due else None,
                "milestone": ms,
                "dateSource": date_source,
                "effortSource": effort_source,
                "barStyle": bar_style,
                "isEstimatedFallback": is_est,
                "durationDays": dur,
                "startDate": None,
                "endDate": None,
                "warning": None,
                "objectiveId": obj.get("id") if obj else None,
                "objectiveWeight": float(obj.get("weight", 0)) if obj else 0.0,
                "canonicalAssignees": list(issue.get("canonicalAssignees") or []),
                "driftDays": drift_by_key.get(k, 0),
                "activeGroup": active_group,
                "activeStageRank": stage_rank,
                "priorityRank": prio_rank,
                "queueOrder": None,
                "guardrails": [],
                "tightestGuardrail": None,
                "es": None,
                "ef": None,
                "ls": None,
                "lf": None,
                "slack": None,
                "isCriticalPath": False,
            }
            raw_meta[k] = (obj, ms, raw_due)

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
                    "issueType": None,
                    "stage": None,
                    "priority": None,
                    "spDraft": None,
                    "spBaseline": None,
                    "spRevised": None,
                    "spLabel": None,
                    "spEffective": None,
                    "spSource": None,
                    "dueDate": None,
                    "milestone": None,
                    "dateSource": "unscheduled",
                    "effortSource": "none",
                    "barStyle": "dashed",
                    "isEstimatedFallback": False,
                    "durationDays": 0,
                    "startDate": None,
                    "endDate": None,
                    "warning": "Referenced in dependencies but missing from snapshot",
                    "objectiveId": obj.get("id") if obj else None,
                    "objectiveWeight": float(obj.get("weight", 0)) if obj else 0.0,
                    "canonicalAssignees": [],
                    "driftDays": 0,
                    "activeGroup": 1,
                    "activeStageRank": 0,
                    "priorityRank": 0,
                    "queueOrder": None,
                    "guardrails": [],
                    "tightestGuardrail": None,
                    "es": None,
                    "ef": None,
                    "ls": None,
                    "lf": None,
                    "slack": None,
                    "isCriticalPath": False,
                }
                raw_meta[missing_key] = (obj, None, None)
                adj[missing_key] = []
                preds[missing_key] = []

        if t_key not in adj[f_key]:
            adj[f_key].append(t_key)
            preds[t_key].append(f_key)
        edges.append({"from": f_key, "to": t_key, "type": dep_type, "note": str(dep.get("note", ""))})

    # Fail-fast cycle check on full dependency graph
    _detect_cycle(list(nodes.keys()), adj)

    # Queue-based Capacity Leveling (RCPSP) on schedulable snapshot items
    sched_keys = [k for k, n in sorted(nodes.items()) if n["dateSource"] != "unscheduled"]
    sched_set = set(sched_keys)
    remaining = set(sched_keys)
    total_workdays_upper = sum(max(1, int(nodes[k]["durationDays"])) for k in sched_keys) + 30
    calendar = _build_calendar(ref_date, total_workdays_upper, sched_cfg["workdaysOnly"])

    limits = ((project_config or {}).get("portfolio") or {}).get("resourceLimits") or {}
    default_wip = int(limits.get("defaultWipLimit", 1))
    per_user = limits.get("perUser") or {}

    serial_cursor = 0
    assignee_usage: dict[str, list[tuple[int, int]]] = {}
    scheduled_seq: list[str] = []

    def _queue_sort_key(k: str) -> tuple[Any, ...]:
        n = nodes[k]
        has_manual = 0 if k in manual_order else 1
        m_idx = manual_order.get(k, 0)
        # In-progress WIP (activeGroup == 0) finishes higher-stage work first;
        # waiting items (activeGroup == 1) prioritize higher Objective weight first.
        primary = -n["activeStageRank"] if n["activeGroup"] == 0 else -n["objectiveWeight"]
        secondary = -n["objectiveWeight"] if n["activeGroup"] == 0 else -n["activeStageRank"]
        return (
            n["activeGroup"],
            has_manual,
            m_idx,
            primary,
            secondary,
            -n["priorityRank"],
            k,
        )

    while remaining:
        ready = [
            k for k in remaining if all(p not in remaining for p in preds[k] if p in sched_set)
        ]
        ready.sort(key=_queue_sort_key)
        pick = ready[0]
        n = nodes[pick]
        raw_dur = int(n["durationDays"])
        pred_ready = max((int(nodes[p]["ef"]) for p in preds[pick] if p in sched_set), default=0)

        if raw_dur == 0:
            # Post-Development items (QA/Done/Staging/PreProd) occupy 0d in Dev capacity
            s_idx = pred_ready
            e_idx = s_idx
            ef_idx = s_idx
        elif sched_cfg["mode"] == "serial":
            s_idx = max(serial_cursor, pred_ready)
            e_idx = s_idx + raw_dur - 1
            ef_idx = e_idx + 1
            serial_cursor = ef_idx
        else:
            owners = n["canonicalAssignees"] or ["__unassigned__"]
            s_idx = pred_ready
            while True:
                e_idx = s_idx + raw_dur - 1
                conflict = False
                for uid in owners:
                    wip = 1 if uid == "__unassigned__" else int((per_user.get(uid) or {}).get("wipLimit", default_wip))
                    windows = assignee_usage.get(uid, [])
                    for slot in range(s_idx, e_idx + 1):
                        active_in_slot = sum(1 for ws, we in windows if ws <= slot <= we)
                        if active_in_slot >= wip:
                            conflict = True
                            break
                    if conflict:
                        break
                if not conflict:
                    break
                s_idx += 1
            ef_idx = e_idx + 1
            for uid in owners:
                assignee_usage.setdefault(uid, []).append((s_idx, e_idx))

        while e_idx >= len(calendar):
            next_start = calendar[-1] + timedelta(days=1)
            calendar.extend(_build_calendar(next_start, 30, sched_cfg["workdaysOnly"]))

        s_d = calendar[s_idx]
        e_d = calendar[e_idx]
        n["es"] = s_idx
        n["ef"] = ef_idx
        n["startDate"] = s_d.isoformat()
        n["endDate"] = e_d.isoformat()
        n["queueOrder"] = len(scheduled_seq) + 1

        obj, ms, raw_due = raw_meta[pick]
        guardrails, tightest = _build_guardrails(n, e_d, obj, ms, raw_due)
        n["guardrails"] = guardrails
        n["tightestGuardrail"] = tightest

        scheduled_seq.append(pick)
        remaining.remove(pick)

    project_duration = max((int(nodes[u]["ef"]) for u in scheduled_seq), default=0)

    # Backward pass over scheduled DAG for slack & Critical Path (leveled-aware)
    for u in reversed(scheduled_seq):
        n = nodes[u]
        s_lss = [int(nodes[v]["ls"]) for v in adj[u] if v in sched_set and nodes[v]["ls"] is not None]
        lf = min(s_lss) if s_lss else project_duration
        ls = lf - int(n["durationDays"])
        slack = ls - int(n["es"])
        n["lf"] = lf
        n["ls"] = ls
        n["slack"] = slack
        n["isCriticalPath"] = project_duration > 0 and slack == 0

    # Priority-ordered Satellite swimlanes metadata
    sat_order_rows: list[tuple[str, int, float, int, str]] = []
    for sat_id in sorted(satellites_in.keys()):
        sat_nodes = [nodes[k] for k in scheduled_seq if nodes[k]["satellite"] == sat_id]
        if sat_nodes:
            earliest = min(str(x["startDate"]) for x in sat_nodes)
            best_group = min(int(x["activeGroup"]) for x in sat_nodes)
            best_weight = max(float(x["objectiveWeight"]) for x in sat_nodes)
            best_prio = max(int(x["priorityRank"]) for x in sat_nodes)
        else:
            earliest = "9999-12-31"
            best_group = 99
            best_weight = -1.0
            best_prio = -1
        sat_order_rows.append((earliest, best_group, -best_weight, -best_prio, sat_id))
    sat_order_rows.sort()
    satellite_order = [row[4] for row in sat_order_rows]

    # Distinct guardrail markers for visual timeline overlays
    distinct_guardrails: dict[tuple[str, str, str], dict[str, Any]] = {}
    for k in scheduled_seq:
        for g in nodes[k]["guardrails"]:
            gk = (g["kind"], g["label"], g["targetDate"])
            rec = distinct_guardrails.setdefault(
                gk,
                {
                    "kind": g["kind"],
                    "label": g["label"],
                    "targetDate": g["targetDate"],
                    "maxVarianceDays": g["varianceDays"],
                    "isOverrun": False,
                },
            )
            if g["varianceDays"] > rec["maxVarianceDays"]:
                rec["maxVarianceDays"] = g["varianceDays"]
            if g["varianceDays"] > 0:
                rec["isOverrun"] = True

    warnings = [
        {"key": n["key"], "message": n["warning"]}
        for n in nodes.values()
        if n["dateSource"] == "unscheduled" and n["warning"]
    ]

    return {
        "capturedAt": captured_at,
        "hub": snapshot_data.get("hub", ""),
        "referenceDate": ref_date.isoformat(),
        "scheduling": sched_cfg,
        "satelliteOrder": satellite_order,
        "guardrails": sorted(distinct_guardrails.values(), key=lambda g: (g["targetDate"], g["label"])),
        "criticalPathDurationDays": project_duration,
        "criticalPathKeys": [k for k in scheduled_seq if nodes[k]["isCriticalPath"]],
        "items": [nodes[k] for k in sorted(nodes.keys())],
        "dependencies": edges,
        "warnings": warnings,
    }
