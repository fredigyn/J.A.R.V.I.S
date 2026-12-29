# Jarvis Híbrido

Assistente de voz para Windows. O Gemini Live escuta e conversa; o cérebro das tarefas é uma página web aberta sob demanda no navegador interno (**ChatGPT** ou **5 contas Claude**) ou o **OpenCode local** (usa o modelo configurado nele, ex.: DeepSeek), escolhidos no menu do botão direito; o Desktop Commander executa ações no computador.

> **Para agentes de IA:** leia primeiro o [AGENTS.md](AGENTS.md) para ver o mapa enxuto do projeto e economizar tokens (evite abrir `src/renderer/avatar-orbe.js` e `src/renderer/vendor/` sem necessidade).
>
> Visão geral e instalação para o público: [README.md](README.md) · Guia de voz (Gemini, XTTS treinado, Fish Audio, ElevenLabs): [CLONAGEM-DE-VOZ.md](CLONAGEM-DE-VOZ.md).

## Instalar e abrir

1. Extraia a pasta do projeto.
2. Dê duplo clique em **Instalar e abrir.bat**.
3. O instalador prepara as dependências, cria o atalho **Jarvis Híbrido** e abre o aplicativo.

Não mova a pasta depois de criar o atalho. Se mover, execute o `.bat` novamente.

## Usar

| Ação | Como |
|---|---|
| Ativar/encerrar conversa | Duplo clique no orbe (ou no rosto 3D) |
| Abrir menu | Botão direito no orbe |
| Painel de Controle (LEDs, cores, camadas e tamanho) | Clique no ícone do Jarvis perto do relógio do Windows; também pelo menu de contexto da bandeja |
| Mostrar/ocultar Jarvis | `Ctrl+Shift+J` ou menu de contexto da bandeja |
| Cancelar tarefa | Botão de cancelar ou `Esc` |
| Ver a tela | Botão redondo, `Tab`, `Ctrl+Alt+S` ou pedido por voz |

Depois do duplo clique, o orbe se transforma no rosto 3D, o Gemini Live é ativado e o Desktop Commander é iniciado em segundo plano.

## Cérebros (ChatGPT, 5 contas Claude e OpenCode local)

O Jarvis guarda **7 cérebros** configurados em `src/main/cerebros.js`. As **5 contas Claude** usam partições próprias (`persist:*`). O ChatGPT é executado no Google Chrome real, em um perfil separado do Jarvis; o Gemini continua sendo usado para imagens.

1. **🟢 1 · ChatGPT** (Chrome externo, perfil `C:\J.A.R.V.I.S\chrome-perfil`)
2. **🟠 2 · Claude (conta 1)** (`persist:jarvis-claude` — padrão)
3. **🟠 3 · Claude (conta 2)** (`persist:jarvis-claude-2`)
4. **🟠 4 · Claude (conta 3)** (`persist:jarvis-claude-3`)
5. **🟠 5 · Claude (conta 4)** (`persist:jarvis-claude-4`)
6. **🟠 6 · Claude (conta 5)** (`persist:jarvis-claude-5`)
7. **⚡ 7 · OpenCode (DeepSeek)** — roda local, sem página web (veja abaixo).

**Economia de memória:** as contas Claude usam o navegador interno sob demanda e mantêm seus logins em partições próprias. O ChatGPT usa o Chrome externo dedicado; o OpenCode roda localmente e não usa `<webview>`.

Os painéis HUD estão ativos (submenu Painéis no menu do orbe). Para alterar o visual do reator, clique no ícone do Jarvis perto do relógio e abra o **Painel de Controle**. Selecione uma camada para ajustar visibilidade, rotação, LED e cor; ative **SCROLL** e use a roda do mouse para alterar a escala. Clique em **SALVAR** e reinicie o Jarvis para aplicar os ajustes no avatar.

O Jarvis remove padrões comuns de chaves, senhas e tokens antes de enviar um pedido, tanto para a página web quanto para o OpenCode.

Na leitura direta da resposta do cérebro web, o Jarvis também remove linhas curtas de anúncios, upgrade, assinatura, cookies e chamadas promocionais antes de falar a resposta.

### Cérebro ChatGPT no Chrome externo (CDP)

- **Como escolher:** botão direito → **🧠 Cérebro** → **ChatGPT**. O Jarvis abre ou traz para frente uma janela real do Google Chrome, fora do Electron.
- **Primeiro uso:** o Chrome abre com o perfil separado `C:\\J.A.R.V.I.S\\chrome-perfil`. Faça login no ChatGPT nessa janela uma única vez. O perfil é independente do Chrome pessoal.
- **Pedidos por voz:** com ChatGPT selecionado, o Jarvis envia o pedido nessa mesma conversa, pressiona Enter e aguarda o texto final para devolver ao fluxo de resposta/voz.
- **Reutilização:** a janela e a conversa são reaproveitadas. Se estiverem minimizadas, o Jarvis tenta restaurar e trazer o Chrome para frente antes de enviar.
- **Segurança:** Playwright Core conecta por CDP somente em `127.0.0.1:9222`. O Jarvis confere se a porta pertence ao perfil dedicado antes de se conectar; não tenta assumir uma sessão de depuração do Chrome pessoal.
- **Desktop Commander:** conecte o Desktop Commander nessa sessão do ChatGPT, como faria normalmente no navegador. O Jarvis não instala extensão nem copia credenciais.
- **Arquivos:** `src/main/chatgpt-cdp.js`; dependência `playwright-core` (não baixa outro navegador).

### Cérebro OpenCode local (DeepSeek)

- **Como escolher:** botão direito → **🧠 Cérebro** → **⚡ 7 · OpenCode (DeepSeek)**. A escolha fica salva.
- **O que ele usa:** o servidor local do OpenCode instalado no PC e o modelo que estiver configurado nele (por padrão, DeepSeek). O Jarvis só envia o pedido e recebe a resposta; a voz continua sendo o Gemini Live (ou a voz clonada).
- **Sessão:** o Jarvis reaproveita a sessão "Jarvis" no OpenCode; se ela expirar, cria outra automaticamente na pasta de trabalho. Com o OpenCode escolhido, o menu do botão direito também ganha **🆕 Nova sessão no OpenCode** (começa uma conversa nova, sem o histórico anterior) e **🗂️ Sessões do OpenCode** (lista as sessões do OpenCode para retomar uma delas).
- **Pasta de trabalho:** em **Configurações → OpenCode**, o campo **Pasta de trabalho das tarefas** (com o botão **Escolher…**) define onde o OpenCode trabalha; vazio usa a pasta do usuário. Trocar a pasta ou o servidor faz o Jarvis criar uma sessão nova.
- **Permissões:** se o OpenCode pedir permissão para uma ação que não libera sozinho, aparece uma caixa com **Negar** (padrão) e **Permitir uma vez**.
- **Cancelar:** o botão de cancelar ou `Esc` interrompe o turno no OpenCode de verdade.
- **Painel de resultado:** quando a tarefa do OpenCode termina, o resultado aparece no painel do app (pedido, resposta e arquivos alterados). Com o OpenCode ativo, o segundo clique no painel do cérebro (horizontal ou vertical) reabre esse resultado fixo na tela, sem contagem. Se ainda não houve tarefa desde que o Jarvis abriu, o painel mostra a última conversa salva no OpenCode (da sessão que o Jarvis está usando ou, se ela não tiver resposta, da sessão usada mais recentemente), com o nome da sessão e a data. Sem conversa ou com o OpenCode fechado, o próprio painel explica o que fazer.
- **Requisito:** ter o OpenCode Desktop instalado (com o modelo, ex.: DeepSeek, configurado). Se o servidor não estiver no ar, o Jarvis tenta iniciá-lo pelo CLI do OpenCode. O endereço e a senha do servidor ficam em **Configurações → OpenCode** e podem ser conferidos no botão **Testar OpenCode**.

## Desktop Commander

O Desktop Commander é iniciado automaticamente (janela oculta, direto pelo Node quando já está em cache no PC, sem abrir PowerShell extra) quando a conversa é ativada.

Para diagnosticar uma conexão, abra o menu com o botão direito e escolha **🖥️ Desktop Commander — mostrar console (diagnóstico)** para acompanhar a sessão atual.

## Cancelamento

O botão de cancelar interrompe a espera do Jarvis pela resposta do cérebro (página web ou OpenCode) e encerra o estado de trabalho. No cérebro web ele também aperta o botão de parar do site; no OpenCode ele interrompe o turno no servidor local. Ele não desfaz uma ação que o Desktop Commander já tenha concluído.

## Voz do Jarvis (Gemini, XTTS, Fish Audio e ElevenLabs)

- Para trocar o provedor: botão direito no orbe → **🗣️ Voz do Jarvis**. Estão disponíveis Gemini, XTTS local, Fish Audio e ElevenLabs.
- Para cadastrar as APIs: botão direito → **🗣️ Voz do Jarvis → 🔑 Configurar APIs de Voz…**. Informe a chave da Fish Audio e/ou da ElevenLabs; para ElevenLabs também informe o ID da voz. Na Fish Audio, o ID da voz clonada é opcional.
- Use **Testar voz** na janela de Configurações para ouvir uma frase de demonstração. Troque o provedor e repita a mesma frase para comparar os dois serviços.
- As chaves são armazenadas no arquivo local de configurações com proteção DPAPI do Windows; elas não são expostas à interface nem incluídas no Git. O áudio das APIs chega em PCM 24 kHz e entra no mesmo reprodutor do orbe.
- Para criar uma voz, use [Fish Audio](https://fish.audio/developers/) ou [ElevenLabs](https://elevenlabs.io/docs/eleven-api/guides/cookbooks/text-to-speech/). Cada serviço usa seu próprio ID de voz; uma clonagem em um serviço não cria automaticamente a voz no outro.
- O servidor local de voz XTTS fica em `C:\OPEN-JARVIS-VOZ-CLONADA\voz-xtts\servidor-voz.py` nesta instalação (o código também aceita a pasta nova `C:\JARVIS-HIBRIDO-VOZ-CLONADA`, que tem prioridade quando existe; cópia de referência sanitizada no repositório: `voz-clonada/servidor-voz.py`) na porta `8130` (`127.0.0.1`), carregando o modelo treinado `modelo-treinado\modelo_passo168.pth`.
- Numa instalação nova o padrão é a **voz pronta do Gemini**; a voz clonada é uma etapa opcional e a escolha fica salva nas configurações.
- Ele é iniciado automaticamente pelo app quando **Voz do Jarvis** está em *Voz clonada*. Enquanto o servidor ainda estiver carregando (ou se ele não estiver instalado), o Jarvis usa a voz do Gemini como reserva.
- **Desempenho:** o servidor de voz clonada roda na **RTX 4060** enquanto o aplicativo Electron do Jarvis roda separado na placa de vídeo integrada (configurado no Windows), evitando engasgos na fala.
- Guia completo (Gemini Live, passo a passo do XTTS treinado, alternativas Fish Audio/ElevenLabs e licenças): [CLONAGEM-DE-VOZ.md](CLONAGEM-DE-VOZ.md).

## Problemas comuns

- **O cérebro web não responde:** confirme o login na conta selecionada abrindo o painel lateral e reinicie a tarefa. Se a interface do site mudar, os seletores em `src/renderer/navegador.js` podem precisar de ajuste.
- **O OpenCode não responde:** confira se o OpenCode Desktop está instalado e aberto, com o modelo (ex.: DeepSeek) configurado. Veja o endereço/senha em **Configurações → OpenCode** e use **Testar OpenCode**.
- **Desktop Commander não conecta:** ative a conversa novamente e use **Desktop Commander — mostrar console** para conferir o log.
- **Microfone:** permita o acesso em *Configurações do Windows > Privacidade e segurança > Microfone*.
- **Logs:** ficam em `%APPDATA%\Jarvis Híbrido\jarvis.log` e `desktop-commander.log`.

## Estrutura dos arquivos

### Documentos e guias
- `README.md` — página pública do projeto: instalação (Node.js, Python, OpenCode, Gemini Live, Desktop Commander), vídeo de demonstração, papel de parede para baixar, cérebros, tese do OpenCode + DeepSeek 1214, créditos e seção para agentes de IA
- `LEIA-ME.md` — este manual de uso e manutenção
- `AGENTS.md` — mapa enxuto do código para agentes de IA
- `llms.txt` — resumo curto do projeto para agentes de IA (o que é, como instalar, links e palavras-chave)
- `LICENSE` — licença MIT do projeto (código e documentação)
- `CLONAGEM-DE-VOZ.md` — guia de voz: Gemini Live, treino XTTS v2 passo a passo, Fish Audio e ElevenLabs com cotas corretas
- `PAPEL-DE-PAREDE.md` — como baixar e aplicar o papel de parede do cenário JARVIS no Windows (`docs/wallpaper.jpg`, 1310×690)
- `docs/` — `logo.png`, `capa.jpg` (capa 1280×640 do projeto, usada na Demonstração do README e no Social preview do GitHub), `jarvis-ativado.jpg` (captura do Jarvis ativado com o HUD) e `wallpaper.jpg` (papel de parede 1310×690 do cenário JARVIS, para baixar e aplicar no Windows)
- `voz-clonada/servidor-voz.py` — cópia sanitizada do servidor XTTS local (opcional: o app usa a instalada em `C:\OPEN-JARVIS-VOZ-CLONADA\voz-xtts\servidor-voz.py` nesta máquina ou, em instalação nova, em `C:\JARVIS-HIBRIDO-VOZ-CLONADA\voz-xtts\servidor-voz.py`; nenhum modelo, áudio ou `venv` vem no repositório)

### Processo principal e preload
- `src/main/main.js` — janela, bandeja, menu, atalhos, IPC, ponte com os cérebros e switches de desempenho (coordenação)
- `src/main/chatgpt-cdp.js` — inicia/reutiliza o Chrome dedicado, conecta por CDP local, envia pedidos ao ChatGPT e captura a resposta final
- `src/main/seguranca.js` — filtro que remove senhas, tokens e chaves de todo pedido antes de ir ao cérebro (web ou OpenCode)
- `src/main/desktop-commander.js` — inicia, para e mostra o console de diagnóstico do Desktop Commander
- `src/main/captura-tela.js` — foto da tela (botão *Ver tela* e pedido por voz): salva em *Imagens\Screenshots* e envia ao cérebro escolhido
- `src/main/gravacoes.js` — gravador de tela: mantém o atalho Win+Shift+R e a abertura da pasta de vídeos; o antigo cartão HUD não é mais exibido
- `src/main/atalho-gravacao.ps1` - script que envia as teclas Win+Shift+R
- `src/main/vigia-janela.js` — vigia que detecta o orbe coberto por outra janela (usa `janela-frente.ps1`)
- `src/main/cerebros.js` — lista de cérebros: ChatGPT externo, cinco contas Claude com partições persistentes, OpenCode local e Gemini para imagens
- `src/main/opencode.js` — cliente do servidor local do OpenCode (descoberta, API v2/v1, sessões, última conversa salva, pedido, permissões, cancelamento e diff)
- `src/main/cerebro-opencode.js` — ponte do cérebro local: reaproveita a sessão "Jarvis", fila de um pedido por vez, permissões e cancelamento
- `src/main/settings.js` — leitura/gravação de configurações e segredos cifrados (DPAPI)
- `src/main/gemini.js` — sessão Gemini Live por WebSocket
- `src/main/personalidade.js` — texto padrão da personalidade do Jarvis
- `src/main/voices.js` — catálogo de vozes do Gemini
- `src/main/voz-clonada.js` — gerencia o servidor XTTS e a fila de áudio frase a frase
- `src/main/voz-api.js` — streaming PCM 24 kHz para Fish Audio e ElevenLabs, fila de frases e prévia de teste
- `src/main/painel-server.js` — coleta CPU, RAM, GPU, temperaturas, cotações e clima
- `src/preload/orb.js` / `src/preload/settings.js` — pontes IPC seguras

### Interface (`src/renderer/`) — tudo offline/local
- `orb.html` / `orb.js` / `orb.css` — janela principal, WebAudio/microfone e Worklet (`pcm-worklet.js`)
- `navegador.js` / `navegador.css` (dentro de `orb.html`) — automação e gestão Zero-RAM das cinco contas Claude; com o cérebro web ativo, o painel HUD do cérebro (clique no painel horizontal ou no vertical) abre o navegador interno, que também continua acessível pelo menu do orbe
- `painel.js` / `painel.css` - painel de resultado do cérebro OpenCode local (markdown simples, arquivos alterados, cópia, links; 12 s na exibição automática e fixo quando reaberto pelo HUD; aceita `tag` e `info` opcionais para mostrar a última conversa salva)
- `avatar-rosto.html` — página que conecta os módulos visuais:
  - `avatar-rosto.css` — estilos do Orb e do reator e dos painéis HUD
  - `sons.js` e `avatar-orbe.js` — sons, animação e estados do Orb
  - `avatar-paineis.js` - painéis HUD ativos
  - `painel-cerebros.js` / `.css` - painel vertical dos 8 cérebros; submenu Painéis no menu do orbe mostra ou esconde
  - `avatar-sintetizador.js` — som do modo trabalhando, sintetizador holográfico e controle de visibilidade
  - `avatar-reator.js` — ponte entre o Orb e o reator em camadas: carrega `avatar-novo/index.html` no `#reator-cena`, repassa estado, voz e tamanho, trata o clique para desmontar/remontar e sincroniza o brilho da transição com os sons
  - `avatar-novo/` — reator J.A.R.V.I.S. em camadas (`index.html`, `ponte.js`, `transicao.js`, `ajustes.js`, `s1.js`–`s8.js` e `layers/1.png`–`8.png`); derivado do projeto ITACHI (MIT), crédito em `rosto-holo/LICENSE-ITACHI.txt`
  - **Painéis HUD:** ativos; ligar e desligar pelo submenu Painéis no menu do orbe.
  - **Persistência do Painel de Controle:** `ajustes.js` inicializa padrões apenas quando não existem; `s1.js` carrega e salva `jarvis-layer-panel-settings-v1` em `localStorage`. A janela de edição (`?editor=1`) e o reator incorporado usam a mesma origem `app://jarvis`; o modo incorporado oculta `#layerPanel`, `#scrollMode` e `nav.controls`. Salvar não altera a execução atual: reiniciar o Jarvis faz o reator carregar os ajustes.
  - `vendor/three.min.js`, `vendor/GLTFLoader.js`, `vendor/OrbitControls.js` — Three.js r147 local (sem CDN), usado pelo rosto holográfico legado
  - `assets/rosto-holo/` — `robo_face.glb` (modelo 3D do rosto holográfico legado; não é carregado pelo reator atual)
  - `assets/rosto/` — `rosto.glb` e `pele.jpg` do rosto antigo (não são mais carregados)
  - `assets/gravador/` — imagem do antigo cartão do gravador de tela (não usada pelo HUD atual)
  - `rosto-holo.js` — removido; o avatar atual usa o reator em camadas (`avatar-reator.js` + `avatar-novo/`)
  - `rosto-holo/index.html` — rosto holográfico legado (Three.js, olhos, cabeça, mandíbula, cristal da testa), limitado a 60 fps; não é mais carregado pelo `avatar-rosto.html`
  - `rosto-3d.js` - rosto antigo (não é mais carregado pelo `avatar-rosto.html`)
  - Crédito do modelo do rosto legado: "Robo_face" por Abhijith Sajikumar (Sketchfab), licença CC-BY-4.0
- `tela.js` / `tela.css` — botões *Ver tela*, mudo e cancelar
- `settings.html` / `settings.js` — tela de configurações

### Testes
- `test/run.js` — testes principais (descoberta, settings/segredos, Fish Audio, ElevenLabs, sessões, delegate/permissão, retomada e ChatGPT CDP)
- `test/chatgpt-cdp.test.js` — teste isolado da reutilização do Chrome, foco da janela, envio do pedido e captura da resposta
- `test/cerebro-opencode.test.js` — cérebro local do OpenCode: lista/seleção, sessão nova/reaproveitada, permissão, diff, cancelamento, nova sessão manual e última conversa salva (sessão do Jarvis, reserva na mais recente, sem resposta e API v1)
- `test/pedido-imagem.test.js` — reconhecimento de pedidos de imagem (Nano Banana)
- `test/modo-imagem.test.js` — fluxo do modo imagem (Gemini no painel, volta ao cérebro anterior)
- `test/voz-clonada.test.js` — fila, limpeza e streaming da voz clonada
- `test/seguranca.test.js` — filtro de senhas, tokens e chaves nos pedidos
- `test/gravacoes.test.js` - escolha da pasta, criação se faltar, envio do atalho e avisos de erro
- `test/simula-fala-direta.js` — simulação de leitura direta


## Manutenção e limpeza do projeto

Para manter `C:\J.A.R.V.I.S` limpo e evitar arquivos soltos, cópias antigas ou pastas de backup misturadas ao código, siga estas regras:

- **Antes de alterar arquivos importantes**, confira `git status` e crie um commit ou uma cópia de segurança fora da pasta do projeto.
- **Nunca deixar backups dentro do projeto:** arquivos `*.bak`, `*.bak-*`, pastas `backup-*`, cópias temporárias e arquivos de teste descartáveis devem ficar fora de `C:\J.A.R.V.I.S`. Use `%USERPROFILE%\Downloads\backup-jarvis\AAAA-MM-DD-motivo\`. Ao terminar uma alteração, confira a raiz e as subpastas para garantir que nenhum backup ficou esquecido. Só descarte uma cópia depois de confirmar que ela não é mais necessária.
- **Não apague em massa** arquivos só pela extensão ou pelo nome. Um arquivo `.log` pode ser útil para diagnosticar falhas; confira a data e o conteúdo antes de arquivar ou remover.
- **Não remova manualmente** `.git`, `node_modules`, `package.json`, `package-lock.json`, `src/`, `assets/` ou `test/`: são partes do histórico, das dependências ou do funcionamento do aplicativo. Para dependências, use os comandos do npm quando necessário.
- Depois de qualquer limpeza, execute `npm test` e confira `git status` para garantir que os testes continuam passando e que nenhuma alteração de código foi descartada.
- Backups de segurança e arquivos pessoais de configuração devem permanecer fora da pasta do projeto; não os inclua em commits nem compartilhe segredos.

**Regra prática:** arquivar primeiro, verificar integridade da cópia e só então retirar o arquivo antigo do projeto. Na dúvida, não apagar; investigar antes.

## Criar imagens (Gemini / Nano Banana)
- **Abrir:** use **🧠 Cérebro → 🍌 Criar imagem** ou peça por voz ("criar imagem de...", "desenhe um...").
- **Primeira vez:** faça login com o Google dentro do painel. O login fica salvo.
- **Enquanto aberto:** os pedidos vão para o Gemini e você acompanha a criação; ver e baixar a imagem é pelo próprio site.
- **Fechar (✕ ou Esc):** libera a memória, cancela o pedido em andamento e devolve o cérebro anterior.
- Arquivos: `src/main/pedido-imagem.js`, `test/pedido-imagem.test.js`, `test/modo-imagem.test.js`.

## Gravador de tela
- O cartão vermelho **Gravação de tela** (no lugar do Nano Banana) lembra o atalho do Windows **Win + Shift + R** (Ferramenta de Captura).
- **Clique no ícone redondo:** aperta o atalho **Win + Shift + R** por você e a barra de gravação do Windows aparece. Quem grava é o Windows (Windows 11, Ferramenta de Captura).
- **Clique no resto do cartão** (ou Enter/Espaço com ele em foco): abre a pasta `%USERPROFILE%\Videos\Gravações de Tela`, onde o Windows salva os vídeos. Se essa pasta não existir, o Jarvis procura a pasta Vídeos do Windows e, sem achar, cria a pedida.
- Os painéis HUD estão ativos; o recurso de gravação permanece nos módulos do app.
- Arquivos: `src/main/gravacoes.js`, `src/main/atalho-gravacao.ps1`, `src/renderer/avatar-paineis.js`, `src/renderer/avatar-rosto.css`, `test/gravacoes.test.js`.



## Nota de manutenção — 26/12/2026

### Menu do botão direito
O menu precisa funcionar tanto quando o botão direito é pressionado sobre o avatar (iframe) quanto sobre a janela principal. O avatar encaminha o evento por mensagem para `orb.js`, que chama a ponte segura do preload e o IPC do processo principal. Se o menu parar, investigue esse caminho completo antes de alterar o menu nativo.

### Painéis antigos e sombra residual
Os painéis HUD fazem parte da interface ativa. O HTML principal (`src/renderer/orb.html`) não carrega mais `painel.css` nem `painel.js`, e não contém o antigo elemento `#painel`. O código antigo pode permanecer no repositório como legado; não o incluir novamente na janela principal nem confundir com o Painel de Controle do reator. Se ainda aparecer uma sombra, identifique a origem visual exata antes de apagar outros estilos ou componentes.

### Intensidade dos LEDs
O ajuste por camada está em `src/renderer/avatar-novo/led-intensity.js`, incluído pelo `avatar-novo/index.html`. Os valores são salvos no Painel de Controle. A animação de voz de algumas camadas lê `--led-intensity`; testar o controle e a resposta luminosa durante escuta e fala. Salvar e reiniciar o Jarvis quando necessário para aplicar os ajustes persistidos.

### Importante: mudanças não aparecendo no aplicativo
Em 26/12/2026, os testes automatizados e verificações de sintaxe passaram, mas o usuário informou que as alterações ainda não estavam sendo aplicadas visualmente. Foi identificado um processo Electron iniciado de `C:\\J.A.R.V.I.S` às 15:40, depois das gravações dos arquivos alterados; mesmo assim, a falha permaneceu sem diagnóstico. Portanto, não considerar menu, remoção de sombra ou intensidade visual como validados até conferir a interface em execução. Verificar instância, janela/iframe e carregamento real antes de modificar mais arquivos.

**Estado do repositório:** existem alterações locais ainda sem commit. Antes de trabalhar, conferir `git status` e preservar todas elas. Backups desta atualização dos guias: `%USERPROFILE%\\Downloads\\backup-jarvis\\2026-12-26-atualizacao-guias\\`.
