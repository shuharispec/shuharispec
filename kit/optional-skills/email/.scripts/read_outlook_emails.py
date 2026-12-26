import os
import sys
import json
import argparse
from datetime import datetime, timedelta
from pathlib import Path
import win32com.client

# Configura encoding UTF-8 no stdout e stderr para suportar emojis e acentos
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

CONTACTS_FILE = Path(__file__).resolve().parent / "contacts.json"

def load_contacts():
    """Carrega apelidos de contatos de contacts.json."""
    if CONTACTS_FILE.exists():
        try:
            with open(CONTACTS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}

def get_sender_email(msg):
    """
    Tenta obter o e-mail SMTP real do remetente.
    Usa PropertyAccessor MAPI local (PR_SENDER_SMTP_ADDRESS) para máxima velocidade,
    com fallback para ExchangeUser quando necessário.
    """
    try:
        # Tenta PropertyAccessor PR_SENDER_SMTP_ADDRESS (rápido e local)
        try:
            pa = getattr(msg, "PropertyAccessor", None)
            if pa:
                smtp = pa.GetProperty("http://schemas.microsoft.com/mapi/proptag/0x5D01001F")
                if smtp:
                    return smtp
        except Exception:
            pass

        sender_type = getattr(msg, "SenderEmailType", "")
        if sender_type == "EX":
            sender = getattr(msg, "Sender", None)
            if sender:
                try:
                    ex_user = sender.GetExchangeUser()
                    if ex_user and ex_user.PrimarySmtpAddress:
                        return ex_user.PrimarySmtpAddress
                except Exception:
                    pass
        
        email = getattr(msg, "SenderEmailAddress", "")
        return email or ""
    except Exception:
        try:
            return getattr(msg, "SenderEmailAddress", "")
        except Exception:
            return ""

def process_mailbox(
    days=2,
    download_dir="anexos_outlook",
    max_emails=None,
    filtro_assunto=None,
    filtro_remetente=None,
    somente_nao_lidos=False,
    baixar_anexos=False
):
    """
    Lê a Caixa de Entrada do Outlook dos últimos `days` dias, aplica filtros e lista anexos.
    """
    download_path = os.path.abspath(download_dir)
    if baixar_anexos:
        os.makedirs(download_path, exist_ok=True)

    contacts = load_contacts()
    if filtro_remetente and filtro_remetente.lower() in contacts:
        filtro_remetente = contacts[filtro_remetente.lower()]

    outlook = win32com.client.Dispatch("Outlook.Application")
    namespace = outlook.GetNamespace("MAPI")
    
    # 6 = olFolderInbox (Caixa de Entrada)
    inbox = namespace.GetDefaultFolder(6)
    try:
        initial_count = inbox.Items.Count
        namespace.SendAndReceive(False)
        import time
        for _ in range(6):
            time.sleep(0.5)
            cur_count = inbox.Items.Count
            if cur_count != initial_count:
                initial_count = cur_count
                time.sleep(0.5)
    except Exception:
        pass
    messages = inbox.Items

    # Ordenar por data decrescente (mais recentes primeiro)
    messages.Sort("[ReceivedTime]", True)

    cutoff_date = datetime.now() - timedelta(days=days)
    emails_data = []
    seen_ids = set()
    total_items = messages.Count
    count = 0
    old_streak = 0

    def scan_range(max_idx):
        nonlocal count, old_streak
        for idx in range(1, max_idx + 1):
            try:
                msg = messages.Item(idx)
            except Exception:
                continue

            if not msg:
                continue

            # Aceita MailItem (43) e MeetingItem (53)
            msg_class = getattr(msg, "Class", None)
            if msg_class not in (43, 53):
                continue

            try:
                entry_id = getattr(msg, "EntryID", "") or ""
                if entry_id and entry_id in seen_ids:
                    continue

                received_time = getattr(msg, "ReceivedTime", None)
                if not received_time:
                    continue

                dt_received = received_time.replace(tzinfo=None) if hasattr(received_time, "tzinfo") and received_time.tzinfo else received_time
                
                if dt_received < cutoff_date:
                    old_streak += 1
                    if old_streak > 30:
                        break
                    continue
                old_streak = 0

                if entry_id:
                    seen_ids.add(entry_id)

                unread = bool(getattr(msg, "UnRead", False))
                if somente_nao_lidos and not unread:
                    continue

                subject = getattr(msg, "Subject", "(Sem Assunto)")
                if filtro_assunto and (filtro_assunto.lower() not in subject.lower()):
                    continue

                sender_name = getattr(msg, "SenderName", "")
                sender_email = get_sender_email(msg)

                if filtro_remetente:
                    filtro_low = filtro_remetente.lower()
                    if filtro_low not in sender_name.lower() and filtro_low not in sender_email.lower():
                        continue
                
                try:
                    body = getattr(msg, "Body", "")
                except Exception:
                    body = ""

                try:
                    html_body = getattr(msg, "HTMLBody", "")
                except Exception:
                    html_body = ""

                # Destinatários
                recipients = []
                try:
                    for r in msg.Recipients:
                        recipients.append({
                            "nome": getattr(r, "Name", ""),
                            "endereco": getattr(r, "Address", "")
                        })
                except Exception:
                    pass

                # Anexos
                attachments_list = []
                attachments = getattr(msg, "Attachments", None)
                if attachments and attachments.Count > 0:
                    sanitized_id = "".join([c for c in entry_id[-16:] if c.isalnum()]) or str(count)
                    msg_download_folder = os.path.join(download_path, f"msg_{sanitized_id}")
                    if baixar_anexos:
                        os.makedirs(msg_download_folder, exist_ok=True)

                    for i in range(1, attachments.Count + 1):
                        try:
                            att = attachments.Item(i)
                            filename = att.FileName
                            size_bytes = getattr(att, "Size", 0)
                            
                            anexo_info = {
                                "nome": filename,
                                "tamanho_bytes": size_bytes
                            }

                            if baixar_anexos:
                                dest_file_path = os.path.join(msg_download_folder, filename)
                                att.SaveAsFile(dest_file_path)
                                anexo_info["caminho_local"] = dest_file_path

                            attachments_list.append(anexo_info)
                        except Exception as att_err:
                            sys.stderr.write(f"[WARN] Erro ao processar anexo {i} de '{subject}': {att_err}\n")

                email_entry = {
                    "id": entry_id,
                    "data_recebimento": dt_received.isoformat(),
                    "assunto": subject,
                    "lido": not unread,
                    "remetente": {
                        "nome": sender_name,
                        "email": sender_email
                    },
                    "destinatarios": recipients,
                    "conteudo": {
                        "texto": body,
                        "html": html_body
                    },
                    "anexos": attachments_list
                }

                emails_data.append(email_entry)
                count += 1

                if max_emails and count >= max_emails:
                    break

            except Exception as err:
                sys.stderr.write(f"[WARN] Erro ao ler mensagem {idx}: {err}\n")

    scan_range(total_items)
    # Re-verifica o topo da Inbox caso novos e-mails tenham sincronizado durante a leitura
    old_streak = 0
    messages.Sort("[ReceivedTime]", True)
    scan_range(min(messages.Count, 30))

    emails_data.sort(key=lambda x: x.get("data_recebimento", ""), reverse=True)
    if max_emails:
        emails_data = emails_data[:max_emails]
    return emails_data

def format_size(bytes_size):
    """Retorna tamanho formatado em KB ou MB."""
    if not bytes_size:
        return "0 B"
    if bytes_size < 1024:
        return f"{bytes_size} B"
    elif bytes_size < 1024 * 1024:
        return f"{bytes_size / 1024:.1f} KB"
    return f"{bytes_size / (1024 * 1024):.1f} MB"

def print_legivel(emails, max_linhas_corpo=6):
    """Exibe os e-mails em formato de fichas/cartões visuais legíveis."""
    total = len(emails)
    if total == 0:
        print("\n📭 Nenhum e-mail encontrado com os filtros selecionados.\n")
        return

    separator = "═" * 80
    sub_sep = "─" * 80

    print(f"\n📨 Encontrados {total} e-mail(s):\n{separator}")

    for idx, email in enumerate(emails, 1):
        status_lido = "✅ Lido" if email.get("lido") else "🆕 NÃO LIDO"
        remetente = email.get("remetente", {})
        remetente_str = remetente.get("nome", "")
        if remetente.get("email"):
            remetente_str += f" <{remetente.get('email')}>"

        destinatarios = [
            d.get("nome") or d.get("endereco")
            for d in email.get("destinatarios", [])
            if d.get("nome") or d.get("endereco")
        ]
        dest_str = ", ".join(destinatarios) if destinatarios else "(Nenhum informado)"

        anexos = email.get("anexos", [])
        if anexos:
            anexos_str = ", ".join([f"{a['nome']} ({format_size(a.get('tamanho_bytes', 0))})" for a in anexos])
        else:
            anexos_str = "Nenhum"

        data_formatada = email.get("data_recebimento", "")
        try:
            dt = datetime.fromisoformat(data_formatada)
            data_formatada = dt.strftime("%d/%m/%Y %H:%M:%S")
        except Exception:
            pass

        print(f"[{idx}/{total}] 📧 {email.get('assunto')}")
        print(f"  📅 Data    : {data_formatada}  |  Status: {status_lido}")
        print(f"  👤 De      : {remetente_str}")
        print(f"  👥 Para    : {dest_str}")
        print(f"  📎 Anexos  : {anexos_str}")

        corpo = email.get("conteudo", {}).get("texto", "").strip()
        if corpo:
            print(f"  {sub_sep}")
            print("  💬 Prévia do Conteúdo:")
            linhas = [linha for linha in corpo.splitlines() if linha.strip()]
            preview_linhas = linhas[:max_linhas_corpo]
            for linha in preview_linhas:
                texto_linha = (linha[:110] + "...") if len(linha) > 110 else linha
                print(f"    {texto_linha}")
            if len(linhas) > max_linhas_corpo:
                print(f"    ... (+{len(linhas) - max_linhas_corpo} linhas omitidas)")

        print(separator)

def print_tabela(emails):
    """Exibe os e-mails em formato de tabela resumida."""
    total = len(emails)
    if total == 0:
        print("\n📭 Nenhum e-mail encontrado com os filtros selecionados.\n")
        return

    print(f"\n{'Data / Hora':<19} | {'Status':<8} | {'De':<25} | {'Assunto':<35} | {'Anexos':<6}")
    print("-" * 105)

    for email in emails:
        data_fmt = email.get("data_recebimento", "")
        try:
            data_fmt = datetime.fromisoformat(data_fmt).strftime("%d/%m/%Y %H:%M")
        except Exception:
            data_fmt = data_fmt[:16]

        status = "Lido" if email.get("lido") else "NOVO"
        de = email.get("remetente", {}).get("nome") or email.get("remetente", {}).get("email") or ""
        de = (de[:22] + "...") if len(de) > 25 else de

        assunto = email.get("assunto") or "(Sem Assunto)"
        assunto = (assunto[:32] + "...") if len(assunto) > 35 else assunto

        qtd_anexos = len(email.get("anexos", []))

        print(f"{data_fmt:<19} | {status:<8} | {de:<25} | {assunto:<35} | {qtd_anexos:<6}")
    print()

def main():
    parser = argparse.ArgumentParser(description="Lê a Caixa de Entrada do Outlook via MAPI COM.")
    parser.add_argument("--dias", type=int, default=2, help="Buscar e-mails dos últimos N dias (padrão: 2)")
    parser.add_argument("--anexos-dir", type=str, default="anexos_outlook", help="Diretório para salvar anexos baixados (padrão: anexos_outlook)")
    parser.add_argument("--limite", type=int, default=None, help="Limite máximo de e-mails a retornar")
    parser.add_argument("--filtro-assunto", type=str, default=None, help="Filtra e-mails cujo assunto contenha o termo")
    parser.add_argument("--filtro-de", type=str, default=None, help="Filtra e-mails pelo remetente (nome, email ou apelido cadastrado)")
    parser.add_argument("--somente-nao-lidos", action="store_true", help="Retorna apenas e-mails não lidos")
    parser.add_argument("--baixar-anexos", action="store_true", help="Faz o download físico dos arquivos anexos no diretório especificado")
    parser.add_argument("--formato", "-f", choices=["legivel", "tabela", "json"], default="legivel",
                        help="Formato de exibição: 'legivel' (padrão com cards), 'tabela' ou 'json'")
    parser.add_argument("--incluir-html", action="store_true", help="Se definido junto com JSON, inclui o código HTML bruto da mensagem")
    parser.add_argument("--linhas-corpo", type=int, default=6, help="Quantidade de linhas de texto do corpo a exibir no modo legível (padrão: 6)")
    parser.add_argument("--saida", "-o", type=str, default=None, help="Salvar o resultado completo (JSON) em um arquivo especificado")

    args = parser.parse_args()

    emails = process_mailbox(
        days=args.dias,
        download_dir=args.anexos_dir,
        max_emails=args.limite,
        filtro_assunto=args.filtro_assunto,
        filtro_remetente=args.filtro_de,
        somente_nao_lidos=args.somente_nao_lidos,
        baixar_anexos=args.baixar_anexos
    )

    # Se solicitado salvar em arquivo, grava o JSON estruturado completo
    if args.saida:
        caminho_saida = os.path.abspath(args.saida)
        os.makedirs(os.path.dirname(caminho_saida) or ".", exist_ok=True)
        with open(caminho_saida, "w", encoding="utf-8") as f:
            json.dump(emails, f, ensure_ascii=False, indent=2)
        print(f"💾 Dados salvos com sucesso em: {caminho_saida}")

    # Exibição no terminal conforme formato
    if args.formato == "legivel":
        print_legivel(emails, max_linhas_corpo=args.linhas_corpo)
    elif args.formato == "tabela":
        print_tabela(emails)
    elif args.formato == "json":
        if not args.incluir_html:
            emails_display = []
            for em in emails:
                item = dict(em)
                item["conteudo"] = {
                    "texto": em.get("conteudo", {}).get("texto", ""),
                    "html": "[OMITIDO NO TERMINAL - use --incluir-html para exibir]" if em.get("conteudo", {}).get("html") else ""
                }
                emails_display.append(item)
            print(json.dumps(emails_display, ensure_ascii=False, indent=2))
        else:
            print(json.dumps(emails, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
