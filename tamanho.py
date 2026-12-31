# -*- coding: utf-8 -*-
"""Aumenta e diminui o reator pelo menu; o tamanho fica salvo."""
import ctypes, json, os
from ctypes import wintypes
from pathlib import Path

ARQUIVO = Path(os.environ.get("APPDATA") or Path.home()) / "Jarvis-leve" / "tamanho-reator.json"
MINIMO, MAXIMO, PASSO = 0.55, 1.5, 0.02


def ler():
    try:
        return min(MAXIMO, max(MINIMO, float(json.loads(ARQUIVO.read_text(encoding="utf-8"))["escala"])))
    except (OSError, ValueError, KeyError, TypeError):
        return 1.0


def aplicar_inicio(config):
    """Antes de criar a janela: já abre no tamanho salvo."""
    e = ler()
    config.WINDOW_WIDTH, config.WINDOW_HEIGHT = round(config.WINDOW_WIDTH * e), round(config.WINDOW_HEIGHT * e)


def mudar(janela, direcao):
    """direcao: 1 aumenta, -1 diminui. O centro do reator fica no mesmo lugar."""
    atual = ler()
    nova = round(min(MAXIMO, max(MINIMO, atual + PASSO * (1 if direcao > 0 else -1))), 2)
    if nova != atual:
        import arrastar
        r = arrastar._area(janela)
        w, h = r.right - r.left, r.bottom - r.top
        nw, nh = round(w * nova / atual), round(h * nova / atual)
        x, y = r.left + (w - nw) // 2, r.top + (h - nh) // 2
        arrastar._u.SetWindowPos(wintypes.HWND(arrastar._hwnd(janela)), None, x, y, nw, nh, 0x0004 | 0x0010 | 0x4000)
        ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
        ARQUIVO.write_text(json.dumps({"escala": nova}), encoding="utf-8")
        if arrastar.ARQUIVO.exists():
            arrastar.ARQUIVO.write_text(json.dumps({"x": x, "y": y}), encoding="utf-8")
    return {"porcento": round(nova * 100)}
