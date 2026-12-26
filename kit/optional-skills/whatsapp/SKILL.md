---
name: whatsapp
version: 1.0.0
description: Automação e interação com o WhatsApp Web no Google Chrome local via Chrome DevTools Protocol (CDP), permitindo listar conversas, ler mensagens, baixar/transcrever áudios nativamente e preparar rascunhos de texto e áudio TTS para envio manual.
when_to_use: "When listing WhatsApp Web chats, reading/transcribing messages, or preparing safe drafts via Chrome DevTools Protocol (/whatsapp)."
allowed-tools: read_file, write_file, run_command
optional: true
---

# /whatsapp - WhatsApp Web CDP Specialist

## Propósito
Esta skill conecta o Antigravity diretamente a uma janela local do Google Chrome rodando o WhatsApp Web via **Chrome DevTools Protocol (CDP)** na porta `9222`. Toda a leitura ocorre exclusivamente em tempo de execução (em memória) e toda escrita é restrita à preparação de **rascunhos** na caixa de mensagem para envio manual humano.

## Diretrizes e Regras Inegociáveis (MANDATORY)

1. **Localização Estrita dos Scripts:**
   - Todos os scripts permanentes desta skill residem em `.agent/skills/whatsapp/.scripts/`.
   - `whatsapp_cdp.py`: CLI principal de gerenciamento da janela CDP, listagem de conversas, leitura de mensagens e preenchimento de rascunhos.
   - `contacts.json`: Base de atalhos/apelidos para nomes de contatos ou grupos frequentes.

2. **Proibição Absoluta de Disparo Automático (Draft-Only Policy):**
   - **JAMAIS** envie mensagens automaticamente. O script não possui e não deve possuir rotina que pressione a tecla `Enter` final ou clique no botão `Enviar`.
   - Toda escrita via `--rascunho` deve apenas abrir a conversa correspondente, preencher o texto na caixa de digitação do WhatsApp Web e encerrar, deixando a conferência e o clique de envio 100% no controle do usuário.

3. **Privacidade e Execução em Memória:**
   - As conversas e mensagens lidas devem ser exibidas apenas na saída padrão (`stdout` em UTF-8) durante a execução. Não grave históricos de conversas em disco, a menos que o usuário solicite explicitamente em um comando pontual.
   - O perfil persistente do navegador com a sessão logada do WhatsApp Web fica isolado em `.private/chrome-whatsapp-profile` (ignorado pelo Git).

4. **Tratamento de Encoding (UTF-8):**
   - Toda leitura e saída no terminal utiliza estritamente `UTF-8`.

---

## Comandos e Execução de Scripts

### 1. Iniciar ou Verificar a Janela do WhatsApp Web (CDP Porta 9222)
Abre a janela dedicada do Google Chrome com a porta `9222` ativa e sessão persistente (ou verifica se já está aberta e autenticada):
```powershell
# Iniciar a janela do WhatsApp Web habilitada para o Antigravity
python .agent/skills/whatsapp/.scripts/whatsapp_cdp.py --launch

# Verificar status da conexão CDP e se o WhatsApp Web está carregado
python .agent/skills/whatsapp/.scripts/whatsapp_cdp.py --status
```

### 2. Listar Conversas Recentes ou Não Lidas
```powershell
# Listar as últimas 15 conversas visíveis na barra lateral
python .agent/skills/whatsapp/.scripts/whatsapp_cdp.py --listar --limite 15

# Listar apenas conversas com mensagens não lidas
python .agent/skills/whatsapp/.scripts/whatsapp_cdp.py --listar --nao-lidas
```

### 3. Ler Mensagens de uma Conversa (Contato ou Grupo)
```powershell
# Ler as últimas 20 mensagens de um contato, grupo ou apelido
python .agent/skills/whatsapp/.scripts/whatsapp_cdp.py --ler "Nome do Contato ou Grupo" --limite 20

# Ler e baixar mensagens de áudio para análise/transcrição nativa no Antigravity
python .agent/skills/whatsapp/.scripts/whatsapp_cdp.py --ler "fisc" --baixar-audios --formato json
```

### 4. Escrever Rascunho de Texto (Envio Manual)
```powershell
# Abre a conversa e digita o rascunho no campo de texto (SEM ENVIAR)
python .agent/skills/whatsapp/.scripts/whatsapp_cdp.py --rascunho "Nome do Contato ou Grupo" --mensagem "Olá pessoal,\nSegue atualização da sprint."
```

### 5. Preparar Mensagem de Voz (PTT) via TTS (Envio Manual ou Direto)
```powershell
# Gera mensagem de voz PTT nativa com onda sonora (padrão: Mariana / pt-BR-ThalitaMultilingualNeural)
python .agent/skills/whatsapp/.scripts/whatsapp_cdp.py --rascunho-audio "fisc" --mensagem "Oi pessoal, vi os chamados aqui e já estamos alinhando."

# Envio direto PTT (sem parar na tela de prévia)
python .agent/skills/whatsapp/.scripts/whatsapp_cdp.py --rascunho-audio "fisc" --mensagem "Tudo certo por aqui." --enviar-excecao

# Enviar no formato de faixa de áudio (fone de ouvido laranja)
python .agent/skills/whatsapp/.scripts/whatsapp_cdp.py --rascunho-audio "fisc" --mensagem "Segue áudio de apoio." --como-audio

# Outras vozes disponíveis
python .agent/skills/whatsapp/.scripts/whatsapp_cdp.py --rascunho-audio "fisc" --mensagem "Atualização concluída." --voz "pt-BR-FranciscaNeural"
python .agent/skills/whatsapp/.scripts/whatsapp_cdp.py --rascunho-audio "fisc" --mensagem "Atualização concluída." --voz "pt-BR-AntonioNeural"

# Anexar um arquivo de áudio já existente em disco como rascunho
python .agent/skills/whatsapp/.scripts/whatsapp_cdp.py --rascunho-audio "fisc" --audio-file ".temp/whatsapp-audios/meu_audio.mp3"

# Apenas sintetizar o áudio localmente em .temp/whatsapp-audios/ sem abrir o WhatsApp
python .agent/skills/whatsapp/.scripts/whatsapp_cdp.py --gerar-audio-apenas "Mensagem para conferência." --voz "pt-BR-AntonioNeural"
```

### 6. Gerenciar Apelidos de Contatos/Grupos
```powershell
# Listar apelidos cadastrados
python .agent/skills/whatsapp/.scripts/whatsapp_cdp.py --listar-contatos

# Cadastrar novo apelido para um grupo ou contato
python .agent/skills/whatsapp/.scripts/whatsapp_cdp.py --adicionar-contato "fisc=FISC - Alinhamento"
```

