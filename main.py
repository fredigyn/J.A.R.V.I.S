# -*- coding: utf-8 -*-
"""
J.A.R.V.I.S. — ponto de entrada.

Arquitetura de threads (a janela nunca congela):
- Thread principal   : loop gráfico do PyWebView (Edge WebView2) — janela transparente.
- Thread "jarvis-ui" : única thread que chama window.evaluate_js (fila com coalescência:
                       o estado mais recente vence, níveis de áudio são limitados a ~20/s).
- Thread "runtime"   : loop asyncio dedicado ao Gemini Live (WebSocket + áudio) e ao
                       OpenCodeBridge (subprocess assíncrono). Nunca bloqueia a UI.

A ponte JS <-> Python é o objeto `JarvisApi` exposto em `window.pywebview.api`:
- toggle_session(): chamado no duplo clique do avatar (e no menu de botão direito)
- quit_app():       encerra o JARVIS (menu de botão direito)
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import re
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Optional

import atalho
import config
from opencode_bridge import OpenCodeBridge
from voz_clonada import VozClonada

log = logging.getLogger("jarvis")


# ---------------------------------------------------------------------------
# Log
# ---------------------------------------------------------------------------
class _OcultarChaves(logging.Filter):
    """Troca chaves de API por asteriscos antes de gravar no log."""

    def filter(self, registro: logging.LogRecord) -> bool:
        texto = registro.getMessage()
        registro.msg = re.sub(r"(key=)[^&\s'\"]+|AIza[\w-]{20,}", lambda m: (m.group(1) or "") + "********", texto)
        registro.args = ()
        return True


def _setup_logging() -> None:
    log.addFilter(_OcultarChaves())
    log.setLevel(logging.INFO)
    log.propagate = False
    fmt = logging.Formatter("%(asctime)s %(message)s", datefmt="%H:%M:%S")

    # Console (UTF-8 quando possível)
    with contextlib.suppress(Exception):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    log.addHandler(sh)

    # Arquivo (jarvis.log ao lado do projeto)
    with contextlib.suppress(Exception):
        fh = logging.FileHandler(config.BASE_DIR / "jarvis.log", encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(fh)


def _log(msg: str) -> None:
    log.info(msg)


# ---------------------------------------------------------------------------
# Ponte UI (thread dedicada para evaluate_js)
# ---------------------------------------------------------------------------
class UiBridge:
    """Entrega atualizações ao avatar (JS) fora das threads de áudio/runtime."""

    def __init__(self, log_fn: Callable[[str], None] = _log) -> None:
        self.window: Any = None
        self._log = log_fn
        self._cv = threading.Condition()
        self._pending_state: Optional[str] = None
        self._pending_caption: Optional[tuple[str, str]] = None
        self._pending_hint: Optional[str] = None
        self._pending_level: Optional[float] = None
        self._last_level_at = 0.0
        self._closed = False
        self._thread = threading.Thread(target=self._worker, name="jarvis-ui", daemon=True)
        self._thread.start()

    def attach(self, window: Any) -> None:
        self.window = window

    def set_state(self, state: str) -> None:
        with self._cv:
            self._pending_state = state
            self._cv.notify()

    def set_caption(self, text: str, who: str = "jarvis") -> None:
        with self._cv:
            self._pending_caption = (text or "", who or "jarvis")
            self._cv.notify()

    def set_hint(self, text: str) -> None:
        with self._cv:
            self._pending_hint = text or ""
            self._cv.notify()

    def set_level(self, value: float) -> None:
        """Nível 0..1 vindo do áudio; limitado a ~20 atualizações por segundo."""
        now = time.monotonic()
        with self._cv:
            if now - self._last_level_at < 0.05:
                return
            self._last_level_at = now
            self._pending_level = value
            self._cv.notify()

    def _worker(self) -> None:
        while True:
            with self._cv:
                while (
                    not self._closed
                    and self._pending_state is None
                    and self._pending_caption is None
                    and self._pending_hint is None
                    and self._pending_level is None
                ):
                    self._cv.wait()
                if self._closed:
                    return
                state = self._pending_state
                caption = self._pending_caption
                hint = self._pending_hint
                level = self._pending_level
                self._pending_state = None
                self._pending_caption = None
                self._pending_hint = None
                self._pending_level = None

            win = self.window
            if win is None:
                continue
            try:
                if state is not None:
                    win.evaluate_js(
                        "window.jarvisAvatar && window.jarvisAvatar.setState(%s)"
                        % json.dumps(state)
                    )
                if caption is not None:
                    text, who = caption
                    win.evaluate_js(
                        "window.jarvisAvatar && window.jarvisAvatar.setCaption(%s, %s)"
                        % (json.dumps(text, ensure_ascii=False), json.dumps(who))
                    )
                if hint is not None:
                    win.evaluate_js(
                        "window.jarvisAvatar && window.jarvisAvatar.setHint(%s)"
                        % json.dumps(hint, ensure_ascii=False)
                    )
                if level is not None:
                    win.evaluate_js(
                        "window.jarvisAvatar && window.jarvisAvatar.setLevel(%.3f)" % float(level)
                    )
            except Exception as exc:  # janela fechando, página recarregando etc.
                if not self._closed:
                    self._log(f"[UI] falha ao atualizar o avatar: {exc}")

    def close(self) -> None:
        """Para a fila de atualizações e espera a thread terminar (não deixa evaluate_js pendente)."""
        with self._cv:
            self._closed = True
            self._pending_state = None
            self._pending_caption = None
            self._pending_hint = None
            self._pending_level = None
            self._cv.notify()
        if threading.current_thread() is not self._thread:
            self._thread.join(timeout=1.5)


# ---------------------------------------------------------------------------
# Runtime asyncio (Gemini Live + OpenCode) em thread própria
# ---------------------------------------------------------------------------
class JarvisRuntime:
    def __init__(self, ui: UiBridge, log_fn: Callable[[str], None] = _log) -> None:
        self.ui = ui
        self._log = log_fn
        self.loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._run_loop, name="jarvis-runtime", daemon=True)
        self.bridge = OpenCodeBridge(log=log_fn)
        # Pontes pesadas são carregadas sob demanda, sem atrasar a abertura do avatar.
        self.chatgpt_bridge = None
        self.claude_bridges: dict[str, Any] = {}
        self.active_brain = self._load_active_brain()
        self.voz = VozClonada(log=log_fn)
        self.session: Optional[Any] = None
        self._active = False
        self._state = "off"
        self._shutdown_done = threading.Event()

    # -- cérebro selecionado ---------------------------------------------------
    @staticmethod
    def _brain_state_path() -> Path:
        root = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))
        return root / "Jarvis-leve" / "estado.json"

    @classmethod
    def _load_active_brain(cls) -> str:
        allowed = {"chatgpt", "opencode", "gemini", "claude", "claude-2", "claude-3", "claude-4", "claude-5"}
        try:
            path, campo = cls._brain_state_path(), "cerebro"
            if not path.exists():  # sem estado.json, vale o que o painel salvou
                path, campo = path.with_name("painel-config.json"), "brain"
            data = json.loads(path.read_text(encoding="utf-8"))
            value = str(data.get(campo, "opencode")).lower()
            return value if value in allowed else "opencode"
        except Exception:
            return "opencode"

    def gravar_painel_config(self, mic_open: Optional[bool] = None) -> bool:
        """Grava painel-config.json sempre com o mesmo cérebro do estado.json."""
        path = self._brain_state_path().with_name("painel-config.json")
        if mic_open is None:  # mantém o microfone como estava
            try:
                mic_open = bool(json.loads(path.read_text(encoding="utf-8")).get("mic_open", False))
            except Exception:
                mic_open = False
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"brain": self.active_brain, "mic_open": bool(mic_open)},
                                       ensure_ascii=False, indent=2), encoding="utf-8")
            return True
        except OSError as exc:
            self._log(f"[JARVIS] não foi possível salvar painel-config.json: {exc}")
            return False

    def set_active_brain(self, brain: str) -> dict[str, Any]:
        brain = str(brain or "").strip().lower()
        allowed = {"chatgpt", "opencode", "gemini", "claude", "claude-2", "claude-3", "claude-4", "claude-5"}
        if brain not in allowed:
            return {"ok": False, "cerebro": self.active_brain, "erro": "Cérebro inválido."}
        self.active_brain = brain
        path = self._brain_state_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"cerebro": brain}, ensure_ascii=False, indent=2), encoding="utf-8")
        self.gravar_painel_config()
        self._log(f"[JARVIS] cérebro selecionado: {brain}")
        if self._active and self.session is not None:
            with contextlib.suppress(Exception):
                self.submit(self.session.notify_brain_change(brain))
        return {"ok": True, "cerebro": brain}

    def get_active_brain(self) -> str:
        return self.active_brain
    # -- ciclo de vida ---------------------------------------------------------
    def start(self) -> None:
        if not self._thread.is_alive():
            self._thread.start()

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self.loop)
        try:
            self.loop.run_forever()
        finally:
            with contextlib.suppress(Exception):
                pending = asyncio.all_tasks(self.loop)
                for task in pending:
                    task.cancel()
                if pending:
                    self.loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            with contextlib.suppress(Exception):
                self.loop.close()

    def submit(self, coro) -> Any:
        return asyncio.run_coroutine_threadsafe(coro, self.loop)

    def shutdown(self) -> None:
        """Encerra a sessão de voz e o loop asyncio (idempotente, seguro entre threads)."""
        if self._shutdown_done.is_set():
            return
        self._shutdown_done.set()
        self.voz.desligar()
        if self._thread.is_alive():
            try:
                fut = self.submit(self._stop_session("encerrada"))
                with contextlib.suppress(Exception):
                    fut.result(timeout=8)
            except Exception:
                pass
            with contextlib.suppress(Exception):
                self.loop.call_soon_threadsafe(self.loop.stop)
            self._thread.join(timeout=5)
        self._log("[JARVIS] runtime encerrado.")

    # -- comandos vindos da UI -------------------------------------------------
    def toggle_session(self) -> None:
        """Chamado pela API JS (duplo clique). Agenda o toggle no loop do runtime."""
        if not self._thread.is_alive():
            self._log("[JARVIS] runtime ainda não iniciado; ignorando toggle.")
            return
        try:
            self.submit(self._toggle_session())
        except RuntimeError as exc:
            self._log(f"[JARVIS] não foi possível agendar toggle: {exc}")

    async def _toggle_session(self) -> None:
        if self._active:
            await self._stop_session("encerrada pelo usuário")
        else:
            await self._start_session()

    # -- sessão Gemini Live ----------------------------------------------------
    async def _start_session(self) -> None:
        if self._active:
            return
        if not config.GEMINI_API_KEY:
            self._log("[JARVIS] GEMINI_API_KEY ausente. Crie um arquivo .env com GEMINI_API_KEY=...")
            self.ui.set_hint("Configure GEMINI_API_KEY no arquivo .env para ativar a voz")
            return

        # Áudio, NumPy e WebSocket só são importados quando o usuário liga a voz.
        from gemini_live import GeminiLiveSession

        self._active = True
        self._log("=" * 58)
        self._log(
            f"[JARVIS] iniciando sessão de voz | modelo={config.GEMINI_MODEL} | "
            f"voz={config.GEMINI_VOICE} | idioma={config.GEMINI_LANGUAGE}"
        )
        session = GeminiLiveSession(
            api_key=config.GEMINI_API_KEY,
            tool_handler=self._handle_tool,
            on_state=self._on_state,
            on_caption=self._on_caption,
            on_level=self._on_level,
            on_log=self._log,
            voz_clonada=self.voz,
            get_active_brain=self.get_active_brain,
        )
        self.session = session
        try:
            # em segundo plano: conferir o servidor de voz leva ~2 s e atrasava a animacao
            threading.Thread(target=self.voz.ligar, daemon=True).start()
            await session.start()
        except Exception as exc:
            self._log(f"[JARVIS] falha ao iniciar a sessão de voz: {exc}")
            self._active = False
            if self.session is session:
                self.session = None
            with contextlib.suppress(Exception):
                await session.stop()
            self._set_state("off")
            self.ui.set_hint(f"Não foi possível abrir o áudio: {exc}")

    async def _stop_session(self, reason: str = "") -> None:
        self._active = False
        session, self.session = self.session, None
        if session is not None:
            try:
                await session.stop()
            except Exception as exc:
                self._log(f"[JARVIS] erro ao encerrar a sessão: {type(exc).__name__}: {exc}")
        self._set_state("off")
        self.ui.set_hint("Sessão encerrada. Duplo clique para falar novamente.")
        self._log(f"[JARVIS] sessão de voz encerrada ({reason or 'motivo não informado'}).")

    # -- callbacks da sessão -----------------------------------------------------
    def _on_state(self, state: str) -> None:
        if state == self._state:
            return
        self._state = state
        self.ui.set_state(state)
        self._log(f"[estado] {state}")

    def _on_caption(self, text: str, who: str) -> None:
        self.ui.set_caption(text, who)

    def _on_level(self, value: float) -> None:
        self.ui.set_level(value)

    def obter_chatgpt(self):
        """Cria a ponte do ChatGPT so no primeiro uso (tarefa ou botao)."""
        if self.chatgpt_bridge is None:
            from chatgpt_cdp_bridge import ChatGPTCDPBridge
            self.chatgpt_bridge = ChatGPTCDPBridge(log=self._log)
        return self.chatgpt_bridge

    def obter_claude(self, brain: str):
        """Cria a ponte da conta Claude selecionada só no primeiro uso."""
        bridge = self.claude_bridges.get(brain)
        if bridge is None:
            from claude_cdp_bridge import ClaudeCDPBridge
            bridge = ClaudeCDPBridge(brain=brain, log=self._log)
            self.claude_bridges[brain] = bridge
        return bridge

    def _abrir_painel_opencode(self, sessao: str = "") -> None:
        """Abre a janela do OpenCode na sessão da tarefa (espelho do cérebro)."""
        try:
            import janela_cerebro
            threading.Thread(
                target=janela_cerebro.abrir_opencode,
                args=(sessao or None,),
                name="jarvis-opencode-painel",
                daemon=True,
            ).start()
            self._log(f"[OpenCode] abrindo painel | sessão={sessao or 'última'}")
        except Exception as exc:
            self._log(f"[OpenCode] não foi possível abrir o painel: {exc}")

    async def _handle_tool(self, tarefa: str, detalhes: str) -> str:
        """Roteia a delegação para o cérebro escolhido sem bloquear o áudio."""
        brain = self.active_brain
        self._log(f"[JARVIS] delegação recebida | cérebro={brain} | tarefa={tarefa!r}")
        if detalhes:
            self._log(f"[JARVIS] detalhes: {detalhes[:400]}")
        self.ui.set_hint(f"Encaminhando para {brain}: {tarefa}")
        if brain == "chatgpt":
            return await self.obter_chatgpt().run_task(tarefa, detalhes)
        if brain.startswith("claude"):
            return await self.obter_claude(brain).run_task(tarefa, detalhes)
        if brain == "opencode":
            result = await self.bridge.run_task(tarefa, detalhes)
            self._log(
                f"[OpenCode] concluído em {result.duration_s:.1f}s | ok={result.ok} | "
                f"tools={result.tools_used or '-'} | resumo={result.summary[:240]!r}"
            )
            self._abrir_painel_opencode(result.session_id)
            return result.as_tool_result()
        if brain == "gemini":
            return "O Gemini Live já é o cérebro de voz desta sessão. Selecione ChatGPT ou OpenCode para delegar uma tarefa."
        return f"O cérebro {brain} está listado no seletor, mas ainda não possui uma ponte configurada nesta versão."

# ---------------------------------------------------------------------------
# API exposta ao JavaScript (window.pywebview.api)
# ---------------------------------------------------------------------------
class JarvisApi:
    def __init__(
        self,
        runtime: JarvisRuntime,
        get_window: Callable[[], Any],
        log_fn: Callable[[str], None] = _log,
        ui: Optional[UiBridge] = None,
    ) -> None:
        self._runtime = runtime
        self._get_window = get_window
        self._log = log_fn
        self._ui = ui

    def toggle_session(self) -> dict[str, Any]:
        """Duplo clique no avatar (ou item do menu): inicia/encerra a sessão de voz."""
        self._log("[API] toggle_session")
        self._runtime.toggle_session()
        return {"ok": True}

    def menu_config(self, x: float, y: float) -> None:
        """Botão direito no reator: abre o menu de configurações junto do mouse."""
        paineis = getattr(self._runtime, "painel_api", None)
        if paineis is not None:
            paineis.mostrar_menu(x, y)

    def arrastar(self) -> None:
        import arrastar
        arrastar.arrastar(self._get_window())

    def quit_app(self) -> dict[str, Any]:
        """Botão direito -> Sair do JARVIS."""
        self._log("[API] quit_app")
        win = self._get_window()
        if win is not None:
            threading.Thread(target=self._destroy_window, args=(win,), name="jarvis-quit", daemon=True).start()
        return {"ok": True}

    def get_status(self) -> dict[str, Any]:
        return {"state": self._runtime._state, "active": bool(self._runtime._active)}

    def _destroy_window(self, win: Any) -> None:
        # Para a fila de atualizações da UI antes de destruir a janela (evita evaluate_js em WebView descartado).
        if self._ui is not None:
            with contextlib.suppress(Exception):
                self._ui.close()
        with contextlib.suppress(Exception):
            win.destroy()


# ---------------------------------------------------------------------------
# Janela / main
# ---------------------------------------------------------------------------
def _ocultar_da_barra(hwnd: int) -> None:
    """Tira o ícone da barra de tarefas (e do Alt+Tab); a janela continua na tela."""
    import ctypes
    from ctypes import wintypes

    u = ctypes.WinDLL("user32")
    ler = getattr(u, "GetWindowLongPtrW", u.GetWindowLongW)
    gravar = getattr(u, "SetWindowLongPtrW", u.SetWindowLongW)
    ler.argtypes = [wintypes.HWND, ctypes.c_int]
    ler.restype = ctypes.c_ssize_t
    gravar.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    u.IsWindowVisible.argtypes = [wintypes.HWND]

    estilo = ler(hwnd, -20)  # GWL_EXSTYLE
    novo = (estilo | 0x00000080) & ~0x00040000  # liga TOOLWINDOW, desliga APPWINDOW
    if novo == estilo:
        return
    visivel = u.IsWindowVisible(hwnd)
    if visivel:
        u.ShowWindow(hwnd, 0)  # esconde para a barra de tarefas perceber a troca
    gravar(hwnd, -20, novo)
    if visivel:
        u.ShowWindow(hwnd, 8)  # mostra de novo sem roubar o foco


def _enable_true_transparency(window: Any) -> None:
    """
    Ativa transparência real por pixel no Windows (contorno para pywebview 6.2.x).

    O pywebview 6.2.1 deixa o WebView2 transparente, mas o formulário WinForms continua
    pintando o fundo padrão (cinza-claro), então a janela aparece como um quadrado opaco.
    Aqui replicamos o que a versão master do pywebview faz: fundo do formulário preto +
    DWM blur-behind com região vazia, que faz o DWM compor a janela com canal alfa
    (os pixels pretos do formulário viram transparência total).
    """
    import ctypes
    from ctypes import wintypes

    native = getattr(window, "native", None)
    if native is None:
        return

    try:
        from System.Drawing import Color  # pythonnet já carregado pelo pywebview
    except Exception as exc:
        _log(f"[JARVIS] transparência: System.Drawing indisponível ({exc})")
        return

    def apply() -> None:
        with contextlib.suppress(Exception):
            native.BackColor = Color.Black
        try:
            hwnd = int(native.Handle.ToInt32())
        except Exception as exc:
            _log(f"[JARVIS] transparência: HWND indisponível ({exc})")
            return
        # 1) remove Mica/Acrylic (deixaria a janela opaca em modo escuro)
        with contextlib.suppress(Exception):
            backdrop = ctypes.c_int(1)  # DWMSBT_NONE
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, 38, ctypes.byref(backdrop), ctypes.sizeof(backdrop)
            )
        # 2) habilita canal alfa no DWM (blur-behind com região vazia = sem desfoque)
        try:
            class _DWM_BLURBEHIND(ctypes.Structure):
                _fields_ = [
                    ("dwFlags", wintypes.DWORD),
                    ("fEnable", wintypes.BOOL),
                    ("hRgnBlur", wintypes.HANDLE),
                    ("fTransitionOnMaximized", wintypes.BOOL),
                ]

            gdi32 = ctypes.windll.gdi32
            gdi32.CreateRectRgn.restype = wintypes.HRGN
            gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
            region = gdi32.CreateRectRgn(0, 0, -1, -1)
            blur = _DWM_BLURBEHIND(
                dwFlags=1 | 2,  # DWM_BB_ENABLE | DWM_BB_BLURREGION
                fEnable=True,
                hRgnBlur=region,
                fTransitionOnMaximized=False,
            )
            dwm = ctypes.windll.dwmapi
            dwm.DwmEnableBlurBehindWindow.argtypes = [wintypes.HWND, ctypes.c_void_p]
            dwm.DwmEnableBlurBehindWindow(hwnd, ctypes.byref(blur))
            gdi32.DeleteObject(region)
            _log("[JARVIS] transparência real por pixel ativada (DWM).")
        except Exception as exc:
            _log(f"[JARVIS] falha ao ativar transparência DWM: {exc}")
        try:
            _ocultar_da_barra(hwnd)
        except Exception as exc:
            _log(f"[JARVIS] não foi possível tirar da barra de tarefas: {exc}")
        with contextlib.suppress(Exception):
            native.Refresh()

    try:
        from System import Action

        if native.InvokeRequired:
            native.Invoke(Action(apply))
        else:
            apply()
    except Exception as exc:
        _log(f"[JARVIS] transparência: aplicando diretamente ({exc})")
        apply()


def _apply_window_geometry(window: Any) -> None:
    """
    Corrige o tamanho da janela e a posiciona na tela.

    No pywebview 6.2 (Windows, DPI > 100%) acontecem dois desvios:
    1. a janela criada fica alguns pixels menor que o pedido (borda interna antiga);
       -> `window.resize(largura, altura)` depois de carregada acerta o viewport.
    2. `webview.screens` pode reportar pixels físicos enquanto `window.move()` espera
       pixels lógicos.
       -> lemos a tela pelo próprio JS (`screen.width/height/availWidth/availHeight`),
          que já está em pixels lógicos/CSS.
    """
    import webview

    w, h = int(config.WINDOW_WIDTH), int(config.WINDOW_HEIGHT)

    # 1) tamanho exato do viewport
    with contextlib.suppress(Exception):
        window.resize(w, h)

    # 2) posição (pixels lógicos)
    try:
        sw = sh = aw = ah = None
        with contextlib.suppress(Exception):
            raw = window.evaluate_js(
                "JSON.stringify({sw: screen.width, sh: screen.height, "
                "aw: screen.availWidth || screen.width, ah: screen.availHeight || screen.height})"
            )
            if isinstance(raw, str) and raw.startswith("{"):
                m = json.loads(raw)
                sw, sh = float(m.get("sw") or 0), float(m.get("sh") or 0)
                aw, ah = float(m.get("aw") or sw), float(m.get("ah") or sh)

        if not sw or not sh:
            # fallback: webview.screens (normaliza a escala quando vier em pixels físicos)
            screens = list(getattr(webview, "screens", []) or [])
            if not screens:
                return
            scr = screens[0]
            scale = float(getattr(scr, "scale", 1.0) or 1.0)
            if abs(scale - 1.0) < 0.02:
                with contextlib.suppress(Exception):
                    scale = float(window.evaluate_js("window.devicePixelRatio || 1") or 1.0)
            if scale <= 0:
                scale = 1.0
            sw, sh = float(scr.width) / scale, float(scr.height) / scale
            aw = sw
            ah = sh - 48.0 / scale
            _log(f"[JARVIS] métricas via webview.screens (escala {scale:.2f})")

        pos = (config.WINDOW_POSITION or "bottom-right").strip().lower()
        mgn = float(config.WINDOW_MARGIN)
        if pos == "center":
            x, y = (sw - w) / 2.0, (sh - h) / 2.0
        elif pos == "top-left":
            x, y = mgn, mgn
        elif pos == "top-right":
            x, y = sw - w - mgn, mgn
        elif pos == "bottom-left":
            x, y = mgn, ah - h - mgn
        else:  # bottom-right (padrão)
            x, y = sw - w - mgn, ah - h - mgn
        x, y = max(0, int(round(x))), max(0, int(round(y)))
        window.move(x, y)
        _log(
            f"[JARVIS] janela {w}x{h} posicionada em ({x}, {y}) | "
            f"tela lógica {sw:.0f}x{sh:.0f} | área útil {aw:.0f}x{ah:.0f} ({pos})"
        )
    except Exception as exc:
        _log(f"[JARVIS] não foi possível posicionar a janela: {exc}")


_SINGLETON_HANDLE: Any = None


def _acquire_single_instance() -> bool:
    """
    Garante uma única instância do JARVIS por sessão do Windows (mutex nomeado).

    Se o usuário clicar duas vezes no atalho, a segunda execução encerra sem abrir
    outra janela nem outra sessão de voz.
    """
    global _SINGLETON_HANDLE
    if os.name != "nt":
        return True
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
        kernel32.CreateMutexW.restype = wintypes.HANDLE
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL
        handle = kernel32.CreateMutexW(None, False, "Local\\JarvisLeveSingleton")
        err = ctypes.get_last_error()
        if not handle:
            return True  # sem mutex, segue o baile
        if err == 183:  # ERROR_ALREADY_EXISTS
            kernel32.CloseHandle(handle)
            return False
        _SINGLETON_HANDLE = handle
        return True
    except Exception:
        return True


def main() -> int:
    _setup_logging()
    _log("=" * 58)
    _log(" J.A.R.V.I.S. — Python + PyWebView + Gemini Live 4 + OpenCode + CLAUDE + CHAT GPT")
    _log("=" * 58)

    if not _acquire_single_instance():
        _log("[JARVIS] já existe uma instância aberta; encerrando esta execução.")
        return 0

    with contextlib.suppress(Exception):
        if atalho.garantir_na_primeira_vez():
            _log("[JARVIS] atalho 'J.A.R.V.I.S' criado na Área de Trabalho.")

    if not config.AVATAR_HTML.is_file():
        _log(f"[JARVIS] avatar.html não encontrado em: {config.AVATAR_HTML}")
        return 1
    if not config.GEMINI_API_KEY:
        _log("[JARVIS] aviso: GEMINI_API_KEY não configurada (crie um .env com GEMINI_API_KEY=...)")
        _log(f"[JARVIS] executor OpenCode: cli={config.OPENCODE_CLI!r} modelo={(config.OPENCODE_MODEL or 'selecionado no OpenCode')!r} cwd={config.OPENCODE_WORKDIR!r}")
    else:
        _log(
            f"[JARVIS] configuração: modelo={config.GEMINI_MODEL} | voz={config.GEMINI_VOICE} | "
            f"idioma={config.GEMINI_LANGUAGE} | avatar={config.AVATAR_HTML.name}"
        )
        _log(
            f"[JARVIS] executor: cli={config.OPENCODE_CLI!r} | modelo={(config.OPENCODE_MODEL or 'selecionado no OpenCode')!r} | "
            f"cwd={config.OPENCODE_WORKDIR!r} | timeout={config.OPENCODE_TIMEOUT_S}s"
        )

    try:
        import webview
    except Exception as exc:  # pragma: no cover
        _log(f"[JARVIS] PyWebView não está instalado corretamente: {exc}")
        return 1

    ui = UiBridge(log_fn=_log)
    runtime = JarvisRuntime(ui, log_fn=_log)
    import ajustes
    ajustes.aplicar(runtime)
    window_holder: dict[str, Any] = {"win": None}
    api = JarvisApi(runtime, lambda: window_holder["win"], log_fn=_log, ui=ui)

    import tamanho
    tamanho.aplicar_inicio(config)
    window = webview.create_window(
        "J.A.R.V.I.S.",
        url=config.AVATAR_HTML.as_uri(),
        js_api=api,
        width=int(config.WINDOW_WIDTH),
        height=int(config.WINDOW_HEIGHT),
        frameless=True,
        transparent=True,
        on_top=bool(config.ALWAYS_ON_TOP),
        easy_drag=False,
        resizable=False,
        text_select=False,
        zoomable=False,
        draggable=False,
        background_color="#000000",
        x=-10000,  # abre fora da tela e so aparece ja no lugar certo (sem "teleporte")
        y=-10000,
    )
    window_holder["win"] = window
    ui.attach(window)

    carregado = False

    def on_loaded(*_args: Any) -> None:
        # Roda em thread separada, depois que o loop gráfico já está ativo.
        nonlocal carregado
        if carregado:  # recarregou depois de salvar as camadas: só repõe o estado
            ui.set_state(runtime._state)
            return
        carregado = True
        runtime.start()
        _enable_true_transparency(window)
        import arrastar
        with contextlib.suppress(Exception):
            window.resize(int(config.WINDOW_WIDTH), int(config.WINDOW_HEIGHT))
        import time
        time.sleep(0.8)  # ainda fora da tela: da tempo do desenho se ajustar ao tamanho novo
        if not arrastar.restaurar(window):  # sem posicao salva: canto padrao
            _apply_window_geometry(window)
        arrastar.garantir_visivel(window)
        arrastar.manter_no_fundo(window, runtime)
        _log("[JARVIS] avatar carregado. Duplo clique no reator para iniciar ou encerrar a voz.")
        _log("[JARVIS] arraste para mover | botão direito abre o menu (iniciar/encerrar/sair).")

    def on_closing(*_args: Any) -> bool:
        _log("[JARVIS] janela fechando; encerrando sessão e runtime...")
        import arrastar
        arrastar._fechando.set()
        runtime.shutdown()
        # se alguma parte travar ao fechar, encerra assim mesmo (senao o icone nao abre de novo)
        trava = threading.Timer(6.0, os._exit, args=(0,))
        trava.daemon = True
        trava.start()
        return True

    window.events.loaded += on_loaded
    window.events.closing += on_closing

    import extras

    extras.criar(window, runtime, _enable_true_transparency)

    try:
        # private_mode=False + pasta propria: posicao e escolha dos paineis sobrevivem ao fechar
        webview.start(gui="edgechromium", debug=bool(config.DEVTOOLS), private_mode=False,
                      storage_path=str(Path(os.environ.get("APPDATA") or Path.home()) / "Jarvis-leve" / "navegador"))
    except Exception as exc:
        _log(f"[JARVIS] falha ao iniciar o WebView2/EdgeChromium: {exc}")
        return 1
    finally:
        runtime.shutdown()
        ui.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
