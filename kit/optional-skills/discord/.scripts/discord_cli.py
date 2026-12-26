import os
import sys
import json
import argparse
from datetime import datetime, timezone
from typing import Dict, Any, Optional

# Força UTF-8 no Windows
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

from discord_client import DiscordClient

CHANNELS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "channels.json")
LAST_SEEN_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".last_seen_message")

# Mapa de cores amigáveis para Embeds
COLOR_PALETTE = {
    "azul": 0x3498DB,
    "blue": 0x3498DB,
    "verde": 0x2ECC71,
    "green": 0x2ECC71,
    "vermelho": 0xE74C3C,
    "red": 0xE74C3C,
    "amarelo": 0xF1C40F,
    "yellow": 0xF1C40F,
    "laranja": 0xE67E22,
    "orange": 0xE67E22,
    "roxo": 0x9B59B6,
    "purple": 0x9B59B6,
    "cinza": 0x95A5A6,
    "gray": 0x95A5A6,
    "escuro": 0x34495E,
}


def load_aliases() -> Dict[str, str]:
    if os.path.exists(CHANNELS_FILE):
        try:
            with open(CHANNELS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def save_aliases(aliases: Dict[str, str]) -> None:
    with open(CHANNELS_FILE, "w", encoding="utf-8") as f:
        json.dump(aliases, f, indent=2, ensure_ascii=False)


def resolve_channel_id(client: DiscordClient, channel_identifier: str, guild_id: Optional[str] = None) -> str:
    """Resolve o identificador para um ID numérico de canal."""
    ident = channel_identifier.strip().lower()
    
    # Se for #canal, remove a cerquilha
    if ident.startswith("#"):
        ident = ident[1:]

    # 1. Verifica aliases salvos
    aliases = load_aliases()
    if ident in aliases:
        return aliases[ident]

    # 2. Se já for puramente numérico (ID direto do Discord)
    if channel_identifier.isdigit() and len(channel_identifier) >= 15:
        return channel_identifier

    # 3. Tenta encontrar pelo nome em servidores conectados
    try:
        guilds = client.get_guilds()
        target_guilds = [g for g in guilds if str(g.get("id")) == str(guild_id)] if guild_id else guilds
        
        for g in target_guilds:
            channels = client.get_guild_channels(g["id"])
            for ch in channels:
                ch_name = ch.get("name", "").lower()
                if ch_name == ident or ch_name == ident.replace(" ", "-"):
                    return str(ch["id"])
    except Exception:
        pass

    # Caso não resolva, assume que o usuário passou o ID direto
    return channel_identifier


def parse_color(color_val: Optional[str]) -> Optional[int]:
    if not color_val:
        return None
    c = color_val.strip().lower()
    if c in COLOR_PALETTE:
        return COLOR_PALETTE[c]
    if c.startswith("#"):
        c = c[1:]
    try:
        return int(c, 16)
    except ValueError:
        return None


def cmd_status(client: DiscordClient, json_mode: bool = False) -> None:
    me = client.get_me()
    guilds = client.get_guilds()
    
    if json_mode:
        print(json.dumps({"bot": me, "guilds": guilds}, indent=2, ensure_ascii=False))
        return

    print("==================================================")
    print(f"🤖 Bot Autenticado: {me.get('username')}#{me.get('discriminator', '0')}")
    print(f"🆔 Bot ID:          {me.get('id')}")
    print(f"🌐 Servidores ({len(guilds)}):")
    for g in guilds:
        print(f"   • {g.get('name')} (ID: {g.get('id')})")
    print("==================================================")


def cmd_listar_canais(client: DiscordClient, guild_id: Optional[str] = None, json_mode: bool = False) -> None:
    guilds = client.get_guilds()
    if not guilds:
        print("[AVISO] O bot não está em nenhum servidor.")
        return

    if not guild_id:
        guild_id = guilds[0]["id"]
        server_name = guilds[0]["name"]
    else:
        server_match = [g["name"] for g in guilds if str(g["id"]) == str(guild_id)]
        server_name = server_match[0] if server_match else guild_id

    channels = client.get_guild_channels(guild_id)
    # Filtra canais de texto (0 = GUILD_TEXT, 5 = GUILD_ANNOUNCEMENT)
    text_channels = [c for c in channels if c.get("type") in (0, 5)]

    if json_mode:
        print(json.dumps(text_channels, indent=2, ensure_ascii=False))
        return

    print(f"\n📁 Canais de Texto no servidor '{server_name}' ({len(text_channels)}):")
    print("-" * 60)
    for c in text_channels:
        tipo = "ANÚNCIO" if c.get("type") == 5 else "TEXTO"
        print(f" #{c.get('name'):<25} | ID: {c.get('id')} [{tipo}]")
    print("-" * 60)


def cmd_ler_mensagens(client: DiscordClient, channel_id: str, limit: int = 10, json_mode: bool = False) -> None:
    resolved_id = resolve_channel_id(client, channel_id)
    messages = client.get_channel_messages(resolved_id, limit=limit)

    if json_mode:
        print(json.dumps(messages, indent=2, ensure_ascii=False))
        return

    print(f"\n📩 Últimas {len(messages)} mensagens no canal (ID: {resolved_id}):")
    print("=" * 70)
    # Exibe em ordem cronológica (as mensagens vêm mais recentes primeiro da API)
    for m in reversed(messages):
        author = m.get("author", {}).get("username", "Desconhecido")
        is_bot = " [BOT]" if m.get("author", {}).get("bot") else ""
        content = m.get("content", "")
        ts = m.get("timestamp", "")
        try:
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            time_str = dt.strftime("%d/%m %H:%M")
        except Exception:
            time_str = ts[:16]

        print(f"[{time_str}] {author}{is_bot}: {content}")
        
        # Anexos
        attachments = m.get("attachments", [])
        for att in attachments:
            print(f"      📎 Anexo: {att.get('filename')} ({att.get('url')})")
        
        # Embeds
        embeds = m.get("embeds", [])
        for emb in embeds:
            t = emb.get("title")
            d = emb.get("description")
            if t:
                print(f"      📋 Embed: {t}")
            if d:
                print(f"         {d}")
    print("=" * 70)


def get_last_seen_id() -> int:
    if os.path.exists(LAST_SEEN_FILE):
        try:
            with open(LAST_SEEN_FILE, "r", encoding="utf-8") as f:
                c = f.read().strip()
                if c.isdigit():
                    return int(c)
        except Exception:
            pass
    return 0


def update_last_seen_id(msg_id: int) -> None:
    try:
        with open(LAST_SEEN_FILE, "w", encoding="utf-8") as f:
            f.write(str(msg_id))
    except Exception:
        pass


def cmd_ler_novas(client: DiscordClient, channel_id: str, limit: int = 15, json_mode: bool = False) -> None:
    resolved_id = resolve_channel_id(client, channel_id)
    last_id = get_last_seen_id()
    messages = client.get_channel_messages(resolved_id, limit=limit)

    new_msgs = []
    max_id_seen = last_id

    for m in messages:
        mid = int(m.get("id", 0))
        if mid > max_id_seen:
            max_id_seen = mid
        if mid > last_id and not m.get("author", {}).get("bot"):
            new_msgs.append(m)

    if max_id_seen > last_id:
        update_last_seen_id(max_id_seen)

    if not new_msgs:
        if json_mode:
            print("[]")
        else:
            print("[INFO] Nenhuma mensagem nova de usuário no canal.")
        return

    if json_mode:
        print(json.dumps(new_msgs, indent=2, ensure_ascii=False))
        return

    print(f"\n🔔 {len(new_msgs)} nova(s) mensagem(ns) de usuário no canal (ID: {resolved_id}):")
    for m in reversed(new_msgs):
        author = m.get("author", {}).get("username", "Desconhecido")
        content = m.get("content", "")
        print(f" • [{author}]: {content}")



def cmd_enviar(
    client: DiscordClient,
    channel_id: str,
    mensagem: Optional[str] = None,
    titulo: Optional[str] = None,
    descricao: Optional[str] = None,
    cor: Optional[str] = None,
    campos: Optional[list] = None,
    anexo: Optional[str] = None,
    embed_json: Optional[str] = None,
) -> None:
    resolved_id = resolve_channel_id(client, channel_id)
    embeds_list = []

    if embed_json:
        try:
            parsed = json.loads(embed_json)
            if isinstance(parsed, list):
                embeds_list = parsed
            elif isinstance(parsed, dict):
                embeds_list = [parsed]
        except Exception as e:
            print(f"[ERRO] JSON de embed inválido: {e}")
            sys.exit(1)

    elif titulo or descricao or campos or cor:
        embed_dict = {}
        if titulo:
            embed_dict["title"] = titulo
        if descricao:
            embed_dict["description"] = descricao
        color_int = parse_color(cor)
        if color_int is not None:
            embed_dict["color"] = color_int

        if campos:
            embed_fields = []
            for item in campos:
                if ":" in item:
                    k, v = item.split(":", 1)
                    embed_fields.append({"name": k.strip(), "value": v.strip(), "inline": True})
                else:
                    embed_fields.append({"name": "Info", "value": item.strip(), "inline": True})
            embed_dict["fields"] = embed_fields

        embed_dict["timestamp"] = datetime.now(timezone.utc).isoformat()
        embeds_list.append(embed_dict)

    result = client.send_message(
        channel_id=resolved_id,
        content=mensagem,
        embeds=embeds_list if embeds_list else None,
        file_path=anexo,
    )
    msg_id = result.get("id")
    print(f"[SUCESSO] Mensagem enviada com sucesso para o canal {resolved_id}! (ID da mensagem: {msg_id})")


def main():
    parser = argparse.ArgumentParser(description="CLI do Antigravity para interação com a API Oficial do Discord.")
    
    parser.add_argument("--status", "-s", action="store_true", help="Verifica a conexão com o Discord e exibe servidores conectados.")
    parser.add_argument("--listar-servidores", action="store_true", help="Lista todos os servidores do bot.")
    parser.add_argument("--listar-canais", "-lc", nargs="?", const="", help="Lista os canais de texto de um servidor (ou do primeiro servidor).")
    
    parser.add_argument("--canal", "-c", type=str, help="Apelido ou ID do canal alvo.")
    parser.add_argument("--enviar", "-m", type=str, help="Texto da mensagem a ser enviada.")
    parser.add_argument("--anexo", "-a", type=str, help="Caminho de arquivo local para anexar à mensagem.")
    
    # Embeds
    parser.add_argument("--titulo", type=str, help="Título do Embed.")
    parser.add_argument("--descricao", type=str, help="Descrição/conteúdo do Embed.")
    parser.add_argument("--cor", type=str, help="Cor do Embed (azul, verde, vermelho, amarelo, ou hex ex: #3498db).")
    parser.add_argument("--campo", action="append", help="Campo do Embed no formato 'Nome: Valor'. Pode repetir.")
    parser.add_argument("--embed", type=str, help="JSON puro contendo a estrutura de Embed.")

    # Leitura
    parser.add_argument("--ler", "-l", nargs="?", const=10, type=int, help="Lê as últimas N mensagens do canal (padrão: 10).")
    parser.add_argument("--ler-novas", action="store_true", help="Lê apenas mensagens novas postadas desde a última verificação.")

    # Aliases
    parser.add_argument("--alias-listar", action="store_true", help="Lista os apelidos de canais configurados.")
    parser.add_argument("--alias-adicionar", nargs=2, metavar=("NOME", "ID"), help="Cadastra um apelido para um canal.")
    parser.add_argument("--alias-remover", type=str, help="Remove um apelido de canal.")

    # Formato
    parser.add_argument("--formato", choices=["texto", "json"], default="texto", help="Formato de saída da resposta.")

    args = parser.parse_args()
    json_mode = args.formato == "json"

    # Comandos de Alias locais não dependem de inicializar o client caso não queira
    if args.alias_listar:
        aliases = load_aliases()
        if json_mode:
            print(json.dumps(aliases, indent=2, ensure_ascii=False))
        else:
            print("\n📋 Apelidos de Canais Salvos (channels.json):")
            print("-" * 50)
            if not aliases:
                print(" Nenhum apelido cadastrado ainda. Use --alias-adicionar <nome> <id>.")
            for name, ch_id in aliases.items():
                print(f" • #{name:<20} -> {ch_id}")
            print("-" * 50)
        return

    if args.alias_adicionar:
        name, ch_id = args.alias_adicionar
        aliases = load_aliases()
        aliases[name.lower().replace("#", "")] = ch_id.strip()
        save_aliases(aliases)
        print(f"[SUCESSO] Apelido '#{name.lower()}' associado ao canal ID '{ch_id.strip()}'.")
        return

    if args.alias_remover:
        name = args.alias_remover.lower().replace("#", "")
        aliases = load_aliases()
        if name in aliases:
            del aliases[name]
            save_aliases(aliases)
            print(f"[SUCESSO] Apelido '#{name}' removido.")
        else:
            print(f"[AVISO] Apelido '#{name}' não encontrado.")
        return

    # Inicializa o cliente do Discord
    try:
        client = DiscordClient()
    except Exception as e:
        print(e)
        sys.exit(1)

    if args.status or args.listar_servidores:
        cmd_status(client, json_mode=json_mode)
        return

    if args.listar_canais is not None:
        cmd_listar_canais(client, guild_id=args.listar_canais if args.listar_canais else None, json_mode=json_mode)
        return

    if args.ler_novas:
        if not args.canal:
            print("[ERRO] Informe o canal para leitura com --canal <nome_ou_id>.")
            sys.exit(1)
        cmd_ler_novas(client, channel_id=args.canal, limit=15, json_mode=json_mode)
        return

    if args.ler is not None:
        if not args.canal:
            print("[ERRO] Informe o canal para leitura com --canal <nome_ou_id>.")
            sys.exit(1)
        cmd_ler_mensagens(client, channel_id=args.canal, limit=args.ler, json_mode=json_mode)
        return

    if args.enviar or args.titulo or args.anexo or args.embed:
        if not args.canal:
            print("[ERRO] Informe o canal de destino com --canal <nome_ou_id>.")
            sys.exit(1)
        cmd_enviar(
            client=client,
            channel_id=args.canal,
            mensagem=args.enviar,
            titulo=args.titulo,
            descricao=args.descricao,
            cor=args.cor,
            campos=args.campo,
            anexo=args.anexo,
            embed_json=args.embed,
        )
        return

    parser.print_help()


if __name__ == "__main__":
    main()

