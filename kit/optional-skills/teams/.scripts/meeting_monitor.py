#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Helper da Skill /teams - Monitoramento de Reunião ao Vivo via Live Captions no Teams Web (CDP).
"""

import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[3]
CAPTIONS_FILE = REPO_ROOT / ".temp" / "meeting_captions.json"
DEFAULT_CDP_PORT = 9223


def load_captions_history() -> List[Dict[str, Any]]:
    if not CAPTIONS_FILE.exists():
        return []
    try:
        with open(CAPTIONS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def save_captions_history(history: List[Dict[str, Any]]) -> None:
    CAPTIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(CAPTIONS_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)


def get_meeting_page(playwright_instance: Any, port: int = DEFAULT_CDP_PORT) -> Any:
    browser = playwright_instance.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
    for ctx in browser.contexts:
        for page in ctx.pages:
            if "teams.microsoft.com" in (page.url or ""):
                return browser, page
    raise RuntimeError("Nenhuma aba do Teams Web encontrada na porta CDP.")


def capture_meeting_live(page: Any) -> Dict[str, Any]:
    """Captura as legendas ao vivo renderizadas no DOM e mensagens do chat da reunião."""
    js_capture = """
    () => {
        const title = document.title;
        
        // 1. Captura legendas renderizadas
        const captionsContainer = document.querySelector('[data-tid="closed-caption-renderer-wrapper"], [data-tid="closed-caption-v2-window-wrapper"]');
        const captionLines = [];
        
        if (captionsContainer) {
            // No Teams v2, cada bloco de fala costuma ter o nome do locutor e o texto
            const blocks = Array.from(captionsContainer.querySelectorAll('[data-tid="closed-caption-item"], [class*="caption-item"], [class*="caption-text"], [role="presentation"] > div, div'));
            
            // Fallback de texto corrido
            const rawText = captionsContainer.innerText.trim();
            if (rawText && !rawText.includes('As legendas serão mostradas em')) {
                const lines = rawText.split('\\n').map(l => l.trim()).filter(Boolean);
                let currentSpeaker = 'Participante';
                for (let i = 0; i < lines.length; i++) {
                    const line = lines[i];
                    // Se for linha de nome (curta, sem pontuação final)
                    if (line.length < 40 && !line.includes('.') && i + 1 < lines.length) {
                        currentSpeaker = line;
                    } else {
                        captionLines.push({
                            speaker: currentSpeaker,
                            text: line
                        });
                    }
                }
            }
        }
        
        // 2. Captura mensagens do chat interno da reunião
        const chatMsgs = [];
        const chatItems = Array.from(document.querySelectorAll('[data-mid], [data-tid="message-item"]'));
        for (const item of chatItems.slice(-8)) {
            const body = item.querySelector('[data-tid="message-body"], [role="document"], p');
            const author = item.querySelector('[data-tid="message-author-name"], [data-tid="message-author"]');
            if (body && body.innerText.trim()) {
                chatMsgs.push({
                    author: author ? author.innerText.trim() : 'Participante',
                    text: body.innerText.trim()
                });
            }
        }
        
        // 3. Status da reunião (duração, contagem de participantes visíveis)
        const durationEl = document.querySelector('[data-tid="calling-duration"], span[aria-label*="Duração" i]');
        
        return {
            title: title,
            duration: durationEl ? durationEl.innerText.trim() : '',
            captionLines: captionLines,
            chatMsgs: chatMsgs
        };
    }
    """
    data = page.evaluate(js_capture)
    
    # Atualiza histórico acumulativo
    history = load_captions_history()
    existing_sigs = {f"{item.get('speaker')}|{item.get('text')}" for item in history}
    
    new_items = []
    ts = time.strftime("%H:%M:%S")
    for c in data.get("captionLines", []):
        sig = f"{c.get('speaker')}|{c.get('text')}"
        if sig not in existing_sigs:
            entry = {
                "time": ts,
                "speaker": c.get("speaker"),
                "text": c.get("text")
            }
            history.append(entry)
            new_items.append(entry)
            existing_sigs.add(sig)
            
    if new_items:
        save_captions_history(history)
        
    return {
        "title": data.get("title"),
        "duration": data.get("duration"),
        "total_captured_history": len(history),
        "new_captions": new_items,
        "recent_chat": data.get("chatMsgs", [])
    }


def send_chat_in_meeting(page: Any, message: str) -> Dict[str, Any]:
    """Envia uma mensagem no chat da reunião ativa."""
    composer = page.locator('div[data-tid="ckeditor"][aria-label*="Digite uma mensagem" i], div[contenteditable="true"][role="textbox"]').first
    if composer.count() == 0:
        return {"status": "error", "message": "Caixa de chat da reunião não encontrada."}
        
    composer.click()
    time.sleep(0.3)
    
    normalized = message.replace("\\n", "\n")
    for idx, line in enumerate(normalized.split("\n")):
        if line:
            page.keyboard.insert_text(line)
        if idx < len(normalized.split("\n")) - 1:
            page.keyboard.press("Shift+Enter")
            
    time.sleep(0.4)
    # Clica no botão de envio ou pressiona Enter
    send_btn = page.locator('button[data-tid="chat-send-message-button"], button[aria-label*="Enviar" i]').first
    if send_btn.count() > 0:
        send_btn.click()
    else:
        page.keyboard.press("Enter")
        
    return {"status": "sent", "message": "Mensagem postada no chat da reunião."}


if __name__ == "__main__":
    from playwright.sync_api import sync_playwright
    
    with sync_playwright() as p:
        browser, page = get_meeting_page(p)
        
        if len(sys.argv) > 1 and sys.argv[1] == "--chat":
            msg = sys.argv[2] if len(sys.argv) > 2 else "Olá!"
            res = send_chat_in_meeting(page, msg)
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            res = capture_meeting_live(page)
            print(json.dumps(res, ensure_ascii=False, indent=2))

