# -*- coding: utf-8 -*-
"""Janela do avatar: transparência real por pixel, geometria/DPI e barra de tarefas.

Extraído de main.py sem mudança de comportamento; main reexporta os três
nomes para manter o código antigo funcionando.
"""
from __future__ import annotations

import contextlib
import json
import logging
from typing import Any

import config

_log = logging.getLogger("jarvis").info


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


