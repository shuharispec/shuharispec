#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Skill /teams - Conector Local Microsoft Teams Web via Chrome DevTools Protocol (CDP).
Opera estritamente em tempo de execução (memória) e possui política padrão Draft-Only (rascunho).
"""

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Garante UTF-8 estrito no terminal Windows
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[3]
ALIASES_FILE = SCRIPT_DIR / "aliases.json"
AUTO_SEND_FILE = SCRIPT_DIR / "auto_send_contacts.json"
STATE_FILE = REPO_ROOT / ".temp" / "teams-state.json"
DEFAULT_PROFILE_DIR = REPO_ROOT / ".private" / "chrome-teams-profile"
DEFAULT_CDP_PORT = 9223
TEAMS_URL = "https://teams.microsoft.com"


def load_auto_send_contacts() -> List[str]:
    if not AUTO_SEND_FILE.exists():
        return []
    try:
        with open(AUTO_SEND_FILE, "r", encoding="utf-8") as f:
            return [str(c).strip().lower() for c in json.load(f)]
    except Exception:
        return []


def save_auto_send_contacts(contacts: List[str]) -> None:
    AUTO_SEND_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(AUTO_SEND_FILE, "w", encoding="utf-8") as f:
        json.dump(contacts, f, ensure_ascii=False, indent=2)


def is_auto_send_allowed(alias_or_name: str) -> bool:
    allowed = load_auto_send_contacts()
    key = alias_or_name.strip().lower()
    resolved = resolve_alias(alias_or_name).strip().lower()
    return any(a in key or a in resolved or key in a or resolved in a for a in allowed)


def load_aliases() -> Dict[str, str]:
    if not ALIASES_FILE.exists():
        return {}
    try:
        with open(ALIASES_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_aliases(aliases: Dict[str, str]) -> None:
    ALIASES_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(ALIASES_FILE, "w", encoding="utf-8") as f:
        json.dump(aliases, f, ensure_ascii=False, indent=2)


def resolve_alias(alias_or_name: str) -> str:
    aliases = load_aliases()
    key = alias_or_name.strip().lower()
    return aliases.get(key, alias_or_name.strip())


def find_chrome_executable() -> Optional[str]:
    candidates = [
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
    ]
    for path in candidates:
        if os.path.isfile(path):
            return path
    return None


def is_cdp_alive(port: int) -> bool:
    url = f"http://127.0.0.1:{port}/json/version"
    try:
        with urllib.request.urlopen(url, timeout=2) as resp:
            return resp.status == 200
    except Exception:
        return False


def launch_chrome_teams(port: int = DEFAULT_CDP_PORT) -> Dict[str, Any]:
    if is_cdp_alive(port):
        return {
            "status": "already_running",
            "port": port,
            "message": f"Instância Chrome CDP do Teams já está ativa na porta {port}.",
        }

    chrome_exe = find_chrome_executable()
    if not chrome_exe:
        return {
            "status": "error",
            "message": "Executável do Google Chrome não encontrado nos caminhos padrão do Windows.",
        }

    DEFAULT_PROFILE_DIR.mkdir(parents=True, exist_ok=True)

    if sys.platform == "win32":
        cmd_str = (
            f'"{chrome_exe}" --remote-debugging-port={port} '
            f'--user-data-dir="{DEFAULT_PROFILE_DIR}" '
            f'--no-first-run --no-default-browser-check --app={TEAMS_URL}'
        )
        ps_cmd = [
            "powershell",
            "-NoProfile",
            "-Command",
            f"Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{{CommandLine='{cmd_str}'}} | Out-Null",
        ]
        subprocess.run(ps_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        args = [
            chrome_exe,
            f"--remote-debugging-port={port}",
            f"--user-data-dir={str(DEFAULT_PROFILE_DIR)}",
            "--no-first-run",
            "--no-default-browser-check",
            f"--app={TEAMS_URL}",
        ]
        subprocess.Popen(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
        )

    for _ in range(20):
        if is_cdp_alive(port):
            return {
                "status": "launched",
                "port": port,
                "profile_dir": str(DEFAULT_PROFILE_DIR),
                "message": f"Janela do Google Chrome (Teams Web) iniciada na porta CDP {port}.",
            }
        time.sleep(0.5)

    return {
        "status": "timeout",
        "port": port,
        "message": "O Chrome foi iniciado, mas a porta CDP 9223 não respondeu dentro do tempo esperado.",
    }


def get_teams_page(playwright_instance: Any, port: int = DEFAULT_CDP_PORT) -> Any:
    browser = playwright_instance.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
    
    # 1. Procura por página do Teams ou de Login Microsoft
    for context in browser.contexts:
        for page in context.pages:
            url = (page.url or "").lower()
            if "teams.microsoft.com" in url or "login.microsoftonline.com" in url or "login.live.com" in url:
                return browser, page

    # 2. Se nenhuma página do Teams estiver aberta, usa a primeira ou abre nova
    if browser.contexts:
        ctx = browser.contexts[0]
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(TEAMS_URL)
        return browser, page

    raise RuntimeError("Nenhum contexto de navegador disponível na conexão CDP do Teams.")


def check_teams_state(page: Any) -> Dict[str, Any]:
    """Verifica se o Teams Web está conectado, aguardando login ou carregando."""
    js_check = """
    () => {
        const url = window.location.href.toLowerCase();
        if (url.includes('login.microsoftonline.com') || url.includes('login.live.com')) {
            return {
                state: 'LOGIN_REQUIRED',
                detail: 'Aguardando autenticação na conta corporativa Microsoft na janela do navegador.'
            };
        }

        // Verifica elementos-chave de interface do Teams v2
        const hasAppRail = !!document.querySelector('[data-tid="app-bar"], nav[aria-label*="Teams" i], [aria-label*="Chat" i], button[id*="chat"]');
        const hasSearch = !!document.querySelector('#searchInput, [data-tid="search-input"], input[placeholder*="Pesquisar" i], input[placeholder*="Search" i]');
        const hasChatList = !!document.querySelector('[data-tid="chat-list"], [role="treeitem"], [role="listitem"]');

        if (hasAppRail || hasSearch || hasChatList) {
            return {
                state: 'LOGGED_IN',
                detail: 'Teams Web carregado e pronto para interação.'
            };
        }

        const splash = document.querySelector('[data-tid="loading-spinner"], .splash-screen, #loading-page');
        if (splash) {
            return {
                state: 'LOADING',
                detail: 'Teams Web está inicializando os módulos da conta...'
            };
        }

        return {
            state: 'INITIALIZING',
            detail: 'Página em carregamento ou redirecionamento.'
        };
    }
    """
    try:
        res = page.evaluate(js_check)
        res["url"] = page.url
        res["title"] = page.title()
        return res
    except Exception as e:
        return {"state": "ERROR", "detail": str(e), "url": page.url, "title": page.title()}


def wait_for_teams_ready(page: Any, timeout_sec: int = 35) -> Tuple[bool, Dict[str, Any]]:
    """Aguarda ativamente até que o Teams Web esteja no estado LOGGED_IN."""
    start_time = time.time()
    last_state = {"state": "UNKNOWN", "detail": "Iniciando verificação..."}
    while time.time() - start_time < timeout_sec:
        last_state = check_teams_state(page)
        st = last_state.get("state")
        if st == "LOGGED_IN":
            return True, last_state
        if st == "LOGIN_REQUIRED":
            return False, last_state
        time.sleep(1.0)
    return False, last_state


def list_chats(page: Any, limit: int = 15, unread_only: bool = False) -> List[Dict[str, Any]]:
    """Lista conversas recentes e canais visíveis no painel lateral do Teams Web."""
    # Garante que a aba Chat ou lista esteja em foco
    try:
        page.wait_for_timeout(1000)
    except Exception:
        pass

    js_extract_chats = """
    ({ limit, unreadOnly }) => {
        const results = [];
        const seen = new Set();

        // Seletores flexíveis para itens da lista de conversas do Teams Web v2
        const items = Array.from(document.querySelectorAll(
            '[data-tid="chat-list-item"], [role="treeitem"], [role="listitem"], [data-tid*="chat-list"] [role="listitem"]'
        ));

        for (const item of items) {
            // Extrai o título ou nome da pessoa / grupo / canal
            const titleEl = item.querySelector(
                '[data-tid="chat-title"], [data-tid="channel-name"], span[title], span[dir="auto"], h3, [role="heading"]'
            );
            if (!titleEl) continue;

            const name = (titleEl.getAttribute('title') || titleEl.innerText || '').trim();
            if (!name || seen.has(name.toLowerCase())) continue;

            // Extrai badge de não lidas
            const unreadBadge = item.querySelector('[data-tid*="unread"], [aria-label*="não lida" i], [aria-label*="unread" i], .unread-badge, [class*="unread"]');
            const hasUnread = !!unreadBadge || item.classList.contains('unread') || (item.getAttribute('aria-label') || '').toLowerCase().includes('unread');
            let unreadCount = 0;
            if (hasUnread) {
                const badgeText = unreadBadge ? unreadBadge.innerText.trim() : '';
                unreadCount = parseInt(badgeText, 10) || 1;
            }

            if (unreadOnly && !hasUnread) {
                continue;
            }

            // Preview da última mensagem
            const previewEl = item.querySelector(
                '[data-tid="chat-list-item-preview"], [data-tid="last-message"], p, [class*="preview"], [class*="snippet"]'
            );
            const preview = previewEl ? previewEl.innerText.trim().replace(/\\s+/g, ' ') : '';

            // Horário
            const timeEl = item.querySelector('time, [data-tid="timestamp"], [class*="timestamp"], [class*="time"]');
            const timeStr = timeEl ? timeEl.innerText.trim() : '';

            seen.add(name.toLowerCase());
            results.push({
                name: name,
                unread: unreadCount,
                time: timeStr,
                preview: preview
            });

            if (results.length >= limit) break;
        }

        return results;
    }
    """
    try:
        return page.evaluate(js_extract_chats, {"limit": limit, "unreadOnly": unread_only})
    except Exception as e:
        return [{"error": f"Falha ao extrair conversas: {str(e)}"}]


def open_chat(page: Any, target: str) -> Dict[str, Any]:
    """Abre uma conversa (1:1, grupo ou canal) pelo nome ou apelido."""
    resolved_name = resolve_alias(target)

    # 1. Verifica se a conversa desejada já está aberta no cabeçalho
    js_check_active = """
    (target) => {
        const lower = target.toLowerCase();
        const header = document.querySelector(
            'header [data-tid="chat-header-title"], header [data-tid="channel-name"], [data-tid="chat-title"], header h2, header h1'
        );
        if (header) {
            const currentTitle = (header.getAttribute('title') || header.innerText || '').trim();
            if (currentTitle.toLowerCase().includes(lower)) {
                return { is_current: true, title: currentTitle };
            }
        }
        return { is_current: false };
    }
    """
    check_res = page.evaluate(js_check_active, resolved_name)
    if check_res.get("is_current"):
        return {"opened": True, "chat": check_res.get("title", resolved_name), "method": "already_active"}

    # 2. Tenta clicar diretamente no item da barra lateral
    js_click_item = """
    (target) => {
        const lower = target.toLowerCase();
        const items = Array.from(document.querySelectorAll(
            '[data-tid="chat-list-item"], [role="treeitem"], [role="listitem"]'
        ));

        for (const item of items) {
            const titleEl = item.querySelector(
                '[data-tid="chat-title"], [data-tid="channel-name"], span[title], span[dir="auto"], h3'
            );
            if (!titleEl) continue;
            const text = (titleEl.getAttribute('title') || titleEl.innerText || '').trim().toLowerCase();
            if (text === lower || text.includes(lower)) {
                item.click();
                return { clicked: true, title: titleEl.innerText || text };
            }
        }
        return { clicked: false };
    }
    """
    res = page.evaluate(js_click_item, resolved_name)
    if res.get("clicked"):
        time.sleep(1.0)
        return {"opened": True, "chat": res.get("title", resolved_name), "method": "sidebar_click"}

    # 3. Fallback: Utiliza a busca rápida do Teams (Ctrl+K) e clica na sugestão correspondente
    try:
        page.keyboard.press("Control+K")
        time.sleep(0.8)

        search_input = page.locator(
            'input[id*="search" i], [data-tid="search-input"], input[placeholder*="Pesquisar" i], input[placeholder*="Search" i]'
        ).first
        if search_input.count() > 0:
            search_input.click()
            search_input.fill("")
            search_input.fill(resolved_name)
            time.sleep(1.8)

            js_click_suggestion = """
            (target) => {
                const lower = target.toLowerCase();
                const options = Array.from(document.querySelectorAll('[role="option"]'));
                
                // Prioridade 1: Grupos de chat, chats e reuniões
                for (const opt of options) {
                    const tid = (opt.getAttribute('data-tid') || '').toLowerCase();
                    if (tid.includes('searches')) continue; // Ignora opção "Pressione Enter para pesquisar tudo"
                    const aria = (opt.getAttribute('aria-label') || '').toLowerCase();
                    const text = (opt.innerText || '').toLowerCase();
                    if (tid.includes('groupchat') || tid.includes('chat') || tid.includes('meeting') || tid.includes('tc_') || tid.includes('channel')) {
                        if (aria.includes(lower) || text.includes(lower)) {
                            opt.click();
                            return { clicked: true, tid: tid, text: text };
                        }
                    }
                }

                // Prioridade 2: Qualquer opção que contenha o nome e não seja a busca geral
                for (const opt of options) {
                    const tid = (opt.getAttribute('data-tid') || '').toLowerCase();
                    if (tid.includes('searches')) continue;
                    const aria = (opt.getAttribute('aria-label') || '').toLowerCase();
                    const text = (opt.innerText || '').toLowerCase();
                    if (aria.includes(lower) || text.includes(lower)) {
                        opt.click();
                        return { clicked: true, tid: tid, text: text };
                    }
                }
                return { clicked: false };
            }
            """
            sug_res = page.evaluate(js_click_suggestion, resolved_name)
            if sug_res.get("clicked"):
                time.sleep(2.0)
                check_after = page.evaluate(js_check_active, resolved_name)
                header_title = check_after.get("title", resolved_name) if check_after.get("is_current") else resolved_name
                return {"opened": True, "chat": header_title, "method": "search_suggestion_click"}
            else:
                # Se nenhuma opção específica foi encontrada, tenta ArrowDown + Enter
                page.keyboard.press("ArrowDown")
                time.sleep(0.3)
                page.keyboard.press("Enter")
                time.sleep(2.0)
                check_after = page.evaluate(js_check_active, resolved_name)
                if check_after.get("is_current"):
                    return {"opened": True, "chat": check_after.get("title"), "method": "arrow_enter"}
    except Exception:
        pass

    return {
        "opened": False,
        "error": f"Não foi possível localizar o chat ou canal '{resolved_name}' no Teams Web.",
    }


def read_open_chat_messages(page: Any, limit: int = 20) -> Dict[str, Any]:
    """Lê as mensagens da conversa aberta no Teams Web."""
    time.sleep(0.5)

    js_read_messages = """
    (limit) => {
        // Localiza título do chat ativo
        const headerEl = document.querySelector(
            'header [data-tid="chat-header-title"], header [data-tid="channel-name"], [data-tid="chat-title"], header h2, header h1'
        );
        const activeChat = headerEl ? (headerEl.getAttribute('title') || headerEl.innerText.trim()) : 'Conversa Ativa';

        // Coleta itens de mensagem no contêiner principal
        const msgItems = Array.from(document.querySelectorAll(
            '[data-tid="chat-pane-message-list"] [role="presentation"], [data-tid="chat-messages"] > div, div[data-mid], [data-tid="message-item"], div[id*="message"]'
        ));

        const messages = [];
        const seen = new Set();

        for (const item of msgItems) {
            // Extrai corpo da mensagem
            const bodyEl = item.querySelector(
                '[data-tid="message-body"], div[id*="message-body"], [role="document"], p, [class*="content"]'
            );
            if (!bodyEl) continue;

            const text = bodyEl.innerText.trim();
            if (!text) continue;

            // Extrai autor
            const authorEl = item.querySelector(
                '[data-tid="message-author-name"], [data-tid="message-author"], span[class*="author"], span[id*="author"]'
            );
            const author = authorEl ? authorEl.innerText.trim() : 'Desconhecido';

            // Extrai horário/timestamp
            const timeEl = item.querySelector(
                '[data-tid="message-timestamp"], time, span[id*="timestamp"], [class*="timestamp"]'
            );
            const timeStr = timeEl ? timeEl.innerText.trim() : '';

            // Assinatura única para evitar duplicidades
            const sig = `${author}|${timeStr}|${text.substring(0, 40)}`;
            if (seen.has(sig)) continue;
            seen.add(sig);

            // Identifica se a mensagem é enviada pelo próprio usuário
            const isMe = item.classList.contains('me') ||
                         item.getAttribute('data-tid') === 'message-mine' ||
                         !!item.querySelector('[data-tid="message-mine"]');

            messages.push({
                author: author,
                direction: isMe ? 'OUT' : 'IN',
                time: timeStr,
                text: text
            });
        }

        const sliced = messages.slice(-limit);
        return {
            chat: activeChat,
            count: sliced.length,
            messages: sliced
        };
    }
    """
    try:
        return page.evaluate(js_read_messages, limit)
    except Exception as e:
        return {"error": f"Falha ao ler mensagens: {str(e)}"}


def write_draft_in_open_chat(page: Any, message: str, auto_send: bool = False) -> Dict[str, Any]:
    """
    Escreve um RASCUNHO na caixa de mensagem da conversa aberta no Teams Web.
    REGRA INEGOCIÁVEL: Por padrão opera em modo DRAFT-ONLY.
    O envio automático só ocorre se auto_send=True.
    """
    # Seletores da caixa de digitação no Teams Web v2
    composer_selectors = [
        'div[contenteditable="true"][role="textbox"]',
        '[data-tid="ckeditor"]',
        'div[aria-label*="Escreva uma mensagem" i]',
        'div[aria-label*="Type a message" i]',
        'div[data-tid="message-input-editor"]',
        '.public-DraftEditor-content',
        'div[contenteditable="true"]',
    ]

    composer = None
    for sel in composer_selectors:
        try:
            loc = page.locator(sel).first
            loc.wait_for(state="visible", timeout=3000)
            composer = loc
            break
        except Exception:
            continue

    if not composer:
        for sel in composer_selectors:
            loc = page.locator(sel).first
            if loc.count() > 0:
                composer = loc
                break

    if not composer:
        return {
            "status": "error",
            "message": "Caixa de digitação da conversa não encontrada no Teams Web.",
        }

    try:
        composer.scroll_into_view_if_needed()
        composer.click()
        time.sleep(0.4)

        # Limpa eventual rascunho anterior
        page.keyboard.press("Control+A")
        page.keyboard.press("Backspace")
        time.sleep(0.2)

        # Normaliza quebras de linha
        normalized_msg = message.replace("\\n", "\n")
        lines = normalized_msg.split("\n")

        for idx, line in enumerate(lines):
            if line:
                page.keyboard.insert_text(line)
            if idx < len(lines) - 1:
                # Shift+Enter pula linha sem disparar envio
                page.keyboard.press("Shift+Enter")
                time.sleep(0.05)

        time.sleep(0.5)

        if auto_send:
            time.sleep(0.5)
            # Tenta clicar no botão Enviar do Teams ou pressiona Enter
            send_btn = page.locator(
                'button[data-tid="chat-send-message-button"], button[aria-label*="Enviar" i], button[aria-label*="Send" i]'
            ).first
            if send_btn.count() > 0:
                send_btn.click()
            else:
                page.keyboard.press("Enter")

            return {
                "status": "sent",
                "message": "Mensagem enviada com sucesso no Teams Web.",
                "preview": message[:60] + ("..." if len(message) > 60 else ""),
            }

        return {
            "status": "draft_ready",
            "message": "Rascunho preenchido na caixa de digitação do Teams. Verifique e envie manualmente.",
            "preview": message[:60] + ("..." if len(message) > 60 else ""),
        }
    except Exception as e:
        return {"status": "error", "message": f"Falha ao inserir rascunho: {str(e)}"}


def _parse_vtt_lines(vtt_content: str) -> List[str]:
    import re
    time_pat = re.compile(r"^\d{2}:\d{2}:\d{2}\.\d{3}\s*-->\s*\d{2}:\d{2}:\d{2}\.\d{3}")
    lines = []
    current_spk = ""
    current_txt = []
    for line in vtt_content.splitlines():
        line = line.strip()
        if not line or line.startswith("WEBVTT") or line.startswith("NOTE") or time_pat.match(line) or line.isdigit():
            continue
        line = re.sub(r'[0-9a-fA-F-]{36}/\d+-\d+\s*', '', line).strip()
        if not line:
            continue
        m = re.match(r"^<v\s+([^>]+)>(.*)(?:</v>)?$", line)
        if m:
            spk = m.group(1).strip()
            txt = m.group(2).replace("</v>", "").strip()
            if spk != current_spk:
                if current_spk and current_txt:
                    lines.append(f"**{current_spk}:** {' '.join(current_txt)}")
                    current_txt = []
                current_spk = spk
            if txt:
                current_txt.append(txt)
        else:
            txt = re.sub(r'</?v[^>]*>', '', line).strip()
            if txt:
                current_txt.append(txt)
    if current_spk and current_txt:
        lines.append(f"**{current_spk}:** {' '.join(current_txt)}")
    return lines


def _parse_json_transcript(jdata: Any) -> str:
    lines = []
    entries = jdata if isinstance(jdata, list) else jdata.get("entries", jdata.get("events", []))
    for item in entries:
        if isinstance(item, dict):
            spk = item.get("speaker") or item.get("author") or item.get("name") or "Participante"
            txt = item.get("text") or item.get("content") or ""
            if txt:
                lines.append(f"**{spk}:** {txt}")
    return "\n\n".join(lines)


def _parse_scrolled_transcript(raw_text: str) -> str:
    """Converte o texto bruto coletado do container de rolagem do Teams/Stream em Markdown estruturado."""
    import re
    lines = [l.strip() for l in raw_text.splitlines() if l.strip()]
    noise_prefixes = ["", "", "", "", "", "Baixar", "Use enter", "Excluir", "Transcrição", "O conteúdo gerado", "começou a transcrição", "parou a transcrição"]
    
    known_speakers = [
        "Wladimir Lotufo Filho",
        "Jackson Guedes Folly Filho",
        "Douglas de Souza Carvalho",
        "Isabelle Alves Padua",
        "Gustavo Augustinho de Melo",
        "Rafaella dos Santos Jesus",
        "Falante 1", "Falante 2"
    ]
    
    parsed_dialogue = []
    current_speaker = None
    current_sentences = []
    time_pattern = re.compile(r"^(\d+\s*minutos?\s*\d+\s*segundos?|\d+:\d+|\d+\s+\d+|[A-Z]{1,3})$")
    
    for l in lines:
        if any(l.startswith(p) for p in noise_prefixes) or "começou a transcrição" in l or "parou a transcrição" in l:
            continue
            
        matched_spk = None
        for spk in known_speakers:
            if l.startswith(spk):
                matched_spk = spk
                break
                
        if not matched_spk:
            m = re.match(r"^([A-ZÀ-Ú][a-zà-ú]+(?:\s+[A-ZÀ-Ú][a-zà-ú]+){1,4})\s+(?:\d+\s+minutos|\d+:\d+|\d+\s+\d+)", l)
            if m:
                matched_spk = m.group(1).strip()
                
        if matched_spk:
            if current_speaker and current_sentences:
                clean_text = " ".join(current_sentences).strip()
                if clean_text:
                    parsed_dialogue.append(f"**{current_speaker}:** {clean_text}")
                current_sentences = []
            current_speaker = matched_spk
            continue
            
        if time_pattern.match(l):
            continue
            
        if current_speaker:
            current_sentences.append(l)
            
    if current_speaker and current_sentences:
        clean_text = " ".join(current_sentences).strip()
        if clean_text:
            parsed_dialogue.append(f"**{current_speaker}:** {clean_text}")
            
    return "\n\n".join(parsed_dialogue)


def _extract_dialogue_from_dom(page: Any) -> str:
    """Extrai o diálogo da reunião através do DOM dos frames, suportando rolagem automática."""
    lines = []
    targets = [page] + list(page.frames)
    
    # 1. Procura primeiro por frame ou elemento com container virtualizado de transcrição
    for frame in targets:
        try:
            txt_preview = frame.evaluate("() => document.body ? document.body.innerText : ''")
            if any(k in txt_preview.lower() for k in ["começou a transcrição", "parou a transcrição", "baixar como .vtt", "falante 1"]):
                # Container virtualizado encontrado! Rola para coletar todas as falas
                scrolled_text = frame.evaluate("""async () => {
                    const scrollers = Array.from(document.querySelectorAll('*'));
                    let scroller = null;
                    for (const s of scrollers) {
                        if (s.scrollHeight > s.clientHeight && s.clientHeight > 200) {
                            scroller = s;
                            break;
                        }
                    }
                    if (!scroller) return document.body.innerText;
                    
                    const turns = [];
                    const seen = new Set();
                    const maxScroll = scroller.scrollHeight;
                    for (let pos = 0; pos <= maxScroll; pos += 200) {
                        scroller.scrollTop = pos;
                        await new Promise(r => setTimeout(r, 80));
                        
                        const text = scroller.innerText || '';
                        const lines = text.split('\\n').map(l => l.trim()).filter(Boolean);
                        for (const line of lines) {
                            if (!seen.has(line)) {
                                seen.add(line);
                                turns.push(line);
                            }
                        }
                    }
                    return turns.join('\\n');
                }""")
                if scrolled_text and len(scrolled_text.strip()) > 100:
                    parsed = _parse_scrolled_transcript(scrolled_text)
                    if parsed and len(parsed.strip()) > 50:
                        return parsed
        except Exception:
            pass

    # 2. Fallback: Seletores DOM convencionais
    for frame in targets:
        try:
            dom_items = frame.evaluate("""
            () => {
                const results = [];
                const entries = document.querySelectorAll('[data-tid="transcript-item"], [data-tid="recap-transcript-entry"], .ui-chat__message, .fui-ListItem');
                for (const el of entries) {
                    const spk = el.querySelector('[data-tid="speaker-name"], .fui-Text--bold, strong, b')?.innerText?.trim();
                    const txt = el.querySelector('[data-tid="transcript-text"], p, .fui-Text')?.innerText?.trim();
                    if (spk && txt && txt.length > 1) {
                        results.push(`**${spk}:** ${txt}`);
                    }
                }
                return results;
            }
            """)
            if dom_items and isinstance(dom_items, list) and len(dom_items) > 0:
                lines.extend(dom_items)
        except Exception:
            pass
    return "\n\n".join(lines)


def _process_and_save_transcript(vtt_file: Path, md_file_path: Path, safe_name: str, today_str: str, dest_path: Path) -> Dict[str, Any]:
    lines = []
    raw_content = ""
    if vtt_file and vtt_file.exists():
        with open(vtt_file, "r", encoding="utf-8", errors="ignore") as vf:
            raw_content = vf.read()
        lines = _parse_vtt_lines(raw_content)

    with open(md_file_path, "w", encoding="utf-8") as mf:
        mf.write(f"# Transcrição da Reunião: {safe_name}\n\n")
        mf.write(f"- **Data:** {today_str}\n")
        mf.write(f"- **Origem:** Microsoft Teams Web (CDP Network/VTT)\n")
        if vtt_file:
            mf.write(f"- **Arquivo VTT:** `{vtt_file.name}`\n\n")
        mf.write("## Diálogo Completo\n\n")
        if lines:
            for l in lines:
                mf.write(f"{l}\n\n")
        else:
            mf.write(raw_content)

    return {
        "status": "success",
        "chat": safe_name,
        "vtt_path": str(vtt_file) if vtt_file else None,
        "md_path": str(md_file_path),
        "lines_count": len(lines),
        "message": f"Transcrição capturada com sucesso! Arquivos salvos em {dest_path}"
    }


def download_meeting_transcript(page: Any, target: str, out_dir: Optional[str] = None) -> Dict[str, Any]:
    """
    Localiza o card ou recap de reunião com transcrição no chat do Teams,
    captura a transcrição diretamente via interceptação de rede (Network CDP / Playwright),
    com fallbacks para leitura do DOM dos frames e download nativo .vtt.
    """
    from datetime import datetime
    today_str = datetime.now().strftime("%Y-%m-%d")
    resolved_name = resolve_alias(target).replace(" (Externo)", "").strip()
    safe_name = "".join([c if c.isalnum() or c in " []-_" else "_" for c in resolved_name]).strip()

    dest_path = (Path(out_dir) if out_dir else (REPO_ROOT / ".temp")).resolve()
    dest_path.mkdir(parents=True, exist_ok=True)
    dated_vtt_name = f"{safe_name} - {today_str}.vtt"
    dated_vtt_path = dest_path / dated_vtt_name
    md_file_path = dest_path / f"{safe_name} - {today_str}.md"

    # =========================================================================
    # CAMADA 0: Verifica se já existe .vtt recente criado hoje no OneDrive
    # =========================================================================
    onedrive_candidates = [
        Path(os.path.expandvars(r"%USERPROFILE%\OneDrive - M I Montreal Informática SA\Arquivos de Chat do Microsoft Teams")),
        Path(os.path.expandvars(r"%USERPROFILE%\OneDrive - M I Montreal Informática SA\Microsoft Teams Chat Files")),
        Path(os.path.expandvars(r"%USERPROFILE%\OneDrive - M I Montreal Informática SA\Gravações")),
    ]
    for od_dir in onedrive_candidates:
        if od_dir.exists():
            for vtt_cand in od_dir.glob("*.vtt"):
                try:
                    mtime = os.path.getmtime(vtt_cand)
                    if (time.time() - mtime) < 43200:
                        vtt_cand_name = vtt_cand.stem.lower()
                        target_clean = target.lower().replace("[daily]", "").replace("time", "").strip()
                        if target_clean in vtt_cand_name or safe_name.lower() in vtt_cand_name:
                            print(f"[INFO] Arquivo de transcrição .vtt encontrado diretamente no OneDrive: {vtt_cand}")
                            import shutil
                            shutil.copyfile(vtt_cand, dated_vtt_path)
                            return _process_and_save_transcript(dated_vtt_path, md_file_path, safe_name, today_str, dest_path)
                except Exception:
                    pass

    # =========================================================================
    # CAMADA 1: Interceptação de Rede via CDP (Response Listener)
    # =========================================================================
    captured_network_content = []

    def on_response(response):
        try:
            url = response.url.lower()
            if any(k in url for k in [".vtt", "transcript", "caption", "timedtext", "subtitles"]) and response.status == 200:
                ct = response.headers.get("content-type", "").lower()
                if any(t in ct for t in ["vtt", "text", "json", "plain"]) or ".vtt" in url:
                    body = response.text()
                    if "WEBVTT" in body:
                        captured_network_content.append(("vtt", body))
                    elif "[" in body and any(k in body for k in ["text", "speaker", "starttime", "content"]):
                        captured_network_content.append(("json", body))
        except Exception:
            pass

    page.on("response", on_response)

    try:
        open_res = open_chat(page, target)
        if not open_res.get("opened"):
            return open_res

        time.sleep(1.0)

        # 1. Verifica se a transcrição já está aberta e renderizada no DOM
        dom_dialogue = _extract_dialogue_from_dom(page)
        if dom_dialogue and len(dom_dialogue.strip()) > 50:
            print(f"[INFO] Diálogo extraído diretamente dos nós renderizados do DOM.")
            with open(md_file_path, "w", encoding="utf-8") as mf:
                mf.write(f"# Transcrição da Reunião: {safe_name}\n\n")
                mf.write(f"- **Data:** {today_str}\n- **Origem:** Teams Web DOM\n\n## Diálogo Completo\n\n")
                mf.write(dom_dialogue)
            return {
                "status": "success",
                "chat": safe_name,
                "vtt_path": None,
                "md_path": str(md_file_path),
                "lines_count": len(dom_dialogue.splitlines()),
                "message": f"Transcrição extraída do DOM com sucesso! Salva em {md_file_path}"
            }

        # 2. Se não estiver aberta, procura botões ou links que abram a transcrição ou o recap
        candidate_selectors = [
            'button[aria-label="Transcrição"]',
            'button[data-tid="Transcript"]',
            'button:has-text("Transcrição")',
            'button:has-text("Exibir recapitulação")',
            'button[aria-label="Recapitular"]',
            'button:has-text("Recapitular")',
            'button:has-text("Recap")',
            'button[data-tid*="recap"]',
            'button:has-text("Exibir detalhes")',
            'button[aria-label*="reunião gravada"]',
            '[data-tid="meeting-callout"] button',
            'button[role="tab"]:has-text("Recap")',
            'button[role="tab"]:has-text("Transcrição")'
        ]

        target_btn = None
        for sel in candidate_selectors:
            loc = page.locator(sel)
            if loc.count() > 0:
                target_btn = loc.last
                break

        if target_btn:
            try:
                target_btn.click()
                time.sleep(2.0)
            except Exception:
                pass

        # Aguarda até 6s pelo tráfego de rede ou pela renderização do iframe DOM
        dom_dialogue = ""
        for attempt in range(12):
            time.sleep(0.5)
            if captured_network_content:
                break
            dom_check = _extract_dialogue_from_dom(page)
            if dom_check and len(dom_check.strip()) > 50:
                dom_dialogue = dom_check
                break

        # Se capturou via rede, salva o arquivo VTT imediatamente
        if captured_network_content:
            ctype, cbody = captured_network_content[0]
            if ctype == "vtt":
                with open(dated_vtt_path, "w", encoding="utf-8") as vf:
                    vf.write(cbody)
                print(f"[INFO] Transcrição capturada com sucesso via rede (CDP Response Intercept - VTT).")
                return _process_and_save_transcript(dated_vtt_path, md_file_path, safe_name, today_str, dest_path)
            elif ctype == "json":
                try:
                    jdata = json.loads(cbody)
                    parsed_txt = _parse_json_transcript(jdata)
                    if parsed_txt:
                        with open(dated_vtt_path, "w", encoding="utf-8") as vf:
                            vf.write(parsed_txt)
                        print(f"[INFO] Transcrição capturada com sucesso via rede (CDP Response Intercept - JSON).")
                        return _process_and_save_transcript(dated_vtt_path, md_file_path, safe_name, today_str, dest_path)
                except Exception:
                    pass

        # =========================================================================
        # CAMADA 2: Extração do DOM após clique
        # =========================================================================
        if not dom_dialogue:
            dom_dialogue = _extract_dialogue_from_dom(page)

        if dom_dialogue and len(dom_dialogue.strip()) > 50:
            print(f"[INFO] Diálogo extraído diretamente dos nós renderizados do DOM.")
            with open(md_file_path, "w", encoding="utf-8") as mf:
                mf.write(f"# Transcrição da Reunião: {safe_name}\n\n")
                mf.write(f"- **Data:** {today_str}\n- **Origem:** Teams Web DOM\n\n## Diálogo Completo\n\n")
                mf.write(dom_dialogue)
            return {
                "status": "success",
                "chat": safe_name,
                "vtt_path": None,
                "md_path": str(md_file_path),
                "lines_count": len(dom_dialogue.splitlines()),
                "message": f"Transcrição extraída do DOM com sucesso! Salva em {md_file_path}"
            }

        # =========================================================================
        # CAMADA 3: Fallback de Download via Botão 'Baixar como .vtt'
        # =========================================================================
        transcript_frame = None
        for f in page.frames:
            try:
                txt = f.evaluate("() => document.body ? document.body.innerText : ''")
                if "Baixar" in txt and ("transcrição" in txt.lower() or "transcript" in txt.lower()):
                    transcript_frame = f
                    break
            except Exception:
                pass

        if transcript_frame:
            try:
                cdp = page.context.new_cdp_session(page)
                cdp.send("Browser.setDownloadBehavior", {
                    "behavior": "allowAndName",
                    "downloadPath": str(dest_path),
                    "eventsEnabled": True
                })
                cdp.send("Page.setDownloadBehavior", {
                    "behavior": "allow",
                    "downloadPath": str(dest_path)
                })
            except Exception:
                pass

            transcript_frame.evaluate("""
            () => {
                let vttItem = Array.from(document.querySelectorAll('*')).find(el => (el.innerText || '').trim() === 'Baixar como .vtt');
                if (!vttItem) {
                    const b = document.querySelector('#downloadTranscript, button[aria-label="Baixar"]');
                    if (b) b.click();
                }
            }
            """)
            time.sleep(1.0)
            transcript_frame.evaluate("""
            () => {
                let vttItem = Array.from(document.querySelectorAll('button, a, span, div')).find(el => (el.innerText || '').trim() === 'Baixar como .vtt');
                if (vttItem) vttItem.click();
            }
            """)

            vtt_file = None
            for _ in range(8):
                time.sleep(0.5)
                vtt_files = sorted(dest_path.glob("*.vtt"), key=os.path.getmtime, reverse=True)
                if vtt_files:
                    vtt_file = vtt_files[0]
                    break

            if vtt_file:
                if vtt_file != dated_vtt_path:
                    import shutil
                    shutil.copyfile(vtt_file, dated_vtt_path)
                return _process_and_save_transcript(dated_vtt_path, md_file_path, safe_name, today_str, dest_path)

        return {
            "status": "error",
            "message": f"Não foi possível obter a transcrição da reunião para '{safe_name}'. Verifique se a transcrição gravada foi processada pelo Teams."
        }
    finally:
        try:
            page.remove_listener("response", on_response)
        except Exception:
            pass
        try:
            back_btn = page.locator('button[aria-label="Voltar"], [data-tid="back-button"], button[title="Voltar"]').first
            if back_btn.count() > 0:
                back_btn.click()
        except Exception:
            pass


def main():
    parser = argparse.ArgumentParser(description="Skill /teams - Automação Microsoft Teams Web via CDP")
    parser.add_argument("--port", type=int, default=DEFAULT_CDP_PORT, help="Porta CDP (padrão: 9223)")
    parser.add_argument("--launch", action="store_true", help="Inicia janela dedicada do Chrome no Teams Web (porta 9223)")
    parser.add_argument("--status", action="store_true", help="Verifica se o Teams Web está conectado e pronto")
    parser.add_argument("--listar", action="store_true", help="Lista conversas recentes e canais visíveis")
    parser.add_argument("--nao-lidas", action="store_true", help="Filtra apenas conversas com mensagens não lidas")
    parser.add_argument("--limite", type=int, default=15, help="Quantidade máxima de itens a listar ou ler")
    parser.add_argument("--ler", type=str, metavar="NOME_OU_APELIDO", help="Lê mensagens da conversa/grupo/canal")
    parser.add_argument("--baixar-transcricao", type=str, metavar="NOME_OU_APELIDO", help="Baixa a transcrição (.vtt e .md) da reunião gravada no chat")
    parser.add_argument("--pasta-destino", type=str, default=".temp", help="Pasta para salvar a transcrição baixada")
    parser.add_argument("--rascunho", type=str, metavar="NOME_OU_APELIDO", help="Prepara rascunho em uma conversa")
    parser.add_argument("--enviar", type=str, metavar="NOME_OU_APELIDO", help="Envia mensagem diretamente (requer --confirmar)")
    parser.add_argument("--mensagem", type=str, help="Texto da mensagem ou rascunho")
    parser.add_argument("--confirmar", action="store_true", help="Confirmação explícita para envio automático")
    parser.add_argument("--formato", choices=["texto", "json"], default="texto", help="Formato de saída da listagem/leitura")
    
    # Gerenciamento de apelidos (aliases)
    parser.add_argument("--alias-list", action="store_true", help="Lista todos os apelidos configurados")
    parser.add_argument("--alias-add", nargs=2, metavar=("APELIDO", "NOME_COMPLETO"), help="Cadastra ou atualiza um apelido")
    parser.add_argument("--alias-remove", type=str, metavar="APELIDO", help="Remove um apelido")

    # Contatos autorizados para envio direto sem confirmação manual
    parser.add_argument("--auto-send-list", action="store_true", help="Lista contatos autorizados para envio direto")
    parser.add_argument("--auto-send-add", type=str, metavar="CONTATO", help="Autoriza envio direto para um contato")
    parser.add_argument("--auto-send-remove", type=str, metavar="CONTATO", help="Remove autorização de envio direto")

    args = parser.parse_args()

    # Comandos de Auto-Send Whitelist
    if args.auto_send_list:
        contacts = load_auto_send_contacts()
        print(json.dumps(contacts, ensure_ascii=False, indent=2))
        return

    if args.auto_send_add:
        name = args.auto_send_add.lower().strip()
        contacts = load_auto_send_contacts()
        if name not in contacts:
            contacts.append(name)
            save_auto_send_contacts(contacts)
        print(f"Envio direto autorizado para: '{name}'")
        return

    if args.auto_send_remove:
        name = args.auto_send_remove.lower().strip()
        contacts = load_auto_send_contacts()
        if name in contacts:
            contacts.remove(name)
            save_auto_send_contacts(contacts)
            print(f"Autorização de envio direto removida para: '{name}'")
        else:
            print(f"Contato '{name}' não estava na lista de envio direto.")
        return

    # 1. Comandos de Aliases (não dependem de CDP ativo)
    if args.alias_list:
        aliases = load_aliases()
        print(json.dumps(aliases, ensure_ascii=False, indent=2))
        return

    if args.alias_add:
        alias, full_name = args.alias_add
        aliases = load_aliases()
        aliases[alias.lower().strip()] = full_name.strip()
        save_aliases(aliases)
        print(f"Apelido cadastrado: '{alias}' -> '{full_name}'")
        return

    if args.alias_remove:
        alias = args.alias_remove.lower().strip()
        aliases = load_aliases()
        if alias in aliases:
            del aliases[alias]
            save_aliases(aliases)
            print(f"Apelido '{alias}' removido com sucesso.")
        else:
            print(f"Apelido '{alias}' não encontrado.")
        return

    # 2. Comando --launch
    if args.launch:
        res = launch_chrome_teams(args.port)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return

    # 3. Comandos que dependem de conexão Playwright CDP
    from playwright.sync_api import sync_playwright

    if not is_cdp_alive(args.port):
        print(json.dumps({
            "status": "error",
            "message": f"Nenhuma instância do Teams Web conectada na porta {args.port}. Execute com '--launch' primeiro."
        }, ensure_ascii=False, indent=2))
        sys.exit(1)

    with sync_playwright() as p:
        try:
            browser, page = get_teams_page(p, args.port)
        except Exception as e:
            print(json.dumps({"status": "error", "message": str(e)}, ensure_ascii=False, indent=2))
            sys.exit(1)

        # --status
        if args.status:
            state = check_teams_state(page)
            print(json.dumps(state, ensure_ascii=False, indent=2))
            return

        # Garante que o Teams Web esteja pronto antes de interagir com o chat
        if args.rascunho or args.enviar or args.listar or args.ler or args.baixar_transcricao:
            ready, rstate = wait_for_teams_ready(page, timeout_sec=30)
            if not ready:
                if rstate.get("state") == "LOGIN_REQUIRED":
                    print(json.dumps({
                        "status": "login_required",
                        "message": "Teams Web requer autenticação manual na janela do navegador."
                    }, ensure_ascii=False, indent=2))
                    sys.exit(1)
                else:
                    print(json.dumps({
                        "status": "not_ready",
                        "message": f"Teams Web ainda está inicializando ({rstate.get('state')}). Aguarde alguns segundos e repita a operação."
                    }, ensure_ascii=False, indent=2))
                    sys.exit(1)

        # --listar
        if args.listar:
            chats = list_chats(page, limit=args.limite, unread_only=args.nao_lidas)
            if args.formato == "json":
                print(json.dumps(chats, ensure_ascii=False, indent=2))
            else:
                print(f"\n--- Conversas no Teams Web (Total: {len(chats)}) ---")
                for c in chats:
                    unread_flag = f" [NÃO LIDA: {c.get('unread')}]" if c.get("unread") else ""
                    time_flag = f" ({c.get('time')})" if c.get("time") else ""
                    print(f"• {c.get('name')}{unread_flag}{time_flag}")
                    if c.get("preview"):
                        print(f"  └─ {c.get('preview')}")
            return

        # --ler
        if args.ler:
            open_res = open_chat(page, args.ler)
            if not open_res.get("opened"):
                print(json.dumps(open_res, ensure_ascii=False, indent=2))
                return

            messages_data = read_open_chat_messages(page, limit=args.limite)
            if args.formato == "json":
                print(json.dumps(messages_data, ensure_ascii=False, indent=2))
            else:
                print(f"\n--- Mensagens de: {messages_data.get('chat')} (Últimas {messages_data.get('count')}) ---")
                for m in messages_data.get("messages", []):
                    prefix = ">> [VOCÊ]" if m.get("direction") == "OUT" else f"<< [{m.get('author')}]"
                    time_str = f" [{m.get('time')}]" if m.get("time") else ""
                    print(f"{prefix}{time_str}: {m.get('text')}")
            return

        # --baixar-transcricao
        if args.baixar_transcricao:
            res_transcript = download_meeting_transcript(page, args.baixar_transcricao, out_dir=args.pasta_destino)
            print(json.dumps(res_transcript, ensure_ascii=False, indent=2))
            return

        # --rascunho (Draft-only)
        if args.rascunho:
            if not args.mensagem:
                print(json.dumps({"status": "error", "message": "O parâmetro '--mensagem' é obrigatório para preparar um rascunho."}, ensure_ascii=False, indent=2))
                return

            open_res = open_chat(page, args.rascunho)
            if not open_res.get("opened"):
                print(json.dumps(open_res, ensure_ascii=False, indent=2))
                return

            draft_res = write_draft_in_open_chat(page, args.mensagem, auto_send=False)
            print(json.dumps(draft_res, ensure_ascii=False, indent=2))
            return

        # --enviar (Envio direto)
        if args.enviar:
            if not args.mensagem:
                print(json.dumps({"status": "error", "message": "O parâmetro '--mensagem' é obrigatório para enviar."}, ensure_ascii=False, indent=2))
                return

            # Permite envio direto se o contato estiver expressamente autorizado pelo usuário
            auto_allowed = is_auto_send_allowed(args.enviar)
            if not args.confirmar and not auto_allowed:
                print(json.dumps({
                    "status": "confirmation_required",
                    "message": "Por segurança (política Draft-Only), o envio automático exige a flag '--confirmar' ou que o contato esteja na lista autorizada (--auto-send-list)."
                }, ensure_ascii=False, indent=2))
                return

            open_res = open_chat(page, args.enviar)
            if not open_res.get("opened"):
                print(json.dumps(open_res, ensure_ascii=False, indent=2))
                return

            send_res = write_draft_in_open_chat(page, args.mensagem, auto_send=True)
            print(json.dumps(send_res, ensure_ascii=False, indent=2))
            return

        # Se nenhum comando de ação for informado
        parser.print_help()


if __name__ == "__main__":
    main()

