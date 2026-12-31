# -*- coding: utf-8 -*-
"""Liga e desliga o "Iniciar com o Windows" (só para o usuário atual)."""
import winreg
from pathlib import Path

CHAVE = r"Software\Microsoft\Windows\CurrentVersion\Run"
NOME = "JarvisLeve"


def ligado():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE) as k:
            winreg.QueryValueEx(k, NOME)
        return True
    except OSError:
        return False


def alternar():
    novo = not ligado()
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CHAVE) as k:
        if novo:
            vbs = Path(__file__).resolve().parent / "iniciar_jarvis.vbs"
            winreg.SetValueEx(k, NOME, 0, winreg.REG_SZ, f'wscript.exe //B //NoLogo "{vbs}"')
        else:
            winreg.DeleteValue(k, NOME)
    return novo
