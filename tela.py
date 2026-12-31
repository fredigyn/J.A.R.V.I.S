# -*- coding: utf-8 -*-
"""Foto da tela para a função "Ver tela". As janelas do Jarvis ficam fora da foto."""
import ctypes, io, time
from ctypes import wintypes


def _esconder(valor):
    import webview
    afinidade = ctypes.windll.user32.SetWindowDisplayAffinity
    afinidade.argtypes = [wintypes.HWND, wintypes.DWORD]
    for janela in list(webview.windows):
        try:
            afinidade(int(janela.native.Handle.ToInt64()), valor)
        except Exception:
            pass


def capturar():
    from PIL import ImageGrab
    _esconder(0x11)  # fora da captura
    try:
        time.sleep(0.15)
        img = ImageGrab.grab().convert("RGB")
    finally:
        _esconder(0)
    img.thumbnail((1600, 1600))
    saida = io.BytesIO()
    img.save(saida, "JPEG", quality=85)
    return saida.getvalue()
