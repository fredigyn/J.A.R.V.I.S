# Guia para agentes de IA — Jarvis-leve

Assistente de voz para Windows: Python + PyWebView (janelas) + Gemini Live (voz) + OpenCode/ChatGPT/Claude (tarefas).

**Leia só este guia, escolha a categoria e abra apenas os arquivos dela.** Procure pelo nome da função em vez de ler o arquivo inteiro.

## Regras (obrigatórias)

1. **Nunca** criar backup, cópia, `.bak`, `_old`, `_v2`, rascunho, teste solto ou log dentro da pasta do app. Se precisar de backup, salvar na pasta **Downloads** do usuário.
2. Apagar o que você criou só para testar (inclusive `__pycache__`).
3. O usuário não é programador: responder em português simples, sem jargão, com solução pronta de um clique.
4. Se o pedido não estiver claro, **perguntar antes de mexer**.
5. Nunca gravar chaves de API em arquivos do projeto (ele vai para o GitHub).
6. Não apagar imagens ou arquivos que pareçam sem uso sem confirmar com o usuário.

## Como economizar tokens

- **Não abrir `avatar.html` inteiro** (≈142 KB, ≈3,6 mil linhas): procurar pelo nome da função (`awk 'length<300 && /texto/ {print NR": "$0}' avatar.html`). As imagens e sons ficam fora dele, em `assets/avatar/` — nunca reembutir base64 no HTML (há teste que bloqueia isso).
- Não abrir `.png`, `.ico` nem os SVGs/logos embutidos no JavaScript, a menos que a tarefa seja visual.
- `gemini_live.py`, `main.py` e `paineis/avatar-paineis.js` são grandes: buscar a função e ler só o trecho.

## Índice: o que você quer mudar?

| Categoria | Abrir |
|---|---|
| 1. Ligar, instalar, atalho | `iniciar_jarvis.*`, `atalho.py`, `windows_inicio.py`, `README.md` |
| 2. Configuração e personalidade | `config.py`, `ajustes.py` |
| 3. Conversa por voz (Gemini) | `gemini_live.py`, `captura_audio.py` |
| 4. Voz clonada / Fish Audio | `voz_clonada.py` |
| 5. Cérebros (quem executa tarefas) | `main.py`, `*_bridge.py`, `janela_cerebro.py` (tamanho da janela), `janela_avatar.py` (transparência/geometria) |
| 6. Reator (avatar) | `avatar.html`, `camadas.py` |
| 7. Janela: mover e tamanho | `main.py`, `arrastar.py`, `tamanho.py` |
| 8. Painéis na tela | `extras.py`, `paineis/` |
| 9. Botões e menu de configurações | `paineis/`, `extras.py` |
| 10. Ver tela | `tela.py`, `gemini_live.py` |
| 11. Chaves e segurança | `segredos.py`, `ajustes.py` |

## Categorias

### 1. Ligar, instalar, atalho
- `iniciar_jarvis.bat` chama o `.vbs` (sem janela preta), que volta ao `.bat`: cria `.venv` (Python 3.11), instala e roda `main.py`.
- Dependências: `requirements.txt` = diretas travadas (inclui `pythonnet`, usado pelo sensor); `requirements-lock.txt` = freeze completo testado, é o que o `.bat` instala. A marca na venv é `.deps-<SHA256 do lock>` — mudou o lock, o instalador reinstala sozinho, sem trocar nome na mão. Para regenerar: instale a versão nova no `.venv`, rode os testes e reaplique o `pip freeze` no lock (mantendo o cabeçalho dele).
- `Criar icone do Jarvis.vbs`: cria o atalho `J.A.R.V.I.S.lnk` na área de trabalho (aceita `--silencioso`, usado pelo `atalho.py`). `atalho.py`: cria o atalho uma única vez, na primeira execução do app (marca em `%APPDATA%\Jarvis-leve\atalho-jarvis-criado.txt`). `windows_inicio.py`: "Iniciar com o Windows".
- `README.md`: instruções de instalação; listar Node.js, OpenCode Desktop + CLI (`npm install -g @opencode/cli`) e Python 3.11 como pré-requisitos.
- Falha na instalação: ver `%TEMP%\jarvis-deps-install.log`.

### 2. Configuração e personalidade
- `config.py`: modelo, voz, instrução do sistema, áudio, posição/tamanho da janela, OpenCode, Chrome. Lê o `.env`.
- `ajustes.py`: menus Personalidade, APIs e Servidor de voz. `aplicar()` **sobrescreve** valores do `config.py` com o que o usuário salvou.

### 3. Conversa por voz (`gemini_live.py`, `captura_audio.py`)
- Funções oferecidas ao Gemini: `TOOL_DECLARATION`, `TELA_DECLARATION`, `_spawn_tool_call`.
- Áudio: classes `MicCapture` e `Speaker` e o `pcm16_rms` moram em `captura_audio.py` (extraídos sem mudança de comportamento). `gemini_live.py` reexporta os três nomes — import antigo continua valendo, código novo deve importar de `captura_audio`.
- Conexão: `_build_setup`, `_connection_loop`, `_run_connection`, `_handle_message`, `_handle_server_content`.
- Estados (ouvindo, falando, pensando): `_refresh_state_impl`.

### 4. Voz clonada
- `voz_clonada.py`: servidor local na porta 8130 (`ligar`), Fish Audio (`_trabalhar`), fila de frases (`alimentar`).
- O servidor XTTS fica **fora do projeto** (lista `RAIZES`).

### 5. Cérebros
- Escolha e roteamento: `main.py` → `set_active_brain`, `_handle_tool`.
- `opencode_bridge.py`: OpenCode. `chatgpt_cdp_bridge.py`: ChatGPT pelo Chrome (porta 9222).
- Os itens Claude 1–5 **não têm ponte**: só abrem o site.
- Para adicionar/remover um cérebro, mudar em todos: `main.py` (lista `allowed`, 2 lugares), `extras.py` (`abrir_cerebro`), `paineis/painel-cerebros.js` (`LISTA`), `paineis/avatar-paineis.js` (`LISTA_CEREBROS`), `paineis/paineis.html` (`cfg-brain`).

### 6. Reator (`avatar.html`, arquivos em `assets/avatar/`)
- As imagens de camadas (`base-reator.webp`, `anel-c2.webp`, `hud-c3.webp`, `mascara-hud-amarela.webp`) e os sons (`ligado.mp3`, `repouso.mp3`, `trabalhando.mp3`) são arquivos separados em `assets/avatar/`; as constantes `BASE_REACTOR_SRC`, `C2_RING_SRC`, `C3_HUD_SRC`, `HUD_YELLOW_MASK_SRC` e `SFX_SOURCES` apontam para lá. Não reembutir base64 no HTML (o teste `TestAvatarAssets` falha se voltar).
Partes, na ordem do arquivo (buscar pelo texto):
- Visual e animações por modo: primeiro `<style>` (comentários `MODO ...`, `Transição ...`).
- Camadas, sons, microfone, desenho: `renderStage`, `setMode`, `toggleDisassemble`, `drawOuterRing`.
- Ligação com o Python: comentário `Adaptador do avatar flutuante` e `window.jarvisAvatar` (`setState`, `setLevel`, `setCaption`, `setHint`), duplo clique e botão direito.
- `camadas.py`: janela "Controle de camadas"; grava `camadas_salvas.js` (criado pelo app, não editar).

### 7. Janela: mover e tamanho
- `janela_avatar.py`: `_enable_true_transparency`, `_apply_window_geometry`, `_ocultar_da_barra` (extraídos de `main.py` sem mudança de comportamento; `main.py` reexporta os três nomes). `main.py` guarda `main()`, o singleton (`_acquire_single_instance`) e as classes `UiBridge`/`JarvisRuntime`/`JarvisApi`.
- `main.py` → `_ocultar_da_barra`: reator e painéis não aparecem na barra de tarefas (modo repouso). Manter assim.
- `arrastar.py`: arrastar e lembrar posição. `tamanho.py`: botões − e + do reator.

### 8. Painéis na tela
- `extras.py`: cria a janela, dados de CPU/RAM/disco/placa de vídeo (`sistema`), Bitcoin/dólar (`cotacoes`), servidor local na porta 8124.
- `paineis/avatar-paineis.js`: lista `PAINEIS`, desenho (`construir`), painel do cérebro, arrasto.
- `paineis/painel-cerebros.js` + `.css`: lista de cérebros. `paineis/avatar-rosto.css`: aparência dos painéis.
- Imagens: molduras/artes grandes em WebP redimensionado para a tela (`paineis/*.webp`, `assets/**/moldura.webp`, `assets/nanobanana/painel.webp`); ícones pequenos seguem PNG. O painel de resultado usa a mesma moldura do sistema (`assets/sistema/moldura.webp`) — não existe cópia separada.

### 9. Botões e menu de configurações
- `paineis/paineis.html`: estrutura dos botões, menu e telas.
- `paineis/botoes.js`: barra de baixo e menu. `configuracoes.js`: cérebro e microfone. `ajustes.js`: personalidade, APIs, servidor de voz, tamanho. `tela.css`: visual da barra.
- O lado Python de cada botão é a classe `Api` em `extras.py` (`pywebview.api.nome`).
- **Atenção:** a janela é recortada no formato dos itens visíveis. Elemento novo precisa entrar na lista de seletores do script no fim de `paineis.html`, senão pode não aparecer.

### 10. Ver tela
- `tela.py` tira a foto; `extras.py` → `ver_tela`; `gemini_live.py` → `enviar_tela`.

### 11. Chaves e segurança
- `segredos.py`: protege as chaves pelo Windows. `ajustes.py` → `guardar_chaves` tira a chave do `.env`.
- `.gitignore` é **estreito de propósito**: ignora só caminhos concretos (`.env`, perfis `chrome-perfil*/`, pastas `secrets/`/`credentials/`, `*.dpapi`). Nome com “token”/“secret” sozinho **não** é ignorado — é código normal e deve ser versionado (teste `test_gitignore.py` trava isso). Segredo de verdade nunca vai para arquivo versionado: fica no `.env` local ou protegido pelo DPAPI em `%APPDATA%\Jarvis-leve\`.
- `main.py` → `_OcultarChaves` esconde chaves no log.

## Armadilhas
- `extras.py` substitui `GeminiLiveSession._on_mic_block` para controlar o microfone. Problema de "não me ouve": olhar os dois arquivos.
- A função `enviar_para_opencode` serve para **qualquer** cérebro, apesar do nome.

## Onde ficam os dados
- `%APPDATA%\Jarvis-leve\`: `ajustes.json`, `estado.json`, `painel-config.json`, `posicao-reator.json`, `tamanho-reator.json`, `atalho-jarvis-criado.txt`, `chrome-perfil*/` (perfis dos cérebros no Chrome — ficam fora do projeto, nunca mover para dentro da pasta do app), `token-sensor-cpu.dpapi` (token do sensor de temperatura, protegido pelo Windows via `segredos.token_sensor_cpu()` — nunca colocar o valor no código).
- O app ainda cria dentro da pasta: `.venv`, `jarvis.log`, `camadas_salvas.js` e `__pycache__` (todos fora do GitHub pelo `.gitignore`).

## Antes de terminar
- Testes automatizados (não abrem Chrome/Jarvis de verdade): `.venv\Scripts\python.exe -B -m unittest discover -s tests -v` ou duplo clique em `tests\rodar_testes.bat`.
- `python -m py_compile arquivo.py` para conferir o que mudou e apagar o `__pycache__`.
- Se mudou a organização do projeto, atualizar este guia **e** a tabela “Arquivos” do `README.md` (o teste `test_docs.py` cobra todo `.py` da raiz listado lá).


## 12. Temperatura da CPU (sensor auxiliar)

- O painel de sistema obtém a temperatura da CPU por meio de um processo auxiliar separado: `cpu_sensor_helper.py`.
- O auxiliar usa **LibreHardwareMonitor** (DLL em `tools/LibreHardwareMonitor/LibreHardwareMonitorLib.dll`) e `pythonnet` para ler os sensores do processador. A pasta `tools/` guarda só as 11 DLLs de runtime que a biblioteca carrega (lista travada em `tests/test_repo_limpo.py`) — o `.exe` da interface gráfica, `.pdb`, `.xml` e idiomas foram removidos; não restaurar sem precisar. Os removidos estão, até o usuário mandar apagar, em `Downloads\backup-jarvis\2027-01-01-tools-librehardwaremonitor\` (fora do repo) — se o sensor quebrar após o corte, restaurar de lá.
- Ele mantém um servidor HTTP somente local em `127.0.0.1:8125`, rota `/temp`. O acesso é protegido pelo cabeçalho interno `X-Jarvis-Token`; **nunca copiar nem expor o token em documentação, logs ou respostas**.
- `extras.py` consulta esse serviço e fornece o valor ao endpoint do painel `http://127.0.0.1:8124/api/sistema` (campo `tempCpu`).
- **Diagnóstico confirmado nesta instalação (i9-13900H):** quando o auxiliar é iniciado sem elevação, o LibreHardwareMonitor identifica a CPU, mas os valores de temperatura vêm como `None`. Iniciado com permissão de administrador, passou a ler normalmente; teste confirmou **57 °C** no serviço auxiliar e **57 °C** na API do painel.
- **Solução operacional (persistência configurada):** a tarefa agendada **`JarvisLeveCpuSensor`** (gatilho de logon, `RunLevel Highest`, `Interactive`, ação `.venv\Scripts\pythonw.exe cpu_sensor_helper.py`) sobe o sensor ao entrar no Windows. Para reiniciar, `Stop-ScheduledTask`/`Start-ScheduledTask -TaskName JarvisLeveCpuSensor` (dispensa UAC). A ponte `Downloads\Consertar_Temperatura_CPU.bat` (fora do repo, pede administrador) faz o caminho completo: para a tarefa antiga, reinstala a ação, inicia a tarefa e testa o `/temp` com o token lido do DPAPI — nenhum valor no arquivo.
- Manual alternativo: iniciar somente `cpu_sensor_helper.py` com elevação (UAC/Executar como administrador), usando o Python do ambiente do projeto:
  `C:\\J.A.R.V.I.S\\.venv\\Scripts\\python.exe`
  com o script:
  `C:\\J.A.R.V.I.S\\cpu_sensor_helper.py`.
  Não é necessário executar o Jarvis inteiro como administrador.
- Diagnóstico rápido:
  1. Verificar se a porta local **8125** está em escuta.
  2. Consultar `http://127.0.0.1:8125/temp` com o cabeçalho de autenticação interno (não registrar nem exibir seu valor).
  3. Confirmar se `tempCpu` contém número, não `null`.
  4. Conferir também `http://127.0.0.1:8124/api/sistema` e o campo `tempCpu`.
  5. Se necessário, consultar `%LOCALAPPDATA%\\Jarvis-leve\\cpu-sensor.log`.
- O auxiliar atualiza a leitura aproximadamente a cada **2 segundos**.
- **Persistência:** configurada pela tarefa `JarvisLeveCpuSensor` (gatilho de logon, ver acima) — não é mais manual como era no diagnóstico original.
- A solução foi validada sem reinstalar dependências, restaurar arquivos do GitHub, modificar o código do projeto ou encerrar os processos principais do Jarvis/servidor de voz.
