# -*- coding: utf-8 -*-
"""Arrasta o reator com o mouse, salva a posição e restaura na próxima abertura."""
import ctypes, json, os, threading, time
from ctypes import wintypes
from pathlib import Path

ARQUIVO = Path(os.environ.get("APPDATA") or Path.home()) / "Jarvis-leve" / "posicao-reator.json"
_u = ctypes.WinDLL("user32")
_u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                            ctypes.c_int, ctypes.c_int, wintypes.UINT]
_u.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
_u.MonitorFromPoint.restype = wintypes.HANDLE
_trava = threading.Lock()
_fechando = threading.Event()


def _hwnd(janela):
    return int(janela.native.Handle.ToInt64())


def _area(janela):
    r = wintypes.RECT()
    _u.GetWindowRect(_hwnd(janela), ctypes.byref(r))
    return r


def _mover(janela, x, y):
    # sem redimensionar, sem mudar a ordem, sem roubar o foco, sem travar a tela
    _u.SetWindowPos(_hwnd(janela), None, x, y, 0, 0, 0x0001 | 0x0004 | 0x0010 | 0x4000)


def _botao_apertado():
    tecla = 0x02 if _u.GetSystemMetrics(23) else 0x01  # mouse para canhoto troca os botões
    return bool(_u.GetAsyncKeyState(tecla) & 0x8000)


def arrastar(janela):
    if janela is None or not _trava.acquire(blocking=False):
        return
    try:
        inicio, p = wintypes.POINT(), wintypes.POINT()
        _u.GetCursorPos(ctypes.byref(inicio))
        r = _area(janela)
        x, y, movendo = r.left, r.top, False
        while _botao_apertado():
            _u.GetCursorPos(ctypes.byref(p))
            dx, dy = p.x - inicio.x, p.y - inicio.y
            movendo = movendo or abs(dx) > 4 or abs(dy) > 4  # não atrapalha o duplo clique
            if movendo:
                x, y = r.left + dx, r.top + dy
                _mover(janela, x, y)
            time.sleep(0.01)
        if movendo:
            ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
            ARQUIVO.write_text(json.dumps({"x": x, "y": y}), encoding="utf-8")
    finally:
        _trava.release()


def garantir_visivel(janela):
    """Se a janela continuar fora de todas as telas, traz para a tela principal."""
    time.sleep(0.3)  # o movimento anterior e assincrono
    r = _area(janela)
    centro = wintypes.POINT((r.left + r.right) // 2, (r.top + r.bottom) // 2)
    if not _u.MonitorFromPoint(centro, 0):
        _mover(janela, 100, 100)


def manter_no_fundo(janela, runtime):
    """Deixa o reator e os painéis atrás dos outros programas, mesmo depois de um clique."""
    def afundar(j):
        # HWND_BOTTOM, sem mover, redimensionar nem roubar o foco
        _u.SetWindowPos(_hwnd(j), wintypes.HWND(1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010 | 0x0200 | 0x4000)

    def vigiar():
        while not _fechando.is_set():
            try:
                afundar(janela)  # primeiro o reator, para ele ficar acima dos painéis
                paineis = getattr(runtime, "painel_api", None)
                # com o menu ou um ajuste aberto, os painéis ficam na frente
                if paineis is not None and not getattr(paineis, "_frente", False):
                    afundar(paineis._janela)
            except Exception:
                pass  # janela ainda abrindo ou já fechada
            time.sleep(0.2)

    threading.Thread(target=vigiar, daemon=True).start()


def restaurar(janela):
    try:
        d = json.loads(ARQUIVO.read_text(encoding="utf-8"))
        x, y = int(d["x"]), int(d["y"])
        r = _area(janela)
        centro = wintypes.POINT(x + (r.right - r.left) // 2, y + (r.bottom - r.top) // 2)
        if _u.MonitorFromPoint(centro, 0):  # ignora posição fora das telas ligadas
            _mover(janela, x, y)
            return True
    except (OSError, ValueError, KeyError):
        pass  # ainda não há posição salva
