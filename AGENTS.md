# AGENTS.md - Mapa rápido do Jarvis Híbrido (`C:\J.A.R.V.I.S`)

Guia enxuto para agentes economizarem tokens antes de explorar o repositório.

## 1. Regras do projeto (ler primeiro)
- **Documentos:** `README.md` (página pública e instalação), `LEIA-ME.md` (uso e manutenção), `CLONAGEM-DE-VOZ.md` (voz) e este `AGENTS.md` (mapa para agentes).
- **Usuário:** não é programador. Responder sempre em **português simples**, sem jargão técnico desnecessário.
- **Histórico = git:** antes de uma mudança grande, faça um `git commit` no repositório (é ele que guarda o histórico; para desfazer use `git restore`/`git checkout`). Não crie `.bak` nem cópias dentro do projeto; se for mesmo preciso um backup fora do git, ele vai para `%USERPROFILE%\Downloads\backup-jarvis\AAAA-MM-DD-motivo\`. Isso vale também para `C:\OPEN-JARVIS-VOZ-CLONADA`.
- **Arquivos pesados (NÃO ler inteiros para não gastar tokens):**
  - `assets/rosto/rosto.glb` (~2 MB) e `assets/rosto/pele.jpg` (~230 KB) - modelo 3D e textura do rosto, arquivos binários normais; não precisa abrir.
  - `assets/rosto-holo/robo_face.glb` (~15 MB, rosto holográfico legado, não carregado pelo avatar atual) e `src/renderer/rosto-holo/index.html` (~80 KB, shaders e lógica inline): não precisa abrir inteiros.
  - `src/renderer/avatar-orbe.js` (~414 KB).
  - src/renderer/avatar-novo/index.html (~466 KB), src/renderer/avatar-novo/s1.js (~628 KB) e src/renderer/avatar-novo/layers/*.png (camadas do reator): não precisa abrir inteiros.
  - `src/renderer/vendor/` (`three.min.js` `147`, `GLTFLoader.js`, `OrbitControls.js`).
- **Documentos antigos de andamento removidos (15/12/2026):** `ANDAMENTO-PAINEL.md`, o `LEIA-ME-AGENTE.md` da voz clonada e o antigo `app.js` do renderer. Este arquivo é o único guia vivo de andamento; o `LEIA-ME.md` só explica instalar e usar. Cópias de segurança: `%USERPROFILE%\Downloads\backup-jarvis\` (fora do repositório).
- **Guias sempre em dia:** a cada etapa da melhoria da arquitetura (arquivo criado, movido, renomeado ou removido), atualizar no mesmo trabalho: a tabela "Onde mexer" e a seção 2 deste arquivo, a seção "Estrutura dos arquivos" do `LEIA-ME.md` e a lista de testes/comandos. Só considerar a etapa concluída depois disso.

## 2. Arquitetura em 30 segundos
- **App Electron (`electron ^45.0.0`, entrada `src/main/main.js`)**: serve `src/renderer/` via protocolo `app://jarvis/`.
- **Conversa por voz (`src/main/gemini.js`)**: Gemini Live (`gemini-4-live`) escuta o microfone e gera texto (`said` / `outputTranscription`).
- **Voz do Jarvis:** `src/main/voz-clonada.js` mantém o XTTS local na porta `8130` (PCM 16-bit, 24 kHz mono); `src/main/voz-api.js` integra Fish Audio (`s2.1-pro-free`) e ElevenLabs (`eleven_multilingual_v2`) por streaming PCM 24 kHz. O menu de contexto **??? Voz do Jarvis** seleciona Gemini, XTTS, Fish ou ElevenLabs; **?? Configurar APIs de Voz.** abre os campos das chaves e IDs, e **Testar voz** reproduz uma prévia. Chaves Fish/Eleven ficam no `settings.json` protegidas por `safeStorage`/DPAPI e nunca saem em `publicView()`.
- Modelo treinado ativo em `C:\OPEN-JARVIS-VOZ-CLONADA\voz-xtts\modelo-treinado\modelo_passo168.pth`; cópia sanitizada do servidor no repositório em `voz-clonada/servidor-voz.py`. Guia de voz: `CLONAGEM-DE-VOZ.md`. O código procura primeiro a pasta nova `C:\JARVIS-HIBRIDO-VOZ-CLONADA` e usa a antiga `C:\OPEN-JARVIS-VOZ-CLONADA` como reserva (nesta máquina a instalada ainda é a antiga).
- **Separação de GPU:** O servidor XTTS roda na **RTX 4060**; o app Electron roda na GPU integrada configurada no Windows para não disputar VRAM/CUDA com a fala. `main.js` ativa switches contra throttling/oclusão (`CalculateNativeWinOcclusion`, `disable-renderer-backgrounding`, `disable-backgrounding-occluded-windows`, `disable-background-timer-throttling`). Reforço no código: `main.js` usa `app.commandLine.appendSwitch('force_low_power_gpu')` e o rosto pede `powerPreference: 'low-power'`; no Windows, `C:\J.A.R.V.I.S\node_modules\electron\dist\electron.exe` está em `GpuPreference=1` (economia de energia = placa integrada).
- **8 Cérebros (5 contas Claude no navegador interno + ChatGPT no Chrome externo + OpenCode local + Gemini para imagens) + Zero-RAM em repouso (`src/main/cerebros.js`, `src/renderer/navegador.js`, `src/main/cerebro-opencode.js`):**
  - Web interno (menu **?? Cérebro**): `claude` (`persist:jarvis-claude`, padrão `PADRAO = 'claude'`), `claude-2` (`persist:jarvis-claude-2`), `claude-3` (`persist:jarvis-claude-3`), `claude-4` (`persist:jarvis-claude-4`) e `claude-5` (`persist:jarvis-claude-5`) - rótulos "Claude (conta 1)" a "Claude (conta 5)".
  - Local: `opencode` (`tipo: 'opencode'`, `local: true`, sem partição nem `<webview>`; usa o servidor/modelo configurado no OpenCode Desktop, ex.: DeepSeek).
  - **1 `<webview>` por vez (conta selecionada sempre carregada):** ao iniciar ou trocar para uma conta web (`claude*`), `escolherCerebro()` já pré-carrega seu `<webview>` e mantém `#navegador` invisível com `.oculto` (`opacity: 0; pointer-events: none`) em vez de `display: none` (que derrubava o `WebFrame` e causava falhas de entrega). As demais contas ficam desmontadas (`0 MB` de RAM), **Liberar RAM do cérebro atual** desmonta manualmente, e o `gemini` (Nano Banana) continua desmontando ao fechar. Logins ficam salvos em disco nas partições `persist:*`. Com OpenCode selecionado, o painel do navegador fecha e **Liberar RAM** só informa que ele roda local.
  - HUD: painel `#pn-cerebro` (`avatar-paineis.js`, `avatar-rosto.css`) mostra logo/cor por `data-tipo` (`claude`, `chatgpt`, `opencode` = baleia DeepSeek) e dica "Clique para abrir o navegador" (web) ou "Clique para ver a última conversa" (OpenCode); clique abre o navegador (web) ou mostra no painel de resultado do OpenCode, fixo e sem contagem (`resultado:abrir`), o resultado da última tarefa; se ainda não houve tarefa nesta execução do Jarvis, mostra a última conversa salva no OpenCode (da sessão do Jarvis ou, se ela não tiver resposta em texto, da sessão mais recente); sem servidor ou sem conversa, o próprio painel explica.
- **Executor local (`src/main/desktop-commander.js`):** Desktop Commander (`@wonderwhy-er/desktop-commander remote`) iniciado direto pelo `node.exe` a partir do cache `_npx`/npm (sem PowerShell extra; fallback PowerShell só se não houver cache) ao ativar a conversa.
- **Vigia de janela (`src/main/vigia-janela.js` + `janela-frente.ps1`):** só roda quando *Sempre no topo* (`alwaysOnTop`) está desligado e o orbe visível (polling `1500 ms`), zerando processos PowerShell no uso padrão.
- **Segurança dos pedidos (`src/main/seguranca.js`):** todo pedido ao cérebro (Claude web, ChatGPT CDP ou OpenCode) passa por `limparPedido` (remove senhas, tokens e chaves, limite de 12000 caracteres).
- **Conversa entre o `main.js` e a página do cérebro (web):** o main envia `cerebro-pedido` (e `cerebro-cancelar`); a página responde por `cerebro:trecho` (frases para falar na hora) e `cerebro:resultado` (texto final). Nomes expostos em `src/preload/orb.js` (`cerebroTrecho`, `cerebroResultado`). O main também envia `cerebro-cancelar` (id): o `navegador.js` para a espera na página, aperta o botão de parar do site e libera a fila. A espera também falha rápido com aviso em português quando a conta está sem login (página de login) ou o plano atingiu o limite de uso, ou se o site não começa a responder em 20 s. Aqui "chatgpt" não é atendido por esse fluxo; usa o módulo CDP externo.
- **ChatGPT no Chrome externo (`src/main/chatgpt-cdp.js`):** quando `cerebro === 'chatgpt'`, `pedirAoCerebro` usa `playwright-core` via CDP em `127.0.0.1:9222`; inicia/reutiliza o Chrome com `C:\\J.A.R.V.I.S\\chrome-perfil`, confere que a porta pertence a esse perfil, traz a janela para frente, envia o prompt e captura a resposta final. Não conecta ao Chrome pessoal. A conversa/aba é reaproveitada; login inicial é manual. `test/chatgpt-cdp.test.js` valida conexão, foco, envio e captura.
- **Cérebro OpenCode local (`src/main/cerebro-opencode.js`):** com `cerebro === 'opencode'`, `pedirAoCerebro` não manda nada ao renderer: a ponte reaproveita a sessão "Jarvis" salva em `sessionId` (se der 404, cria outra em `workdir || os.homedir()`), serializa um pedido por vez em fila e chama `opencode.prompt(sessionId, texto, { onPermission: askPermission, signal })`. Permissões abrem diálogo nativo com **Negar** (padrão) e **Permitir uma vez**; cancelar (Esc/botão) dispara `AbortSignal` ? `opencode.abort(sessionId)` (turno interrompido no servidor). A resposta final volta pelo mesmo caminho de `delegate` (voz clonada ou Gemini); não há leitura direta frase a frase. Ao concluir, `info.arquivos` recebe `opencode.diff(id)` e o `delegate` envia `task-result` (task, texto até 6000 caracteres, arquivos) para o painel de resultado no orbe (mesmo tamanho do painel do navegador; na exibição automática dura 12 s com barra e segundos, fechando com clique ou `Esc`; via `resultado:estado`/`resultado:link`/`resultado:copiar`/`resultado-fechar`); o main guarda o último resultado em `ultimoResultadoOpenCode` e o clique no `#pn-cerebro` com OpenCode ativo o reabre (`resultado:abrir`) com `semTimer: true` - fixo na tela, sem contagem, fechando só com clique ou `Esc`. Sem resultado nesta execução, `resultado:abrir` chama `cerebroOpencode.conversaAnterior()` (sessão de `sessionId`; se ela não tiver resposta em texto ou der 404, a sessão mais recente de `listSessions({ allowStart: false })`), monta o painel com `tag: "ÚLTIMA CONVERSA"`, pedido, linha `info` (título da sessão e data/hora), texto e `diff`; sem servidor ou sem conversa, abre o mesmo painel com um aviso explicativo. Com o OpenCode ativo, o menu do botão direito mostra **?? Nova sessão no OpenCode** (`cerebroOpencode.novaSessao()`) e **??? Sessões do OpenCode** (`opencode.listSessions()` com timeout de 2 s; clicar grava `sessionId`). `workdir` é editável em Configurações ? OpenCode (diálogo `settings:pick-folder`); mudar `workdir` ou `serverUrl` zera `sessionId`.
- **OpenCode (`src/main/opencode.js`):** cliente HTTP do servidor local (descoberta por `service.json`/portas, Basic auth, fallback CLI `service start` / `serve --port 4097`). Fala API v2 (`/api/...`) e v1 (`/session...`): `connect`, `listSessions({ allowStart })`, `ultimaConversa(sessionId)` (última resposta em texto + pedido que a originou, v2 e v1, sem iniciar o servidor), `createSession`, `prompt`/`runPrompt` (poll de mensagens e permissões), `handlePermissions`, `abort`, `diff`. Usado no cérebro local, no token de voz do Gemini (modo *Automático*/*Pelo OpenCode*) e no botão "Testar OpenCode". O `src/renderer/painel.js`/`painel.css` é o painel de resultado do cérebro OpenCode (mesmo visual do app antigo).
- **Organização do `main.js`:** ele só coordena (janela, menu, IPC, ponte com o cérebro); lógica isolada vive em módulos próprios (`seguranca`, `desktop-commander`, `captura-tela`, `vigia-janela`, `chatgpt-cdp`), criados por funções `criarXxx({...})` que recebem `log`, `toOrb` etc.
- **Avatar e Painel de Controle (estado atual):** `avatar-rosto.html` carrega `avatar-orbe.js`, `avatar-sintetizador.js` e `avatar-reator.js`. Os painéis HUD flutuantes estão ATIVOS (ver "Estado em 27/12/2026" no fim). O ícone da bandeja abre o Painel de Controle (`main.js` ? `openAvatarEditor()` ? `avatar-novo/index.html?editor=1`). A mesma página é usada dentro do reator (`avatar-reator.js` ? `avatar-novo/index.html`), mas os controles de edição são ocultados no modo incorporado (`html:not(.editor-mode)`). LEDs, cores, visibilidade, rotação e escalas são editados por `s1.js` e salvos em `localStorage` (`ajustes.js` semeia os padrões somente na primeira execução); como editor e reator usam a mesma origem `app://jarvis`, os ajustes salvos são carregados pelo reator na próxima inicialização do Jarvis. O botão SALVAR grava; reiniciar o app aplica no avatar.

## 3. Onde mexer (mapa direto de arquivos)
| Assunto | Arquivos |
|---|---|
| Documentação pública e imagens do README | `README.md`, `LEIA-ME.md`, `CLONAGEM-DE-VOZ.md`, `PAPEL-DE-PAREDE.md`, `llms.txt`, `LICENSE` (MIT), `docs/` (logo, capa, captura do Jarvis ativado, papel de parede) |
| Ciclo do app, IPC, menu, atalhos (`Ctrl+Shift+J`), ponte com os cérebros | `src/main/main.js`, `src/preload/orb.js` |
| ChatGPT no Chrome externo (CDP, perfil dedicado, envio/captura) | `src/main/chatgpt-cdp.js`, `src/main/main.js`, `test/chatgpt-cdp.test.js` |
| Filtro de senhas/tokens dos pedidos (testes em `test/seguranca.test.js`) | `src/main/seguranca.js` |
| Desktop Commander (iniciar, parar, console de diagnóstico) | `src/main/desktop-commander.js` |
| Botão Ver tela (captura, salva o print em `Imagens\Screenshots` como `Jarvis tela ....jpg` e envia ao **cérebro**; o Gemini não vê a imagem) | `src/main/captura-tela.js` |
| Vigia de janela coberta (poupa CPU/GPU) | `src/main/vigia-janela.js`, `src/main/janela-frente.ps1` |
| Lista de cérebros (ChatGPT externo, 5 contas Claude, `opencode` local e `gemini`)  | `src/main/cerebros.js` |
| Ponte do cérebro local OpenCode (sessão "Jarvis", fila, permissões, cancelamento) | `src/main/cerebro-opencode.js`, `src/main/opencode.js` |
| Automação Claude, painel lateral, Zero-RAM (web) | `src/renderer/navegador.js`, `src/renderer/navegador.css` |
| Painel de resultado do cérebro OpenCode local (12 s na exibição automática; fixo ao reabrir pelo HUD; `tag`/`info` opcionais para a última conversa; copiar e links) | `src/renderer/painel.js`, `src/renderer/painel.css`, `src/renderer/orb.html`, `src/main/main.js`, `src/preload/orb.js` |
| Painel do Cérebro horizontal (ativo) | `avatar-paineis.js`, `avatar-rosto.css`, `avatar-orbe.js` (em src/renderer) |
| Painéis HUD e painel vertical dos 8 cérebros | `avatar-paineis.js`, `painel-cerebros.js`, `painel-cerebros.css`, `avatar-rosto.html` (em src/renderer) |
| Gemini Live WebSocket e personalidade | `src/main/gemini.js`, `src/main/personalidade.js`, `src/main/voices.js`, `src/main/opencode.js` (token de voz e tarefas do cérebro OpenCode) |
| Voz clonada local XTTS (cliente Node + fila/streaming) | `src/main/voz-clonada.js` |
| APIs de voz Fish Audio / ElevenLabs (streaming PCM + prévia de teste) | `src/main/voz-api.js` |
| Voz clonada (servidor Python XTTS / GPU) | `C:\OPEN-JARVIS-VOZ-CLONADA\voz-xtts\servidor-voz.py` (cópia sanitizada: `voz-clonada/servidor-voz.py`; a pasta nova `C:\JARVIS-HIBRIDO-VOZ-CLONADA` tem prioridade quando existe) |
| Reprodução PCM, microfone e UI principal do orbe | `src/renderer/orb.html`, `src/renderer/orb.js`, `src/renderer/pcm-worklet.js` |
| Dados dos antigos painéis HUD (backend mantido, sem cartões flutuantes na interface) | `src/main/painel-server.js`, `src/renderer/avatar-paineis.js` |
| Painel de Controle pela bandeja (LEDs, cores, visibilidade, rotação e escala; SALVAR em localStorage; reiniciar para aplicar) | `src/main/main.js`, `src/renderer/avatar-novo/index.html`, `src/renderer/avatar-novo/ajustes.js`, `src/renderer/avatar-novo/s1.js`, `src/renderer/avatar-reator.js` |
| Reator em camadas (visual, transição de brilho, desmontar) | `src/renderer/avatar-reator.js`, `src/renderer/avatar-novo/index.html`, `src/renderer/avatar-novo/ponte.js`, `src/renderer/avatar-novo/transicao.js`, `src/renderer/avatar-rosto.css` |
| Rosto holográfico legado (não carregado pelo avatar atual) | src/renderer/rosto-holo/index.html, ssets/rosto-holo/robo_face.glb |
| Botão Ver tela / cancelar / mudo | `src/renderer/tela.js`, `src/renderer/tela.css` |
| Configurações (inclui pasta de trabalho do OpenCode) e armazenamento cifrado (DPAPI) | `src/main/settings.js`, `src/renderer/settings.html`, `src/renderer/settings.js`, `src/preload/settings.js` |

## 4. Comandos de verificação
```powershell
node test/run.js
node test/chatgpt-cdp.test.js
node test/cerebro-opencode.test.js
node test/pedido-imagem.test.js
node test/modo-imagem.test.js
node test/voz-clonada.test.js
node test/seguranca.test.js
node test/gravacoes.test.js
node test/simula-fala-direta.js
node --check <caminho-do-arquivo.js>
# HUD: conferir sintaxe e testar manualmente ligar/desligar, opacidade, dados e arraste
node --check src/renderer/avatar-paineis.js
node --check src/renderer/painel-cerebros.js
```

## Modo imagem (Gemini / Nano Banana)
- Cérebro `gemini` (`cerebros.js`): site `gemini.google.com` em `<webview>`, partição `persist:jarvis-gemini`, login Google manual. Sem API e sem salvamento automático.
- Entrada: menu do botão direito ou pedido de imagem reconhecido em `src/main/pedido-imagem.js`.
- `main.js`: o cérebro anterior fica em `cerebroAnterior` (settings) e volta ao fechar o painel ou na próxima abertura. Fechar o painel cancela o pedido em andamento.
- `navegador.js`: o webview do Gemini é desmontado ao fechar; se outro cérebro web estiver respondendo, o Gemini espera (há um só webview).
- Menu **Trocar cérebro** do HUD (`#cb-menu`): sem a opção Gemini desde 16/12/2026. O cartão Nano Banana (`#pn-nanobanana`) abre o Gemini no Chrome; o cérebro `gemini` dentro do app continua só pelo menu do botão direito e por pedido de imagem.



## Atualização de estado - 26/12/2026 (sessão de ajustes visuais)

### Menu de contexto e remoção dos painéis HUD antigos
- O botão direito dentro do iframe do avatar é tratado em `src/renderer/avatar-orbe.js`: o evento `contextmenu` é cancelado e encaminhado à janela pai por `postMessage({ __jarvis_menu: 1 })`.
- `src/renderer/orb.js` recebe essa mensagem e chama `api.menu()`; `src/preload/orb.js` encaminha para o IPC `orb:menu`, tratado no processo principal em `src/main/main.js`.
- O clique do botão direito na própria janela principal também é tratado em `orb.js`. Ao investigar falha do menu, conferir a cadeia completa iframe ? postMessage ? orb.js ? preload ? main, sem remover os dois caminhos.
- A antiga alternância dos cartões HUD foi retirada da cadeia ativa. Os cartões antigos não devem ser reativados nem recriados como janelas flutuantes sem pedido explícito.
- Em `src/renderer/orb.html` foram retirados o link para `painel.css`, o elemento HTML antigo `#painel` de resultado e o carregamento de `painel.js`. Esses recursos podem continuar no repositório como legado, mas não são carregados por essa página principal. Não confundir esse painel antigo com o Painel de Controle do reator.
- Em `avatar-rosto.css` foram retiradas regras do HUD antigo. `avatar-paineis.js` permanece como código legado e não deve ser incluído em `avatar-rosto.html`.

### Controle de intensidade dos LEDs
- O controle por camada está em `src/renderer/avatar-novo/led-intensity.js`; é incluído por `avatar-novo/index.html` e grava os valores nas configurações do Painel de Controle.
- A animação de voz das camadas 1 e 2 em `avatar-novo/s5.js` lê a variável CSS `--led-intensity`. Os efeitos de voz das camadas 3 e 7 também usam essa variável no CSS inline de `index.html`.
- Preservar os ajustes individuais salvos e testar tanto o controle deslizante quanto o brilho durante escuta/fala. Não substituir os valores salvos pelos padrões ao abrir o editor.

### Estado de validação e pendências
- Em 26/12/2026, verificações de sintaxe JavaScript e `node test/run.js` passaram após as alterações descritas acima.
- Isso confirma testes automatizados/sintaxe, **não** confirma que o menu, os LEDs ou a ausência de sombras estejam visualmente corretos no aplicativo aberto.
- Foi observado um processo Electron iniciado de `C:\\J.A.R.V.I.S` às 15:40 de 26/12/2026, após os horários de gravação dos arquivos principais (15:26-15:33). Mesmo assim, o usuário relatou que as mudanças não estavam aparecendo. A causa ainda não foi identificada; não declarar resolvido. Investigar carregamento/instância/iframe e conferir a tela real antes de novas alterações.
- O painel de resultado antigo foi removido do HTML da janela principal, mas se ainda houver sombra, identificar primeiro o elemento/estilo que a produz; não fazer remoções amplas por suposição.
- O usuário pediu que este guia seja atualizado para orientar outros agentes. Antes de continuar, ler `git status`: há mudanças locais de código e documentação ainda sem commit. Preservá-las; não usar `git reset`, checkout amplo ou limpeza automática.
- Backup dos dois guias antes desta atualização: `%USERPROFILE%\\Downloads\\backup-jarvis\\2026-12-26-atualizacao-guias\\`.

## Estado em 27/12/2026 (substitui o que foi dito antes sobre os HUD)
- Os painéis HUD estão ativos e funcionando (confirmado pelo usuário).
- Painel vertical `#pn-cerebros` (`painel-cerebros.js` e `.css`): 8 cérebros com ícones, moldura da Temperatura, entrada igual ao painel horizontal. Gemini nele abre no navegador externo.
- Submenu "Painéis" no menu do orbe (`main.js`) mostra ou esconde cada painel (`paineisOcultos`).
- Não alterar o painel Temperatura sem pedido do usuário.

## Estado em 28/12/2026 — painel do OpenCode com a última conversa
- Com o OpenCode ativo, o segundo clique no painel do cérebro (horizontal `#pn-cerebro` ou vertical `#pn-cerebros`, ambos via `__jarvis_abrir_cerebro` -> `navegador.js` -> `resultado:abrir`) agora sempre abre o painel: (1) se há resultado de tarefa nesta execução do Jarvis, reabre como antes; (2) senão, mostra a última conversa salva no OpenCode — da sessão de `sessionId`; se ela não tiver resposta em texto ou der 404, da sessão mais recente de `listSessions({ allowStart: false })` que tenha resposta; (3) sem conversa ou sem servidor, o painel abre com um aviso explicativo em vez do toast "Ainda não há resultado do OpenCode".
- `opencode.ultimaConversa(sessionId)` lê a última mensagem `assistant` com parte `text` (ignora `reasoning`) e o último `user` antes dela; funciona com API v2 e v1. `cerebro-opencode.conversaAnterior()` escolhe a sessão; `painelUltimaConversaOpenCode()` em `main.js` monta o painel (`tag: "ÚLTIMA CONVERSA"`, `task`, `info` com título e data/hora, `text`, `files` do `diff` com tempo limite curto).
- `orb.html`/`painel.js`/`painel.css` aceitam `tag` e `info` opcionais; o padrão do painel automático continua `RESULTADO` e sem linha de origem. A dica do painel horizontal do OpenCode virou "Clique para ver a última conversa".
- Verificação: `node --check` nos arquivos alterados, `node test/cerebro-opencode.test.js` (novos casos: sessão do Jarvis, queda para a mais recente, sessão sem resposta e API v1) e `node test/run.js` passaram. A conferência visual no app aberto depende de reiniciar o Jarvis (a instância em execução é anterior à mudança).
