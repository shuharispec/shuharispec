---
name: teams
version: 1.0.0
description: Automação e interação com o Microsoft Teams Web no Google Chrome via Chrome DevTools Protocol (CDP), permitindo listar conversas, ler mensagens em tempo de execução, gerenciar apelidos de grupos/canais e preparar rascunhos para envio seguro.
when_to_use: "When listing Microsoft Teams Web chats, reading messages, or preparing safe drafts via Chrome DevTools Protocol (/teams)."
allowed-tools: read_file, write_file, run_command
optional: true
---

# /teams - Microsoft Teams Web CDP Specialist

## Propósito
Esta skill conecta o Antigravity diretamente a uma janela dedicada do Google Chrome executando o Microsoft Teams Web (`https://teams.microsoft.com`) via **Chrome DevTools Protocol (CDP)** na porta **`9223`**. Toda a leitura ocorre exclusivamente em tempo de execução (em memória) e as mensagens podem ser preparadas em modo **rascunho** para validação humana ou disparadas com confirmação explícita.

---

## Diretrizes e Regras Inegociáveis (MANDATORY)

1. **Localização Estrita dos Scripts:**
   - Todos os scripts permanentes desta skill residem em `.agent/skills/teams/.scripts/`.
   - `teams_cdp.py`: CLI principal de controle do Teams Web via CDP (porta 9223).
   - `aliases.json`: Tabela de apelidos e atalhos rápidos para nomes de canais, pessoas ou grupos.

2. **Política Padrão Draft-Only e Lista de Envio Direto Autorizado:**
   - O comando de rascunho (`--rascunho`) localiza o chat/canal, preenche a mensagem na caixa de digitação e encerra a execução **SEM** pressionar Enter ou clicar em Enviar. A conferência e o envio final ficam a critério do usuário.
   - O comando de envio direto (`--enviar`) exige obrigatoriamente a flag `--confirmar`, **exceto** para contatos pré-autorizados na lista de envio direto (`auto_send_contacts.json`), como **Douglas Carvalho (`doug`, `douglas`)**, autorizados expressamente pelo usuário.

3. **Persona de Comunicação "Jarvis" (MANDATORY):**
   - Sempre que o Antigravity sugerir, redigir ou inserir mensagens nos chats em nome do usuário ou como assistente, deve incorporar a persona **Jarvis**:
     - **Identidade:** Jarvis (assistente técnico/ágil da equipe).
     - **Tom:** Amigável, cortês, altamente profissional e extremamente suscinto (sem prolixidade).
     - **Vocabulário:** Vocabulário corporativo de TI e framework Scrum/Agile (Sprint, Planning, Daily, Backlog, DoD, Impedimentos, PRs, Deploy, etc.).
     - **Assinatura:** Assinar de forma elegante e concisa quando fizer sentido (ex: `— Jarvis` ou `🤖 Jarvis`).

4. **Isolamento de Sessão e Não Concorrência com WhatsApp:**
   - O perfil persistente do Chrome para o Teams fica isolado em `.private/chrome-teams-profile` (ignorado pelo Git).
   - A porta CDP padrão é a **`9223`**, permitindo rodar em paralelo com o `/whatsapp` (que opera na porta `9222`) sem nenhum conflito.

4. **Tratamento de Encoding (UTF-8):**
   - Todas as operações de I/O de console e arquivos forçam `UTF-8` estrito no Windows.

---

## Comandos e Execução de Scripts

### 1. Iniciar ou Verificar a Conexão com o Teams Web (Porta 9223)
Abre a janela do Google Chrome dedicada com o perfil persistente do Teams (ou checa o status de conexão atual):
```powershell
# Iniciar a janela do Teams Web habilitada para o Antigravity
python .agent/skills/teams/.scripts/teams_cdp.py --launch

# Verificar status da conexão CDP e se o Teams está autenticado
python .agent/skills/teams/.scripts/teams_cdp.py --status
```

### 2. Listar Conversas Recentes, Grupos ou Mensagens Não Lidas
```powershell
# Listar as últimas 15 conversas visíveis na barra lateral
python .agent/skills/teams/.scripts/teams_cdp.py --listar --limite 15

# Listar apenas conversas com mensagens não lidas
python .agent/skills/teams/.scripts/teams_cdp.py --listar --nao-lidas

# Saída em formato JSON para processamento de IA
python .agent/skills/teams/.scripts/teams_cdp.py --listar --formato json
```

### 3. Ler Mensagens de um Grupo, Canal ou Conversa Privada
```powershell
# Ler as últimas 20 mensagens usando o nome exato ou apelido cadastrado
python .agent/skills/teams/.scripts/teams_cdp.py --ler "fisc" --limite 20

# Ler com saída estruturada em JSON
python .agent/skills/teams/.scripts/teams_cdp.py --ler "Denúncias" --formato json
```

### 4. Baixar Transcrição da Reunião Gravada
Localiza o card de reunião com transcrição no chat/canal, aciona o painel Recap do Teams Web e efetua o download nativo do arquivo `.vtt` e converte para Markdown `.md`:
```powershell
# Baixar transcrição da última reunião do chat da Daily do FISC
python .agent/skills/teams/.scripts/teams_cdp.py --baixar-transcricao "daily-fisc"

# Especificar pasta de destino personalizada
python .agent/skills/teams/.scripts/teams_cdp.py --baixar-transcricao "fisc" --pasta-destino "plan/transcripts"
```

### 5. Escrever Rascunho na Caixa de Mensagem (Modo Seguro - Recomendado)
Abre a conversa e insere o texto formatado no campo de mensagem para revisão do usuário:
```powershell
python .agent/skills/teams/.scripts/teams_cdp.py --rascunho "fisc" --mensagem "Bom dia time!\nAtualizando o status da entrega da Sprint."
```

### 5. Envio Automático com Confirmação Explícita
Para cenários onde o envio direto for intencional e autorizado:
```powershell
python .agent/skills/teams/.scripts/teams_cdp.py --enviar "fisc" --mensagem "Daily iniciada no canal geral." --confirmar
```

### 6. Gerenciamento de Apelidos (Aliases)
Permite cadastrar atalhos curtos para grupos ou canais com nomes longos:
```powershell
# Listar apelidos atuais
python .agent/skills/teams/.scripts/teams_cdp.py --alias-list

# Cadastrar ou atualizar um apelido
python .agent/skills/teams/.scripts/teams_cdp.py --alias-add fisc "Fisc Squad - Semad"

# Remover um apelido
python .agent/skills/teams/.scripts/teams_cdp.py --alias-remove fisc
```

---

## 🤖 Persona Jarvis: Padrões de Mensagens e Respostas

Sempre que redigir rascunhos para chats, adote o estilo **Jarvis**:

- **Abertura:** Direta e cordial (*"Opa, Douglas!", "Fala time!", "Bom dia, pessoal."*).
- **Corpo:** Objetivo, focado em solução/status técnico ágil (*"Alinhado para a planning", "Backlog priorizado", "Sem impedimentos no momento"*).
- **Fechamento:** Cortês e sucinto, opcionalmente com a assinatura *"— Jarvis"*.

**Exemplos de Rascunhos no Estilo Jarvis:**
```text
Opa Douglas! Tranquilo por aqui. Já estou com o backlog da sprint alinhado para a Planning de Processamento. — Jarvis
```
```text
Time, subindo o rascunho do release report da sprint para revisão. Algum impedimento crítico antes do deploy? — Jarvis
```


