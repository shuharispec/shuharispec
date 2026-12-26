#!/usr/bin/env python3
"""ShuhariSpec Team, Roles & Communication Plan Map Engine.

Manages `.agents/team-map.json` (Git-tracked) + `.agents/team-contacts.local.json`
(gitignored local overlay), enforces PII guardrails, imports users across
projects, and generates synchronized Markdown & standalone interactive HTML guides:
  - docs/guides/team-communication-map.md
  - docs/guides/team-communication-map.html
"""
from __future__ import annotations

import argparse
import copy
import html
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

TEAM_MAP_REL = Path(".agents/team-map.json")
LOCAL_CONTACTS_REL = Path(".agents/team-contacts.local.json")
PROJECT_CONFIG_REL = Path(".agents/project-config.json")
MD_REL = Path("docs/guides/team-communication-map.md")
HTML_REL = Path("docs/guides/team-communication-map.html")

CANONICAL_ROLES = ["Business", "PO", "UX", "TechLead", "Dev", "QA", "SM", "DevOps"]
VALID_TOOLS = {"gitlab", "whatsapp", "teams", "discord", "email", "meet", "miro", "slack", "other"}
VALID_EVENT_TYPES = {"handoff", "ceremony", "alert", "report"}
VALID_USER_KINDS = {"internal", "external"}

BANNED_PUBLIC_KEYS = {
    "phone",
    "cellphone",
    "mobile",
    "phonenumber",
    "whatsappnumber",
    "personalemail",
    "webhook",
    "webhookurl",
    "token",
    "secret",
    "password",
    "apikey",
    "localcontacts",
    "localconfig",
}

PII_PATTERNS = [
    ("phone number", re.compile(r"(?:\+\d{1,3}[\s-]?)?(?:\(\d{2,3}\)\s?|\b\d{2}\s?)\d{4,5}[-\s]\d{4}\b|\+\d{8,15}\b")),
    ("webhook URL", re.compile(r"https?://(?:hooks\.slack\.com|discord(?:app)?\.com/api/webhooks|[^\s]*webhook[^\s]*)", re.IGNORECASE)),
]

I18N: dict[str, dict[str, str]] = {
    "en": {
        "title": "Team, Roles & Communication Plan Map",
        "subtitle": "Single source of truth for Users x Roles x Communication Channels & Kanban Handoffs",
        "generated_note": "Generated file — do not edit manually. Source: `.agents/team-map.json`.",
        "sec_summary": "Overview",
        "sec_users": "Users & Roles",
        "sec_channels": "Communication Tools & Channels",
        "sec_plan": "Communication Plan (Handoffs & Ceremonies)",
        "sec_diagram": "Communication Topology",
        "col_user": "User",
        "col_kind": "Type",
        "col_roles": "Roles",
        "col_handles": "Public Handles",
        "col_preferred": "Preferred Channels",
        "col_channel": "Channel",
        "col_tool": "Tool",
        "col_purpose": "Purpose",
        "col_ref": "Public Ref / Adapter",
        "col_trigger": "Trigger / Event",
        "col_event_type": "Type",
        "col_responsible": "Responsible Roles",
        "col_notified": "Notified Roles",
        "col_cadence": "Cadence / SLA",
        "filter_search": "Search user, role, trigger...",
        "filter_role": "All Roles",
        "filter_tool": "All Tools",
        "filter_event": "All Events",
        "theme_toggle": "Toggle Theme",
        "kpi_users": "Active Users",
        "kpi_roles": "Mapped Roles",
        "kpi_channels": "Channels",
        "kpi_events": "Plan Rules",
        "empty_users": "No users match the current filter.",
        "empty_plan": "No communication rules match the current filter.",
    },
    "pt": {
        "title": "Mapa de Usuários, Papéis & Plano de Comunicação",
        "subtitle": "Fonte única de verdade para Usuários × Papéis × Canais de Comunicação e Handoffs Kanban",
        "generated_note": "Arquivo gerado automaticamente — não edite manualmente. Origem: `.agents/team-map.json`.",
        "sec_summary": "Visão Geral",
        "sec_users": "Usuários & Papéis",
        "sec_channels": "Ferramentas & Canais de Comunicação",
        "sec_plan": "Plano de Comunicação (Handoffs & Ritos)",
        "sec_diagram": "Topologia de Comunicação",
        "col_user": "Usuário",
        "col_kind": "Tipo",
        "col_roles": "Papéis",
        "col_handles": "Handles Públicos",
        "col_preferred": "Canais Preferenciais",
        "col_channel": "Canal",
        "col_tool": "Ferramenta",
        "col_purpose": "Propósito",
        "col_ref": "Ref. Pública / Adapter",
        "col_trigger": "Gatilho / Evento",
        "col_event_type": "Tipo",
        "col_responsible": "Papéis Responsáveis",
        "col_notified": "Papéis Notificados",
        "col_cadence": "Cadência / SLA",
        "filter_search": "Filtrar usuário, papel, evento...",
        "filter_role": "Todos os Papéis",
        "filter_tool": "Todas as Ferramentas",
        "filter_event": "Todos os Eventos",
        "theme_toggle": "Alternar Tema",
        "kpi_users": "Usuários Ativos",
        "kpi_roles": "Papéis Mapeados",
        "kpi_channels": "Canais",
        "kpi_events": "Regras no Plano",
        "empty_users": "Nenhum usuário corresponde ao filtro atual.",
        "empty_plan": "Nenhuma regra de comunicação corresponde ao filtro atual.",
    },
}


def default_repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def resolve_language(repo_root: Path, team_map: dict[str, Any]) -> str:
    lang = str(team_map.get("workingLanguage") or "").strip().lower()
    if not lang:
        cfg_path = repo_root / PROJECT_CONFIG_REL
        if cfg_path.exists():
            try:
                cfg = json.loads(cfg_path.read_text("utf-8"))
                lang = str(cfg.get("workingLanguage") or "").strip().lower()
            except json.JSONDecodeError:
                lang = "en"
    return "pt" if lang.startswith("pt") else "en"


def _scan_pii(obj: Any, path: str = "$") -> list[str]:
    errors: list[str] = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            key_norm = re.sub(r"[^a-z0-9]", "", str(key).lower())
            cur = f"{path}.{key}"
            if key_norm in BANNED_PUBLIC_KEYS:
                errors.append(
                    f"PII guardrail: sensitive key '{key}' at {cur} is forbidden in {TEAM_MAP_REL}; move it to {LOCAL_CONTACTS_REL}."
                )
            errors.extend(_scan_pii(value, cur))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            errors.extend(_scan_pii(item, f"{path}[{idx}]"))
    elif isinstance(obj, str):
        for label, pattern in PII_PATTERNS:
            if pattern.search(obj):
                errors.append(
                    f"PII guardrail: detected {label} in {TEAM_MAP_REL} at {path}; move sensitive contact info to {LOCAL_CONTACTS_REL}."
                )
    return errors


def has_local_contacts_gitignore(repo_root: Path) -> bool:
    gi_path = repo_root / ".gitignore"
    if not gi_path.exists():
        return False
    lines = [
        line.strip().lstrip("/")
        for line in gi_path.read_text("utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    accepted = {
        ".agents/team-contacts.local.json",
        ".agents/*.local.json",
        "*.local.json",
        "team-contacts.local.json",
    }
    return any(line in accepted for line in lines)


def validate_team_map(repo_root: Path, data: dict[str, Any] | None = None) -> tuple[bool, list[str]]:
    errors: list[str] = []
    map_path = repo_root / TEAM_MAP_REL
    if data is None:
        if not map_path.exists():
            return False, [f"Missing {TEAM_MAP_REL}. Run `/team init` or `generate_team_map.py --init`."]
        try:
            data = json.loads(map_path.read_text("utf-8"))
        except json.JSONDecodeError as exc:
            return False, [f"Invalid JSON in {TEAM_MAP_REL}: {exc}"]

    if not isinstance(data, dict):
        return False, [f"{TEAM_MAP_REL} must be a JSON object."]

    for req in ("schemaVersion", "projectName", "channels", "users", "communicationPlan"):
        if req not in data:
            errors.append(f"Missing required top-level field '{req}' in {TEAM_MAP_REL}.")
    if data.get("schemaVersion") != 1:
        errors.append("Field 'schemaVersion' must equal 1.")

    if not has_local_contacts_gitignore(repo_root):
        errors.append(
            f"Security guardrail: .gitignore must ignore '{LOCAL_CONTACTS_REL.as_posix()}' before using team-map."
        )

    errors.extend(_scan_pii(data))

    channel_ids: set[str] = set()
    for idx, ch in enumerate(data.get("channels", []) or []):
        cid = ch.get("id")
        if not cid or not re.match(r"^[a-z0-9-]+$", str(cid)):
            errors.append(f"channels[{idx}].id must be a lowercase slug.")
        elif cid in channel_ids:
            errors.append(f"Duplicate channel id '{cid}'.")
        else:
            channel_ids.add(cid)
        if ch.get("tool") not in VALID_TOOLS:
            errors.append(f"channels[{idx}].tool '{ch.get('tool')}' must be one of {sorted(VALID_TOOLS)}.")
        if not ch.get("name"):
            errors.append(f"channels[{idx}].name is required.")

    user_ids: set[str] = set()
    for idx, usr in enumerate(data.get("users", []) or []):
        uid = usr.get("id")
        if not uid or not re.match(r"^[a-z0-9-]+$", str(uid)):
            errors.append(f"users[{idx}].id must be a lowercase slug.")
        elif uid in user_ids:
            errors.append(f"Duplicate user id '{uid}'.")
        else:
            user_ids.add(uid)
        if not usr.get("name"):
            errors.append(f"users[{idx}].name is required.")
        if usr.get("kind") not in VALID_USER_KINDS:
            errors.append(f"users[{idx}].kind must be 'internal' or 'external'.")
        roles = usr.get("roles")
        if not isinstance(roles, list) or len(roles) == 0:
            errors.append(f"users[{idx}].roles must be a non-empty array.")
        for pref in usr.get("preferredChannels", []) or []:
            if pref not in channel_ids:
                errors.append(f"users[{idx}].preferredChannels references unknown channel '{pref}'.")

    plan_ids: set[str] = set()
    for idx, rule in enumerate(data.get("communicationPlan", []) or []):
        pid = rule.get("id")
        if not pid or not re.match(r"^[a-z0-9-]+$", str(pid)):
            errors.append(f"communicationPlan[{idx}].id must be a lowercase slug.")
        elif pid in plan_ids:
            errors.append(f"Duplicate communicationPlan id '{pid}'.")
        else:
            plan_ids.add(pid)
        if rule.get("eventType") not in VALID_EVENT_TYPES:
            errors.append(f"communicationPlan[{idx}].eventType must be one of {sorted(VALID_EVENT_TYPES)}.")
        if not rule.get("trigger"):
            errors.append(f"communicationPlan[{idx}].trigger is required.")
        ch_id = rule.get("channelId")
        if ch_id not in channel_ids:
            errors.append(f"communicationPlan[{idx}].channelId '{ch_id}' does not exist in channels[].")
        if not isinstance(rule.get("responsibleRoles"), list) or not rule.get("responsibleRoles"):
            errors.append(f"communicationPlan[{idx}].responsibleRoles must be non-empty.")

    return len(errors) == 0, errors


def load_team_map(repo_root: Path, include_local: bool = True) -> dict[str, Any]:
    public_path = repo_root / TEAM_MAP_REL
    data = json.loads(public_path.read_text("utf-8"))
    ok, errors = validate_team_map(repo_root, data)
    if not ok:
        raise ValueError("\n".join(errors))

    merged = copy.deepcopy(data)
    if not include_local:
        return merged

    local_path = repo_root / LOCAL_CONTACTS_REL
    if local_path.exists():
        local_data = json.loads(local_path.read_text("utf-8"))
        local_users = local_data.get("users", {}) or {}
        local_channels = local_data.get("channels", {}) or {}
        for usr in merged.get("users", []):
            if usr["id"] in local_users:
                usr["localContacts"] = copy.deepcopy(local_users[usr["id"]])
        for ch in merged.get("channels", []):
            if ch["id"] in local_channels:
                ch["localConfig"] = copy.deepcopy(local_channels[ch["id"]])
    return merged


def ensure_gitignore_entry(repo_root: Path) -> bool:
    gi_path = repo_root / ".gitignore"
    entry = LOCAL_CONTACTS_REL.as_posix()
    if has_local_contacts_gitignore(repo_root):
        return False
    existing = gi_path.read_text("utf-8") if gi_path.exists() else ""
    sep = "" if (not existing or existing.endswith("\n")) else "\n"
    gi_path.write_text(f"{existing}{sep}{entry}\n", encoding="utf-8")
    return True


def init_team_map(
    repo_root: Path,
    project_name: str | None = None,
    language: str | None = None,
    with_local_template: bool = False,
    force: bool = False,
) -> dict[str, Any]:
    ensure_gitignore_entry(repo_root)
    map_path = repo_root / TEAM_MAP_REL
    map_path.parent.mkdir(parents=True, exist_ok=True)

    if not project_name:
        cfg_path = repo_root / PROJECT_CONFIG_REL
        if cfg_path.exists():
            try:
                cfg = json.loads(cfg_path.read_text("utf-8"))
                project_name = cfg.get("projectName")
                language = language or cfg.get("workingLanguage")
            except json.JSONDecodeError:
                pass
    project_name = project_name or repo_root.name

    if not map_path.exists() or force:
        starter: dict[str, Any] = {
            "schemaVersion": 1,
            "projectName": project_name,
            "channels": [
                {
                    "id": "gitlab",
                    "tool": "gitlab",
                    "name": "GitLab Issues & Merge Requests",
                    "purpose": "Kanban stage transitions, code review, and [Role] handoff notes",
                    "skillAdapter": "gitlab-issues",
                }
            ],
            "users": [],
            "communicationPlan": [
                {
                    "id": "dev-to-qa",
                    "eventType": "handoff",
                    "trigger": "Development -> QABacklog",
                    "channelId": "gitlab",
                    "responsibleRoles": ["Dev"],
                    "notifiedRoles": ["QA"],
                    "cadenceOrSla": "On MR / deploy:dev",
                    "messageTemplate": "[Dev] {issue} ready for QA: {url} {mentions}",
                }
            ],
        }
        if language:
            starter["workingLanguage"] = language
        map_path.write_text(json.dumps(starter, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    local_path = repo_root / LOCAL_CONTACTS_REL
    if with_local_template and not local_path.exists():
        local_starter = {"schemaVersion": 1, "users": {}, "channels": {}}
        local_path.write_text(json.dumps(local_starter, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    return json.loads(map_path.read_text("utf-8"))


def import_user(
    source_path: Path,
    target_repo: Path,
    user_id: str,
    roles: list[str] | None = None,
) -> dict[str, Any]:
    src_file = source_path / TEAM_MAP_REL if source_path.is_dir() else source_path
    if not src_file.exists():
        raise FileNotFoundError(f"Source team-map not found: {src_file}")

    src_data = json.loads(src_file.read_text("utf-8"))
    src_user = next((u for u in src_data.get("users", []) if u.get("id") == user_id), None)
    if not src_user:
        raise ValueError(f"User '{user_id}' not found in {src_file}.")

    target_file = target_repo / TEAM_MAP_REL
    if not target_file.exists():
        init_team_map(target_repo)
    target_data = json.loads(target_file.read_text("utf-8"))

    target_channel_ids = {c["id"] for c in target_data.get("channels", [])}
    imported_entry: dict[str, Any] = {
        "id": src_user["id"],
        "name": src_user["name"],
        "kind": src_user.get("kind", "internal"),
        "active": src_user.get("active", True),
        "roles": roles if roles else copy.deepcopy(src_user.get("roles", ["Dev"])),
        "handles": copy.deepcopy(src_user.get("handles", {})),
        "preferredChannels": [
            c for c in src_user.get("preferredChannels", []) if c in target_channel_ids
        ],
    }

    users = target_data.setdefault("users", [])
    existing_idx = next((i for i, u in enumerate(users) if u.get("id") == user_id), None)
    if existing_idx is not None:
        users[existing_idx] = imported_entry
    else:
        users.append(imported_entry)

    ok, errors = validate_team_map(target_repo, target_data)
    if not ok:
        raise ValueError("\n".join(errors))

    target_file.write_text(json.dumps(target_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return imported_entry


def render_markdown(repo_root: Path, public_data: dict[str, Any]) -> str:
    lang = resolve_language(repo_root, public_data)
    t = I18N[lang]
    ch_map = {c["id"]: c for c in public_data.get("channels", [])}

    lines = [
        f"# {t['title']} — {public_data['projectName']}",
        "",
        f"> {t['generated_note']}",
        "",
        f"## 1. {t['sec_users']}",
        "",
        f"| {t['col_user']} | {t['col_kind']} | {t['col_roles']} | {t['col_handles']} | {t['col_preferred']} |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    for u in public_data.get("users", []):
        roles_str = ", ".join(f"`{r}`" for r in u.get("roles", []))
        handles_str = ", ".join(f"{k}: `{v}`" for k, v in (u.get("handles") or {}).items()) or "—"
        pref_str = ", ".join(ch_map[c]["name"] if c in ch_map else c for c in u.get("preferredChannels", [])) or "—"
        status_suffix = "" if u.get("active", True) else " *(inactive)*"
        lines.append(f"| **{u['name']}** (`{u['id']}`){status_suffix} | `{u['kind']}` | {roles_str} | {handles_str} | {pref_str} |")

    lines.extend([
        "",
        f"## 2. {t['sec_channels']}",
        "",
        f"| {t['col_channel']} | {t['col_tool']} | {t['col_purpose']} | {t['col_ref']} |",
        "| :--- | :--- | :--- | :--- |",
    ])
    for c in public_data.get("channels", []):
        ref_parts = [p for p in (c.get("publicRef"), c.get("skillAdapter")) if p]
        ref_str = " · ".join(f"`{p}`" for p in ref_parts) or "—"
        lines.append(f"| **{c['name']}** (`{c['id']}`) | `{c['tool']}` | {c.get('purpose') or '—'} | {ref_str} |")

    lines.extend([
        "",
        f"## 3. {t['sec_plan']}",
        "",
        f"| {t['col_trigger']} | {t['col_event_type']} | {t['col_channel']} | {t['col_responsible']} | {t['col_notified']} | {t['col_cadence']} |",
        "| :--- | :--- | :--- | :--- | :--- | :--- |",
    ])
    for p in public_data.get("communicationPlan", []):
        ch_name = ch_map[p["channelId"]]["name"] if p["channelId"] in ch_map else p["channelId"]
        resp = ", ".join(f"`{r}`" for r in p.get("responsibleRoles", []))
        notif = ", ".join(f"`{r}`" for r in p.get("notifiedRoles", [])) or "—"
        lines.append(
            f"| **{p['trigger']}** | `{p['eventType']}` | {ch_name} | {resp} | {notif} | {p.get('cadenceOrSla') or '—'} |"
        )

    lines.extend([
        "",
        f"## 4. {t['sec_diagram']}",
        "",
        "```mermaid",
        "flowchart LR",
    ])
    seen_edges: set[tuple[str, str, str]] = set()
    for p in public_data.get("communicationPlan", []):
        ch_id = p["channelId"]
        ch_label = ch_map.get(ch_id, {}).get("name", ch_id).replace('"', "'")
        for role in p.get("responsibleRoles", []):
            r_node = re.sub(r"[^A-Za-z0-9_]", "_", role)
            c_node = re.sub(r"[^A-Za-z0-9_]", "_", ch_id)
            trig = p["trigger"].replace('"', "'")
            edge = (r_node, c_node, trig)
            if edge not in seen_edges:
                seen_edges.add(edge)
                lines.append(f'    R_{r_node}["{role}"] -->|"{trig}"| C_{c_node}["{ch_label}"]')
    lines.append("```")
    lines.append("")
    return "\n".join(lines)


def render_html(repo_root: Path, public_data: dict[str, Any]) -> str:
    lang = resolve_language(repo_root, public_data)
    t = I18N[lang]
    safe_json = json.dumps(
        {
            "projectName": public_data["projectName"],
            "users": public_data.get("users", []),
            "channels": public_data.get("channels", []),
            "communicationPlan": public_data.get("communicationPlan", []),
            "i18n": t,
        },
        ensure_ascii=False,
    ).replace("</", "<\\/")

    all_roles = sorted({r for u in public_data.get("users", []) for r in u.get("roles", [])}
                       | {r for p in public_data.get("communicationPlan", []) for r in p.get("responsibleRoles", []) + p.get("notifiedRoles", [])})
    all_tools = sorted({c["tool"] for c in public_data.get("channels", [])})
    all_events = sorted({p["eventType"] for p in public_data.get("communicationPlan", [])})

    role_opts = "\n".join(f'<option value="{html.escape(r)}">{html.escape(r)}</option>' for r in all_roles)
    tool_opts = "\n".join(f'<option value="{html.escape(tl)}">{html.escape(tl)}</option>' for tl in all_tools)
    event_opts = "\n".join(f'<option value="{html.escape(ev)}">{html.escape(ev)}</option>' for ev in all_events)

    active_users = sum(1 for u in public_data.get("users", []) if u.get("active", True))
    title_text = html.escape(f"{t['title']} — {public_data['projectName']}")

    return f"""<!DOCTYPE html>
<html lang="{html.escape(lang)}" data-theme="dark">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{title_text}</title>
  <style>
    :root, [data-theme="dark"] {{
      --bg: #0B1120; --surface: #111827; --surface-2: #162033; --border: #1E293B;
      --border-strong: #334155; --text: #F8FAFC; --muted: #94A3B8;
      --sky: #38BDF8; --teal: #14B8A6; --blue: #3B82F6; --amber: #F59E0B;
      --emerald: #10B981; --red: #EF4444; --shadow: 0 10px 26px rgba(2, 6, 23, 0.45);
    }}
    [data-theme="light"] {{
      --bg: #F1F5F9; --surface: #FFFFFF; --surface-2: #F8FAFC; --border: #CBD5E1;
      --border-strong: #94A3B8; --text: #0F172A; --muted: #475569;
      --sky: #0369A1; --teal: #0F766E; --blue: #1D4ED8; --amber: #B45309;
      --emerald: #047857; --red: #B91C1C; --shadow: 0 6px 18px rgba(15, 23, 42, 0.08);
    }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
           background: var(--bg); color: var(--text); line-height: 1.45; padding: 20px 20px 56px; }}
    .wrap {{ max-width: 1520px; margin: 0 auto; }}
    header {{ display: flex; justify-content: space-between; align-items: flex-start; flex-wrap: wrap; gap: 14px;
              padding-bottom: 16px; border-bottom: 1px solid var(--border); margin-bottom: 18px; }}
    h1 {{ margin: 0; font-size: 22px; font-weight: 750; }}
    .subtitle {{ color: var(--muted); font-size: 13px; margin-top: 4px; }}
    .btn {{ background: var(--surface); color: var(--text); border: 1px solid var(--border-strong);
            border-radius: 8px; padding: 7px 12px; font-size: 12px; font-weight: 600; cursor: pointer; }}
    .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; margin-bottom: 18px; }}
    .kpi {{ background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 14px; box-shadow: var(--shadow); }}
    .kpi-val {{ font-size: 24px; font-weight: 750; color: var(--sky); }}
    .kpi-lbl {{ font-size: 12px; color: var(--muted); margin-top: 2px; }}
    .filters {{ display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 20px; background: var(--surface);
                padding: 12px; border-radius: 12px; border: 1px solid var(--border); }}
    .filters input, .filters select {{ background: var(--surface-2); color: var(--text); border: 1px solid var(--border-strong);
                                      border-radius: 8px; padding: 7px 10px; font-size: 13px; }}
    .filters input {{ flex: 1 1 240px; }}
    section {{ margin-bottom: 26px; }}
    h2 {{ font-size: 16px; margin: 0 0 12px; color: var(--sky); }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(290px, 1fr)); gap: 12px; }}
    .card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 14px; box-shadow: var(--shadow); }}
    .card-title {{ font-weight: 700; font-size: 15px; display: flex; justify-content: space-between; align-items: center; gap: 8px; }}
    .muted {{ color: var(--muted); font-size: 12px; }}
    .pills {{ display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }}
    .pill {{ font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: 999px;
             background: rgba(56, 189, 248, 0.14); color: var(--sky); border: 1px solid rgba(56, 189, 248, 0.3); }}
    .pill.role {{ background: rgba(16, 185, 129, 0.14); color: var(--emerald); border-color: rgba(16, 185, 129, 0.35); }}
    .pill.warn {{ background: rgba(245, 158, 11, 0.14); color: var(--amber); border-color: rgba(245, 158, 11, 0.35); }}
    table {{ width: 100%; border-collapse: collapse; background: var(--surface); border-radius: 12px; overflow: hidden;
             border: 1px solid var(--border); box-shadow: var(--shadow); }}
    th, td {{ text-align: left; padding: 10px 12px; border-bottom: 1px solid var(--border); font-size: 13px; vertical-align: top; }}
    th {{ background: var(--surface-2); color: var(--muted); font-size: 11px; text-transform: uppercase; letter-spacing: 0.04em; }}
    code {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 12px; }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <h1>{title_text}</h1>
        <div class="subtitle">{html.escape(t['subtitle'])}</div>
      </div>
      <button class="btn" id="themeBtn">{html.escape(t['theme_toggle'])}</button>
    </header>

    <div class="kpis">
      <div class="kpi"><div class="kpi-val">{active_users}</div><div class="kpi-lbl">{html.escape(t['kpi_users'])}</div></div>
      <div class="kpi"><div class="kpi-val">{len(all_roles)}</div><div class="kpi-lbl">{html.escape(t['kpi_roles'])}</div></div>
      <div class="kpi"><div class="kpi-val">{len(public_data.get('channels', []))}</div><div class="kpi-lbl">{html.escape(t['kpi_channels'])}</div></div>
      <div class="kpi"><div class="kpi-val">{len(public_data.get('communicationPlan', []))}</div><div class="kpi-lbl">{html.escape(t['kpi_events'])}</div></div>
    </div>

    <div class="filters">
      <input id="qInput" type="search" placeholder="{html.escape(t['filter_search'])}" />
      <select id="roleSelect"><option value="">{html.escape(t['filter_role'])}</option>{role_opts}</select>
      <select id="toolSelect"><option value="">{html.escape(t['filter_tool'])}</option>{tool_opts}</select>
      <select id="eventSelect"><option value="">{html.escape(t['filter_event'])}</option>{event_opts}</select>
    </div>

    <section>
      <h2>{html.escape(t['sec_users'])}</h2>
      <div class="grid" id="usersGrid"></div>
    </section>

    <section>
      <h2>{html.escape(t['sec_channels'])}</h2>
      <div class="grid" id="channelsGrid"></div>
    </section>

    <section>
      <h2>{html.escape(t['sec_plan'])}</h2>
      <table>
        <thead>
          <tr>
            <th>{html.escape(t['col_trigger'])}</th>
            <th>{html.escape(t['col_event_type'])}</th>
            <th>{html.escape(t['col_channel'])}</th>
            <th>{html.escape(t['col_responsible'])}</th>
            <th>{html.escape(t['col_notified'])}</th>
            <th>{html.escape(t['col_cadence'])}</th>
          </tr>
        </thead>
        <tbody id="planBody"></tbody>
      </table>
    </section>
  </div>

  <script>
    const DATA = {safe_json};
    const chMap = Object.fromEntries(DATA.channels.map(c => [c.id, c]));
    const esc = (s) => String(s ?? "").replace(/[&<>"]/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}}[c]));

    document.getElementById("themeBtn").addEventListener("click", () => {{
      const root = document.documentElement;
      root.setAttribute("data-theme", root.getAttribute("data-theme") === "dark" ? "light" : "dark");
    }});

    function applyFilters() {{
      const q = document.getElementById("qInput").value.trim().toLowerCase();
      const role = document.getElementById("roleSelect").value;
      const tool = document.getElementById("toolSelect").value;
      const ev = document.getElementById("eventSelect").value;

      const users = DATA.users.filter(u => {{
        if (role && !(u.roles || []).includes(role)) return false;
        if (tool && !(u.preferredChannels || []).some(cid => chMap[cid]?.tool === tool)) return false;
        if (q) {{
          const blob = [u.name, u.id, ...(u.roles || []), ...Object.values(u.handles || {{}})].join(" ").toLowerCase();
          if (!blob.includes(q)) return false;
        }}
        return true;
      }});

      document.getElementById("usersGrid").innerHTML = users.length ? users.map(u => `
        <div class="card">
          <div class="card-title"><span>${{esc(u.name)}}</span><span class="pill ${{u.kind === 'external' ? 'warn' : ''}}">${{esc(u.kind)}}</span></div>
          <div class="muted"><code>${{esc(u.id)}}</code></div>
          <div class="pills">${{(u.roles || []).map(r => `<span class="pill role">${{esc(r)}}</span>`).join("")}}</div>
          <div class="muted" style="margin-top:8px">${{Object.entries(u.handles || {{}}).map(([k,v]) => `${{esc(k)}}: <code>${{esc(v)}}</code>`).join(" · ") || "—"}}</div>
        </div>
      `).join("") : `<div class="muted">${{esc(DATA.i18n.empty_users)}}</div>`;

      const channels = DATA.channels.filter(c => (!tool || c.tool === tool) && (!q || (c.name + " " + c.tool + " " + (c.purpose || "")).toLowerCase().includes(q)));
      document.getElementById("channelsGrid").innerHTML = channels.map(c => `
        <div class="card">
          <div class="card-title"><span>${{esc(c.name)}}</span><span class="pill">${{esc(c.tool)}}</span></div>
          <div class="muted" style="margin-top:4px">${{esc(c.purpose || "")}}</div>
          <div class="muted" style="margin-top:6px"><code>${{esc(c.publicRef || c.skillAdapter || c.id)}}</code></div>
        </div>
      `).join("");

      const plans = DATA.communicationPlan.filter(p => {{
        const ch = chMap[p.channelId];
        if (ev && p.eventType !== ev) return false;
        if (tool && ch?.tool !== tool) return false;
        if (role && !(p.responsibleRoles || []).includes(role) && !(p.notifiedRoles || []).includes(role)) return false;
        if (q && !(p.trigger + " " + (ch?.name || "") + " " + (p.cadenceOrSla || "")).toLowerCase().includes(q)) return false;
        return true;
      }});

      document.getElementById("planBody").innerHTML = plans.length ? plans.map(p => `
        <tr>
          <td><strong>${{esc(p.trigger)}}</strong></td>
          <td><span class="pill">${{esc(p.eventType)}}</span></td>
          <td>${{esc(chMap[p.channelId]?.name || p.channelId)}}</td>
          <td>${{(p.responsibleRoles || []).map(r => `<span class="pill role">${{esc(r)}}</span>`).join(" ")}}</td>
          <td>${{(p.notifiedRoles || []).map(r => `<span class="pill">${{esc(r)}}</span>`).join(" ") || "—"}}</td>
          <td>${{esc(p.cadenceOrSla || "—")}}</td>
        </tr>
      `).join("") : `<tr><td colspan="6" class="muted">${{esc(DATA.i18n.empty_plan)}}</td></tr>`;
    }}

    ["qInput", "roleSelect", "toolSelect", "eventSelect"].forEach(id => {{
      document.getElementById(id).addEventListener("input", applyFilters);
      document.getElementById(id).addEventListener("change", applyFilters);
    }});
    applyFilters();
  </script>
</body>
</html>
"""


def render_outputs(repo_root: Path) -> tuple[Path, Path]:
    public_data = load_team_map(repo_root, include_local=False)
    md_path = repo_root / MD_REL
    html_path = repo_root / HTML_REL
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(render_markdown(repo_root, public_data), encoding="utf-8")
    html_path.write_text(render_html(repo_root, public_data), encoding="utf-8")
    return md_path, html_path


def show_team_map(
    repo_root: Path,
    role: str | None = None,
    user: str | None = None,
    trigger: str | None = None,
) -> dict[str, Any]:
    merged = load_team_map(repo_root, include_local=True)
    users = merged.get("users", [])
    plan = merged.get("communicationPlan", [])
    if role:
        users = [u for u in users if role in u.get("roles", [])]
        plan = [p for p in plan if role in p.get("responsibleRoles", []) or role in p.get("notifiedRoles", [])]
    if user:
        users = [u for u in users if u.get("id") == user or user.lower() in u.get("name", "").lower()]
    if trigger:
        plan = [p for p in plan if trigger.lower() in p.get("trigger", "").lower()]
    return {
        "projectName": merged["projectName"],
        "users": users,
        "channels": merged.get("channels", []),
        "communicationPlan": plan,
    }


def _normalize_trigger(text: str) -> str:
    norm = re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()
    replacements = {"dev": "development", "refin": "refinement", "proto": "prototype"}
    return " ".join(replacements.get(tok, tok) for tok in norm.split())


def resolve_handoff_targets(
    repo_root: Path,
    trigger: str,
    issue: str = "",
    title: str = "",
    url: str = "",
) -> dict[str, Any]:
    """Resolve GitLab @mentions and 1 OK Gate notification drafts for a handoff trigger.

    Gracefully returns found=False when .agents/team-map.json does not exist.
    Never leaks private fields from .agents/team-contacts.local.json into GitLab mentions or notes.
    """
    map_path = repo_root / TEAM_MAP_REL
    if not map_path.exists():
        return {
            "found": False,
            "trigger": trigger,
            "gitlabMentions": [],
            "gitlabNoteDraft": "",
            "externalDrafts": [],
        }

    merged = load_team_map(repo_root, include_local=True)
    ch_map = {c["id"]: c for c in merged.get("channels", [])}
    active_users = [u for u in merged.get("users", []) if u.get("active", True)]

    q_raw = trigger.strip().lower()
    q_norm = _normalize_trigger(trigger)
    matched_rules = []
    for rule in merged.get("communicationPlan", []):
        rid = str(rule.get("id", "")).lower()
        rtrig = str(rule.get("trigger", "")).lower()
        rnorm = _normalize_trigger(rtrig)
        if q_raw == rid or q_raw in rtrig or rtrig in q_raw or q_norm in rnorm or rnorm in q_norm:
            matched_rules.append(rule)

    gitlab_mentions: list[str] = []
    gitlab_drafts: list[str] = []
    external_drafts: list[dict[str, Any]] = []

    for rule in matched_rules:
        target_roles = rule.get("notifiedRoles") or rule.get("responsibleRoles") or []
        recipients = [
            u for u in active_users if any(r in (u.get("roles") or []) for r in target_roles)
        ]
        rule_mentions: list[str] = []
        for u in recipients:
            gh = (u.get("handles") or {}).get("gitlab", "").strip()
            if gh:
                mention = gh if gh.startswith("@") else f"@{gh}"
                if mention not in rule_mentions:
                    rule_mentions.append(mention)
                if mention not in gitlab_mentions:
                    gitlab_mentions.append(mention)

        mentions_str = " ".join(rule_mentions)
        issue_ref = issue if (not issue or issue.startswith("#")) else f"#{issue}"
        template = rule.get("messageTemplate") or f"[{rule['trigger']}] {{issue}} {{title}} {{url}} {{mentions}}"
        draft_text = (
            template.replace("{issue}", issue_ref)
            .replace("{title}", title)
            .replace("{url}", url)
            .replace("{mentions}", mentions_str)
        )
        draft_text = re.sub(r"\s{2,}", " ", draft_text).strip()

        ch = ch_map.get(rule["channelId"], {"id": rule["channelId"], "name": rule["channelId"], "tool": "other"})
        if ch.get("tool") == "gitlab":
            gitlab_drafts.append(draft_text)
        else:
            external_drafts.append(
                {
                    "ruleId": rule["id"],
                    "trigger": rule["trigger"],
                    "channelId": ch["id"],
                    "channelName": ch.get("name", ch["id"]),
                    "tool": ch.get("tool", "other"),
                    "skillAdapter": ch.get("skillAdapter"),
                    "requiresConfirmation": True,
                    "recipients": [
                        {
                            "id": u["id"],
                            "name": u["name"],
                            "handles": copy.deepcopy(u.get("handles") or {}),
                            "localContacts": copy.deepcopy(u.get("localContacts") or {}),
                        }
                        for u in recipients
                    ],
                    "draft": draft_text,
                }
            )

    return {
        "found": True,
        "projectName": merged["projectName"],
        "trigger": trigger,
        "matchedRules": [r["id"] for r in matched_rules],
        "gitlabMentions": gitlab_mentions,
        "gitlabNoteDraft": "\n".join(gitlab_drafts),
        "externalDrafts": external_drafts,
    }


def _detect_origin_host(repo_root: Path) -> str | None:
    try:
        proc = subprocess.run(
            ["git", "remote", "get-url", "origin"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    url = proc.stdout.strip()
    m = re.search(r"(?:https?://|ssh://[^@]+@|[^@]+@)([^/:]+)", url)
    return m.group(1).lower() if m else None


def _detect_glab_handle(repo_root: Path) -> str | None:
    try:
        proc = subprocess.run(
            ["glab", "auth", "status"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=8,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    output = f"{proc.stdout}\n{proc.stderr}"
    matches = re.findall(r"Logged in to\s+([^\s]+)\s+as\s+([^\s(]+)", output, flags=re.IGNORECASE)
    if not matches:
        return None
    origin_host = _detect_origin_host(repo_root)
    if origin_host:
        for host, username in matches:
            if host.lower() == origin_host:
                return username
    return matches[0][1]


def _detect_git_user_name(repo_root: Path) -> str | None:
    try:
        proc = subprocess.run(
            ["git", "config", "user.name"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    val = proc.stdout.strip()
    return val if proc.returncode == 0 and val else None


def resolve_actor(
    repo_root: Path,
    user_override: str | None = None,
    glab_handle: str | None = None,
    git_user_name: str | None = None,
) -> dict[str, Any]:
    """Resolve the acting user from public .agents/team-map.json without reading local PII contacts.

    Resolution order:
    1. Explicit user_override (--user <id|name|@handle>)
    2. GitLab CLI authenticated user (glab auth status -> handles.gitlab)
    3. Git config user.name (git config user.name -> users[].name or users[].id)
    """
    map_path = repo_root / TEAM_MAP_REL
    if not map_path.exists():
        return {
            "found": False,
            "resolved": False,
            "source": None,
            "actor": None,
            "error": f"Missing {TEAM_MAP_REL}. Run `/team init` to configure team roles before using stage chaining.",
        }

    public_data = load_team_map(repo_root, include_local=False)
    active_users = [u for u in public_data.get("users", []) if u.get("active", True)]

    def _public_actor(user: dict[str, Any], source: str) -> dict[str, Any]:
        return {
            "found": True,
            "resolved": True,
            "source": source,
            "actor": {
                "id": user["id"],
                "name": user["name"],
                "kind": user.get("kind", "internal"),
                "roles": list(user.get("roles") or []),
                "handles": copy.deepcopy(user.get("handles") or {}),
            },
            "error": None,
        }

    if user_override:
        needle = user_override.strip().lstrip("@").lower()
        for u in active_users:
            gh = str((u.get("handles") or {}).get("gitlab") or "").strip().lstrip("@").lower()
            if u["id"].lower() == needle or u["name"].lower() == needle or (gh and gh == needle):
                return _public_actor(u, "override")
        return {
            "found": True,
            "resolved": False,
            "source": "override",
            "actor": None,
            "error": f"User '{user_override}' not found among active users in {TEAM_MAP_REL}.",
        }

    handle = (glab_handle if glab_handle is not None else _detect_glab_handle(repo_root)) or ""
    handle_norm = handle.strip().lstrip("@").lower()
    if handle_norm:
        for u in active_users:
            gh = str((u.get("handles") or {}).get("gitlab") or "").strip().lstrip("@").lower()
            if gh and gh == handle_norm:
                return _public_actor(u, "glab")

    git_name = (git_user_name if git_user_name is not None else _detect_git_user_name(repo_root)) or ""
    git_norm = git_name.strip().lower()
    if git_norm:
        for u in active_users:
            if u["name"].strip().lower() == git_norm or u["id"].strip().lower() == git_norm:
                return _public_actor(u, "git")

    return {
        "found": True,
        "resolved": False,
        "source": None,
        "actor": None,
        "error": (
            f"Could not match current user (glab='{handle_norm or 'unknown'}', "
            f"git='{git_name or 'unknown'}') to any active user in {TEAM_MAP_REL}. "
            "Pass --user <id> or register the handle in .agents/team-map.json."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ShuhariSpec Team, Roles & Communication Plan Map CLI")
    parser.add_argument("--repo", default=str(default_repo_root()), help="Target repository root")
    parser.add_argument("--init", action="store_true", help="Initialize .agents/team-map.json and .gitignore rule")
    parser.add_argument("--project-name", help="Project name for --init")
    parser.add_argument("--language", help="Working language for --init (e.g., en, pt-BR)")
    parser.add_argument("--with-local-template", action="store_true", help="Create starter .agents/team-contacts.local.json")
    parser.add_argument("--validate", action="store_true", help="Validate schema, references, .gitignore, and PII guardrails")
    parser.add_argument("--render", action="store_true", help="Generate Markdown and HTML guides")
    parser.add_argument("--import-user", metavar="SOURCE", help="Import user from another repo or team-map.json")
    parser.add_argument("--id", dest="user_id", help="Canonical user.id for --import-user or --show")
    parser.add_argument("--roles", help="Comma-separated roles for --import-user")
    parser.add_argument("--show", action="store_true", help="Print resolved view (with local contacts merged in memory)")
    parser.add_argument("--role", help="Filter --show by role")
    parser.add_argument("--trigger", help="Filter --show by trigger")
    parser.add_argument("--handoff", metavar="TRIGGER", help="Resolve @mentions and 1 OK Gate notification drafts for a trigger")
    parser.add_argument("--issue", default="", help="Issue ID for --handoff (e.g., 24 or #24)")
    parser.add_argument("--title", default="", help="Issue/event title for --handoff")
    parser.add_argument("--url", default="", help="Issue/MR URL for --handoff")
    parser.add_argument("--resolve-actor", action="store_true", help="Resolve acting user from team-map (no PII)")
    parser.add_argument("--user", help="Explicit user ID, name, or @handle override for --resolve-actor")
    args = parser.parse_args(argv)

    repo_root = Path(args.repo).resolve()

    if args.init:
        init_team_map(
            repo_root,
            project_name=args.project_name,
            language=args.language,
            with_local_template=args.with_local_template,
        )
        print(f"Initialized {repo_root / TEAM_MAP_REL}")

    if args.import_user:
        if not args.user_id:
            print("Error: --import-user requires --id <user-id>", file=sys.stderr)
            return 2
        roles = [r.strip() for r in args.roles.split(",") if r.strip()] if args.roles else None
        imported = import_user(Path(args.import_user).resolve(), repo_root, args.user_id, roles=roles)
        print(f"Imported user '{imported['id']}' with roles {imported['roles']}")

    if args.validate:
        ok, errors = validate_team_map(repo_root)
        if not ok:
            for err in errors:
                print(f"ERROR: {err}", file=sys.stderr)
            return 1
        print(f"OK: {repo_root / TEAM_MAP_REL} passed schema, referential, .gitignore, and PII checks.")

    if args.render:
        md_path, html_path = render_outputs(repo_root)
        print(f"Generated {md_path} and {html_path}")

    if args.show:
        view = show_team_map(repo_root, role=args.role, user=args.user_id, trigger=args.trigger)
        print(json.dumps(view, indent=2, ensure_ascii=False))

    if args.handoff:
        resolved = resolve_handoff_targets(
            repo_root,
            args.handoff,
            issue=args.issue,
            title=args.title,
            url=args.url,
        )
        print(json.dumps(resolved, indent=2, ensure_ascii=False))

    if args.resolve_actor:
        actor_res = resolve_actor(repo_root, user_override=args.user)
        print(json.dumps(actor_res, indent=2, ensure_ascii=False))
        if not actor_res["resolved"]:
            return 1

    if not any([args.init, args.import_user, args.validate, args.render, args.show, args.handoff, args.resolve_actor]):
        parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
