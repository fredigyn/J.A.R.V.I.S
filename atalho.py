# -*- coding: utf-8 -*-
"""Cria o atalho 'J.A.R.V.I.S' na Area de Trabalho na primeira execucao do app."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
VBS_ATALHO = BASE_DIR / "Criar icone do Jarvis.vbs"


def _marca() -> Path:
    appdata = os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming")
    return Path(appdata) / "Jarvis-leve" / "atalho-jarvis-criado.txt"


def garantir_na_primeira_vez() -> bool:
    """Cria o atalho na Area de Trabalho uma unica vez (na primeira execucao).

    Devolve True quando o atalho acabou de ser criado.
    """
    if os.name != "nt":
        return False

    marca = _marca()
    if marca.exists() or not VBS_ATALHO.is_file():
        return False

    wscript = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "wscript.exe"
    exe = str(wscript) if wscript.is_file() else "wscript.exe"
    try:
        res = subprocess.run(
            [exe, "//B", "//NoLogo", str(VBS_ATALHO), "--silencioso"],
            timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception:
        return False
    if res.returncode != 0:
        return False

    try:
        marca.parent.mkdir(parents=True, exist_ok=True)
        marca.write_text("ok\n", encoding="utf-8")
    except OSError:
        pass
    return True
