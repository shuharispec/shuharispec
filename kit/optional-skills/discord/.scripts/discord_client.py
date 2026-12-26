import os
import sys
import time
import json
import mimetypes
from typing import Optional, Dict, Any, List
import requests

# Força UTF-8 no console do Windows para evitar erros com emojis e caracteres acentuados
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass


def load_env(filepath: str = ".env") -> None:
    """Carrega variáveis do arquivo .env sem dependência de bibliotecas externas."""
    # Tenta no caminho relativo atual ou sobe um diretório se necessário
    paths_to_check = [filepath, os.path.join(os.getcwd(), filepath)]
    
    # Se estiver rodando dentro de .agent/skills/discord/.scripts/
    parent_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
    paths_to_check.append(os.path.join(parent_dir, ".env"))

    for p in paths_to_check:
        if os.path.exists(p):
            with open(p, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        key, val = line.split("=", 1)
                        key = key.strip()
                        val = val.strip().strip('"').strip("'")
                        if key not in os.environ:
                            os.environ[key] = val
            break


class DiscordClient:
    """Cliente HTTP oficial para a API REST do Discord (v10) via Bot Token."""

    BASE_URL = "https://discord.com/api/v10"

    def __init__(self, token: Optional[str] = None):
        if not token:
            load_env()
            token = os.environ.get("DISCORD_BOT_TOKEN")

        if not token:
            raise ValueError(
                "[ERRO] DISCORD_BOT_TOKEN não encontrado no .env nem informado. "
                "Adicione DISCORD_BOT_TOKEN=<seu_token> no seu arquivo .env."
            )

        self.token = token.strip()
        self.headers = {
            "Authorization": f"Bot {self.token}",
            "User-Agent": "AntigravityDiscordKit/1.0",
        }

    def _request(
        self,
        method: str,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
        json_data: Optional[Dict[str, Any]] = None,
        files: Optional[Dict[str, Any]] = None,
        max_retries: int = 2,
    ) -> requests.Response:
        """Executa chamadas HTTP com tratamento de Rate Limit (HTTP 429) e status codes amigáveis."""
        url = f"{self.BASE_URL}{endpoint}" if endpoint.startswith("/") else f"{self.BASE_URL}/{endpoint}"

        headers = dict(self.headers)
        if json_data is not None and not files:
            headers["Content-Type"] = "application/json"

        for attempt in range(max_retries + 1):
            try:
                if json_data is not None and not files:
                    response = requests.request(
                        method, url, headers=headers, params=params, json=json_data, timeout=30
                    )
                elif files:
                    # Quando há arquivos, requests gera automaticamente o multipart boundary
                    response = requests.request(
                        method, url, headers=headers, params=params, data=json_data, files=files, timeout=45
                    )
                else:
                    response = requests.request(
                        method, url, headers=headers, params=params, timeout=30
                    )

                # Tratamento de Rate Limit (HTTP 429)
                if response.status_code == 429:
                    retry_data = response.json()
                    retry_after = float(retry_data.get("retry_after", 1.0))
                    if attempt < max_retries:
                        time.sleep(retry_after + 0.2)
                        continue
                    else:
                        raise RuntimeError(f"[ERRO 429] Rate limit excedido no Discord: aguarde {retry_after}s.")

                return response

            except requests.RequestException as e:
                if attempt == max_retries:
                    raise RuntimeError(f"[ERRO] Falha de conexão com a API do Discord: {e}")
                time.sleep(1)

        raise RuntimeError("[ERRO] Máximo de tentativas excedido na requisição ao Discord.")

    def get_me(self) -> Dict[str, Any]:
        """Obtém os dados do bot autenticado."""
        resp = self._request("GET", "/users/@me")
        if resp.status_code == 200:
            return resp.json()
        elif resp.status_code == 401:
            raise PermissionError("[ERRO 401] Token do Discord inválido ou não autorizado. Verifique DISCORD_BOT_TOKEN.")
        resp.raise_for_status()
        return resp.json()

    def get_guilds(self) -> List[Dict[str, Any]]:
        """Lista os servidores (guilds) nos quais o bot está inserido."""
        resp = self._request("GET", "/users/@me/guilds")
        resp.raise_for_status()
        return resp.json()

    def get_guild_channels(self, guild_id: str) -> List[Dict[str, Any]]:
        """Lista todos os canais de um servidor."""
        resp = self._request("GET", f"/guilds/{guild_id}/channels")
        if resp.status_code == 403:
            raise PermissionError(f"[ERRO 403] Bot sem permissão para listar canais no servidor {guild_id}.")
        resp.raise_for_status()
        return resp.json()

    def get_channel(self, channel_id: str) -> Dict[str, Any]:
        """Obtém detalhes de um canal específico."""
        resp = self._request("GET", f"/channels/{channel_id}")
        if resp.status_code == 404:
            raise FileNotFoundError(f"[ERRO 404] Canal {channel_id} não encontrado.")
        resp.raise_for_status()
        return resp.json()

    def get_channel_messages(self, channel_id: str, limit: int = 10) -> List[Dict[str, Any]]:
        """Lê as últimas mensagens de um canal."""
        resp = self._request("GET", f"/channels/{channel_id}/messages", params={"limit": min(limit, 100)})
        if resp.status_code == 403:
            raise PermissionError(f"[ERRO 403] Bot não possui permissão de 'Read Message History' no canal {channel_id}.")
        elif resp.status_code == 404:
            raise FileNotFoundError(f"[ERRO 404] Canal {channel_id} não encontrado.")
        resp.raise_for_status()
        return resp.json()

    def send_message(
        self,
        channel_id: str,
        content: Optional[str] = None,
        embeds: Optional[List[Dict[str, Any]]] = None,
        file_path: Optional[str] = None,
        reply_to_message_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Envia uma mensagem para o canal.
        Suporta texto simples, embeds visuais, anexo de arquivo local e resposta direta (reply).
        """
        if not content and not embeds and not file_path:
            raise ValueError("[ERRO] É necessário fornecer ao menos 'content', 'embeds' ou 'file_path'.")

        payload = {}
        if content:
            payload["content"] = content
        if embeds:
            payload["embeds"] = embeds
        if reply_to_message_id:
            payload["message_reference"] = {"message_id": reply_to_message_id}

        if file_path:
            if not os.path.exists(file_path):
                raise FileNotFoundError(f"[ERRO] Arquivo anexo não encontrado: {file_path}")

            filename = os.path.basename(file_path)
            mime_type, _ = mimetypes.guess_type(file_path)
            mime_type = mime_type or "application/octet-stream"

            with open(file_path, "rb") as f:
                file_bytes = f.read()

            files = {
                "files[0]": (filename, file_bytes, mime_type)
            }
            data = {"payload_json": json.dumps(payload)}

            resp = self._request("POST", f"/channels/{channel_id}/messages", json_data=data, files=files)
        else:
            resp = self._request("POST", f"/channels/{channel_id}/messages", json_data=payload)

        if resp.status_code in (200, 201):
            return resp.json()
        elif resp.status_code == 403:
            raise PermissionError(f"[ERRO 403] Bot sem permissão de 'Send Messages' ou 'Attach Files' no canal {channel_id}.")
        elif resp.status_code == 404:
            raise FileNotFoundError(f"[ERRO 404] Canal {channel_id} não encontrado.")

        raise RuntimeError(f"[ERRO {resp.status_code}] Falha ao enviar mensagem: {resp.text}")

    def create_thread(
        self,
        channel_id: str,
        name: str,
        message_id: Optional[str] = None,
        auto_archive_duration: int = 1440,
    ) -> Dict[str, Any]:
        """Cria uma thread (tópico de discussão) a partir de uma mensagem ou avulsa no canal."""
        payload = {
            "name": name,
            "auto_archive_duration": auto_archive_duration,
        }
        if message_id:
            endpoint = f"/channels/{channel_id}/messages/{message_id}/threads"
        else:
            payload["type"] = 11  # GUILD_PUBLIC_THREAD
            endpoint = f"/channels/{channel_id}/threads"

        resp = self._request("POST", endpoint, json_data=payload)
        resp.raise_for_status()
        return resp.json()

