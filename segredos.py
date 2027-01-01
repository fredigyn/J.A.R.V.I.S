# -*- coding: utf-8 -*-
"""Protege as chaves de API com a criptografia do Windows (DPAPI).

O texto protegido só abre com o mesmo usuário, no mesmo computador.
"""
import base64
import ctypes
import os
import secrets
import time
from ctypes import wintypes
from pathlib import Path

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


def _caminho_token_sensor_cpu() -> Path:
    return Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming")) / "Jarvis-leve" / "token-sensor-cpu.dpapi"


def token_sensor_cpu() -> str:
    """Token local do sensor de temperatura, gerado uma vez e guardado protegido fora do projeto."""
    caminho = _caminho_token_sensor_cpu()
    caminho.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(10):
        if caminho.is_file():
            bruto = caminho.read_text(encoding="utf-8").strip()
            if not bruto:
                time.sleep(0.05)  # outro processo ainda escrevendo
                continue
            token = abrir(bruto)
            if not token:
                raise RuntimeError("token do sensor protegido para outro usuário; apague token-sensor-cpu.dpapi para gerar outro")
            return token
        novo = secrets.token_urlsafe(32)
        protegido = proteger(novo)
        if protegido == novo or not protegido.startswith(MARCA):
            raise RuntimeError("o Windows não conseguiu proteger o token do sensor")
        try:
            fd = os.open(caminho, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
        except FileExistsError:
            continue  # outro processo criou primeiro; lê o dele na próxima volta
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(protegido)
        return novo
    raise RuntimeError("não foi possível obter o token do sensor")
