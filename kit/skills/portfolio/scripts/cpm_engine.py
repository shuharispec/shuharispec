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
    mode = str(raw.get("mode") or "per-assignee").lower()
    if mode not in ("serial", "per-assignee"):
        mode = "per-assignee"
    workdays_only = bool(raw.get("workdaysOnly", True))
    default_days = max(1, int(raw.get("defaultDays", 3)))
    bug_slot_days = max(1, int(raw.get("bugSlotDays", 1)))
    at_risk_slack_days = max(0, int(raw.get("atRiskSlackDays", 2)))
    start_date = raw.get("startDate")
    return {
        "mode": mode,
        "workdaysOnly": workdays_only,
        "defaultDays": default_days,
        "bugSlotDays": bug_slot_days,
        "atRiskSlackDays": at_risk_slack_days,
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


def _workdays_between(start_d: date, end_d: date, workdays_only: bool) -> int:
    """Signed workday count from start_d (exclusive) to end_d (inclusive)."""
    if start_d == end_d:
        return 0
    step = 1 if end_d > start_d else -1
    cur = start_d
    count = 0
    while cur != end_d:
        cur += timedelta(days=step)
        if not workdays_only or cur.weekday() < 5:
            count += step
    return count


def _resolve_resource_pool(
    sat_id: str,
    issue: dict[str, Any],
    sat_data: dict[str, Any],
) -> tuple[list[str], str]:
    """Resolve candidate assignees: explicit GitLab -> active Dev(s) in team-map -> satellite fallback."""
    explicit = [str(u) for u in (issue.get("canonicalAssignees") or []) if u]
    if explicit:
        return explicit, "assignee"

    team = sat_data.get("team") or []
    devs = sorted(
        str(m["id"])
        for m in team
        if isinstance(m, dict)
        and m.get("id")
        and m.get("active", True)
        and any(str(r).strip().lower() == "dev" for r in (m.get("roles") or []))
    )
    if len(devs) == 1:
        return devs, "team-map"
    if len(devs) >= 2:
        return devs, "team-map-balanced"
    return [f"sat:{sat_id}:dev"], "satellite-fallback"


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
    obj_milestones = (objective or {}).get("milestones") or []
    if obj_milestones:
        for om in obj_milestones:
            om_due = _parse_date((om or {}).get("targetDate"))
            if om_due is None:
                continue
            om_items = (om or {}).get("items") or []
            if om_items:
                allowed = {node_key(str(r["satellite"]), r["issueId"]) for r in om_items if isinstance(r, dict)}
                if node.get("key") not in allowed:
                    continue
            guardrails.append(
                {
                    "kind": "objective",
                    "label": str((om or {}).get("title") or (om or {}).get("id") or (objective or {}).get("id") or "Milestone"),
                    "targetDate": om_due.isoformat(),
                    "varianceDays": (end_d - om_due).days,
                }
            )
    else:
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
            res_pool, res_source = _resolve_resource_pool(sat_id, issue, sat_data)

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
                "resourcePool": res_pool,
                "resourceSource": res_source,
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
                "objectiveSlack": None,
                "isObjectiveCritical": False,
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
                    "resourcePool": [],
                    "resourceSource": "none",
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
                    "objectiveSlack": None,
                    "isObjectiveCritical": False,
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
    serial_last_key: str | None = None
    assignee_usage: dict[str, list[tuple[int, int]]] = {}
    last_on_resource: dict[str, str] = {}
    chain_adj: dict[str, list[str]] = {k: list(v) for k, v in adj.items()}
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

    def _earliest_slot_for_user(uid: str, start_from: int, dur: int) -> int:
        wip = int((per_user.get(uid) or {}).get("wipLimit", default_wip))
        windows = assignee_usage.get(uid, [])
        s = start_from
        while True:
            e = s + dur - 1
            if not any(sum(1 for ws, we in windows if ws <= slot <= we) >= wip for slot in range(s, e + 1)):
                return s
            s += 1

    while remaining:
        ready = [
            k for k in remaining if all(p not in remaining for p in preds[k] if p in sched_set)
        ]
        ready.sort(key=_queue_sort_key)
        pick = ready[0]
        n = nodes[pick]
        is_zero_dur = int(n["durationDays"]) == 0
        dur = max(1, int(n["durationDays"]))
        pred_ready = max((int(nodes[p]["ef"]) for p in preds[pick] if p in sched_set), default=0)

        if is_zero_dur:
            s_idx = pred_ready
            e_idx = s_idx
        elif sched_cfg["mode"] == "serial":
            s_idx = max(serial_cursor, pred_ready)
            e_idx = s_idx + dur - 1
            if s_idx > pred_ready and serial_last_key and pick not in chain_adj[serial_last_key]:
                chain_adj[serial_last_key].append(pick)
            serial_cursor = e_idx + 1
            serial_last_key = pick
        else:
            pool = n.get("resourcePool") or [f"sat:{n['satellite']}:dev"]
            if n.get("resourceSource") == "team-map-balanced" and len(pool) >= 2:
                best_uid = min(pool, key=lambda u: (_earliest_slot_for_user(u, pred_ready, dur), u))
                owners = [best_uid]
                n["canonicalAssignees"] = [best_uid]
            else:
                owners = pool
                if not n["canonicalAssignees"] and n.get("resourceSource") in ("team-map", "satellite-fallback"):
                    n["canonicalAssignees"] = list(owners)

            s_idx = pred_ready
            while True:
                e_idx = s_idx + dur - 1
                conflict = False
                for uid in owners:
                    wip = int((per_user.get(uid) or {}).get("wipLimit", default_wip))
                    windows = assignee_usage.get(uid, [])
                    for slot in range(s_idx, e_idx + 1):
                        if sum(1 for ws, we in windows if ws <= slot <= we) >= wip:
                            conflict = True
                            break
                    if conflict:
                        break
                if not conflict:
                    break
                s_idx += 1
            for uid in owners:
                prev_k = last_on_resource.get(uid)
                if prev_k and s_idx >= int(nodes[prev_k]["ef"]) and s_idx > pred_ready:
                    if pick not in chain_adj[prev_k]:
                        chain_adj[prev_k].append(pick)
                assignee_usage.setdefault(uid, []).append((s_idx, e_idx))
                last_on_resource[uid] = pick

        while e_idx >= len(calendar):
            next_start = calendar[-1] + timedelta(days=1)
            calendar.extend(_build_calendar(next_start, 30, sched_cfg["workdaysOnly"]))

        s_d = calendar[s_idx]
        e_d = calendar[e_idx]
        n["es"] = s_idx
        n["ef"] = s_idx if is_zero_dur else (e_idx + 1)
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

    # Backward pass over Simplified Critical Chain (logical + resource edges)
    for u in reversed(scheduled_seq):
        n = nodes[u]
        s_lss = [int(nodes[v]["ls"]) for v in chain_adj[u] if v in sched_set and nodes[v]["ls"] is not None]
        lf = min(s_lss) if s_lss else project_duration
        ls = lf - int(n["durationDays"])
        slack = ls - int(n["es"])
        n["lf"] = lf
        n["ls"] = ls
        n["slack"] = slack
        n["isCriticalPath"] = project_duration > 0 and slack == 0 and int(n["durationDays"]) > 0

    # Per-Objective Critical Chain & 3-State Milestone Summary
    chain_preds: dict[str, list[str]] = {k: [] for k in sched_keys}
    for u in sched_keys:
        for v in chain_adj.get(u, []):
            if v in sched_set and u not in chain_preds[v]:
                chain_preds[v].append(u)

    objectives_summary: list[dict[str, Any]] = []
    at_risk_days = int(sched_cfg.get("atRiskSlackDays", 2))
    for obj in sorted(objectives, key=lambda o: float(o.get("weight", 0)), reverse=True):
        oid = str(obj.get("id") or "")
        obj_status = str(obj.get("status") or "active").lower()
        obj_keys = [
            node_key(str(ref["satellite"]), ref["issueId"])
            for ref in (obj.get("items") or [])
            if isinstance(ref, dict) and node_key(str(ref["satellite"]), ref["issueId"]) in nodes
        ]
        obj_nodes = [nodes[k] for k in obj_keys]
        obj_sched = [n for n in obj_nodes if n["dateSource"] != "unscheduled" and n["endDate"]]
        done_count = sum(1 for n in obj_nodes if str(n.get("stage") or "") in POST_DEV_STAGES)
        remaining_sp = sum(
            float(n.get("spEffective") or 0)
            for n in obj_nodes
            if str(n.get("stage") or "") not in POST_DEV_STAGES and n.get("effortSource") != "bug"
        )
        has_unfrozen = any(
            n.get("effortSource") in ("draft", "default_est") and int(n.get("durationDays") or 0) > 0
            for n in obj_nodes
        )

        # Objective-level backward pass on subgraph of obj items + upstream blockers
        obj_ef_max = max((int(n["ef"]) for n in obj_sched), default=0)
        obj_ls: dict[str, int] = {}
        if obj_ef_max > 0:
            relevant: set[str] = set()
            stack = [n["key"] for n in obj_sched]
            while stack:
                cur = stack.pop()
                if cur in relevant or cur not in sched_set:
                    continue
                relevant.add(cur)
                for p in chain_preds.get(cur, []):
                    stack.append(p)
            for u in reversed(scheduled_seq):
                if u not in relevant:
                    continue
                succ_ls = [obj_ls[v] for v in chain_adj.get(u, []) if v in obj_ls]
                lf_u = min(succ_ls) if succ_ls else obj_ef_max
                ls_u = lf_u - int(nodes[u]["durationDays"])
                obj_ls[u] = ls_u
                sl_u = ls_u - int(nodes[u]["es"])
                if nodes[u].get("objectiveId") == oid:
                    nodes[u]["objectiveSlack"] = sl_u
                    nodes[u]["isObjectiveCritical"] = sl_u == 0 and int(nodes[u]["durationDays"]) > 0

        raw_ms = obj.get("milestones") or []
        if not raw_ms and obj.get("targetDate"):
            raw_ms = [{"id": oid, "title": obj.get("title", oid), "targetDate": obj.get("targetDate"), "items": None}]

        ms_evals: list[dict[str, Any]] = []
        for idx_m, m in enumerate(raw_ms):
            m_target = _parse_date((m or {}).get("targetDate"))
            if m_target is None:
                continue
            m_refs = (m or {}).get("items") or []
            if m_refs:
                m_keys = {node_key(str(r["satellite"]), r["issueId"]) for r in m_refs if isinstance(r, dict)}
                m_nodes = [n for n in obj_nodes if n["key"] in m_keys]
            else:
                m_nodes = obj_nodes
            m_sched = [n for n in m_nodes if n["dateSource"] != "unscheduled" and n["endDate"]]
            proj_end_iso = max((str(n["endDate"]) for n in m_sched), default=None)
            proj_end_d = _parse_date(proj_end_iso)
            m_unfrozen = any(
                n.get("effortSource") in ("draft", "default_est") and int(n.get("durationDays") or 0) > 0
                for n in m_nodes
            )
            if proj_end_d is not None:
                var_cal = (proj_end_d - m_target).days
                slack_wd = _workdays_between(proj_end_d, m_target, sched_cfg["workdaysOnly"])
                if var_cal > 0:
                    m_status = "delayed"
                elif slack_wd <= at_risk_days or m_unfrozen:
                    m_status = "at_risk"
                else:
                    m_status = "on_track"
            else:
                var_cal = 0
                slack_wd = 0
                m_status = "at_risk" if m_unfrozen else "on_track"

            ms_evals.append(
                {
                    "id": str((m or {}).get("id") or f"{oid}-M{idx_m + 1}"),
                    "title": str((m or {}).get("title") or oid),
                    "targetDate": m_target.isoformat(),
                    "projectedDate": proj_end_iso,
                    "varianceDays": var_cal,
                    "slackWorkdays": slack_wd,
                    "hasUnfrozenEstimates": m_unfrozen,
                    "status": m_status,
                }
            )

        if obj_status == "paused":
            overall_health = "paused"
        elif any(m["status"] == "delayed" for m in ms_evals):
            overall_health = "delayed"
        elif any(m["status"] == "at_risk" for m in ms_evals) or has_unfrozen:
            overall_health = "at_risk"
        else:
            overall_health = "on_track"

        objectives_summary.append(
            {
                "id": oid,
                "title": str(obj.get("title") or oid),
                "weight": float(obj.get("weight", 0)),
                "status": obj_status,
                "health": overall_health,
                "totalItems": len(obj_nodes),
                "doneItems": done_count,
                "remainingSp": remaining_sp,
                "hasUnfrozenEstimates": has_unfrozen,
                "projectedEndDate": max((str(n["endDate"]) for n in obj_sched), default=None),
                "milestones": ms_evals,
            }
        )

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
        "objectivesSummary": objectives_summary,
        "guardrails": sorted(distinct_guardrails.values(), key=lambda g: (g["targetDate"], g["label"])),
        "criticalPathDurationDays": project_duration,
        "criticalPathKeys": [k for k in scheduled_seq if nodes[k]["isCriticalPath"]],
        "items": [nodes[k] for k in sorted(nodes.keys())],
        "dependencies": edges,
        "warnings": warnings,
    }
