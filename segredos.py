# -*- coding: utf-8 -*-
"""Protege as chaves de API com a criptografia do Windows (DPAPI).

O texto protegido só abre com o mesmo usuário, no mesmo computador.
"""
import base64
import ctypes
from ctypes import wintypes

MARCA = "dpapi:"


class _Bloco(ctypes.Structure):
    _fields_ = [("tam", wintypes.DWORD), ("dados", ctypes.POINTER(ctypes.c_char))]


def _dpapi(nome, dados):
    fn = getattr(ctypes.windll.crypt32, nome)
    fn.argtypes = [ctypes.c_void_p] * 5 + [wintypes.DWORD, ctypes.c_void_p]
    fn.restype = wintypes.BOOL
    buf = ctypes.create_string_buffer(dados, len(dados))
    entra = _Bloco(len(dados), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    sai = _Bloco()
    if not fn(ctypes.byref(entra), None, None, None, None, 0x1, ctypes.byref(sai)):
        raise OSError("o Windows não conseguiu proteger/abrir a chave")
    try:
        return ctypes.string_at(sai.dados, sai.tam)
    finally:
        livre = ctypes.windll.kernel32.LocalFree
        livre.argtypes = [ctypes.c_void_p]
        livre(sai.dados)


def proteger(texto):
    if not texto:
        return ""
    try:
        return MARCA + base64.b64encode(_dpapi("CryptProtectData", texto.encode("utf-8"))).decode("ascii")
    except Exception:
        return texto  # sem proteção é melhor que perder a chave


def abrir(texto):
    if not texto.startswith(MARCA):
        return texto  # chave antiga, ainda em texto comum
    try:
        return _dpapi("CryptUnprotectData", base64.b64decode(texto[len(MARCA):])).decode("utf-8")
    except Exception:
        return ""  # outro computador ou usuário: precisa colar a chave de novo
