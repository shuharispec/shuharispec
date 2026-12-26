import os
import sys
import json
import argparse
from pathlib import Path
import win32com.client

# Configura encoding UTF-8 no stdout e stderr para suporte a acentos e emojis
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
        except Exception as e:
            sys.stderr.write(f"[WARN] Erro ao ler {CONTACTS_FILE}: {e}\n")
    return {}

def save_contacts(contacts):
    """Salva apelidos de contatos em contacts.json."""
    try:
        with open(CONTACTS_FILE, "w", encoding="utf-8") as f:
            json.dump(contacts, f, ensure_ascii=False, indent=2)
        print(f"✅ Contatos atualizados em: {CONTACTS_FILE}")
    except Exception as e:
        sys.stderr.write(f"[ERRO] Falha ao salvar {CONTACTS_FILE}: {e}\n")

def resolve_recipient_string(recipients_raw, contacts):
    """
    Resolve uma string de destinatários separados por vírgula ou ponto-e-vírgula,
    substituindo apelidos cadastrados pelo respectivo e-mail real.
    """
    if not recipients_raw:
        return ""
    
    parts = [p.strip() for p in recipients_raw.replace(";", ",").split(",") if p.strip()]
    resolved_list = []

    for part in parts:
        key = part.lower()
        if key in contacts:
            resolved_list.append(contacts[key])
        else:
            resolved_list.append(part)

    return "; ".join(resolved_list)

def format_body_html(text_or_html, is_raw_html=False):
    """
    Gera um corpo HTML corporativo e elegante mantendo compatibilidade
    com a renderização Word/HTML do Outlook Desktop.
    """
    if is_raw_html:
        return text_or_html

    # Converte texto puro em parágrafos e preserva quebras de linha
    paragraphs = text_or_html.split("\n\n")
    html_paragraphs = []
    for p in paragraphs:
        p_clean = p.replace("\n", "<br/>").strip()
        if p_clean:
            html_paragraphs.append(f"<p style='margin: 0 0 12px 0; line-height: 1.5;'>{p_clean}</p>")

    body_content = "".join(html_paragraphs)

    html_template = f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <style>
    body {{
      font-family: 'Segoe UI', Arial, Helvetica, sans-serif;
      font-size: 11pt;
      color: #1a1a1a;
      background-color: #ffffff;
      margin: 0;
      padding: 0;
    }}
  </style>
</head>
<body>
  {body_content}
</body>
</html>"""
    return html_template

def create_or_send_email(
    para,
    assunto,
    corpo,
    cc="",
    cco="",
    anexos=None,
    modo="abrir",
    is_html=False
):
    """
    Cria a mensagem via interface COM do Outlook.
    Modos:
      - 'abrir': Exibe a janela de composição do Outlook na tela (Display).
      - 'enviar': Dispara o e-mail diretamente em background (Send).
      - 'rascunho': Salva na pasta Rascunhos sem abrir nem enviar (Save).
    """
    contacts = load_contacts()
    to_resolved = resolve_recipient_string(para, contacts)
    cc_resolved = resolve_recipient_string(cc, contacts)
    cco_resolved = resolve_recipient_string(cco, contacts)

    if not to_resolved and modo != "rascunho":
        raise ValueError("Ao menos um destinatário ('para') é obrigatório para envio ou exibição.")

    try:
        outlook = win32com.client.Dispatch("Outlook.Application")
    except Exception as e:
        raise RuntimeError(f"Falha ao conectar ao Outlook via MAPI COM: {e}")

    # 0 = olMailItem
    mail = outlook.CreateItem(0)

    # Adiciona destinatários individualmente à coleção Recipients e resolve contra o catálogo
    def add_recipients(recipients_str, recipient_type):
        if not recipients_str:
            return
        parts = [p.strip() for p in recipients_str.replace(";", ",").split(",") if p.strip()]
        for p in parts:
            try:
                r = mail.Recipients.Add(p)
                r.Type = recipient_type
            except Exception as e:
                sys.stderr.write(f"[WARN] Falha ao adicionar destinatário '{p}': {e}\n")

    add_recipients(to_resolved, 1)  # 1 = olTo
    add_recipients(cc_resolved, 2)  # 2 = olCC
    add_recipients(cco_resolved, 3) # 3 = olBCC

    # Força a resolução de todos os destinatários no catálogo de endereços (GAL / Exchange / SMTP)
    try:
        resolved_ok = mail.Recipients.ResolveAll()
        if not resolved_ok:
            for i in range(1, mail.Recipients.Count + 1):
                r = mail.Recipients.Item(i)
                if not r.Resolved:
                    sys.stderr.write(f"[WARN] Destinatário não resolvido automaticamente: {r.Name}\n")
    except Exception as res_err:
        sys.stderr.write(f"[WARN] Erro ao resolver destinatários: {res_err}\n")

    mail.Subject = assunto or "(Sem Assunto)"

    html_body = format_body_html(corpo, is_raw_html=is_html)
    mail.HTMLBody = html_body

    # Anexos
    if anexos:
        for anexo_path in anexos:
            abs_path = os.path.abspath(anexo_path)
            if not os.path.exists(abs_path):
                sys.stderr.write(f"[WARN] Anexo não encontrado e ignorado: {abs_path}\n")
                continue
            try:
                mail.Attachments.Add(abs_path)
                print(f"📎 Anexo adicionado: {os.path.basename(abs_path)}")
            except Exception as att_err:
                sys.stderr.write(f"[ERRO] Falha ao anexar {abs_path}: {att_err}\n")

    # Execução baseada no modo
    if modo == "enviar":
        mail.Send()
        print(f"🚀 E-mail enviado com sucesso!")
        print(f"   Assunto: {mail.Subject}")
        print(f"   Para: {to_resolved}")
    elif modo == "rascunho":
        mail.Save()
        print(f"💾 E-mail salvo na pasta 'Rascunhos' do Outlook com sucesso!")
        print(f"   Assunto: {mail.Subject}")
        print(f"   Para: {to_resolved or '(Sem destinatário)'}")
    else:  # modo "abrir" / display (padrão)
        # mail.Display(True) torna visível para edição pelo usuário no Outlook
        mail.Display(False)
        print(f"🖥️ Janela de composição do Outlook aberta para revisão!")
        print(f"   Assunto: {mail.Subject}")
        print(f"   Para: {to_resolved}")

def main():
    parser = argparse.ArgumentParser(description="Compositor e emissor de e-mails via Outlook MAPI COM.")

    # Ações de Contatos
    parser.add_argument("--listar-contatos", action="store_true", help="Lista todos os apelidos de contatos cadastrados.")
    parser.add_argument("--adicionar-contato", type=str, metavar="APELIDO=EMAIL",
                        help="Cadastra ou atualiza um apelido de contato (ex: 'time=time@empresa.com').")

    # Parâmetros de E-mail
    parser.add_argument("--para", "-to", type=str, default="",
                        help="Destinatários separados por vírgula (suporta apelidos cadastrados).")
    parser.add_argument("--cc", type=str, default="",
                        help="Destinatários em cópia (suporta apelidos cadastrados).")
    parser.add_argument("--cco", "--bcc", type=str, default="",
                        help="Destinatários em cópia oculta (suporta apelidos cadastrados).")
    parser.add_argument("--assunto", "-s", type=str, default="",
                        help="Assunto do e-mail.")
    parser.add_argument("--corpo", "-b", type=str, default="",
                        help="Texto ou mensagem do corpo do e-mail.")
    parser.add_argument("--corpo-arquivo", type=str, default=None,
                        help="Caminho para arquivo de texto/html contendo o corpo da mensagem.")
    parser.add_argument("--anexos", "-a", nargs="*", default=[],
                        help="Caminhos de arquivos para anexar ao e-mail.")
    parser.add_argument("--html", action="store_true",
                        help="Indica que o corpo fornecido já é HTML bruto.")

    # Modos de Ação (abrir é o padrão)
    group_modo = parser.add_mutually_exclusive_group()
    group_modo.add_argument("--abrir", action="store_true", default=False,
                            help="Abre a janela de composição do Outlook na tela (comportamento padrão).")
    group_modo.add_argument("--enviar", action="store_true", default=False,
                            help="Dispara o e-mail diretamente via Outlook sem abrir janela.")
    group_modo.add_argument("--rascunho", action="store_true", default=False,
                            help="Apenas salva o e-mail na pasta Rascunhos do Outlook.")

    args = parser.parse_args()

    # Gerenciamento de apelidos
    if args.listar_contatos:
        contacts = load_contacts()
        print("\n📇 Apelidos de Contatos Cadastrados:")
        if not contacts:
            print("  (Nenhum contato cadastrado ainda)")
        else:
            for apelido, email in contacts.items():
                print(f"  • {apelido:<15} -> {email}")
        print()
        return

    if args.adicionar_contato:
        if "=" not in args.adicionar_contato:
            sys.stderr.write("[ERRO] Formato inválido. Use: --adicionar-contato 'apelido=email@dominio.com'\n")
            sys.exit(1)
        apelido, email = args.adicionar_contato.split("=", 1)
        apelido = apelido.strip().lower()
        email = email.strip()
        contacts = load_contacts()
        contacts[apelido] = email
        save_contacts(contacts)
        print(f"✅ Apelido cadastrado: '{apelido}' -> {email}")
        return

    # Leitura do corpo do e-mail
    corpo = args.corpo
    if args.corpo_arquivo:
        caminho_corpo = os.path.abspath(args.corpo_arquivo)
        if os.path.exists(caminho_corpo):
            with open(caminho_corpo, "r", encoding="utf-8") as f:
                corpo = f.read()
        else:
            sys.stderr.write(f"[ERRO] Arquivo de corpo não encontrado: {caminho_corpo}\n")
            sys.exit(1)

    # Determina o modo (padrão é abrir se nada for especificado)
    modo = "abrir"
    if args.enviar:
        modo = "enviar"
    elif args.rascunho:
        modo = "rascunho"

    create_or_send_email(
        para=args.para,
        assunto=args.assunto,
        corpo=corpo,
        cc=args.cc,
        cco=args.cco,
        anexos=args.anexos,
        modo=modo,
        is_html=args.html
    )

if __name__ == "__main__":
    main()
