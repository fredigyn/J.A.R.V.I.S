# -*- coding: utf-8 -*-
"""Abre o site do cerebro em janela sem abas, encaixada no centro da moldura do Jarvis."""
import ctypes, os, subprocess, threading, time, webbrowser
from ctypes import wintypes
from pathlib import Path
from urllib.parse import urlencode

import config

# Posicao como fracao da tela: esquerda, topo, direita, base (ajuste aqui o tamanho).
AREA = (0.130, 0.194, 0.875, 0.937)
_u = ctypes.WinDLL("user32")
_dwm = ctypes.WinDLL("dwmapi")
_PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
_u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                            ctypes.c_int, ctypes.c_int, wintypes.UINT]
_u.SetWindowPos.restype = wintypes.BOOL
_u.GetForegroundWindow.restype = wintypes.HWND
_u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_u.GetWindowThreadProcessId.restype = wintypes.DWORD
_u.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
_u.AttachThreadInput.restype = wintypes.BOOL
_u.BringWindowToTop.argtypes = [wintypes.HWND]
_u.BringWindowToTop.restype = wintypes.BOOL
_u.SetForegroundWindow.argtypes = [wintypes.HWND]
_u.SetForegroundWindow.restype = wintypes.BOOL
_janelas_por_chave = {}
_urls_por_chave = {}
_trava_opencode = threading.Lock()


def janelas():
    """Janelas visiveis do Chrome: {hwnd: titulo}."""
    achadas = {}

    def ver(h, _):
        classe, titulo = ctypes.create_unicode_buffer(64), ctypes.create_unicode_buffer(256)
        _u.GetClassNameW(wintypes.HWND(h), classe, 64)
        _u.GetWindowTextW(wintypes.HWND(h), titulo, 256)
        if classe.value == "Chrome_WidgetWin_1" and titulo.value and _u.IsWindowVisible(wintypes.HWND(h)):
            achadas[h] = titulo.value
        return True

    _u.EnumWindows(_PROC(ver), 0)
    return achadas


def _retangulo():
    largura, altura = _u.GetSystemMetrics(0), _u.GetSystemMetrics(1)
    return tuple(round(f * t) for f, t in zip(AREA, (largura, altura, largura, altura)))


def argumentos():
    """Faz o Chrome ja nascer no tamanho certo (ele usa pixels logicos)."""
    escala = _u.GetDpiForSystem() / 96
    x, y, x2, y2 = (v / escala for v in _retangulo())
    return [
        f"--window-position={round(x)},{round(y)}",
        f"--window-size={round(x2 - x)},{round(y2 - y)}",
        "--force-dark-mode",
    ]


def _existente(nome):
    # janela sem abas nao tem o final " - Google Chrome" no titulo
    return next((h for h, t in janelas().items()
                 if nome.lower() in t.lower() and not t.endswith("Google Chrome")), None)


def _trazer_para_frente(h):
    """Deixa a janela acima das outras e ativa.

    O Windows bloqueia o foco vindo de processo em segundo plano; por isso sobe
    a janela ao topo por um instante e liga a thread atual à do primeiro plano.
    """
    h = wintypes.HWND(int(h.value) if hasattr(h, "value") else int(h))
    try:
        # HWND_TOPMOST e, em seguida, HWND_NOTOPMOST: fica acima das comuns.
        _u.SetWindowPos(h, wintypes.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0040)
        _u.SetWindowPos(h, wintypes.HWND(-2), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0040)
    except Exception:
        pass
    try:
        _u.ShowWindow(h, 5)  # SW_SHOW
    except Exception:
        pass
    try:
        fg = _u.GetForegroundWindow()
        fg_thread = _u.GetWindowThreadProcessId(wintypes.HWND(fg), None) if fg else 0
        meu = ctypes.windll.kernel32.GetCurrentThreadId()
        ligou = bool(fg_thread and fg_thread != meu and _u.AttachThreadInput(meu, fg_thread, True))
        try:
            _u.BringWindowToTop(h)
            _u.SetForegroundWindow(h)
        finally:
            if ligou:
                _u.AttachThreadInput(meu, fg_thread, False)
    except Exception:
        pass


def _encaixar(h):
    h = wintypes.HWND(h)
    try:
        _dwm.DwmSetWindowAttribute(h, 20, ctypes.byref(ctypes.c_int(1)), ctypes.sizeof(ctypes.c_int))
    except Exception:
        pass
    if _u.IsZoomed(h) or _u.IsIconic(h):  # so restaura se precisar (restaurar anima a janela)
        _u.ShowWindow(h, 9)
        time.sleep(0.15)
    x, y, x2, y2 = _retangulo()
    # compensa a borda invisivel que o Windows coloca em volta das janelas
    fora, visivel = wintypes.RECT(), wintypes.RECT()
    _u.GetWindowRect(h, ctypes.byref(fora))
    if _dwm.DwmGetWindowAttribute(h, 9, ctypes.byref(visivel), ctypes.sizeof(visivel)) == 0:
        x -= visivel.left - fora.left
        y -= visivel.top - fora.top
        x2 += fora.right - visivel.right
        y2 += fora.bottom - visivel.bottom
    ja = (fora.left, fora.top, fora.right, fora.bottom)
    if max(abs(a - b) for a, b in zip(ja, (x, y, x2, y2))) > 2:  # ja no lugar: nao mexe
        _u.SetWindowPos(h, None, x, y, x2 - x, y2 - y, 0x0004)
    _trazer_para_frente(h)


def encaixar(nome, antes=(), espera=10.0, chave=None):
    """Encaixa a janela nova (ou a ja aberta) cujo titulo tenha o nome."""
    fim = time.monotonic() + espera
    while time.monotonic() < fim:
        novas = [h for h, t in janelas().items() if h not in antes and nome.lower() in t.lower()
                 and not t.endswith("Google Chrome")]  # nunca mexe no seu Chrome normal
        h = novas[0] if novas else (None if chave else _existente(nome))
        if h:
            _encaixar(h)
            if chave:
                _janelas_por_chave[chave] = h
            return True
        time.sleep(0.02)  # ajusta assim que a janela aparece
    return False


def _janela_viva(h):
    return bool(h and _u.IsWindow(wintypes.HWND(h)) and _u.IsWindowVisible(wintypes.HWND(h)))


def fechar_janela(chave):
    """Fecha a janela do cérebro para liberar RAM sem apagar o perfil/login."""
    h = _janelas_por_chave.pop(chave, None)
    _urls_por_chave.pop(chave, None)
    if not _janela_viva(h):
        return False
    _u.PostMessageW(wintypes.HWND(h), 0x0010, 0, 0)  # WM_CLOSE
    return True


def _navegar_escuro(porta, url):
    """Aplica fundo e tema escuros via CDP antes de abrir o site, evitando clarão branco."""
    import asyncio, json, urllib.request
    fim = time.monotonic() + 10.0
    ws_url = None
    while time.monotonic() < fim:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{porta}/json", timeout=0.6) as r:
                targets = json.loads(r.read().decode("utf-8", "replace"))
            tgt = next((t for t in targets if t.get("type") == "page" and t.get("webSocketDebuggerUrl")), None)
            if tgt:
                ws_url = tgt["webSocketDebuggerUrl"]
                break
        except Exception:
            pass
        time.sleep(0.1)
    if not ws_url:
        return
    try:
        import websockets

        async def _go():
            async with websockets.connect(ws_url, open_timeout=5) as ws:
                cmds = [
                    {"id": 1, "method": "Emulation.setDefaultBackgroundColorOverride", "params": {"color": {"r": 25, "g": 25, "b": 25, "a": 1}}},
                    {"id": 2, "method": "Emulation.setEmulatedMedia", "params": {"features": [{"name": "prefers-color-scheme", "value": "dark"}]}},
                    {"id": 3, "method": "Page.navigate", "params": {"url": url}},
                ]
                for c in cmds:
                    await ws.send(json.dumps(c))
                    await asyncio.wait_for(ws.recv(), timeout=3)

        asyncio.run(_go())
    except Exception:
        pass


def abrir_site(url, nome, perfil=None, chave=None, porta=None):
    """Claude, Gemini e OpenCode: reaproveita a janela aberta ou cria uma sem abas."""
    if chave:
        h = _janelas_por_chave.get(chave)
        if _janela_viva(h):
            _encaixar(h)
            return True
    h = _existente(nome) if not chave else None
    if h:
        _encaixar(h)
        return True
    chrome = config.CHATGPT_CHROME_EXE
    if not os.path.isfile(chrome):
        webbrowser.open(url)
        return False
    antes = set(janelas())
    inicio = 'data:text/html,<html style="background:%23191919"><body style="margin:0;background:%23191919"></body></html>' if porta else url
    args = [chrome, "--app=" + inicio, *argumentos()]
    if porta:
        args.extend([f"--remote-debugging-port={porta}", "--remote-debugging-address=127.0.0.1"])
    if perfil:
        Path(perfil).mkdir(parents=True, exist_ok=True)
        args.append(f"--user-data-dir={perfil}")
    subprocess.Popen(args)
    if porta:
        _navegar_escuro(porta, url)
    return encaixar(nome, antes, chave=chave)


def _opencode_servidor():
    """Descobre o servidor local do OpenCode (serviço em segundo plano).

    Se o serviço não estiver respondendo, pede ao próprio CLI para iniciá-lo.
    Devolve (url_base, senha).
    """
    import base64, json, urllib.request
    home = Path.home()
    state_dir = Path(os.environ.get("XDG_STATE_HOME") or (home / ".local" / "state")) / "opencode"
    cfg_dir = Path(os.environ.get("XDG_CONFIG_HOME") or (home / ".config")) / "opencode"
    candidatos = []

    def add(url, pwd=""):
        if not url:
            return
        u = str(url).rstrip("/").replace("//0.0.0.0", "//127.0.0.1")
        if not any(c[0] == u for c in candidatos):
            candidatos.append((u, pwd or ""))

    def ler_candidatos():
        candidatos.clear()
        if state_dir.is_dir():
            for f in sorted(state_dir.iterdir()):
                if f.suffix == ".json" and (f.name.startswith("service") or f.name.startswith("server")):
                    try:
                        rec = json.loads(f.read_text(encoding="utf-8"))
                        add(rec.get("url") or (rec.get("urls") or [None])[0], rec.get("password", ""))
                    except Exception:
                        pass
        try:
            cfg = json.loads((cfg_dir / "service.json").read_text(encoding="utf-8"))
        except Exception:
            cfg = {}
        for port in (cfg.get("port"), 28894, 49374, 4096, 4097):
            if port:
                add(f"http://127.0.0.1:{port}", cfg.get("password", ""))

    def probe(url, pwd):
        try:
            req = urllib.request.Request(url + "/api/info", headers={"Accept": "application/json"})
            if pwd:
                tok = base64.b64encode(f"opencode:{pwd}".encode()).decode()
                req.add_header("Authorization", "Basic " + tok)
            with urllib.request.urlopen(req, timeout=0.8) as r:
                if r.status != 200:
                    return False
                info = json.loads(r.read().decode("utf-8", "replace") or "{}")
                return isinstance(info, dict) and ("version" in info or "urls" in info)
        except Exception:
            return False

    def procurar():
        for url, pwd in list(candidatos):
            if probe(url, pwd):
                return url, pwd
        return None

    ler_candidatos()
    achado = procurar()
    if achado:
        return achado

    # O serviço pode estar reiniciando: pede ao CLI para subir o serviço em
    # segundo plano e tenta de novo (não cria servidor avulso com senha).
    try:
        import opencode_bridge
        cmd = [*opencode_bridge._resolve_cli(config.OPENCODE_CLI), "service", "start"]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=15, creationflags=flags,
        )
    except Exception:
        pass
    fim = time.monotonic() + 8.0
    while time.monotonic() < fim:
        ler_candidatos()
        achado = procurar()
        if achado:
            return achado
        time.sleep(0.4)
    return candidatos[0] if candidatos else ("http://127.0.0.1:4097", "")


def _opencode_ultima_sessao(base="", pwd=""):
    """ID da conversa mais recente do OpenCode (ou '' se não houver)."""
    import base64, json, urllib.request
    if not base:
        base, pwd = _opencode_servidor()
    try:
        req = urllib.request.Request(
            base + "/api/session?parentID=null&archived=false&order=desc&limit=1",
            headers={"Accept": "application/json"},
        )
        if pwd:
            tok = base64.b64encode(f"opencode:{pwd}".encode()).decode()
            req.add_header("Authorization", "Basic " + tok)
        with urllib.request.urlopen(req, timeout=3) as r:
            dados = json.loads(r.read().decode("utf-8", "replace") or "{}")
        itens = dados.get("data") if isinstance(dados, dict) else dados
        if isinstance(itens, list) and itens:
            sid = str(itens[0].get("id") or "")
            if sid.startswith("ses_"):
                return sid
    except Exception:
        pass
    return ""


def _opencode_url(session_id="", base="", pwd=None):
    """Endereço da interface web do OpenCode com login e sessão (quando houver)."""
    if not base:
        base, pwd = _opencode_servidor()
    elif pwd is None:
        pwd = ""
    params = []
    if pwd:
        params.append(("password", pwd))
    if session_id:
        params.append(("session", session_id))
    query = ("?" + urlencode(params)) if params else ""
    return base + "/" + query


def abrir_opencode(session_id=None):
    """Abre a interface web nativa do OpenCode encaixada no centro da tela,
    na sessão pedida (ou na última conversa salva)."""
    with _trava_opencode:
        base, pwd = _opencode_servidor()
        sessao = str(session_id or "").strip()
        if not sessao:
            sessao = _opencode_ultima_sessao(base, pwd)
        url = _opencode_url(sessao, base, pwd)
        h = _janelas_por_chave.get("opencode")
        if _janela_viva(h):
            if _urls_por_chave.get("opencode") == url:
                _encaixar(h)
                return True
            # A janela está em outra sessão: fecha e reabre na sessão pedida.
            fechar_janela("opencode")
            fim = time.monotonic() + 4.0
            while time.monotonic() < fim and _janela_viva(h):
                time.sleep(0.05)
        perfil = str(Path(config.CHATGPT_PROFILE_DIR).parent / "chrome-perfil-opencode")
        ok = abrir_site(url, "OpenCode", perfil=perfil, chave="opencode")
        if ok:
            _urls_por_chave["opencode"] = url
        return ok


def abrir_chatgpt():
    """Abre o painel do ChatGPT pelo mesmo fluxo rápido do Gemini/Cloud.

    Mantém o perfil dedicado e a porta CDP para a integração futura,
    sem esperar a ponte responder para mostrar a janela.
    """
    h = _janelas_por_chave.get("chatgpt")
    if _janela_viva(h):
        _encaixar(h)
        return True
    h = _existente("ChatGPT")
    if h:
        _janelas_por_chave["chatgpt"] = h
        _encaixar(h)
        return True

    chrome = config.CHATGPT_CHROME_EXE
    if not os.path.isfile(chrome):
        webbrowser.open("https://chatgpt.com")
        return False

    from pathlib import Path
    perfil = Path(config.CHATGPT_PROFILE_DIR)
    perfil.mkdir(parents=True, exist_ok=True)
    antes = set(janelas())
    args = [
        chrome,
        *argumentos(),
        "--remote-debugging-port=9222",
        "--remote-debugging-address=127.0.0.1",
        f"--user-data-dir={perfil}",
        "--app=https://chatgpt.com",
    ]
    flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    if os.name == "nt":
        flags |= getattr(subprocess, "DETACHED_PROCESS", 0)
    subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, creationflags=flags)
    return encaixar("ChatGPT", antes, espera=10.0, chave="chatgpt")
