# -*- coding: utf-8 -*-
"""Ponte ChatGPT via Chrome real e CDP. Playwright roda em thread própria."""
from __future__ import annotations

import asyncio
import logging
import os
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import Callable, Optional

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

import config

LogFn = Callable[[str], None]


class ChatGPTCDPBridge:
    def __init__(self, log: Optional[LogFn] = None) -> None:
        self._log = log or logging.getLogger("jarvis").info
        self._lock = None

    def _cdp_ok(self) -> bool:
        try:
            req = urllib.request.Request(config.CHATGPT_CDP_ENDPOINT + "/json/version")
            with urllib.request.urlopen(req, timeout=1.5) as response:
                return response.status == 200
        except Exception:
            return False

    def _start_chrome(self) -> None:
        profile = Path(config.CHATGPT_PROFILE_DIR)
        profile.mkdir(parents=True, exist_ok=True)
        chrome = Path(config.CHATGPT_CHROME_EXE)
        if not chrome.is_file():
            raise FileNotFoundError(f"Chrome não encontrado: {chrome}")
        args = [
            str(chrome),
            *__import__("janela_cerebro").argumentos(),
            "--remote-debugging-port=9222",
            "--remote-debugging-address=127.0.0.1",
            f"--user-data-dir={profile}",
            "--app=https://chatgpt.com",  # janela sem abas nem barra de endereco
        ]
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        if os.name == "nt":
            flags |= getattr(subprocess, "DETACHED_PROCESS", 0)
        subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=flags)
        self._log("[ChatGPT/CDP] Chrome real iniciado com perfil dedicado.")
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            if self._cdp_ok():
                return
            time.sleep(0.35)
        raise TimeoutError("Chrome não abriu a porta CDP 9222 dentro de 25 segundos.")

    @staticmethod
    def _foreground_chrome() -> None:
        if os.name != "nt":
            return
        try:
            import ctypes
            user32 = ctypes.windll.user32
            SW_RESTORE = 9
            @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
            def enum_proc(hwnd, _):
                if not user32.IsWindowVisible(hwnd):
                    return True
                n = user32.GetWindowTextLengthW(hwnd)
                if n <= 0:
                    return True
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                title = buf.value.lower()
                if "chrome" in title:
                    user32.ShowWindow(hwnd, SW_RESTORE)
                    user32.SetForegroundWindow(hwnd)
                    return False
                return True
            user32.EnumWindows(enum_proc, 0)
        except Exception:
            pass

    def _maximize(self, browser, page) -> None:
        page.bring_to_front()
        try:
            page_cdp = page.context.new_cdp_session(page)
            target_info = page_cdp.send("Target.getTargetInfo").get("targetInfo", {})
            target_id = target_info.get("targetId")
            if target_id:
                browser_cdp = browser.new_browser_cdp_session()
                win = browser_cdp.send("Browser.getWindowForTarget", {"targetId": target_id})
                browser_cdp.send("Browser.setWindowBounds", {
                    "windowId": win["windowId"],
                    "bounds": {"windowState": "normal"},
                })
                browser_cdp.detach()
            page_cdp.detach()
        except Exception as exc:
            self._log(f"[ChatGPT/CDP] aviso ao maximizar via CDP: {exc}")
        import janela_cerebro
        janela_cerebro.encaixar("ChatGPT", espera=5, chave="chatgpt")

    @staticmethod
    def _assistant_locator(page):
        return page.locator('[data-message-author-role="assistant"]')

    @staticmethod
    def _extract_response_text(page, prompt: str = "") -> tuple[int, str]:
        """Extrai o texto da última resposta do assistente usando seletores em cascata e fallback de main."""
        res = page.evaluate(
            """(sentPrompt) => {
                const pickLast = (sel, skipUser) => {
                    const els = Array.from(document.querySelectorAll(sel));
                    if (!els.length) return null;
                    for (let i = els.length - 1; i >= 0; i--) {
                        if (skipUser && els[i].querySelector('[data-message-author-role="user"]')) continue;
                        const t = (els[i].innerText || '').trim();
                        if (t && (!sentPrompt || t !== sentPrompt)) return [els.length, t];
                    }
                    return null;
                };
                for (const [sel, skipUser] of [
                    ['[data-message-author-role="assistant"]', false],
                    ['[data-turn="assistant"]', false],
                    ['main article', true],
                    ['main .markdown, main [class*="markdown"], main [class*="prose"]', false],
                ]) {
                    const hit = pickLast(sel, skipUser);
                    if (hit) return hit;
                }
                if (sentPrompt) {
                    const root = document.querySelector('main') || document.body;
                    const full = (root && root.innerText ? root.innerText : '').trim();
                    const needle = sentPrompt.slice(0, 80);
                    const idx = full.lastIndexOf(needle);
                    if (idx !== -1) {
                        const after = full.slice(idx + sentPrompt.length).trim();
                        if (after) return [1, after];
                    }
                }
                return [0, ''];
            }""",
            prompt,
        )
        return int(res[0]), str(res[1])

    @staticmethod
    def _stop_locator(page):
        return page.locator(
            'button[data-testid="stop-button"], '
            'button[aria-label*="Stop"], button[aria-label*="Parar"]'
        )

    def _select_page(self, browser):
        pages = [p for ctx in browser.contexts for p in ctx.pages]
        page = next((p for p in reversed(pages)
                     if "chatgpt.com" in (p.url or "").lower()), None)
        if page is None:
            context = browser.contexts[0] if browser.contexts else browser.new_context()
            page = context.new_page()
            page.goto("https://chatgpt.com", wait_until="domcontentloaded", timeout=60000)
        return page

    def _run_sync(self, prompt: str) -> str:
        self._log("[ChatGPT/CDP] verificando Chrome e porta 9222.")
        if not self._cdp_ok():
            self._start_chrome()
        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp(config.CHATGPT_CDP_ENDPOINT, timeout=20000)
            page = self._select_page(browser)
            try:
                page.emulate_media(color_scheme="dark")
                cdp = page.context.new_cdp_session(page)
                cdp.send("Emulation.setDefaultBackgroundColorOverride", {"color": {"r": 25, "g": 25, "b": 25, "a": 1}})
                cdp.detach()
            except Exception:
                pass
            page.bring_to_front()
            self._maximize(browser, page)
            page.wait_for_load_state("domcontentloaded", timeout=20000)
            assistants = self._assistant_locator(page)
            previous_count, previous_text = self._extract_response_text(page)
            self._log(f"[ChatGPT/CDP] aba pronta; mensagens anteriores={previous_count}.")
            prompt_box = page.locator("#prompt-textarea")
            if not prompt_box.count() or not prompt_box.first.is_visible():
                prompt_box = page.locator('div[contenteditable="true"]').filter(
                    has_not=page.locator('[data-testid="composer-speech-button"]')
                )
            prompt_box = prompt_box.last
            prompt_box.wait_for(state="visible", timeout=20000)
            # fill() falha ou corta linhas no editor atual do ChatGPT: foca e digita de uma vez.
            if getattr(self, "_imagem", None):
                page.locator('input[type="file"]').first.set_input_files(
                    {"name": "tela.jpg", "mimeType": "image/jpeg", "buffer": self._imagem})
                page.wait_for_timeout(4000)  # espera a imagem subir
            prompt_box.click()
            page.keyboard.press("Control+A")  # substitui algum rascunho esquecido na caixa
            page.keyboard.insert_text(prompt)
            prompt_box.press("Enter")
            self._log("[ChatGPT/CDP] pedido enviado; aguardando início da resposta (até 10s).")

            stop = self._stop_locator(page)
            started = False
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if stop.count() and stop.first.is_visible():
                    started = True
                    break
                # Resposta rápida: o botão Parar pode sumir antes de ser visto.
                count = assistants.count()
                if count > previous_count:
                    started = True
                    break
                if count and count == previous_count:
                    try:
                        current = assistants.nth(count - 1).inner_text(timeout=1000).strip()
                    except PlaywrightTimeoutError:
                        current = ""
                    if current and current != previous_text:
                        started = True
                        break
                time.sleep(0.2)
            if not started:
                raise TimeoutError("O ChatGPT não iniciou a geração em até 10 segundos.")
            self._log("[ChatGPT/CDP] geração iniciada; aguardando botão Parar desaparecer (até 120s).")
            deadline = time.monotonic() + 120
            while time.monotonic() < deadline:
                if not stop.count() or not stop.first.is_visible():
                    break
                time.sleep(0.25)
            else:
                raise TimeoutError("A geração do ChatGPT excedeu 120 segundos.")
            self._log("[ChatGPT/CDP] botão Parar desapareceu; iniciando estabilização de 1,2s.")

            last_text = ""
            identical = 0
            stable_since = None
            first_seen_since = None
            deadline = time.monotonic() + 120
            final_text = ""
            logged_empty = False
            while time.monotonic() < deadline:
                try:
                    count, current = self._extract_response_text(page, prompt)
                except PlaywrightError as exc:
                    if last_text:
                        self._log(f"[ChatGPT/CDP] janela/aba encerrada após captura parcial ({len(last_text)} chars); devolvendo resultado.")
                        final_text = last_text
                        break
                    if browser.is_connected():
                        try:
                            page = self._select_page(browser)
                            time.sleep(0.3)
                            continue
                        except PlaywrightError:
                            pass
                    raise RuntimeError("A janela do ChatGPT foi fechada antes de entregar a resposta.") from exc
                if not current and not logged_empty:
                    logged_empty = True
                    sample = ""
                    try:
                        sample = page.evaluate("() => ((document.querySelector('main') || document.body).innerText || '').slice(0, 200)")
                    except Exception:
                        pass
                    self._log(f"[ChatGPT/CDP] aguardando texto visível (count={count}, url={page.url!r}, amostra={sample!r}).")
                is_new = count > previous_count or (count == previous_count and current != previous_text)
                if is_new and current:
                    now = time.monotonic()
                    if first_seen_since is None:
                        first_seen_since = now
                    if current == last_text:
                        identical += 1
                    else:
                        last_text = current
                        identical = 1
                        stable_since = now
                    if (identical >= 3 and stable_since is not None and now - stable_since >= 1.2) or (now - first_seen_since >= 4.0):
                        final_text = current
                        break
                time.sleep(0.3)
            if not final_text:
                if last_text:
                    final_text = last_text
                else:
                    raise TimeoutError("A resposta não estabilizou em até 120 segundos após a geração.")
            self._log(f"[ChatGPT/CDP] resposta estabilizada, {len(final_text)} caracteres.")
            return final_text

    def open_browser(self) -> bool:
        """Abre a janela dedicada do ChatGPT sem enviar pedido."""
        import janela_cerebro
        # caminho rapido: so mostrar a janela nao precisa ligar a automacao
        if not self._cdp_ok():
            antes = set(janela_cerebro.janelas())
            self._start_chrome()
            if janela_cerebro.encaixar("ChatGPT", antes, espera=5):
                return True
        elif janela_cerebro.encaixar("ChatGPT", espera=0.1):
            return True
        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp(config.CHATGPT_CDP_ENDPOINT, timeout=20000)
            page = self._select_page(browser)
            self._maximize(browser, page)
        self._log("[ChatGPT/CDP] navegador dedicado aberto pelo painel.")
        return True
    async def enviar_imagem(self, pedido: str, jpg: bytes) -> str:
        self._lock = self._lock or asyncio.Lock()
        async with self._lock:
            self._imagem = jpg
            try:
                return await asyncio.to_thread(self._run_sync, pedido)
            finally:
                self._imagem = None

    async def run_task(self, tarefa: str, detalhes: str = "") -> str:
        tarefa = (tarefa or "").strip()
        detalhes = (detalhes or "").strip()
        if not tarefa and not detalhes:
            return "O pedido para o ChatGPT estava vazio."
        if detalhes and (not tarefa or tarefa.lower() in detalhes.lower()):
            prompt = detalhes
        elif detalhes:
            prompt = f"{tarefa}\n{detalhes}"
        else:
            prompt = tarefa
        self._log(f"[ChatGPT/CDP] encaminhando tarefa: {tarefa[:180]!r}")
        try:
            self._lock = self._lock or asyncio.Lock()
            async with self._lock:
                result = await asyncio.to_thread(self._run_sync, prompt)
            self._log(f"[ChatGPT/CDP] resposta devolvida ao Gemini Live ({len(result)} caracteres).")
            return f"Resposta do ChatGPT: {result}"
        except Exception as exc:
            self._log(f"[ChatGPT/CDP] falha: {type(exc).__name__}: {exc}")
            return f"Não foi possível concluir pelo ChatGPT via Chrome: {exc}"
