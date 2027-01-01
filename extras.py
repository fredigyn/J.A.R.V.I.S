# -*- coding: utf-8 -*-
"""Janela dos painéis e da barra de botões, mais o servidor local de dados (porta 8124)."""
import contextlib, ctypes, json, os, shutil, subprocess, threading, time, urllib.request, webbrowser
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import gemini_live
import segredos

PASTA = Path(__file__).resolve().parent / "paineis"
OCULTO = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_cache = {}


def _guardar(chave, segundos, fn):
    t, v = _cache.get(chave, (0, None))
    if time.time() - t >= segundos:
        try:
            v = fn()
        except Exception:
            pass
        _cache[chave] = (time.time(), v)
    return v


def _json(url):
    req = urllib.request.Request(url, headers={"user-agent": "jarvis"})
    with urllib.request.urlopen(req, timeout=6) as r:
        return json.load(r)


def cotacoes():
    def ler():
        b = _json("https://api.binance.com/api/v3/ticker/24hr?symbol=BTCUSDT")
        d = _json("https://economia.awesomeapi.com.br/json/last/USD-BRL")["USDBRL"]
        return {"btcUsd": float(b["lastPrice"]), "btcVar": float(b["priceChangePercent"]),
                "usdBrl": float(d["bid"]), "usdVar": float(d["pctChange"]), "ts": int(time.time() * 1000)}
    return _guardar("cot", 10, ler) or {}


def _tempos():
    v = [ctypes.c_ulonglong() for _ in range(3)]
    ctypes.windll.kernel32.GetSystemTimes(*(ctypes.byref(x) for x in v))
    return v[0].value, v[1].value + v[2].value


_cpu = _tempos()


def _uso_cpu():
    global _cpu
    a, _cpu_ant = _tempos(), _cpu
    _cpu = a
    total = a[1] - _cpu_ant[1]
    return (1 - (a[0] - _cpu_ant[0]) / total) * 100 if total else 0


class _Mem(ctypes.Structure):
    _fields_ = [("tam", wintypes.DWORD), ("uso", wintypes.DWORD)] + [(n, ctypes.c_ulonglong) for n in
                ("total", "livre", "a", "b", "c", "d", "e")]


def _gpu():
    out = subprocess.check_output(["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
                                   "--format=csv,noheader,nounits"], text=True, timeout=5, creationflags=OCULTO)
    n, u, mu, mt, t = [p.strip() for p in out.splitlines()[0].split(",")]
    return {"nome": n.replace("NVIDIA GeForce ", "").replace("Laptop GPU", "").strip(), "uso": float(u),
            "usoNvidia": float(u), "memUsada": float(mu) / 1024, "memTotal": float(mt) / 1024, "temp": float(t)}


_CPU_SENSOR_TOKEN = None


def _token_sensor_cpu():
    global _CPU_SENSOR_TOKEN
    if _CPU_SENSOR_TOKEN is None:
        _CPU_SENSOR_TOKEN = segredos.token_sensor_cpu()
    return _CPU_SENSOR_TOKEN


def _temperatura_cpu():
    """Consulta o auxiliar local elevado sem elevar o processo principal."""
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:8125/temp",
            headers={"X-Jarvis-Token": _token_sensor_cpu(), "user-agent": "jarvis"},
        )
        with urllib.request.urlopen(req, timeout=0.45) as resposta:
            valor = json.load(resposta).get("tempCpu")
        return float(valor) if valor is not None else None
    except Exception:
        return None


def sistema():
    def ler():
        m = _Mem(); m.tam = ctypes.sizeof(m)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        drive = os.environ.get("SystemDrive", "C:")
        d = shutil.disk_usage(drive + "\\")
        gpu = _guardar("gpu", 4, _gpu)
        temp_cpu = _guardar("temp_cpu", 4, _temperatura_cpu)
        return {"cpu": {"uso": _uso_cpu(), "modelo": "CPU", "threads": os.cpu_count()},
                "ram": {"usada": (m.total - m.livre) / 2**30, "total": m.total / 2**30, "uso": m.uso},
                "disco": {"unidade": drive, "livreGb": d.free / 2**30, "totalGb": d.total / 2**30, "uso": d.used / d.total * 100},
                "gpu": gpu, "tempCpu": temp_cpu, "tempPc": temp_cpu, "ts": int(time.time() * 1000)}
    return _guardar("sis", 2.5, ler) or {}


class _Rotas(BaseHTTPRequestHandler):
    def do_GET(self):
        fn = {"/api/sistema": sistema, "/api/cotacoes": cotacoes}.get(self.path.split("?")[0])
        rota = self.path.split("?")[0]
        if rota == "/api/status":
            runtime = getattr(_Rotas, "runtime", None)
            dados = {"active": bool(runtime and runtime._active)}
            bridge = getattr(runtime, "bridge", None)
            if bridge is not None:
                dados["opencode"] = {
                    "trabalhando": bool(getattr(bridge, "em_andamento", "")),
                    "sessao": getattr(bridge, "ultima_sessao", "") or "",
                }
            status = 200
        else:
            dados = fn() if fn else {}
            status = 200 if fn else 404
        corpo = json.dumps(dados).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("access-control-allow-origin", "*")
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *a):
        pass


class Api:
    def __init__(self, principal, runtime):
        self._p, self._rt, self._janela = principal, runtime, None
        self._aberto = self._segura = self._saindo = False
        self._config_path = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming")) / "Jarvis-leve" / "painel-config.json"
        try:
            saved = json.loads(self._config_path.read_text(encoding="utf-8"))
            self._aberto = bool(saved.get("mic_open", False))
        except Exception:
            pass
        runtime.gravar_painel_config(self._aberto)  # alinha os dois arquivos ao abrir
        original = gemini_live.GeminiLiveSession._on_mic_block

        def com_mudo(sessao, dados, rms):
            if self._aberto or self._segura:
                self._fim_fala = time.monotonic() + 1.5
                original(sessao, dados, rms)
            elif time.monotonic() < getattr(self, "_fim_fala", 0):
                # Soltou o botao: manda um pouco de silencio para o Gemini perceber o fim da frase.
                original(sessao, bytes(len(dados)), 0.0)

        gemini_live.GeminiLiveSession._on_mic_block = com_mudo

    def acao(self, nome):
        if nome == "conversar":
            self._rt.toggle_session()
        elif nome in ("segurar", "soltar"):
            self._segura = nome == "segurar"
        elif nome == "aberto":
            self._aberto = not self._aberto
            self._rt.gravar_painel_config(self._aberto)
            return self._aberto
        elif nome == "calar":
            s = self._rt.session
            self._rt.voz.parar()
            if s is not None and s._speaker is not None:
                s.interromper_fala()
        elif nome == "voz":
            self._rt.voz.usar = not getattr(self._rt.voz, "usar", True)
            return self._rt.voz.usar
        elif nome == "sair" and not self._saindo:
            self._saindo = True
            threading.Thread(target=self._encerrar, name="jarvis-quit", daemon=True).start()
        return True

    def _encerrar(self):
        # Primeiro para as atualizações da tela e o runtime; só depois fecha a janela.
        for passo in (self._rt.ui.close, self._rt.shutdown, self._p.destroy):
            with contextlib.suppress(Exception):
                passo()

    def selecionar_cerebro(self, nome):
        return self._rt.set_active_brain(nome)

    def get_cerebro(self):
        return self._rt.get_active_brain()

    def get_config_paineis(self):
        return {"brain": self._rt.get_active_brain(), "voice_clone": bool(getattr(self._rt.voz, "usar", True)), "mic_open": bool(self._aberto)}

    def salvar_config_paineis(self, dados):
        dados = dados if isinstance(dados, dict) else {}
        brain = str(dados.get("brain") or self._rt.get_active_brain()).strip().lower()
        resultado = self._rt.set_active_brain(brain)
        if not resultado.get("ok"):
            return resultado
        self._aberto = bool(dados.get("mic_open", False))
        if not self._rt.gravar_painel_config(self._aberto):
            return {"ok": False, "mensagem": "Não consegui salvar as configurações."}
        self._rt._log(f"[Painéis] configurações salvas | cérebro={brain} | mic_aberto={self._aberto}")
        return {"ok": True, "mensagem": "Configurações salvas."}
    def tamanho_reator(self, direcao):
        import tamanho
        return tamanho.mudar(self._p, int(direcao))

    def get_ajustes(self):
        import ajustes
        return ajustes.para_tela()

    def salvar_ajustes(self, dados):
        import ajustes
        return ajustes.salvar(self._rt, dados)

    def mostrar_menu(self, x, y):
        self.na_frente(True)
        ctypes.windll.user32.SetForegroundWindow(wintypes.HWND(int(self._janela.native.Handle.ToInt64())))
        self._janela.evaluate_js(f"window.jarvisMenu && jarvisMenu({float(x)}, {float(y)})")

    def reator_retangulo(self):
        """Retangulo do reator na tela, em pixels logicos (os mesmos do JS dos paineis)."""
        try:
            import arrastar

            win = self._rt.ui.window
            if win is None:
                return None
            r = arrastar._area(win)
            u = arrastar._u
            u.GetDpiForWindow.argtypes = [wintypes.HWND]
            u.GetDpiForWindow.restype = wintypes.UINT
            escala = u.GetDpiForWindow(arrastar._hwnd(win)) / 96.0 or 1.0
            return {
                "x": r.left / escala,
                "y": r.top / escala,
                "largura": (r.right - r.left) / escala,
                "altura": (r.bottom - r.top) / escala,
            }
        except Exception:
            return None

    def desmontar_reator(self):
        """Liga/desliga a desmontagem 3D do reator (mesmo botao da barra do avatar)."""
        try:
            win = self._rt.ui.window
            if win is not None:
                win.evaluate_js("document.getElementById('disassembleBtn')?.click()")
        except Exception:
            pass
        return True

    def som_apresentacao(self, alternar=False):
        import ajustes

        d = ajustes.ler()
        atual = d.get("som_apresentacao", True)
        if isinstance(atual, str):
            atual = atual.lower() not in ("false", "0", "nao", "não", "")
        atual = bool(atual)
        if alternar:
            atual = not atual
            d["som_apresentacao"] = atual
            ajustes.gravar(d)
            self._rt.som_apresentacao = atual
        return atual

    def na_frente(self, valor):
        """Deixa o menu por cima das outras janelas enquanto está aberto."""
        self._frente = bool(valor)  # arrastar.manter_no_fundo respeita isto
        u = ctypes.windll.user32
        u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]
        u.SetWindowPos(int(self._janela.native.Handle.ToInt64()), -1 if valor else -2, 0, 0, 0, 0, 0x0013)

    async def _print_para_cerebro(self, brain):
        import asyncio, tela
        rt = self._rt
        pedido = ""
        try:
            jpg = await asyncio.to_thread(tela.capturar)
            if brain == "opencode":
                resposta = await rt.bridge.enviar_imagem(pedido or ".", jpg)  # o OpenCode nao aceita texto vazio
            elif brain == "chatgpt":
                resposta = await rt.obter_chatgpt().enviar_imagem(pedido, jpg)
            else:
                resposta = await rt.obter_claude(brain).enviar_imagem(pedido, jpg)
            rt._log(f"[tela] imagem enviada ao cerebro {brain} ({len(jpg) // 1024} KB).")
            s = rt.session
            if s is not None and s._ws is not None and resposta:
                await s._send(s._ws, {"realtimeInput": {"text": "O cérebro analisou a minha tela. Conte em poucas frases: " + resposta}})
        except Exception as exc:
            rt._log(f"[tela] falha ao enviar ao cerebro {brain}: {exc!r}")

    def ver_tela(self):
        rt = self._rt
        brain = str(rt.get_active_brain() or "").strip().lower()
        if brain == "opencode" or brain == "chatgpt" or brain.startswith("claude"):
            rt.submit(self._print_para_cerebro(brain))
            return {"ok": True, "mensagem": "Print enviado ao cérebro."}
        if not rt._active or rt.session is None:
            return {"ok": False, "mensagem": "Primeiro dê dois cliques no Jarvis para conversar."}
        try:
            rt.submit(rt.session.enviar_tela("")).result(timeout=20)
        except Exception as exc:
            rt._log(f"[tela] falha: {exc}")
            return {"ok": False, "mensagem": "Não consegui ver a tela."}
        return {"ok": True, "mensagem": "Olhando a tela..."}

    def iniciar_windows(self, mudar=False):
        import windows_inicio
        return windows_inicio.alternar() if mudar else windows_inicio.ligado()

    def abrir_camadas(self):
        import camadas
        camadas.abrir(self._p, self._rt)
        return True

    def abrir_cerebro(self):
        nome = self._rt.get_active_brain()
        if nome == "chatgpt":
            import janela_cerebro
            threading.Thread(target=janela_cerebro.abrir_chatgpt, daemon=True).start()
            return {"ok": True, "mensagem": "Abrindo painel próprio do ChatGPT no Chrome."}
        urls = {
            "claude": "https://claude.ai/", "claude-2": "https://claude.ai/",
            "claude-3": "https://claude.ai/", "claude-4": "https://claude.ai/",
            "claude-5": "https://claude.ai/",
            "gemini": "https://gemini.google.com/app?hl=pt-BR",
        }
        url = urls.get(nome)
        if url:
            import config, janela_cerebro
            titulo = "Gemini" if nome == "gemini" else "Claude"
            perfil = str(Path(config.CHATGPT_PROFILE_DIR).parent / f"chrome-perfil-{nome}") if nome.startswith("claude") else None
            from claude_cdp_bridge import porta_claude
            chave = nome if (nome.startswith("claude") or nome == "gemini") else None
            porta = porta_claude(nome) if nome.startswith("claude") else None
            threading.Thread(target=janela_cerebro.abrir_site, args=(url, titulo, perfil, chave, porta), daemon=True).start()
            return {"ok": True, "mensagem": "Abrindo " + nome + " no navegador."}
        if nome == "opencode":
            import janela_cerebro
            sessao = getattr(getattr(self._rt, "bridge", None), "ultima_sessao", "") or None
            threading.Thread(target=janela_cerebro.abrir_opencode, args=(sessao,), daemon=True, name="jarvis-opencode-painel").start()
            return {"ok": True, "mensagem": "Abrindo o painel do OpenCode."}
        return {"ok": False, "mensagem": "Cérebro não encontrado."}

    def _abrir_chatgpt(self):
        try:
            self._rt.obter_chatgpt().open_browser()
        except Exception as exc:
            self._rt._log(f"[Painéis] não foi possível abrir ChatGPT: {exc}")

    def get_opencode_painel(self):
        b = self._rt.bridge
        return {
            "modelo": b.model or "padrão",
            "workdir": b.workdir,
            "em_andamento": getattr(b, "em_andamento", ""),
            "sessao": getattr(b, "ultima_sessao", "") or "",
            "historico": list(getattr(b, "historico", [])),
        }

    def enviar_opencode(self, texto):
        texto = str(texto or "").strip()
        if not texto:
            return {"ok": False, "mensagem": "Digite um pedido."}
        try:
            res = self._rt.submit(self._rt.bridge.run_task(texto, "")).result(timeout=self._rt.bridge.timeout_s + 5)
            return {"ok": res.ok, "resumo": res.summary or res.error or ""}
        except Exception as exc:
            return {"ok": False, "mensagem": str(exc)}

    def liberar_cerebro(self):
        nome = self._rt.get_active_brain()
        if nome == "chatgpt" or nome.startswith("claude") or nome in ("gemini", "opencode"):
            import janela_cerebro
            fechou = janela_cerebro.fechar_janela(nome)
            if fechou:
                return {"ok": True, "mensagem": f"Janela de {nome} fechada para liberar RAM (login mantido)."}
            return {"ok": True, "mensagem": f"Nenhuma janela de {nome} aberta no momento."}

        return {"ok": True, "mensagem": "Não há sessão web em memória para este cérebro."}
    def recortar(self, rects):
        g, u = ctypes.windll.gdi32, ctypes.windll.user32
        g.CreateRectRgn.restype = wintypes.HRGN
        g.CombineRgn.argtypes = [wintypes.HRGN, wintypes.HRGN, wintypes.HRGN, ctypes.c_int]
        g.DeleteObject.argtypes = [wintypes.HGDIOBJ]
        u.SetWindowRgn.argtypes = [wintypes.HWND, wintypes.HRGN, wintypes.BOOL]
        total = g.CreateRectRgn(0, 0, 0, 0)
        for r in rects:
            parte = g.CreateRectRgn(*[int(v) for v in r])
            g.CombineRgn(total, total, parte, 2)  # soma as áreas
            g.DeleteObject(parte)
        u.SetWindowRgn(int(self._janela.native.Handle.ToInt64()), total, True)


def criar(principal, runtime, transparencia):
    import webview
    try:
        servidor = ThreadingHTTPServer(("127.0.0.1", 8124), _Rotas)
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
    except OSError:
        pass  # porta já em uso
    api = Api(principal, runtime)
    _Rotas.runtime = runtime
    area = wintypes.RECT()
    ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(area), 0)  # área útil da tela
    escala = ctypes.windll.user32.GetDpiForSystem() / 96
    janela = webview.create_window("Jarvis Painéis", url=(PASTA / "paineis.html").as_uri(), js_api=api,
                                   x=-10000, y=-10000, width=int(area.right / escala), height=int(ctypes.windll.user32.GetSystemMetrics(1) / escala),
                                   frameless=True, transparent=True, resizable=False, easy_drag=False,
                                   background_color="#000000")
    api._janela = janela
    runtime.painel_api = api

    def mostrar(*_):
        # So entra na tela depois de transparente e recortada, para nao piscar preto.
        try:
            transparencia(janela)
            time.sleep(1.5)
        finally:
            ctypes.windll.user32.SetWindowPos(wintypes.HWND(int(janela.native.Handle.ToInt64())), None,
                                              0, 0, 0, 0, 0x0001 | 0x0004 | 0x0010)

    janela.events.loaded += mostrar
    principal.events.closed += lambda *_: janela.destroy()
