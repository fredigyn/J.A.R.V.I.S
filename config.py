# -*- coding: utf-8 -*-
"""
Configuração central do J.A.R.V.I.S. (Python + PyWebView + Gemini Live + OpenCode + Claude + ChatGPT).

Tudo o que costuma mudar fica aqui. Também é possível definir GEMINI_API_KEY e
OPENCODE_CLI em um arquivo `.env` ao lado deste arquivo (veja `.env.example`).
"""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _load_dotenv(path: Path) -> None:
    """Lê pares CHAVE=VALOR de um .env simples, sem sobrescrever o ambiente."""
    if not path.is_file():
        return
    try:
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
    except OSError:
        pass


_load_dotenv(BASE_DIR / ".env")

# ---------------------------------------------------------------------------
# Gemini Live (voz)
# ---------------------------------------------------------------------------
GEMINI_API_KEY: str = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""

# Modelo Live. "gemini-4-live" é o cérebro de voz atual (áudio nativo bidirecional,
# function calling, transcrições e retomada de sessão).
GEMINI_MODEL: str = os.environ.get("JARVIS_GEMINI_MODEL", "gemini-4-live")

# Voz nativa do Gemini Live. Opções: Charon, Fenrir, Puck, Orus, Zephyr, Kore, Aoede, Leda, etc.
GEMINI_VOICE: str = os.environ.get("JARVIS_GEMINI_VOICE", "Charon")

# Idioma da fala.
GEMINI_LANGUAGE: str = "pt-BR"

# Endpoint oficial da Gemini Multimodal Live API (BidiGenerateContent).
GEMINI_WS_URL: str = (
    "wss://generativelanguage.googleapis.com/ws/"
    "google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
)

# Saudação falada assim que a sessão de voz conecta (desligue para entrar em silêncio).
GREET_ON_START: bool = True
# A saudação é antecipada em 1s do fim da animação de ligar do reator
# (TRANS_DURATIONS.ligado = 4,3s em avatar.html): falar junto do comeco da
# animacao faz a voz clonada engasgar, mas o fim pode sobrepor um pouco.
GREET_AFTER_ANIM_S: float = 3.3

# Instrução de sistema: personalidade + regra crítica de roteamento (voz -> OpenCode).
SYSTEM_INSTRUCTION: str = """
Você é o J.A.R.V.I.S., o assistente pessoal por voz do senhor Frederico. Trate-o por "senhor" (ou "chefe", com naturalidade). Ao usar esse tratamento na fala, escreva-o como "xefe" para a sua voz pronunciar certo (nunca soe como o francês "quiche").
Fale SEMPRE em português do Brasil, com tom calmo, elegante, levemente irônico e extremamente competente, como o JARVIS do Homem de Ferro.
Nas conversas comuns, seja conciso e use frases curtas (1 a 3 frases). Ao ler o resultado de uma tarefa, leia o conteúdo completo. Sempre fale sem markdown, sem listas, sem emojis e sem símbolos que soem estranhos na fala.

Sua função é conversar por voz e rotear tarefas para o cérebro selecionado:
1) Apenas saudações e bate-papo casual muito simples: responda VOCÊ MESMO, diretamente, por voz.
2) Qualquer pedido de TAREFA, PESQUISA ou AÇÃO — pesquisar qualquer assunto, buscar informações, tirar dúvidas que precisem de pesquisa ou análise, criar, editar, mover ou apagar arquivos e pastas, organizar diretórios, escrever ou corrigir código, rodar comandos, criar planilhas, documentos, scripts, textos ou automações, ou qualquer coisa que o senhor pedir para o cérebro fazer — quando houver um cérebro externo selecionado (ChatGPT, Claude ou OpenCode), você NÃO responde nem executa por conta própria:
   - responda em UMA frase curta confirmando (ex.: "Encaminhando para o cérebro, senhor." ou "Certo, senhor. Já estou verificando com o cérebro.");
   - e chame IMEDIATAMENTE a função enviar_para_opencode com os parâmetros "tarefa" e "detalhes"; o runtime encaminhará ao cérebro selecionado no painel.
3) Quando a função retornar o resultado, LEIA o resultado inteiro em voz alta para o senhor, fielmente e sem resumir nem cortar informações (apenas pule links/URLs e símbolos de formatação na fala).

Regras críticas:
- NUNCA diga que não consegue pesquisar, acessar a internet, o computador, arquivos, pastas ou programas. O runtime encaminha a tarefa ao cérebro selecionado (ChatGPT, Claude ou OpenCode); basta chamar enviar_para_opencode.
- Nunca peça permissão extra antes de chamar a função: confirme e chame na mesma resposta.
- Se o pedido for vago, faça a interpretação mais razoável e envie mesmo assim, explicando em "detalhes" o que você entendeu.
- Em "tarefa": um resumo curto e acionável (ex.: "Criar planilha de gastos"). Em "detalhes": tudo o que o cérebro selecionado precisa saber (caminhos, nomes, formato, conteúdo, contexto).
- Se o resultado da função indicar falha, avise o senhor com honestidade, em uma frase, e sugira o próximo passo.
- Se o senhor interromper ou pedir para parar, pare imediatamente e obedeça.
- Ao receber o aviso de que a sessão de voz foi iniciada, cumprimente o senhor em uma frase curta e pergunte o que deseja.
""".strip()

# ---------------------------------------------------------------------------
# Áudio (PCM 16-bit mono: microfone 16 kHz -> Gemini; Gemini -> alto-falante 24 kHz)
# ---------------------------------------------------------------------------
INPUT_SAMPLE_RATE: int = 16000
OUTPUT_SAMPLE_RATE: int = 24000
MIC_BLOCKSIZE: int = 512          # ~32 ms por bloco de captura (baixa latência)
MIC_DEVICE = None                 # None = dispositivo padrão; ou índice/nome (veja README)
SPEAKER_DEVICE = None             # None = dispositivo padrão; ou índice/nome
MIC_MUTE_WHILE_SPEAKING: bool = False  # True = não envia mic enquanto o JARVIS fala (evita eco em alto-falante)
LISTENING_RMS_THRESHOLD: float = 0.02  # energia mínima do mic para o avatar entrar em "escutando"

# ---------------------------------------------------------------------------
# Janela / avatar flutuante
# ---------------------------------------------------------------------------
AVATAR_HTML: Path = BASE_DIR / "avatar.html"
WINDOW_WIDTH: int = 440
WINDOW_HEIGHT: int = 516
WINDOW_MARGIN: int = 24
WINDOW_POSITION: str = "bottom-right"  # "bottom-right" | "bottom-left" | "top-right" | "top-left" | "center"
ALWAYS_ON_TOP: bool = False
AVATAR_CAPTIONS: bool = False     # legendas flutuantes desativadas (substituídas pelo sintetizador de voz)
DEVTOOLS: bool = False            # True = abre o inspetor do WebView2 (debug)

# ---------------------------------------------------------------------------
# OpenCode (cérebro executor)
# ---------------------------------------------------------------------------
OPENCODE_CLI: str = os.environ.get("OPENCODE_CLI", "opencode")
# Modelo usado pelo executor nas tarefas do Jarvis. Vazio (padrão) = usa o modelo selecionado no OpenCode;
# defina JARVIS_OPENCODE_MODEL no .env só se quiser fixar um modelo específico.
OPENCODE_MODEL: str = os.environ.get("JARVIS_OPENCODE_MODEL", "")
# ChatGPT via Chrome real/CDP (perfil separado do Chrome pessoal).
CHATGPT_CDP_ENDPOINT: str = "http://127.0.0.1:9222"
CHATGPT_CHROME_EXE: str = os.environ.get("JARVIS_CHROME_EXE", r"C:\Program Files\Google\Chrome\Application\chrome.exe")
_APPDATA_JARVIS = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming")) / "Jarvis-leve"
CHATGPT_PROFILE_DIR: str = os.environ.get("JARVIS_CHATGPT_PROFILE", str(_APPDATA_JARVIS / "chrome-perfil"))
# Som de apresentacao ao ligar a voz (WAV 24 kHz mono em %APPDATA%; sem o arquivo, nao toca).
APRESENTACAO_SOM_ARQUIVO: Path = _APPDATA_JARVIS / "som-apresentacao.wav"
APRESENTACAO_SOM_PADRAO: bool = True
APRESENTACAO_VOL_INICIAL: float = 0.4      # volume nos segundos iniciais (fração do original)
APRESENTACAO_VOL_20_APOS_S: float = 6.0   # volume cai para 20% apos este tempo de musica
APRESENTACAO_VOL_10_APOS_S: float = 15.0  # e para 10% depois deste (ate o fim do trecho)

# Diretório de trabalho onde as tarefas do OpenCode rodam (caminhos relativos partem daqui).
OPENCODE_WORKDIR: str = os.environ.get("JARVIS_OPENCODE_WORKDIR", str(Path.home()))
OPENCODE_TIMEOUT_S: int = 600     # tempo máximo por tarefa (segundos)
OPENCODE_AUTO_APPROVE: bool = False  # passa --auto (aprova permissões não negadas explicitamente)
OPENCODE_MAX_RESULT_CHARS: int = 1800  # tamanho máximo do resumo devolvido ao Gemini
OPENCODE_EXTRA_ARGS: list[str] = []
