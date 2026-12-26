#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Skill /whatsapp - Conector Local WhatsApp Web via Chrome DevTools Protocol (CDP).
Opera estritamente em tempo de execução (memória) e apenas escreve rascunhos (sem envio automático).
"""

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

# Garante UTF-8 estrito no terminal Windows
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[3]
CONTACTS_FILE = SCRIPT_DIR / "contacts.json"
STATE_FILE = REPO_ROOT / ".temp" / "whatsapp-state.json"
DEFAULT_PROFILE_DIR = REPO_ROOT / ".private" / "chrome-whatsapp-profile"
DEFAULT_CDP_PORT = 9222
WHATSAPP_URL = "https://web.whatsapp.com"
AUDIO_OUTPUT_DIR = REPO_ROOT / ".temp" / "whatsapp-audios"


def load_state() -> Dict[str, Any]:
    if not STATE_FILE.exists():
        return {}
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(state: Dict[str, Any]) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def check_novidades(chats: List[Dict[str, Any]], targets: List[str]) -> Dict[str, Any]:
    """
    Compara as conversas atuais com o estado salvo e identifica se há novidades
    reais para os contatos monitorados. Atualiza o estado automaticamente.
    Retorna apenas os chats que tiveram alteração relevante.
    """
    last_state = load_state()
    normalized_targets = [t.strip().lower() for t in targets]
    novidades = []

    for c in chats:
        c_name = (c.get("name") or "").strip()
        c_name_lower = c_name.lower()

        # Verifica se o chat é um dos contatos monitorados
        is_target = any(t in c_name_lower or c_name_lower in t for t in normalized_targets)
        if not is_target:
            continue

        prev = c.get("preview") or ""
        tm = c.get("time") or ""
        unread = c.get("unread") or 0

        # Chave de assinatura da conversa
        sig = f"{tm}|{unread}|{prev}"
        saved_sig = last_state.get(c_name)

        if saved_sig != sig:
            novidades.append({
                "name": c_name,
                "time": tm,
                "unread": unread,
                "preview": prev,
                "previous_signature": saved_sig,
                "current_signature": sig
            })
            last_state[c_name] = sig

    save_state(last_state)
    return {
        "has_changes": len(novidades) > 0,
        "count": len(novidades),
        "novidades": novidades
    }


def load_contacts() -> Dict[str, str]:
    if not CONTACTS_FILE.exists():
        return {}
    try:
        with open(CONTACTS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_contacts(contacts: Dict[str, str]) -> None:
    with open(CONTACTS_FILE, "w", encoding="utf-8") as f:
        json.dump(contacts, f, ensure_ascii=False, indent=2)


def resolve_contact(alias_or_name: str) -> str:
    contacts = load_contacts()
    key = alias_or_name.strip().lower()
    return contacts.get(key, alias_or_name.strip())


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


def launch_chrome_cdp(port: int) -> Dict[str, Any]:
    if is_cdp_alive(port):
        return {
            "status": "already_running",
            "port": port,
            "message": f"Chrome CDP já está ativo na porta {port}.",
        }

    chrome_exe = find_chrome_executable()
    if not chrome_exe:
        return {
            "status": "error",
            "message": "Executável do Google Chrome não encontrado nos caminhos padrão do Windows.",
        }

    DEFAULT_PROFILE_DIR.mkdir(parents=True, exist_ok=True)

    args = [
        chrome_exe,
        f"--remote-debugging-port={port}",
        f"--user-data-dir={str(DEFAULT_PROFILE_DIR)}",
        "--no-first-run",
        "--no-default-browser-check",
        f"--app={WHATSAPP_URL}",
    ]

    if sys.platform == "win32":
        # Usa Invoke-WmiMethod Win32_Process.Create para desacoplar 100% do Job Object do terminal
        cmd_str = f'"{chrome_exe}" --remote-debugging-port={port} --user-data-dir="{DEFAULT_PROFILE_DIR}" --no-first-run --no-default-browser-check --app={WHATSAPP_URL}'
        ps_cmd = [
            "powershell",
            "-NoProfile",
            "-Command",
            f"Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{{CommandLine='{cmd_str}'}} | Out-Null",
        ]
        subprocess.run(ps_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        subprocess.Popen(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
        )

    for _ in range(15):
        if is_cdp_alive(port):
            return {
                "status": "launched",
                "port": port,
                "profile_dir": str(DEFAULT_PROFILE_DIR),
                "message": f"Janela do Google Chrome (WhatsApp Web) iniciada na porta CDP {port}.",
            }
        time.sleep(0.5)

    return {
        "status": "timeout",
        "port": port,
        "message": "O Chrome foi iniciado, mas a porta CDP não respondeu dentro do tempo esperado.",
    }


def get_whatsapp_page(playwright_instance: Any, port: int) -> Any:
    browser = playwright_instance.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
    for context in browser.contexts:
        for page in context.pages:
            if "web.whatsapp.com" in (page.url or ""):
                return browser, page

    # Se não houver aba do WhatsApp aberta ainda no contexto, usa a primeira ou cria uma
    if browser.contexts:
        ctx = browser.contexts[0]
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(WHATSAPP_URL)
        return browser, page

    raise RuntimeError("Nenhum contexto de navegador disponível na conexão CDP.")


def check_whatsapp_state(page: Any) -> Dict[str, Any]:
    """Verifica se o WhatsApp Web está logado, aguardando QR Code ou carregando."""
    js_check = """
    () => {
        const paneSide = document.querySelector('#pane-side') || document.querySelector('[aria-label="Lista de conversas"]') || document.querySelector('[aria-label="Chat list"]');
        if (paneSide) {
            return { state: 'LOGGED_IN', detail: 'Lista de conversas carregada e pronta.' };
        }
        const qrCanvas = document.querySelector('canvas[aria-label*="Scan"], canvas[aria-label*="QR"], [data-ref]');
        if (qrCanvas) {
            return { state: 'QR_CODE_REQUIRED', detail: 'Aguardando leitura do QR Code na janela do Chrome.' };
        }
        return { state: 'LOADING', detail: 'WhatsApp Web está carregando ou sincronizando mensagens...' };
    }
    """
    try:
        res = page.evaluate(js_check)
        res["url"] = page.url
        res["title"] = page.title()
        return res
    except Exception as e:
        return {"state": "ERROR", "detail": str(e)}


def extract_chat_list(page: Any, limit: int = 15, unread_only: bool = False) -> List[Dict[str, Any]]:
    """Extrai a lista de conversas visíveis no painel lateral do WhatsApp Web."""
    js_extract_chats = """
    ({ limit, unreadOnly }) => {
        const pane = document.querySelector('#pane-side') || document;
        const rows = Array.from(pane.querySelectorAll('[role="listitem"], [role="row"]'));
        const results = [];

        for (const row of rows) {
            const titleEl = row.querySelector('span[title][dir="auto"], span[title]');
            if (!titleEl) continue;
            const name = titleEl.getAttribute('title') || titleEl.innerText || '';
            if (!name.trim()) continue;

            // Extrai textos internos da linha para horário, prévia e badge de não lida
            const fullText = (row.innerText || '').split('\\n').map(s => s.trim()).filter(Boolean);
            let time = fullText.length > 1 ? fullText[1] : '';
            let preview = fullText.length > 2 ? fullText.slice(2).join(' | ') : (fullText[1] || '');

            // Verifica badge de mensagens não lidas
            const unreadBadge = row.querySelector('[aria-label*="não lida"], [aria-label*="unread"]');
            let unreadCount = 0;
            if (unreadBadge) {
                const label = unreadBadge.getAttribute('aria-label') || unreadBadge.innerText || '1';
                const match = label.match(/\\d+/);
                unreadCount = match ? parseInt(match[0], 10) : 1;
            }

            if (unreadOnly && unreadCount === 0) continue;

            results.push({
                name: name.trim(),
                time: time,
                unread: unreadCount,
                preview: preview.substring(0, 140),
                yOffset: row.getBoundingClientRect().top
            });
        }

        // Ordena pela posição vertical real na lista do WhatsApp Web
        results.sort((a, b) => a.yOffset - b.yOffset);
        return results.slice(0, limit).map(({ yOffset, ...rest }) => rest);
    }
    """
    return page.evaluate(js_extract_chats, {"limit": limit, "unreadOnly": unread_only})


def open_chat(page: Any, target_name: str) -> Dict[str, Any]:
    """Localiza e abre uma conversa pelo nome (na barra lateral ou via caixa de busca)."""
    resolved_name = resolve_contact(target_name)

    # 1. Tenta clicar diretamente se o chat já estiver visível na lista lateral
    js_click_visible = """
    (target) => {
        const lower = target.toLowerCase().trim();
        const pane = document.querySelector('#pane-side') || document;
        const titles = Array.from(pane.querySelectorAll('span[title]'));
        
        // Busca match exato primeiro, depois substring em ambas as direções
        let match = titles.find(el => (el.getAttribute('title') || '').toLowerCase().trim() === lower);
        if (!match) {
            match = titles.find(el => (el.getAttribute('title') || '').toLowerCase().includes(lower));
        }
        if (!match) {
            match = titles.find(el => {
                const t = (el.getAttribute('title') || '').toLowerCase().trim();
                return t.length > 2 && lower.includes(t);
            });
        }
        if (!match) {
            // Busca pelo innerText da linha (ex: "Miro (Você)")
            const rows = Array.from(pane.querySelectorAll('[role="listitem"], [role="row"]'));
            for (const row of rows) {
                const rText = (row.innerText || '').toLowerCase();
                if (rText.includes(lower) || lower.split(' ').every(w => w.length > 1 && rText.includes(w))) {
                    const t = row.querySelector('span[title]');
                    if (t) { match = t; break; }
                }
            }
        }

        if (match) {
            const matchedTitle = match.getAttribute('title') || target;
            const clickable = match.closest('[role="listitem"], [role="row"]') || match;
            clickable.click();
            return { found: true, matchedTitle, method: 'sidebar_direct' };
        }
        return { found: false };
    }
    """
    res = page.evaluate(js_click_visible, resolved_name)
    if res.get("found"):
        time.sleep(0.5)
        matched_title = res.get("matchedTitle", resolved_name)
        try:
            locator = page.locator('#pane-side span[title]').filter(has_text=matched_title).first
            if locator.count() > 0:
                locator.click(timeout=2000)
                time.sleep(0.6)
        except Exception:
            pass
        return {"opened": True, "chat": matched_title, "method": "sidebar"}

    # 2. Se não estiver visível na barra lateral, usa a caixa de pesquisa do WhatsApp Web
    search_selectors = [
        '#side div[contenteditable="true"]',
        '#side [role="textbox"]',
        'div[contenteditable="true"][data-tab="3"]',
        '[aria-label*="Pesquisar" i][contenteditable="true"]',
        '[aria-label*="Search" i][contenteditable="true"]',
        'div[contenteditable="true"]',
    ]

    search_box = None
    for sel in search_selectors:
        loc = page.locator(sel).first
        if loc.count() > 0:
            search_box = loc
            break

    if not search_box:
        return {"opened": False, "error": "Caixa de busca do WhatsApp Web não localizada."}

    search_box.click()
    page.keyboard.press("Control+A")
    page.keyboard.press("Backspace")
    search_box.fill(resolved_name)
    time.sleep(1.0)

    # Clica no primeiro resultado de conversa na lista filtrada
    js_find_search_result = """
    (target) => {
        const lower = target.toLowerCase();
        const pane = document.querySelector('#pane-side') || document;
        const titles = Array.from(pane.querySelectorAll('span[title]'));
        let match = titles.find(el => (el.getAttribute('title') || '').toLowerCase() === lower);
        if (!match) {
            match = titles.find(el => (el.getAttribute('title') || '').toLowerCase().includes(lower));
        }
        return match ? match.getAttribute('title') : null;
    }
    """
    matched_title = page.evaluate(js_find_search_result, resolved_name)
    if matched_title:
        loc = page.locator('#pane-side span[title]').filter(has_text=matched_title).first
        if loc.count() > 0:
            loc.click(timeout=3000)
            time.sleep(0.8)
            return {"opened": True, "chat": matched_title, "method": "search"}

    return {"opened": False, "error": f"Conversa '{resolved_name}' não encontrada."}


def extract_blob_as_base64(page: Any, blob_url: str) -> Optional[Dict[str, str]]:
    """Extrai os dados de uma URL blob: executando fetch no contexto da página."""
    js_extract = """
    async (url) => {
        try {
            const res = await fetch(url);
            const blob = await res.blob();
            return new Promise((resolve) => {
                const reader = new FileReader();
                reader.onloadend = () => {
                    const dataUrl = reader.result || '';
                    const commaIdx = dataUrl.indexOf(',');
                    resolve({
                        ok: true,
                        mime: blob.type || 'audio/ogg',
                        b64: commaIdx >= 0 ? dataUrl.substring(commaIdx + 1) : dataUrl
                    });
                };
                reader.onerror = () => resolve({ ok: false, error: 'Erro no FileReader' });
                reader.readAsDataURL(blob);
            });
        } catch (e) {
            return { ok: false, error: String(e) };
        }
    }
    """
    try:
        res = page.evaluate(js_extract, blob_url)
        if res and res.get("ok") and res.get("b64"):
            return res
    except Exception:
        pass
    return None


def read_open_chat_messages(page: Any, limit: int = 20, download_audios: bool = False) -> Dict[str, Any]:
    """Lê as mensagens da conversa atualmente aberta no painel #main."""
    # Aguarda brevemente o carregamento das mensagens no painel #main
    try:
        page.wait_for_selector('#main [role="row"], #main [data-pre-plain-text], #main .message-in, #main .message-out', timeout=2500)
    except Exception:
        pass

    js_read_messages = """
    (limit) => {
        const main = document.querySelector('#main');
        if (!main) {
            return { error: 'Nenhuma conversa aberta no painel principal (#main).' };
        }

        const headerTitleEl = main.querySelector('header span[title], header [dir="auto"]');
        const activeChat = headerTitleEl ? (headerTitleEl.getAttribute('title') || headerTitleEl.innerText) : 'Conversa Ativa';

        // Estratégia 1: containers clássicos ou [data-id]
        let msgNodes = Array.from(main.querySelectorAll('div.message-in, div.message-out, [data-id*="true_"], [data-id*="false_"]'));
        
        // Estratégia 2 (Fallback moderno do WhatsApp Web): linhas [role="row"] ou ancestrais de [data-pre-plain-text]
        if (msgNodes.length === 0) {
            const rows = Array.from(main.querySelectorAll('[role="row"]'));
            if (rows.length > 0) {
                msgNodes = rows;
            } else {
                const copyables = Array.from(main.querySelectorAll('[data-pre-plain-text]'));
                msgNodes = copyables.map(el => el.parentElement || el);
            }
        }

        // Evita nós duplicados aninhados
        const uniqueRows = [];
        const seen = new Set();
        for (const node of msgNodes) {
            const container = node.closest('.message-in, .message-out, [role="row"]') || node;
            if (!seen.has(container)) {
                seen.add(container);
                uniqueRows.push(container);
            }
        }

        const sliced = uniqueRows.slice(-limit);
        const messages = [];

        for (let i = 0; i < sliced.length; i++) {
            const row = sliced[i];
            const dataId = row.getAttribute('data-id') || (row.querySelector('[data-id]')?.getAttribute('data-id') || '');
            const hasMsgOut = row.classList.contains('message-out') || !!row.querySelector('.message-out');
            const hasMsgIn = row.classList.contains('message-in') || !!row.querySelector('.message-in');
            const isOut = hasMsgOut || dataId.includes('true_') || (!hasMsgIn && !dataId.includes('false_') && !!row.querySelector('[data-icon="msg-dblcheck"], [data-icon="msg-check"], [data-icon="msg-time"], [aria-label*="Entregue"], [aria-label*="Lida"], [aria-label*="Enviada"]'));

            const copyable = row.querySelector('[data-pre-plain-text]');
            const prePlainText = copyable ? (copyable.getAttribute('data-pre-plain-text') || '').trim() : '';

            // Detecta se é mensagem de áudio
            const audioEl = row.querySelector('audio');
            const hasAudioIcon = !!row.querySelector('[data-icon*="audio"], [data-icon*="ptt"], button[aria-label*="Reproduzir" i], button[aria-label*="Play" i]');
            const isAudio = !!audioEl || hasAudioIcon;

            let audioDuration = '';
            if (isAudio) {
                const durMatch = (row.innerText || '').match(/\\b(\\d{1,2}:\\d{2})\\b/);
                if (durMatch) {
                    audioDuration = durMatch[1];
                }
            }

            // Extrai o texto principal da mensagem
            const textEl = row.querySelector('.selectable-text.copyable-text span, .selectable-text span, .selectable-text, [data-pre-plain-text]');
            let text = textEl ? textEl.innerText.trim() : '';

            if (!text) {
                const rawText = (row.innerText || '').split('\\n').map(s => s.trim()).filter(Boolean);
                text = rawText.join(' ');
            }

            if (!text && !prePlainText && !isAudio) continue;

            if (isAudio && (!text || text === audioDuration)) {
                text = `[Mensagem de Áudio${audioDuration ? ' - ' + audioDuration : ''}]`;
            }

            // Extrai horário se não veio no prePlainText
            const timeEl = row.querySelector('span[dir="auto"][class*="x1rg5ohu"], div[class*="_amk6"] span');
            const timeFallback = timeEl ? timeEl.innerText.trim() : '';

            messages.push({
                direction: isOut ? 'OUT' : 'IN',
                meta: prePlainText || timeFallback,
                text: text,
                is_audio: isAudio,
                audio_duration: audioDuration || null,
                blob_url: (audioEl && audioEl.src && audioEl.src.startsWith('blob:')) ? audioEl.src : null,
                row_index: i
            });
        }

        return {
            chat: activeChat,
            count: messages.length,
            messages: messages
        };
    }
    """
    res = page.evaluate(js_read_messages, limit)
    if "error" in res or not download_audios:
        return res

    import base64
    AUDIO_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    ts = int(time.time())

    # Instala hook global no HTMLAudioElement para captura silenciosa de URLs blob
    page.evaluate("""() => {
        window._lastAudioSrc = null;
        if (!window._audioHooked) {
            window._audioHooked = true;
            const origPlay = HTMLAudioElement.prototype.play;
            HTMLAudioElement.prototype.play = function() {
                const s = this.src || this.currentSrc;
                if (s && s.startsWith('blob:')) {
                    window._lastAudioSrc = s;
                }
                if (window._muteAudio) {
                    this.muted = true;
                    this.pause();
                }
                return origPlay.apply(this, arguments);
            };
        }
    }""")

    for idx, msg in enumerate(res.get("messages", [])):
        if not msg.get("is_audio"):
            continue

        blob_url = msg.get("blob_url")
        # Se não tiver blob_url carregado ainda, aciona o play em modo silencioso para capturar a URL blob:
        if not blob_url:
            row_idx = msg.get("row_index", idx)
            page.evaluate("() => { window._muteAudio = true; window._lastAudioSrc = null; }")
            
            js_click_play = """
            ({ rowIdx, limit }) => {
                const rows = Array.from(document.querySelectorAll('#main [role="row"]')).slice(-limit);
                const targetRow = rows[rowIdx];
                if (!targetRow) return false;
                const btn = targetRow.querySelector('button[aria-label*="Reproduzir" i], button[aria-label*="Play" i]');
                if (btn) {
                    btn.click();
                    return true;
                }
                return false;
            }
            """
            clicked = page.evaluate(js_click_play, {"rowIdx": row_idx, "limit": limit})
            if clicked:
                time.sleep(0.4)
                page.evaluate("""() => {
                    window._muteAudio = false;
                    const pauseBtn = document.querySelector('#main button[aria-label*="Pausar" i]');
                    if (pauseBtn) pauseBtn.click();
                }""")
                blob_url = page.evaluate("() => window._lastAudioSrc")

        if blob_url:
            data = extract_blob_as_base64(page, blob_url)
            if data and data.get("b64"):
                mime = data.get("mime", "audio/ogg")
                ext = ".ogg" if "ogg" in mime or "opus" in mime else (".mp3" if "mpeg" in mime or "mp3" in mime else ".ogg")
                audio_file = AUDIO_OUTPUT_DIR / f"audio_{ts}_{idx}{ext}"
                with open(audio_file, "wb") as f:
                    f.write(base64.b64decode(data["b64"]))
                msg["audio_file"] = str(audio_file)
                msg["audio_mime"] = mime

    return res


IMAGE_ALLOWED_CHATS = ("márcio single", "marcio single")
IMAGE_OUTPUT_DIR = REPO_ROOT / ".temp" / "whatsapp-imagens"


def save_open_chat_images(page: Any, limit: int = 3) -> Dict[str, Any]:
    """
    Captura as últimas imagens (blob:) na conversa aberta em resolução original e salva em .temp/whatsapp-imagens/.
    Restrito às conversas autorizadas em IMAGE_ALLOWED_CHATS (autorização expressa do usuário).
    """
    import base64

    header_el = page.locator('#main header span[title], #main header [dir="auto"]').first
    chat_title = header_el.inner_text() if header_el.count() > 0 else ""
    if chat_title.strip().lower() not in IMAGE_ALLOWED_CHATS:
        return {"status": "denied", "chat": chat_title, "message": "Salvar imagens não autorizado para esta conversa."}

    # Extrai imagens blob: de alta resolução diretamente via Canvas no navegador
    js_extract_blobs = """
    (limit) => {
        const imgs = Array.from(document.querySelectorAll('#main [role="row"] img[src^="blob:"], #main img[src^="blob:"]'))
            .filter(img => img.naturalWidth > 100 && img.naturalHeight > 60);
        const sliced = imgs.slice(-limit);
        return sliced.map((img, i) => {
            try {
                const canvas = document.createElement('canvas');
                canvas.width = img.naturalWidth;
                canvas.height = img.naturalHeight;
                const ctx = canvas.getContext('2d');
                ctx.drawImage(img, 0, 0);
                const dataUrl = canvas.toDataURL('image/png');
                return { ok: true, width: img.naturalWidth, height: img.naturalHeight, b64: dataUrl.split(',')[1] };
            } catch (e) {
                return { ok: false, error: String(e) };
            }
        });
    }
    """
    extracted = page.evaluate(js_extract_blobs, limit)
    IMAGE_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    saved: List[str] = []
    ts = int(time.time())

    for idx, item in enumerate(extracted):
        if item.get("ok") and item.get("b64"):
            path = IMAGE_OUTPUT_DIR / f"marcio_{ts}_{idx}.png"
            with open(path, "wb") as f:
                f.write(base64.b64decode(item["b64"]))
            saved.append(str(path))
        else:
            saved.append(f"erro:{item.get('error')}")

    return {"status": "ok", "chat": chat_title, "found": len(extracted), "saved": saved}


def write_draft_in_open_chat(page: Any, message: str, auto_send: bool = False) -> Dict[str, Any]:
    """
    Escreve um RASCUNHO na caixa de mensagem da conversa aberta.
    REGRA CRÍTICA: Por padrão NUNCA envia a mensagem. O disparo (Enter) só ocorre
    quando `auto_send=True` (via flag explícita `--enviar-excecao` autorizada pelo usuário).
    """
    composer_selectors = [
        '#main footer div[contenteditable="true"][role="textbox"]',
        '#main footer div[contenteditable="true"]',
        'div[contenteditable="true"][data-tab="10"]',
    ]

    composer = None
    for sel in composer_selectors:
        loc = page.locator(sel).first
        if loc.count() > 0:
            composer = loc
            break

    if not composer:
        return {"status": "error", "message": "Caixa de digitação da conversa não encontrada em #main footer."}

    composer.click()
    # Limpa eventual rascunho anterior na mesma caixa para não concatenar indevidamente
    page.keyboard.press("Control+A")
    page.keyboard.press("Backspace")

    # Normaliza quebras de linha escapadas (\n) passadas via CLI
    normalized_msg = message.replace("\\n", "\n")
    lines = normalized_msg.split("\n")

    for idx, line in enumerate(lines):
        if line:
            page.keyboard.insert_text(line)
        if idx < len(lines) - 1:
            # Shift+Enter cria nova linha sem disparar a mensagem
            page.keyboard.press("Shift+Enter")

    header_el = page.locator('#main header span[title], #main header [dir="auto"]').first
    chat_title = header_el.inner_text() if header_el.count() > 0 else "Conversa Ativa"

    if auto_send:
        time.sleep(0.3)
        page.keyboard.press("Enter")
        time.sleep(0.8)
        return {
            "status": "sent_exception",
            "chat": chat_title,
            "sent_message": normalized_msg,
            "notice": "MENSAGEM ENVIADA AUTOMATICAMENTE (exceção autorizada pelo usuário via --enviar-excecao).",
        }

    return {
        "status": "draft_ready",
        "chat": chat_title,
        "draft": normalized_msg,
        "notice": "RASCUNHO preenchido com sucesso na caixa de texto. Revise na janela do WhatsApp Web e pressione Enter manualmente para enviar.",
    }


def generate_tts_audio(text: str, voice: str = "pt-BR-ThalitaMultilingualNeural", output_path: Optional[Path] = None) -> Path:
    """Gera arquivo de áudio sintético usando edge-tts."""
    import asyncio
    import edge_tts
    import concurrent.futures

    AUDIO_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    if not output_path:
        ts = int(time.time())
        output_path = AUDIO_OUTPUT_DIR / f"tts_resposta_{ts}.mp3"

    async def _communicate() -> None:
        communicate = edge_tts.Communicate(text, voice)
        await communicate.save(str(output_path))

    def _worker() -> None:
        asyncio.run(_communicate())

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        executor.submit(_worker).result()

    return output_path


def attach_audio_draft_in_open_chat(page: Any, audio_path: Path, caption: Optional[str] = None, auto_send: bool = False) -> Dict[str, Any]:
    """
    Anexa o áudio via menu de anexo -> opção 'Áudio' do WhatsApp Web.
    Garante o formato nativo com ícone laranja de fone de ouvido, play direto e barra de progresso.
    """
    audio_path = Path(audio_path).resolve()
    if not audio_path.exists():
        return {"status": "error", "message": f"Arquivo de áudio não encontrado: {audio_path}"}

    header_el = page.locator('#main header span[title], #main header [dir="auto"]').first
    chat_title = header_el.inner_text() if header_el.count() > 0 else "Conversa Ativa"

    btn_anexar = page.locator('#main footer button[aria-label="Anexar"]').first
    if btn_anexar.count() == 0:
        return {"status": "error", "message": "Botão de anexo não encontrado no footer do WhatsApp Web."}

    attached = False
    try:
        with page.expect_file_chooser(timeout=5000) as fc_info:
            btn_anexar.click(force=True)
            time.sleep(0.4)
            btn_audio = page.locator('button[role="menuitem"]').filter(has_text="Áudio").first
            if btn_audio.count() == 0:
                btn_audio = page.locator('[role="menuitem"]:has-text("Áudio"), span:has-text("Áudio")').first
            btn_audio.click()

        file_chooser = fc_info.value
        file_chooser.set_files(str(audio_path))
        attached = True
    except Exception:
        attached = False

    # Fallback: seletor de arquivos no DOM
    if not attached:
        inputs = page.locator('input[type="file"]')
        if inputs.count() > 0:
            target_input = inputs.first
            target_input.set_input_files(str(audio_path))
            attached = True

    if not attached:
        return {"status": "error", "message": "Não foi possível acionar o seletor de áudio no WhatsApp Web."}

    time.sleep(1.5)

    if caption:
        caption_selectors = [
            'div[contenteditable="true"][data-tab="10"]',
            'div[contenteditable="true"][aria-label*="legenda" i]',
            'div[contenteditable="true"][aria-label*="caption" i]',
            'div[role="textbox"][contenteditable="true"]',
        ]
        for c_sel in caption_selectors:
            loc = page.locator(c_sel).last
            if loc.count() > 0:
                loc.click()
                page.keyboard.insert_text(caption)
                break

    if auto_send:
        send_btn = page.locator('div[aria-label*="Enviar"], span[data-icon="send"]').first
        if send_btn.count() > 0:
            send_btn.click()
            time.sleep(1.0)
            return {
                "status": "sent_audio_player",
                "chat": chat_title,
                "audio_file": str(audio_path),
                "caption": caption or "",
                "notice": "ÁUDIO ENVIADO! O arquivo foi enviado no formato de player de áudio (fone de ouvido laranja com play direto).",
            }

    return {
        "status": "draft_audio_player_ready",
        "chat": chat_title,
        "audio_file": str(audio_path),
        "caption": caption or "",
        "notice": "RASCUNHO DE ÁUDIO PRONTO! O áudio foi anexado pelo menu Áudio do WhatsApp Web (ícone laranja de fone de ouvido). A tela de confirmação está aberta, revise e clique em Enviar quando quiser.",
    }


def send_voice_note_ptt(page: Any, audio_path: Path, auto_send: bool = False) -> Dict[str, Any]:
    """
    Grava e envia o áudio como NOTA DE VOZ NATIVA (PTT com forma de onda e play direto) no WhatsApp Web.
    Usa injeção de microfone virtual no Web Audio API para reproduzir o arquivo diretamente no fluxo do WhatsApp.
    Se auto_send=False: pausa a gravação mantendo o rascunho com o player pronto para o usuário ouvir e enviar.
    Se auto_send=True: clica em Enviar na gravação.
    """
    import base64

    audio_path = Path(audio_path).resolve()
    if not audio_path.exists():
        return {"status": "error", "message": f"Arquivo de áudio não encontrado: {audio_path}"}

    header_el = page.locator('#main header span[title], #main header [dir="auto"]').first
    chat_title = header_el.inner_text() if header_el.count() > 0 else "Conversa Ativa"

    try:
        page.context.grant_permissions(["microphone"], origin="https://web.whatsapp.com")
    except Exception:
        pass

    with open(audio_path, "rb") as f:
        b64_audio = base64.b64encode(f.read()).decode("utf-8")
    data_url = f"data:audio/mp3;base64,{b64_audio}"

    js_setup_mic = """
    async (dataUrl) => {
        window._virtualAudioEnded = false;
        const audioCtx = new (window.AudioContext || window.webkitAudioContext)();
        const res = await fetch(dataUrl);
        const arrayBuffer = await res.arrayBuffer();
        const audioBuffer = await audioCtx.decodeAudioData(arrayBuffer);
        const dest = audioCtx.createMediaStreamDestination();

        navigator.mediaDevices.getUserMedia = async (constraints) => {
            const source = audioCtx.createBufferSource();
            source.buffer = audioBuffer;
            source.connect(dest);
            source.start(0);
            source.onended = () => {
                window._virtualAudioEnded = true;
            };
            return dest.stream;
        };

        return { duration: audioBuffer.duration };
    }
    """
    info = page.evaluate(js_setup_mic, data_url)
    duration = info.get("duration", 5.0)

    mic_btn = page.locator('#main footer button[aria-label="Mensagem de voz"]').first
    if mic_btn.count() == 0:
        return {"status": "error", "message": "Botão de mensagem de voz não encontrado no WhatsApp Web."}

    mic_btn.click()

    total_wait = min(duration + 1.2, 35.0)
    start_t = time.time()
    while time.time() - start_t < total_wait:
        time.sleep(0.3)
        if page.evaluate("() => window._virtualAudioEnded"):
            break

    time.sleep(0.4)

    if auto_send:
        send_btn = page.locator('#main footer button[aria-label*="Enviar" i], #main footer [data-icon="send"]').first
        if send_btn.count() > 0:
            send_btn.click()
            time.sleep(1.0)
            return {
                "status": "sent_ptt",
                "chat": chat_title,
                "audio_file": str(audio_path),
                "duration": round(duration, 1),
                "notice": "MENSAGEM DE VOZ ENVIADA! O áudio foi gravado e enviado como nota de voz nativa (PTT com play direto).",
            }

    pause_btn = page.locator('#main footer button[aria-label*="Pausar" i]').first
    if pause_btn.count() > 0:
        pause_btn.click()
        time.sleep(0.5)

    return {
        "status": "draft_ptt_ready",
        "chat": chat_title,
        "audio_file": str(audio_path),
        "duration": round(duration, 1),
        "notice": "RASCUNHO DE VOZ PRONTO! A nota de voz foi gravada e pausada no WhatsApp Web. O player com waveform já está no chat, basta clicar no botão verde de enviar quando quiser.",
    }


def print_formatted(data: Any, fmt: str) -> None:
    if fmt == "json":
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return

    if isinstance(data, list):
        if not data:
            print("Nenhuma conversa encontrada com os critérios informados.")
            return
        print(f"{'#':<3} | {'Conversa / Grupo':<32} | {'Horário':<10} | {'Não Lidas':<9} | {'Prévia'}")
        print("-" * 105)
        for i, item in enumerate(data, 1):
            name = (item.get("name") or "")[:32]
            tm = (item.get("time") or "")[:10]
            unread = str(item.get("unread") or 0)
            prev = (item.get("preview") or "").replace("\n", " ")[:45]
            print(f"{i:<3} | {name:<32} | {tm:<10} | {unread:<9} | {prev}")
        return

    if isinstance(data, dict) and "messages" in data:
        print(f"=== Conversa: {data.get('chat')} ({data.get('count')} mensagens) ===")
        print("-" * 90)
        for msg in data.get("messages", []):
            direction = "VOCÊ" if msg.get("direction") == "OUT" else "CHAT"
            meta = msg.get("meta") or ""
            text = msg.get("text") or ""
            audio_info = ""
            if msg.get("is_audio"):
                dur = f" ({msg.get('audio_duration')})" if msg.get("audio_duration") else ""
                audio_file = f" -> salvo em {msg.get('audio_file')}" if msg.get("audio_file") else ""
                audio_info = f"\n  [Áudio{dur}]{audio_file}"
            print(f"[{direction}] {meta}\n  {text}{audio_info}\n")
        return

    print(json.dumps(data, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Conector Local WhatsApp Web via Chrome DevTools Protocol (CDP) - Leitura em Memória e Rascunho Seguro."
    )
    parser.add_argument("--port", type=int, default=DEFAULT_CDP_PORT, help="Porta CDP do Google Chrome (padrão: 9222)")
    parser.add_argument("--launch", action="store_true", help="Inicia a janela dedicada do Google Chrome com WhatsApp Web e CDP ativo")
    parser.add_argument("--status", action="store_true", help="Verifica o status da conexão CDP e da sessão do WhatsApp Web")
    parser.add_argument("--listar", action="store_true", help="Lista as conversas recentes visíveis na barra lateral")
    parser.add_argument("--nao-lidas", action="store_true", help="Filtra apenas conversas com mensagens não lidas (usado com --listar)")
    parser.add_argument("--ler", type=str, metavar="CONTATO_OU_GRUPO", help="Abre a conversa indicada e lê as últimas mensagens em memória")
    parser.add_argument("--rascunho", type=str, metavar="CONTATO_OU_GRUPO", help="Abre a conversa indicada e escreve a mensagem apenas como RASCUNHO")
    parser.add_argument("--mensagem", type=str, help="Texto do rascunho a ser preenchido (usado com --rascunho ou --rascunho-audio)")
    parser.add_argument("--enviar-excecao", action="store_true", help="Dispara a mensagem (Enter) após preencher o rascunho (uso restrito a exceções expressamente autorizadas)")
    parser.add_argument("--salvar-imagens", action="store_true", help="Com --ler: salva as últimas imagens recebidas em .temp/whatsapp-imagens/ (somente conversas autorizadas)")
    parser.add_argument("--baixar-audios", action="store_true", help="Com --ler: detecta e baixa as mensagens de áudio para .temp/whatsapp-audios/ para análise/transcrição")
    parser.add_argument("--rascunho-audio", type=str, metavar="CONTATO_OU_GRUPO", help="Gera um áudio via TTS a partir de --mensagem ou usa --audio-file e anexa na conversa como RASCUNHO")
    parser.add_argument("--audio-file", type=str, help="Caminho de um arquivo de áudio existente (.mp3/.ogg) para anexar como rascunho (usado com --rascunho-audio)")
    parser.add_argument("--voz", type=str, default="pt-BR-ThalitaMultilingualNeural", help="Voz neural para o TTS (padrão: pt-BR-ThalitaMultilingualNeural; opções: pt-BR-FranciscaNeural, pt-BR-AntonioNeural)")
    parser.add_argument("--legenda", type=str, help="Legenda opcional para o anexo de áudio no WhatsApp Web")
    parser.add_argument("--gerar-audio-apenas", type=str, help="Gera o áudio TTS a partir do texto informado e salva em .temp/whatsapp-audios/, sem anexar no WhatsApp")
    parser.add_argument("--como-audio", action="store_true", help="Envia como faixa de áudio (fone de ouvido laranja) em vez do padrão de mensagem de voz (PTT com onda sonora)")
    parser.add_argument("--limite", type=int, default=20, help="Limite de conversas ou mensagens a retornar (padrão: 20)")
    parser.add_argument("--formato", choices=["tabela", "json"], default="tabela", help="Formato de saída no terminal (padrão: tabela)")
    parser.add_argument("--checar-novidades", type=str, metavar="CONTATO1,CONTATO2", help="Verifica se há novidades nos contatos monitorados comparando com .temp/whatsapp-state.json (retorna has_changes: true/false)")
    parser.add_argument("--listar-contatos", action="store_true", help="Lista apelidos de contatos/grupos salvos em contacts.json")
    parser.add_argument("--adicionar-contato", type=str, metavar="APELIDO=NOME_DO_CHAT", help="Adiciona um apelido em contacts.json")

    args = parser.parse_args()

    if args.gerar_audio_apenas:
        path = generate_tts_audio(args.gerar_audio_apenas, voice=args.voz)
        print(json.dumps({"status": "generated", "audio_file": str(path), "voice": args.voz}, ensure_ascii=False, indent=2))
        return

    if args.listar_contatos:
        print(json.dumps(load_contacts(), ensure_ascii=False, indent=2))
        return

    if args.adicionar_contato:
        if "=" not in args.adicionar_contato:
            print("Erro: Use o formato apelido=Nome Exato da Conversa", file=sys.stderr)
            sys.exit(1)
        k, v = args.adicionar_contato.split("=", 1)
        contacts = load_contacts()
        contacts[k.strip().lower()] = v.strip()
        save_contacts(contacts)
        print(f"Apelido '{k.strip().lower()}' -> '{v.strip()}' salvo com sucesso.")
        return

    if args.launch:
        res = launch_chrome_cdp(args.port)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        if not (args.status or args.listar or args.ler or args.rascunho or args.rascunho_audio):
            return

    if not is_cdp_alive(args.port):
        print(
            json.dumps(
                {
                    "status": "offline",
                    "port": args.port,
                    "message": f"Nenhuma instância do Chrome respondendo na porta CDP {args.port}. Execute com --launch para abrir a janela do WhatsApp Web.",
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        sys.exit(1)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser, page = get_whatsapp_page(p, args.port)
        try:
            state = check_whatsapp_state(page)
            if args.status:
                print(json.dumps(state, ensure_ascii=False, indent=2))
                return

            if state.get("state") != "LOGGED_IN":
                print(json.dumps(state, ensure_ascii=False, indent=2))
                return

            if args.listar:
                chats = extract_chat_list(page, limit=args.limite, unread_only=args.nao_lidas)
                if args.checar_novidades:
                    alvos = [a.strip() for a in args.checar_novidades.split(",") if a.strip()]
                    res = check_novidades(chats, alvos)
                    print(json.dumps(res, ensure_ascii=False, indent=2))
                    return
                print_formatted(chats, args.formato)
                return

            if args.ler:
                open_res = open_chat(page, args.ler)
                if not open_res.get("opened"):
                    print(json.dumps(open_res, ensure_ascii=False, indent=2), file=sys.stderr)
                    sys.exit(1)
                msgs = read_open_chat_messages(page, limit=args.limite, download_audios=args.baixar_audios)
                if args.salvar_imagens:
                    msgs["imagens"] = save_open_chat_images(page)
                print_formatted(msgs, args.formato)
                return

            if args.rascunho:
                if not args.mensagem:
                    print("Erro: Informe o texto do rascunho usando --mensagem \"...\"", file=sys.stderr)
                    sys.exit(1)
                open_res = open_chat(page, args.rascunho)
                if not open_res.get("opened"):
                    print(json.dumps(open_res, ensure_ascii=False, indent=2), file=sys.stderr)
                    sys.exit(1)
                draft_res = write_draft_in_open_chat(page, args.mensagem, auto_send=args.enviar_excecao)
                print(json.dumps(draft_res, ensure_ascii=False, indent=2))
                return

            if args.rascunho_audio:
                open_res = open_chat(page, args.rascunho_audio)
                if not open_res.get("opened"):
                    print(json.dumps(open_res, ensure_ascii=False, indent=2), file=sys.stderr)
                    sys.exit(1)
                if args.audio_file:
                    audio_target = Path(args.audio_file)
                elif args.mensagem:
                    audio_target = generate_tts_audio(args.mensagem, voice=args.voz)
                else:
                    print("Erro: Para rascunho de áudio informe --mensagem \"texto a falar\" ou --audio-file caminho/do/audio.mp3", file=sys.stderr)
                    sys.exit(1)
                if args.como_audio:
                    audio_draft_res = attach_audio_draft_in_open_chat(page, audio_target, caption=args.legenda, auto_send=args.enviar_excecao)
                else:
                    audio_draft_res = send_voice_note_ptt(page, audio_target, auto_send=args.enviar_excecao)
                print(json.dumps(audio_draft_res, ensure_ascii=False, indent=2))
                return

            parser.print_help()
        finally:
            browser.close()


if __name__ == "__main__":
    main()
