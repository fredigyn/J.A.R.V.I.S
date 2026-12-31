# -*- coding: utf-8 -*-
"""
Conexão em tempo real com a Gemini Multimodal Live API (BidiGenerateContent)
via WebSocket oficial, com streaming de áudio PCM bidirecional:

    microfone 16 kHz  -> realtimeInput.audio (base64) -> Gemini Live 4
    Gemini Live 4     -> serverContent.modelTurn.inlineData (PCM 24 kHz) -> alto-falante

Também cuida de:
- function calling: a única tool é `enviar_para_opencode(tarefa, detalhes)`;
  a execução pesada fica com o OpenCodeBridge (fora deste módulo, sem bloquear o áudio);
- respostas de tool (`toolResponse`) para o Gemini narrar a conclusão em voz alta;
- barge-in (interrupção): o buffer de saída é esvaziado quando o servidor sinaliza `interrupted`;
- retomada de sessão (`sessionResumption`) e reconexão automática com backoff;
- máquina de estados do avatar: off / connecting / idle / listening / thinking / speaking.
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import threading
import time
from typing import Any, Awaitable, Callable, Optional
from urllib.parse import quote

import numpy as np
import sounddevice as sd
import websockets

import config
import tela

# ---------------------------------------------------------------------------
# Tool obrigatória de roteamento
# ---------------------------------------------------------------------------
TOOL_NAME = "enviar_para_opencode"

TOOL_DECLARATION: dict[str, Any] = {
    "name": TOOL_NAME,
    "description": (
        "Encaminha qualquer tarefa, pesquisa ou solicitação ao cérebro selecionado no painel do JARVIS "
        "(ChatGPT ou Claude via Chrome/CDP, ou OpenCode): pesquisar na internet, buscar informações, responder perguntas "
        "que exijam pesquisa ou análise, criar/editar arquivos e pastas, escrever código e executar comandos. "
        "SEMPRE chame esta função quando o usuário pedir para pesquisar, fazer uma tarefa ou consultar o cérebro. "
        "O resultado volta como retorno desta função para você narrar em voz alta ao usuário."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "tarefa": {
                "type": "STRING",
                "description": "Resumo curto e acionável do que deve ser feito (ex.: 'Criar planilha de gastos').",
            },
            "detalhes": {
                "type": "STRING",
                "description": (
                    "Todos os detalhes necessários para o executor: caminhos, nomes de arquivos, "
                    "conteúdo, formato, contexto e preferências mencionadas pelo usuário."
                ),
            },
        },
        "required": ["tarefa", "detalhes"],
    },
}

TELA_DECLARATION: dict[str, Any] = {
    "name": "ver_tela",
    "description": "Tira uma foto da tela do usuário agora e entrega a imagem a você. "
                   "Use quando ele pedir para olhar, ver ou ler a tela.",
}

StateFn = Callable[[str], None]
CaptionFn = Callable[[str, str], None]   # (texto, "user" | "jarvis")
LevelFn = Callable[[float], None]        # nível 0..1
LogFn = Callable[[str], None]
ToolHandler = Callable[[str, str], Awaitable[str]]


# ---------------------------------------------------------------------------
# Utilidades de áudio
# ---------------------------------------------------------------------------
def pcm16_rms(data: bytes) -> float:
    """RMS normalizado (0..1) de amostras PCM 16-bit little-endian."""
    if not data:
        return 0.0
    samples = np.frombuffer(data, dtype="<i2")
    if samples.size == 0:
        return 0.0
    x = samples.astype(np.float32) / 32768.0
    return float(np.sqrt(np.mean(x * x)))


class MicCapture:
    """Captura o microfone em 16 kHz mono PCM16 e entrega blocos ao loop asyncio."""

    def __init__(
        self,
        loop: asyncio.AbstractEventLoop,
        on_block: Callable[[bytes, float], None],
        samplerate: int = 16000,
        blocksize: int = 512,
        device: Any = None,
    ) -> None:
        self._loop = loop
        self._on_block = on_block
        self._samplerate = samplerate
        self._blocksize = blocksize
        self._device = device
        self._stream: Optional[sd.RawInputStream] = None
        self._closed = False

    def open(self) -> None:
        self._closed = False
        self._stream = sd.RawInputStream(
            samplerate=self._samplerate,
            channels=1,
            dtype="int16",
            blocksize=self._blocksize,
            device=self._device,
            callback=self._callback,
        )
        self._stream.start()

    def _callback(self, indata, frames, time_info, status) -> None:  # roda na thread do PortAudio
        if self._closed:
            return
        try:
            data = bytes(indata)
            rms = pcm16_rms(data)
            self._loop.call_soon_threadsafe(self._on_block, data, rms)
        except Exception:
            # nunca deixar uma exceção escapar para o callback de áudio
            pass

    def close(self) -> None:
        self._closed = True
        stream, self._stream = self._stream, None
        if stream is not None:
            with contextlib.suppress(Exception):
                stream.stop()
            with contextlib.suppress(Exception):
                stream.close()


class Speaker:
    """Toca PCM16 24 kHz em streaming com buffer thread-safe e flush imediato (barge-in)."""

    def __init__(
        self,
        samplerate: int = 24000,
        on_level: Optional[LevelFn] = None,
        device: Any = None,
        max_buffer_seconds: float = 12.0,
    ) -> None:
        self._samplerate = samplerate
        self._on_level = on_level
        self._device = device
        self._lock = threading.Lock()
        self._buf = bytearray()
        self._max_bytes = int(samplerate * 2 * max_buffer_seconds)
        self._stream: Optional[sd.RawOutputStream] = None

    def start(self) -> None:
        self._stream = sd.RawOutputStream(
            samplerate=self._samplerate,
            channels=1,
            dtype="int16",
            callback=self._callback,
            device=self._device,
            latency="low",
        )
        self._stream.start()

    def _callback(self, outdata, frames, time_info, status) -> None:  # thread do PortAudio
        need = frames * 2
        with self._lock:
            available = len(self._buf)
            n = need if available >= need else available
            chunk = bytes(self._buf[:n]) if n else b""
            if n:
                del self._buf[:n]
        if n:
            outdata[:n] = chunk
        if n < need:
            outdata[n:need] = b"\x00" * (need - n)
        if self._on_level is not None:
            try:
                self._on_level(pcm16_rms(chunk) if n else 0.0)
            except Exception:
                pass

    def enqueue(self, pcm: bytes) -> None:
        if not pcm:
            return
        with self._lock:
            overflow = len(self._buf) + len(pcm) - self._max_bytes
            if overflow > 0:
                # descarta o áudio mais antigo para manter a latência baixa
                del self._buf[:overflow]
            self._buf.extend(pcm)

    def flush(self) -> None:
        with self._lock:
            self._buf.clear()

    @property
    def buffered_seconds(self) -> float:
        with self._lock:
            return len(self._buf) / float(self._samplerate * 2)

    def stop(self) -> None:
        stream, self._stream = self._stream, None
        self.flush()
        if stream is not None:
            with contextlib.suppress(Exception):
                stream.abort()
            with contextlib.suppress(Exception):
                stream.stop()
            with contextlib.suppress(Exception):
                stream.close()


# ---------------------------------------------------------------------------
# Sessão Gemini Live
# ---------------------------------------------------------------------------
class GeminiLiveSession:
    """Uma sessão de voz com o Gemini Live 4 (WebSocket + áudio + tools)."""

    def __init__(
        self,
        *,
        api_key: str,
        tool_handler: ToolHandler,
        model: Optional[str] = None,
        voice: Optional[str] = None,
        language: Optional[str] = None,
        system_instruction: Optional[str] = None,
        on_state: Optional[StateFn] = None,
        on_caption: Optional[CaptionFn] = None,
        on_level: Optional[LevelFn] = None,
                on_log: Optional[LogFn] = None,
        voz_clonada: Any = None,
        get_active_brain: Optional[Callable[[], str]] = None,
    ) -> None:
        self.voz_clonada = voz_clonada
        self.get_active_brain = get_active_brain
        self._usar_clone: Optional[bool] = None
        self.api_key = api_key
        self.model = model or config.GEMINI_MODEL
        self.voice = voice or config.GEMINI_VOICE
        self.language = language or config.GEMINI_LANGUAGE
        self.system_instruction = system_instruction or config.SYSTEM_INSTRUCTION
        self.tool_handler = tool_handler

        self.on_state = on_state
        self.on_caption = on_caption
        self.on_level = on_level
        self._log = on_log or (lambda _m: None)

        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._running = False
        self._connected = False
        self._state = "off"

        self._ws: Any = None
        self._send_lock: Optional[asyncio.Lock] = None
        self._main_task: Optional[asyncio.Task] = None
        self._monitor_task: Optional[asyncio.Task] = None
        self._tool_tasks: set[asyncio.Task] = set()
        self._bg_tasks: set[asyncio.Task] = set()

        self._mic_q: Optional[asyncio.Queue] = None
        self._mic: Optional[MicCapture] = None
        self._speaker: Optional[Speaker] = None

        self._setup_done: Optional[asyncio.Event] = None
        self._turn_complete: Optional[asyncio.Event] = None

        self._resume_handle: Optional[str] = None
        self._backoff = 1.0
        self._greeted = False

        self._tools_running = 0
        self._awaiting_narration_since = 0.0
        self._last_audio_rx = 0.0
        self._last_mic_voice = 0.0
        self._suppress_output = False

        self._in_buf: list[str] = []
        self._out_buf: list[str] = []
        self._in_turn_done = True
        self._out_turn_done = True

    # ------------------------------------------------------------------ API
    @property
    def state(self) -> str:
        return self._state

    @property
    def is_running(self) -> bool:
        return self._running

    async def start(self) -> None:
        if self._running:
            return
        self._loop = asyncio.get_running_loop()
        self._send_lock = asyncio.Lock()
        self._mic_q = asyncio.Queue(maxsize=80)
        self._running = True
        self._connected = False
        self._backoff = 1.0
        self._set_state("connecting")

        # Abre microfone/alto-falante fora do loop (PortAudio pode levar dezenas de ms)
        try:
            await asyncio.to_thread(self._open_audio)
        except Exception as exc:
            self._running = False
            self._set_state("off")
            raise RuntimeError(f"Falha ao abrir microfone/alto-falante: {exc}") from exc

        self._main_task = asyncio.create_task(self._connection_loop(), name="jarvis-gemini-conn")
        self._monitor_task = asyncio.create_task(self._monitor_loop(), name="jarvis-gemini-monitor")

    async def stop(self) -> None:
        was_active = self._running or self._main_task is not None or self._speaker is not None
        self._running = False
        self._connected = False

        tasks: list[asyncio.Task] = []
        for t in (self._monitor_task, self._main_task, *self._tool_tasks, *self._bg_tasks):
            if t is not None and not t.done():
                t.cancel()
                tasks.append(t)
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._tool_tasks.clear()
        self._bg_tasks.clear()

        ws, self._ws = self._ws, None
        if ws is not None:
            with contextlib.suppress(Exception):
                await ws.close()

        if self._mic is not None or self._speaker is not None:
            await asyncio.to_thread(self._close_audio)

        self._monitor_task = None
        self._main_task = None
        if self.voz_clonada is not None:
            self.voz_clonada.parar()
        self._usar_clone = None
        self._set_state("off")
        if was_active:
            self._log("[Gemini] sessão de voz encerrada.")

    # ------------------------------------------------------------- áudio I/O
    def _open_audio(self) -> None:
        speaker = Speaker(
            samplerate=config.OUTPUT_SAMPLE_RATE,
            on_level=lambda v: self._emit_level("speaker", v),
            device=config.SPEAKER_DEVICE,
            max_buffer_seconds=120.0,
        )
        speaker.start()
        if self.voz_clonada is not None:
            def tocar(pcm: bytes) -> None:
                self._last_audio_rx = time.monotonic()
                speaker.enqueue(pcm)
            self.voz_clonada.tocar = tocar
        try:
            mic = MicCapture(
                loop=self._loop,  # type: ignore[arg-type]
                on_block=self._on_mic_block,
                samplerate=config.INPUT_SAMPLE_RATE,
                blocksize=config.MIC_BLOCKSIZE,
                device=config.MIC_DEVICE,
            )
            mic.open()
        except Exception:
            speaker.stop()
            raise
        self._speaker = speaker
        self._mic = mic

    def _close_audio(self) -> None:
        mic, self._mic = self._mic, None
        if mic is not None:
            mic.close()
        speaker, self._speaker = self._speaker, None
        if speaker is not None:
            speaker.stop()

    def _on_mic_block(self, data: bytes, rms: float) -> None:
        """Chamado no thread do loop asyncio (via call_soon_threadsafe)."""
        now = time.monotonic()
        if rms >= config.LISTENING_RMS_THRESHOLD:
            self._last_mic_voice = now
        self._emit_level("mic", rms)
        q = self._mic_q
        if q is not None:
            if q.full():
                with contextlib.suppress(asyncio.QueueEmpty):
                    q.get_nowait()
            with contextlib.suppress(asyncio.QueueFull):
                q.put_nowait(data)

    def _drain_mic_queue(self) -> None:
        q = self._mic_q
        if q is None:
            return
        while True:
            try:
                q.get_nowait()
            except asyncio.QueueEmpty:
                break

    def _emit_level(self, scope: str, value: float) -> None:
        if self.on_level is None:
            return
        value = max(0.0, min(1.0, float(value)))
        # Microfone e alto-falante compartilham o mesmo medidor do avatar.
        # O callback do alto-falante roda continuamente (silêncio = 0.0): sem o filtro
        # abaixo, esse silêncio apagaria o nível do microfone enquanto o JARVIS escuta
        # (e o microfone apagaria o nível da voz enquanto ele fala).
        if scope == "speaker":
            if self._state != "speaking" and value <= 0.0:
                return
        elif scope == "mic":
            if self._state == "speaking":
                return
        try:
            self.on_level(value)
        except Exception:
            pass

    # ------------------------------------------------------------- conexão
    def _brain_instruction(self) -> str:
        brain = self.get_active_brain() if self.get_active_brain is not None else ""
        if brain == "chatgpt" or brain == "opencode" or brain.startswith("claude"):
            nome = "ChatGPT" if brain == "chatgpt" else ("OpenCode" if brain == "opencode" else "Claude")
            return (
                f"\n\nCérebro ativo no painel agora: {nome}. "
                f"Sempre que o senhor pedir para pesquisar, fazer uma tarefa, executar algo ou consultar o {nome}, "
                "chame IMEDIATAMENTE a função enviar_para_opencode e, quando ela retornar, leia a resposta em voz alta."
            )
        if brain == "gemini":
            return "\n\nCérebro ativo no painel agora: Gemini (você mesmo). Responda diretamente por voz."
        return ""

    def _build_setup(self) -> dict[str, Any]:
        setup: dict[str, Any] = {
            "model": f"models/{self.model}",
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {
                    "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": self.voice}},
                    "languageCode": self.language,
                },
            },
            "systemInstruction": {"parts": [{"text": self.system_instruction +
                self._brain_instruction() +
                "\n\nQuando pedirem para olhar, ver ou ler a tela, use a função ver_tela e responda você mesmo, sem encaminhar."}]},
            "tools": [{"functionDeclarations": [TOOL_DECLARATION, TELA_DECLARATION]}],
            "inputAudioTranscription": {},
            "outputAudioTranscription": {},
        }
        # precisa ser enviado sempre, senão o servidor não entrega o código de retomada
        setup["sessionResumption"] = {"handle": self._resume_handle} if self._resume_handle else {}
        return {"setup": setup}

    async def _send(self, ws: Any, payload: dict[str, Any]) -> None:
        data = json.dumps(payload, ensure_ascii=False)
        lock = self._send_lock
        if lock is None:
            await ws.send(data)
            return
        async with lock:
            await ws.send(data)

    async def _connection_loop(self) -> None:
        while self._running:
            try:
                await self._run_connection()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self._log(f"[Gemini] conexão encerrada: {type(exc).__name__}: {exc}")
            if not self._running:
                break
            self._connected = False
            self._set_state("connecting")
            delay = self._backoff
            self._log(f"[Gemini] reconectando em {delay:.0f}s...")
            await asyncio.sleep(delay)
            self._backoff = min(self._backoff * 2.0, 10.0)

    async def _run_connection(self) -> None:
        if not self.api_key:
            raise RuntimeError("GEMINI_API_KEY não configurada")

        url = f"{config.GEMINI_WS_URL}?key={quote(self.api_key, safe='')}"
        self._setup_done = asyncio.Event()
        self._turn_complete = asyncio.Event()
        self._drain_mic_queue()
        if self._speaker is not None:
            self._speaker.flush()

        async with websockets.connect(
            url,
            open_timeout=15,
            ping_interval=20,
            ping_timeout=20,
            max_size=None,
            close_timeout=5,
        ) as ws:
            self._ws = ws
            await self._send(ws, self._build_setup())
            sender = asyncio.create_task(self._mic_sender(ws), name="jarvis-gemini-mic")
            watchdog = asyncio.create_task(self._setup_watchdog(ws), name="jarvis-gemini-watchdog")
            try:
                async for raw in ws:
                    await self._handle_message(raw)
            finally:
                if not self._setup_done.is_set():
                    self._resume_handle = None  # código vencido: recomeça do zero
                for t in (sender, watchdog):
                    if not t.done():
                        t.cancel()
                await asyncio.gather(sender, watchdog, return_exceptions=True)
                if self._ws is ws:
                    self._ws = None
                self._connected = False

    async def _setup_watchdog(self, ws: Any) -> None:
        assert self._setup_done is not None
        try:
            await asyncio.wait_for(self._setup_done.wait(), timeout=15.0)
        except asyncio.TimeoutError:
            self._log("[Gemini] o servidor não confirmou o setup em 15s; fechando conexão.")
            with contextlib.suppress(Exception):
                await ws.close()

    async def _mic_sender(self, ws: Any) -> None:
        assert self._setup_done is not None
        await self._setup_done.wait()
        mime = f"audio/pcm;rate={config.INPUT_SAMPLE_RATE}"
        while True:
            chunk = await self._mic_q.get()  # type: ignore[union-attr]
            if not chunk:
                continue
            if config.MIC_MUTE_WHILE_SPEAKING and self._speaker is not None and self._speaker.buffered_seconds > 0.05:
                continue
            b64 = base64.b64encode(chunk).decode("ascii")
            await self._send(ws, {"realtimeInput": {"audio": {"data": b64, "mimeType": mime}}})

    # ------------------------------------------------------- mensagens do servidor
    async def _handle_message(self, raw: Any) -> None:
        if isinstance(raw, (bytes, bytearray)):
            raw = raw.decode("utf-8", "replace")
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return
        if not isinstance(data, dict) or not data:
            return

        if "setupComplete" in data:
            self._connected = True
            self._backoff = 1.0
            if self._setup_done is not None:
                self._setup_done.set()
            self._log(f"[Gemini] sessão conectada (modelo={self.model}, voz={self.voice}).")
            self._maybe_greet()

        if "sessionResumptionUpdate" in data:
            upd = data.get("sessionResumptionUpdate") or {}
            if upd.get("resumable") and upd.get("newHandle"):
                self._resume_handle = upd["newHandle"]

        if "toolCall" in data:
            calls = (data.get("toolCall") or {}).get("functionCalls") or []
            for fc in calls:
                if isinstance(fc, dict):
                    self._spawn_tool_call(fc)

        if "serverContent" in data:
            sc = data.get("serverContent") or {}
            if isinstance(sc, dict):
                self._handle_server_content(sc)

        if "goAway" in data:
            self._log("[Gemini] goAway recebido; encerrando para reconectar com retomada de sessão.")
            ws = self._ws
            if ws is not None:
                asyncio.create_task(ws.close())

        if "error" in data and data.get("error"):
            self._log(f"[Gemini] erro do servidor: {str(data['error'])[:300]}")

    def _handle_server_content(self, sc: dict[str, Any]) -> None:
        if sc.get("interrupted"):
            if self._speaker is not None:
                self._speaker.flush()
            if self.voz_clonada is not None:
                self.voz_clonada.parar()
            self._usar_clone = None
            self._awaiting_narration_since = 0.0
            if self._turn_complete is not None:
                self._turn_complete.set()
            self._log("[Gemini] fala interrompida pelo usuário (barge-in).")

        in_tr = sc.get("inputTranscription") or {}
        in_text = in_tr.get("text") if isinstance(in_tr, dict) else None
        if in_text:
            self._suppress_output = False
            if self._in_turn_done:
                self._in_buf = []
                self._in_turn_done = False
            self._in_buf.append(str(in_text))
            self._emit_caption("".join(self._in_buf), "user")

        out_tr = sc.get("outputTranscription") or {}
        out_text = out_tr.get("text") if isinstance(out_tr, dict) else None
        if out_text and not self._suppress_output:
            if self._out_turn_done:
                self._out_buf = []
                self._out_turn_done = False
            self._out_buf.append(str(out_text))
            self._emit_caption("".join(self._out_buf), "jarvis")
            if self._clonando():
                self.voz_clonada.alimentar(str(out_text))

        turn = sc.get("modelTurn") or {}
        parts = turn.get("parts") if isinstance(turn, dict) else None
        for part in parts or []:
            if not isinstance(part, dict):
                continue
            inline = part.get("inlineData") or part.get("inline_data")
            if isinstance(inline, dict):
                if self._suppress_output:
                    continue
                mime = str(inline.get("mimeType") or inline.get("mime_type") or "").lower()
                b64 = inline.get("data") or ""
                if b64 and ("pcm" in mime or "audio" in mime):
                    try:
                        pcm = base64.b64decode(b64)
                    except Exception:
                        continue
                    self._last_audio_rx = time.monotonic()
                    self._awaiting_narration_since = 0.0
                    if self._speaker is not None and not self._clonando():
                        self._speaker.enqueue(pcm)
            elif part.get("text"):
                self._log(f"[Gemini] texto do modelo: {str(part['text'])[:200]}")

        if sc.get("turnComplete"):
            self._suppress_output = False
            self._awaiting_narration_since = 0.0
            self._in_turn_done = True
            self._out_turn_done = True
            if self._usar_clone:
                self.voz_clonada.fim_do_turno()
            self._usar_clone = None
            if self._turn_complete is not None:
                self._turn_complete.set()

    def _clonando(self) -> bool:
        """Decide uma vez por resposta: voz clonada (se pronta) ou voz do Gemini."""
        if self._usar_clone is None:
            self._usar_clone = self.voz_clonada is not None and self.voz_clonada.pronta and getattr(self.voz_clonada, "usar", True)
        return self._usar_clone

    def _emit_caption(self, text: str, who: str) -> None:
        if not config.AVATAR_CAPTIONS or self.on_caption is None:
            return
        try:
            self.on_caption(text, who)
        except Exception:
            pass

    # --------------------------------------------------------------- saudação
    def _maybe_greet(self) -> None:
        if self._greeted or not config.GREET_ON_START:
            return
        self._greeted = True
        task = asyncio.create_task(self._send_greeting(), name="jarvis-gemini-greet")
        self._bg_tasks.add(task)
        task.add_done_callback(self._bg_tasks.discard)

    async def _send_greeting(self) -> None:
        try:
            await asyncio.sleep(0.15)
            ws = self._ws
            if ws is None or self._turn_complete is None:
                return
            self._turn_complete.clear()
            self._out_turn_done = True
            self._in_turn_done = True
            await self._send(
                ws,
                {
                    "clientContent": {
                        "turns": [
                            {
                                "role": "user",
                                "parts": [
                                    {
                                        "text": (
                                            "(Sistema: a sessão de voz com o senhor foi iniciada. "
                                            "Cumprimente-o brevemente e pergunte o que ele deseja.)"
                                        )
                                    }
                                ],
                            }
                        ],
                        "turnComplete": True,
                    }
                },
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self._log(f"[Gemini] falha ao enviar saudação inicial: {exc}")

    # ---------------------------------------------------------- function calling
    def _spawn_tool_call(self, fc: dict[str, Any]) -> None:
        name = str(fc.get("name") or fc.get("name_") or "")
        call_id = str(fc.get("id") or "")
        args = fc.get("args") or {}
        if not isinstance(args, dict):
            args = {}

        if name == "ver_tela":
            self._tools_running += 1
            task = asyncio.create_task(self._run_ver_tela(call_id), name="jarvis-gemini-tela")
        elif name != TOOL_NAME:
            self._log(f"[Gemini] função desconhecida recebida: {name!r}")
            task = asyncio.create_task(
                self._send_unknown_tool(call_id, name), name="jarvis-gemini-unknown-tool"
            )
        else:
            tarefa = str(args.get("tarefa") or "").strip()
            detalhes = str(args.get("detalhes") or "").strip()
            self._tools_running += 1
            if self._turn_complete is not None:
                self._turn_complete.clear()
            self._log(f"[Gemini] toolCall -> tarefa={tarefa!r} | detalhes={detalhes[:200]!r}")
            task = asyncio.create_task(
                self._run_tool_call(call_id, tarefa, detalhes, self._ws), name="jarvis-gemini-tool"
            )
        self._tool_tasks.add(task)
        task.add_done_callback(self._tool_tasks.discard)

    async def update_personality(self, new_instruction: str) -> None:
        """Atualiza a personalidade na sessão ativa sem derrubar a conversa."""
        self.system_instruction = new_instruction
        ws = self._ws
        if ws is None or not self._connected:
            return
        msg = (
            "(Sistema: o usuário atualizou suas preferências de personalidade. "
            "Siga a partir de agora estas instruções, sem precisar responder a este aviso:\n"
            f"{new_instruction})"
        )
        with contextlib.suppress(Exception):
            await self._send(ws, {
                "clientContent": {
                    "turns": [{"role": "user", "parts": [{"text": msg}]}],
                    "turnComplete": False,
                }
            })

    async def notify_brain_change(self, brain: str) -> None:
        """Avisa o Gemini Live na sessão ativa que o usuário trocou o cérebro no painel."""
        ws = self._ws
        if ws is None or not self._connected:
            return
        if brain == "chatgpt" or brain == "opencode" or brain.startswith("claude"):
            nome = "ChatGPT" if brain == "chatgpt" else ("OpenCode" if brain == "opencode" else "Claude")
            msg = (
                f"(Sistema: o usuário selecionou o cérebro {nome} no painel. "
                f"A partir de agora, encaminhe tarefas, pesquisas e pedidos para o {nome} "
                "usando enviar_para_opencode e narre o resultado quando retornar. Não precisa responder a este aviso.)"
            )
        elif brain == "gemini":
            msg = "(Sistema: o usuário selecionou o cérebro Gemini no painel. Responda diretamente por voz. Não precisa responder a este aviso.)"
        else:
            return
        with contextlib.suppress(Exception):
            await self._send(ws, {
                "clientContent": {
                    "turns": [{"role": "user", "parts": [{"text": msg}]}],
                    "turnComplete": False,
                }
            })

    async def _run_tool_call(self, call_id: str, tarefa: str, detalhes: str, ws_origem: Any) -> None:
        try:
            try:
                if tarefa:
                    result_text = await self.tool_handler(tarefa, detalhes)
                else:
                    result_text = "A tarefa recebida estava vazia; nada foi executado."
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                result_text = f"Falha ao executar a tarefa: {exc}"
                self._log(f"[Gemini] erro no executor: {type(exc).__name__}: {exc}")

            if not isinstance(result_text, str) or not result_text.strip():
                result_text = "Tarefa concluída."

            # Regra da Live API: não enviar toolResponse no meio de um turno do modelo.
            if self._turn_complete is not None:
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(self._turn_complete.wait(), timeout=2.0)

            while self._running:
                ws = self._ws
                if ws is None or not self._connected:  # reconectando: espera voltar
                    await asyncio.sleep(0.5)
                    continue
                if ws is ws_origem:
                    payload: dict[str, Any] = {"toolResponse": {"functionResponses": [
                        {"id": call_id, "name": TOOL_NAME, "response": {"result": result_text}}
                    ]}}
                    tipo = "toolResponse"
                else:  # a conexão mudou: o call_id antigo não vale mais
                    texto = (
                        "(Sistema: a conexão caiu e voltou enquanto uma tarefa era executada. "
                        "Narre agora ao senhor a conclusão. O resultado abaixo é só informação; "
                        "não execute a tarefa de novo.)\n"
                        f"Tarefa: {tarefa}\nResultado: {result_text}"
                    )
                    payload = {"clientContent": {
                        "turns": [{"role": "user", "parts": [{"text": texto}]}],
                        "turnComplete": True,
                    }}
                    tipo = "resultado após reconexão"
                if self._turn_complete is not None:
                    self._turn_complete.clear()
                self._suppress_output = False
                self._awaiting_narration_since = time.monotonic()
                try:
                    await self._send(ws, payload)
                except Exception as exc:  # caiu bem na hora do envio: tenta de novo
                    self._log(f"[Gemini] falha ao enviar o resultado: {type(exc).__name__}: {exc}")
                    await asyncio.sleep(0.5)
                    continue
                self._log(f"[Gemini] {tipo} enviado (id={call_id}, {len(result_text)} chars).")
                break
        finally:
            self._tools_running = max(0, self._tools_running - 1)

    async def enviar_tela(self, pedido: str = "") -> None:
        """Fotografa a tela e manda para o Gemini olhar."""
        jpg = await asyncio.to_thread(tela.capturar)
        ws = self._ws
        if ws is None or not self._connected:
            raise RuntimeError("a conversa ainda não está conectada")
        b64 = base64.b64encode(jpg).decode("ascii")
        await self._send(ws, {"realtimeInput": {"video": {"data": b64, "mimeType": "image/jpeg"}}})
        if pedido:
            await self._send(ws, {"realtimeInput": {"text": pedido}})
        self._log(f"[tela] imagem enviada ({len(jpg) // 1024} KB).")

    async def _run_ver_tela(self, call_id: str) -> None:
        try:
            try:
                await self.enviar_tela()
                resultado = "A foto da tela acabou de ser enviada. Olhe a imagem e responda ao pedido; se não enxergar, diga."
            except Exception as exc:
                resultado = f"Não consegui ver a tela: {exc}"
                self._log(f"[tela] {resultado}")
            ws = self._ws
            if ws is not None:
                self._awaiting_narration_since = time.monotonic()
                await self._send(ws, {"toolResponse": {"functionResponses": [
                    {"id": call_id, "name": "ver_tela", "response": {"result": resultado}}]}})
        finally:
            self._tools_running = max(0, self._tools_running - 1)

    async def _send_unknown_tool(self, call_id: str, name: str) -> None:
        ws = self._ws
        if ws is None:
            return
        with contextlib.suppress(Exception):
            await self._send(
                ws,
                {
                    "toolResponse": {
                        "functionResponses": [
                            {
                                "id": call_id,
                                "name": name or "desconhecida",
                                "response": {"result": "Função não suportada."},
                            }
                        ]
                    }
                },
            )

    # --------------------------------------------------------- máquina de estados
    async def _monitor_loop(self) -> None:
        while self._running:
            self._refresh_state()
            await asyncio.sleep(0.05)

    def interromper_fala(self) -> None:
        """Silencia imediatamente a fala atual e descarta o restante do turno do Gemini."""
        self._suppress_output = True
        self._awaiting_narration_since = 0.0
        self._last_audio_rx = 0.0
        self._out_buf = []
        self._out_turn_done = True
        self._usar_clone = None
        if self.voz_clonada is not None:
            self.voz_clonada.parar()
        if self._speaker is not None:
            self._speaker.flush()
        self._refresh_state()

    def _refresh_state(self) -> None:
        now = time.monotonic()
        self._refresh_state_impl(now)

    def _refresh_state_impl(self, now: float) -> None:
        if not self._running:
            new_state = "off"
        elif not self._connected:
            new_state = "connecting"
        elif self._tools_running > 0:
            new_state = "thinking"
        elif self._speaker is not None and (
            (self.voz_clonada is not None and self.voz_clonada.ocupada)
            or self._speaker.buffered_seconds > 0.04 or (now - self._last_audio_rx) < 0.12
        ):
            new_state = "speaking"
        elif self._awaiting_narration_since and (now - self._awaiting_narration_since) < 15.0:
            new_state = "thinking"
        else:
            if self._awaiting_narration_since and (now - self._awaiting_narration_since) >= 15.0:
                self._awaiting_narration_since = 0.0
            if (now - self._last_mic_voice) < 0.7:
                new_state = "listening"
            else:
                new_state = "idle"
        self._set_state(new_state)

    def _set_state(self, state: str) -> None:
        if state == self._state:
            return
        self._state = state
        if self.on_state is not None:
            try:
                self.on_state(state)
            except Exception:
                pass
