# -*- coding: utf-8 -*-
"""Ponte Claude via Chrome real e CDP. Playwright roda em thread própria."""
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

CLAUDE_PORTAS = {
    "claude": 9223,
    "claude-2": 9224,
    "claude-3": 9225,
    "claude-4": 9226,
    "claude-5": 9227,
}


def porta_claude(brain: str) -> int:
    return CLAUDE_PORTAS.get(brain, 9223)


def perfil_claude(brain: str) -> Path:
    return Path(config.CHATGPT_PROFILE_DIR).parent / f"chrome-perfil-{brain}"


class ClaudeCDPBridge:
    def __init__(self, brain: str = "claude", log: Optional[LogFn] = None) -> None:
        self.brain = brain
        self.porta = porta_claude(brain)
        self.endpoint = f"http://127.0.0.1:{self.porta}"
        self.perfil = perfil_claude(brain)
        self._log = log or logging.getLogger("jarvis").info
        self._lock = None

    def _cdp_ok(self) -> bool:
        try:
            req = urllib.request.Request(self.endpoint + "/json/version")
            with urllib.request.urlopen(req, timeout=1.5) as response:
                return response.status == 200
        except Exception:
            return False

    def _start_chrome(self) -> None:
        self.perfil.mkdir(parents=True, exist_ok=True)
        chrome = Path(config.CHATGPT_CHROME_EXE)
        if not chrome.is_file():
            raise FileNotFoundError(f"Chrome não encontrado: {chrome}")
        args = [
            str(chrome),
            *__import__("janela_cerebro").argumentos(),
            f"--remote-debugging-port={self.porta}",
            "--remote-debugging-address=127.0.0.1",
            f"--user-data-dir={self.perfil}",
            '--app=data:text/html,<html style="background:%23191919"><body style="margin:0;background:%23191919"></body></html>',
        ]
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        if os.name == "nt":
            flags |= getattr(subprocess, "DETACHED_PROCESS", 0)
        subprocess.Popen(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=flags,
        )
        self._log(f"[Claude/CDP:{self.brain}] Chrome iniciado (porta {self.porta}).")
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            if self._cdp_ok():
                return
            time.sleep(0.35)
        raise TimeoutError(f"Chrome não abriu a porta CDP {self.porta} dentro de 25 segundos.")

    def _select_page(self, browser):
        pages = [p for ctx in browser.contexts for p in ctx.pages]
        page = next((p for p in reversed(pages) if "claude.ai" in (p.url or "").lower()), None)
        if page is None:
            page = pages[-1] if pages else (browser.contexts[0] if browser.contexts else browser.new_context()).new_page()
        return page

    @staticmethod
    def _is_generating(page) -> bool:
        try:
            return bool(page.evaluate("""() => {
                if (document.querySelector('[data-is-streaming="true"]')) return true;
                const btns = document.querySelectorAll('button[aria-label*="Stop"], button[aria-label*="Parar"], button[data-testid="stop-button"]');
                return Array.from(btns).some(b => b.offsetParent !== null);
            }"""))
        except Exception:
            return False

    @staticmethod
    def _extract_response_text(page, prompt: str = "") -> tuple[int, str]:
        """Extrai o texto da última resposta do Claude com fallback para o texto principal."""
        res = page.evaluate(
            """(sentPrompt) => {
                const pickLast = (sel) => {
                    const els = Array.from(document.querySelectorAll(sel));
                    if (!els.length) return null;
                    for (let i = els.length - 1; i >= 0; i--) {
                        const t = (els[i].innerText || '').trim();
                        if (!t) continue;
                        if (sentPrompt && (t === sentPrompt || sentPrompt.includes(t) || t === sentPrompt.split('\\n')[0].trim())) continue;
                        return [els.length, t];
                    }
                    return null;
                };
                for (const sel of [
                    '.font-claude-response',
                    '.font-claude-message',
                    '[data-testid="assistant-message"]',
                    '[class*="claude-message"]',
                    'main [class*="prose"]',
                    'main .markdown, main [class*="markdown"]',
                ]) {
                    const hit = pickLast(sel);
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

    def _run_sync(self, prompt: str) -> str:
        self._log(f"[Claude/CDP:{self.brain}] verificando Chrome e porta {self.porta}.")
        if not self._cdp_ok():
            self._start_chrome()
        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp(self.endpoint, timeout=20000)
            page = self._select_page(browser)
            try:
                page.emulate_media(color_scheme="dark")
                cdp = page.context.new_cdp_session(page)
                cdp.send("Emulation.setDefaultBackgroundColorOverride", {"color": {"r": 25, "g": 25, "b": 25, "a": 1}})
                cdp.detach()
            except Exception:
                pass
            if "claude.ai" not in (page.url or "").lower():
                page.goto("https://claude.ai/", wait_until="domcontentloaded", timeout=60000)
            page.bring_to_front()
            import janela_cerebro
            janela_cerebro.encaixar("Claude", espera=5, chave=self.brain)
            page.wait_for_load_state("domcontentloaded", timeout=20000)

            previous_count, previous_text = self._extract_response_text(page)
            self._log(f"[Claude/CDP:{self.brain}] aba pronta; mensagens anteriores={previous_count}.")

            prompt_box = page.locator('div.ProseMirror[contenteditable="true"], div[contenteditable="true"]')
            if not prompt_box.count() or not prompt_box.first.is_visible():
                prompt_box = page.locator("textarea")
            prompt_box = prompt_box.last
            prompt_box.wait_for(state="visible", timeout=20000)
            if getattr(self, "_imagem", None):
                page.locator('input[type="file"]').first.set_input_files(
                    {"name": "tela.jpg", "mimeType": "image/jpeg", "buffer": self._imagem})
                page.wait_for_timeout(4000)  # espera a imagem subir
            prompt_box.click()
            page.keyboard.press("Control+A")
            page.keyboard.insert_text(prompt)
            prompt_box.press("Enter")
            self._log(f"[Claude/CDP:{self.brain}] pedido enviado; aguardando início da resposta (até 12s).")

            started = False
            deadline = time.monotonic() + 12
            while time.monotonic() < deadline:
                if self._is_generating(page):
                    started = True
                    break
                count, current = self._extract_response_text(page, prompt)
                if (count > previous_count or (count == previous_count and current != previous_text)) and current:
                    started = True
                    break
                time.sleep(0.25)
            if not started:
                raise TimeoutError("O Claude não iniciou a geração em até 12 segundos.")

            self._log(f"[Claude/CDP:{self.brain}] geração iniciada; aguardando conclusão (até 120s).")
            deadline = time.monotonic() + 120
            idle_since = None
            while time.monotonic() < deadline:
                if self._is_generating(page):
                    idle_since = None
                else:
                    if idle_since is None:
                        idle_since = time.monotonic()
                    elif time.monotonic() - idle_since >= 0.8:
                        break
                time.sleep(0.25)
            else:
                raise TimeoutError("A geração do Claude excedeu 120 segundos.")
            self._log(f"[Claude/CDP:{self.brain}] geração concluída; estabilizando resposta.")

            last_text = ""
            identical = 0
            stable_since = None
            first_seen_since = None
            deadline = time.monotonic() + 120
            final_text = ""
            while time.monotonic() < deadline:
                try:
                    count, current = self._extract_response_text(page, prompt)
                    gerando = self._is_generating(page)
                except PlaywrightError as exc:
                    if last_text:
                        final_text = last_text
                        break
                    if browser.is_connected():
                        try:
                            page = self._select_page(browser)
                            time.sleep(0.3)
                            continue
                        except PlaywrightError:
                            pass
                    raise RuntimeError("A janela do Claude foi fechada antes de entregar a resposta.") from exc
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
                    if not gerando and ((identical >= 2 and stable_since is not None and now - stable_since >= 0.8) or (now - first_seen_since >= 3.0)):
                        final_text = current
                        break
                time.sleep(0.3)
            if not final_text:
                if last_text:
                    final_text = last_text
                else:
                    raise TimeoutError("A resposta do Claude não apareceu em até 120 segundos.")
            self._log(f"[Claude/CDP:{self.brain}] resposta capturada ({len(final_text)} chars): {final_text[:120]!r}")
            return final_text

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
            return "O pedido para o Claude estava vazio."
        if detalhes and (not tarefa or tarefa.lower() in detalhes.lower()):
            prompt = detalhes
        elif detalhes:
            prompt = f"{tarefa}\n{detalhes}"
        else:
            prompt = tarefa
        self._log(f"[Claude/CDP:{self.brain}] encaminhando: {prompt[:180]!r}")
        try:
            self._lock = self._lock or asyncio.Lock()
            async with self._lock:
                result = await asyncio.to_thread(self._run_sync, prompt)
            self._log(f"[Claude/CDP:{self.brain}] resposta devolvida ao Gemini Live ({len(result)} chars).")
            return f"Resposta do Claude: {result}"
        except Exception as exc:
            self._log(f"[Claude/CDP:{self.brain}] falha: {type(exc).__name__}: {exc}")
            return f"Não foi possível concluir pelo Claude via Chrome: {exc}"
