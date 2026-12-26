---
name: discord
version: 1.0.0
description: Automação e interação com o Discord via API Oficial REST (v10) e Bot Token configurado no .env, permitindo listar servidores/canais, ler histórico de mensagens, enviar textos, relatórios em anexo e Embeds ricos.
when_to_use: "When listing Discord servers/channels, reading message history, or sending messages/embeds via Discord REST API v10 (/discord)."
allowed-tools: read_file, write_file, run_command
optional: true
---

# /discord - Discord Official REST API Specialist

## Propósito
Esta skill conecta o Antigravity diretamente à **API Oficial do Discord (REST v10)** utilizando um **Bot Token** configurado no arquivo `.env`. Ao contrário do WhatsApp e Teams (que utilizam automação de navegador via CDP), o Discord opera através de chamadas HTTP ultrarrápidas, sem necessidade de navegador aberto, com suporte nativo a formatação avançada (Markdown, Embeds coloridos com campos e envio de arquivos/relatórios).

---

## Configuração Rápida (Pré-requisitos)

### 1. Criar o Bot no Discord Developer Portal (3 minutos)
1. Acesse: [https://discord.com/developers/applications](https://discord.com/developers/applications).
2. Clique em **New Application**, dê um nome (ex: `Antigravity Assistant` ou `Jarvis`) e crie.
3. No menu lateral esquerdo, vá em **Bot**:
   - Clique em **Reset Token** (ou **Copy Token**) para copiar o seu Bot Token.
   - Na seção **Privileged Gateway Intents**, marque **Message Content Intent** (necessário para ler o conteúdo textual das mensagens).
4. No menu lateral esquerdo, vá em **OAuth2 -> URL Generator**:
   - Em *Scopes*, marque: `bot`.
   - Em *Bot Permissions*, marque: `View Channels`, `Send Messages`, `Read Message History`, `Attach Files` e `Embed Links`.
   - Copie o link gerado no final da página, abra no navegador e convide o bot para o seu servidor.

### 2. Configurar o arquivo `.env`
Adicione o token obtido no arquivo `.env` na raiz do projeto:
```env
DISCORD_BOT_TOKEN=seu_bot_token_aqui
```

---

## Diretrizes e Regras Inegociáveis (MANDATORY)

1. **Localização Estrita dos Scripts:**
   - Todos os scripts permanentes desta skill residem em `.agent/skills/discord/.scripts/`.
   - `discord_client.py`: Cliente HTTP REST v10 oficial (suporte a rate limit 429, embeds e upload multipart).
   - `discord_cli.py`: CLI unificado de operações.
   - `channels.json`: Tabela de apelidos e atalhos rápidos para IDs numéricos de canais.

2. **Segurança de Credenciais:**
   - A IA **NUNCA** deve expor o valor do `DISCORD_BOT_TOKEN` nas respostas do chat.
   - As credenciais devem ser carregadas silenciosamente do `.env`.

3. **Tratamento de Encoding (UTF-8):**
   - Todas as operações forçam explicitamente `UTF-8` no Windows para prevenir erros de codificação com caracteres acentuados ou emojis.

---

## Comandos e Execução de Scripts

### 1. Verificar Conexão e Status do Bot
```powershell
python .agent/skills/discord/.scripts/discord_cli.py --status
```

### 2. Listar Servidores e Canais
```powershell
# Listar todos os canais de texto do primeiro servidor conectado
python .agent/skills/discord/.scripts/discord_cli.py --listar-canais

# Listar canais de um servidor específico por ID
python .agent/skills/discord/.scripts/discord_cli.py --listar-canais 123456789012345678
```

### 3. Gerenciar Apelidos de Canais (`channels.json`)
Evite ter que digitar IDs longos do Discord associando apelidos simples:
```powershell
# Associar o apelido 'daily' ao ID do canal
python .agent/skills/discord/.scripts/discord_cli.py --alias-adicionar daily 123456789012345678

# Associar outros canais (ex: 'alertas', 'geral', 'deploy')
python .agent/skills/discord/.scripts/discord_cli.py --alias-adicionar alertas 987654321098765432

# Listar apelidos cadastrados
python .agent/skills/discord/.scripts/discord_cli.py --alias-listar
```

### 4. Ler Mensagens Recentes de um Canal
```powershell
# Ler as últimas 10 mensagens do canal 'daily' (ou por ID)
python .agent/skills/discord/.scripts/discord_cli.py --canal daily --ler

# Ler as últimas 25 mensagens
python .agent/skills/discord/.scripts/discord_cli.py --canal daily --ler 25

# Ler e retornar em formato JSON (ideal para automações com o agente)
python .agent/skills/discord/.scripts/discord_cli.py --canal daily --ler 10 --formato json
```

### 5. Enviar Mensagens de Texto Diretas
```powershell
python .agent/skills/discord/.scripts/discord_cli.py --canal daily --enviar "Bom dia time! Iniciando apuração da daily de hoje."
```

### 6. Enviar Embeds Ricos (Cards Visuais com Cores e Campos)
```powershell
# Embed simples com título, descrição e cor
python .agent/skills/discord/.scripts/discord_cli.py --canal daily --titulo "Status da Sprint 21" --descricao "Deploy de homologação concluído com sucesso." --cor verde

# Embed completo com múltiplos campos estruturados
python .agent/skills/discord/.scripts/discord_cli.py --canal alertas `
  --titulo "🚨 Alerta de Defeito Crítico" `
  --descricao "Identificado erro 500 no processamento de lotes." `
  --cor vermelho `
  --campo "Ambiente: Produção" `
  --campo "Mantis ID: #21045" `
  --campo "Squad: Processamento"
```

*Cores amigáveis suportadas:* `azul`, `verde`, `vermelho`, `amarelo`, `laranja`, `roxo`, `cinza` ou qualquer código hexadecimal (ex: `#3498db`).

### 7. Enviar Arquivos Anexos (Relatórios, Imagens, CSVs, Prints)
```powershell
python .agent/skills/discord/.scripts/discord_cli.py --canal daily `
  --enviar "Segue o relatório executivo da sprint em anexo:" `
  --anexo "admin/termos/SISDEN/TA SISDEN sp3.html"
```

