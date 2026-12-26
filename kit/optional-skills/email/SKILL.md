---
name: email
version: 1.0.0
description: Automação e interação com o Outlook Desktop via MAPI COM (leitura, busca, download de anexos, criação de rascunhos, composição visual e envio).
when_to_use: "When reading, searching, drafting, or sending emails via Outlook Desktop MAPI COM on Windows (/email)."
allowed-tools: read_file, write_file, run_command
optional: true
---

# /email - Outlook MAPI COM Specialist

## Propósito
Esta skill fornece ferramentas e padrões para interagir diretamente com o Microsoft Outlook Desktop rodando no Windows através da interface MAPI COM (`win32com.client`), dispensando a necessidade de credenciais ou tokens em texto plano.

## Diretrizes e Regras (MANDATORY)

1. **Localização Estrita dos Scripts:**
   - Todos os scripts desta skill residem obrigatoriamente na pasta oculta `.agent/skills/email/.scripts/`.
   - `send_outlook_email.py`: Responsável por composição, rascunhos, exibição (`Display`) e envio de e-mails.
   - `read_outlook_emails.py`: Responsável por leitura, filtros, extração de texto/HTML e download de anexos.
   - `contacts.json`: Base de atalhos e apelidos de contatos corporativos.

2. **Segurança Anti-Disparo Acidental (Display First):**
   - **Por padrão**, a composição de novos e-mails deve abrir a janela nativa do Outlook na tela (`.Display()`) para conferência humana antes do envio.
   - O disparo automático sem janela (`--enviar`) só deve ser executado se o usuário solicitar explicitamente "enviar diretamente" ou "disparar".
   - Se a intenção for apenas guardar a mensagem para depois, usar `--rascunho`.

3. **Gerenciamento de Apelidos de Contatos:**
   - Suporta nomes curtos mapeados em `contacts.json` (ex: `fisc`, `time`).
   - O script resolve apelidos para os respectivos e-mails tanto no campo `Para` quanto em `CC` e `CCO`.
   - Novos apelidos podem ser cadastrados via `--adicionar-contato "apelido=email"`.

4. **Tratamento de Encoding e Caracteres:**
   - Toda comunicação de terminal e arquivo utiliza estritamente codificação `UTF-8`.

---

## Comandos e Execução de Scripts

### 1. Criar e Exibir E-mail no Outlook (Padrão)
Abre a janela de composição do Outlook com o e-mail pré-preenchido pronto para revisão:
```powershell
python .agent/skills/email/.scripts/send_outlook_email.py --para "fisc" --assunto "Alinhamento Sprint" --corpo "Olá time,\n\nSegue o alinhamento da sprint."
```

### 2. Salvar como Rascunho no Outlook
```powershell
python .agent/skills/email/.scripts/send_outlook_email.py --para "cliente@dominio.com" --assunto "Proposta" --corpo "Texto..." --rascunho
```

### 3. Enviar Diretamente em Segundo Plano
```powershell
python .agent/skills/email/.scripts/send_outlook_email.py --para "fisc" --assunto "Aviso Urgente" --corpo "Mensagem..." --enviar
```

### 4. Anexar Arquivos
```powershell
python .agent/skills/email/.scripts/send_outlook_email.py --para "fisc" --assunto "Relatório" --corpo "Segue anexo" --anexos "caminho/arquivo.pdf" "caminho/dados.xlsx"
```

### 5. Ler e Buscar E-mails na Caixa de Entrada
```powershell
# Exibir resumo em tabela dos últimos 3 dias
python .agent/skills/email/.scripts/read_outlook_emails.py --dias 3 --formato tabela

# Buscar e-mails não lidos de um remetente específico
python .agent/skills/email/.scripts/read_outlook_emails.py --filtro-de "fisc" --somente-nao-lidos

# Buscar e-mails por assunto e salvar resultado em JSON
python .agent/skills/email/.scripts/read_outlook_emails.py --filtro-assunto "Relatório" --saida "temp_emails.json"
```

### 6. Gerenciar Apelidos de Contatos
```powershell
# Listar apelidos
python .agent/skills/email/.scripts/send_outlook_email.py --listar-contatos

# Adicionar ou atualizar apelido
python .agent/skills/email/.scripts/send_outlook_email.py --adicionar-contato "coordenacao=gestor@meioambiente.mg.gov.br"
```
