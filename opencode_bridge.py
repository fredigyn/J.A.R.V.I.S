# -*- coding: utf-8 -*-
"""
Ponte assíncrona entre o J.A.R.V.I.S. e o OpenCode (cérebro executor com DeepSeek).

- Roda o OpenCode CLI em segundo plano via asyncio.subprocess (não trava a janela
  nem o streaming de áudio do Gemini Live).
- Serializa as tarefas (uma por vez) para evitar dois agentes mexendo nos mesmos
  arquivos ao mesmo tempo.
- Lê a saída JSON (`opencode run --format json`), extrai o texto final e as
  ferramentas usadas, e devolve um resumo curto pronto para ser narrado pelo Gemini.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Awaitable, Callable, Optional

import config

LogFn = Callable[[str], None]


@dataclass
class OpenCodeResult:
    ok: bool
    summary: str
    raw_text: str = ""
    tools_used: list[str] = field(default_factory=list)
    duration_s: float = 0.0
    error: str = ""
    exit_code: Optional[int] = None
    session_id: str = ""

    def as_tool_result(self) -> str:
        """Texto que volta ao Gemini no toolResponse (será narrado em voz alta)."""
        text = (self.summary or "").strip()
        if self.ok:
            if not text:
                return "Tarefa concluída com sucesso pelo OpenCode."
            return f"Tarefa concluída pelo OpenCode. Resultado: {text}"
        detail = text or self.error or "erro desconhecido"
        return f"A tarefa falhou no OpenCode: {detail}"


def _resolve_cli(cli: str) -> list[str]:
    """
    Resolve o executável do OpenCode.

    No Windows o npm instala um shim `opencode.cmd` que chama um .exe real dentro de
    node_modules. Preferimos chamar esse .exe direto (sem cmd.exe) para que
    aspas, quebras de linha e caracteres especiais no prompt cheguem intactos.
    """
    exe = shutil.which(cli) or cli
    if os.name == "nt" and exe.lower().endswith((".cmd", ".bat")):
        try:
            shim = Path(exe).read_text(encoding="utf-8", errors="ignore")
            m = re.search(r'"%~?dp0%?\\([^"\r\n]+?\.exe)"', shim, re.IGNORECASE)
            if m:
                candidate = Path(exe).parent / m.group(1).replace("\\", os.sep)
                if candidate.is_file():
                    return [str(candidate)]
        except OSError:
            pass
        return ["cmd.exe", "/d", "/s", "/c", exe]
    return [exe]


def _decode(data: bytes) -> str:
    if not data:
        return ""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def _clip(text: str, limit: int) -> str:
    text = (text or "").strip()
    if limit > 0 and len(text) > limit:
        return text[: max(0, limit - 1)].rstrip() + "…"
    return text


class OpenCodeBridge:
    """Executa tarefas no OpenCode CLI sem bloquear o loop de eventos."""

    def __init__(
        self,
        workdir: Optional[str] = None,
        model: Optional[str] = None,
        timeout_s: Optional[int] = None,
        log: Optional[LogFn] = None,
    ) -> None:
        self.workdir = str(workdir or config.OPENCODE_WORKDIR)
        self.model = (config.OPENCODE_MODEL if model is None else model) or ""
        self.timeout_s = int(timeout_s or config.OPENCODE_TIMEOUT_S)
        self._log = log or (lambda _msg: None)
        self._lock: Optional[asyncio.Lock] = None
        self.historico: list[dict] = []
        self.em_andamento: str = ""
        self.ultima_sessao: str = ""

    # -- construção de comando -------------------------------------------------
    def _build_command(self, prompt: str, server_url: str = "", files: Optional[list[str]] = None) -> list[str]:
        cmd = [*_resolve_cli(config.OPENCODE_CLI), "run", "--format", "json"]
        if server_url:
            cmd += ["--server", server_url]
        if self.ultima_sessao:
            cmd += ["--session", self.ultima_sessao]
        else:
            cmd += ["--title", "Jarvis"]
        if self.model:
            cmd += ["--model", self.model]
        if config.OPENCODE_AUTO_APPROVE:
            cmd += ["--auto"]
        if files:
            for arq in files:
                cmd += ["--file", str(arq)]
        cmd += list(config.OPENCODE_EXTRA_ARGS)
        cmd += [prompt]
        return cmd

    @staticmethod
    def _compose_prompt(tarefa: str, detalhes: str) -> str:
        tarefa = (tarefa or "").strip()
        detalhes = (detalhes or "").strip()
        if detalhes and (not tarefa or tarefa.lower() in detalhes.lower()):
            return detalhes
        if detalhes:
            return f"{tarefa}\n{detalhes}"
        return tarefa

    # -- execução ----------------------------------------------------------------
    async def enviar_imagem(self, pedido: str, jpg: bytes) -> str:
        """Salva o print em pasta temporária, anexa ao OpenCode e apaga depois."""
        fd, tmp_path = tempfile.mkstemp(prefix="jarvis-tela-", suffix=".jpg")
        try:
            with os.fdopen(fd, "wb") as arq:
                arq.write(jpg)
            res = await self.run_task(pedido, files=[tmp_path])
            if not res.ok:
                raise RuntimeError(res.error or res.summary or "falha ao enviar imagem ao OpenCode")
            return res.summary
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

    async def run_task(self, tarefa: str, detalhes: str = "", files: Optional[list[str]] = None) -> OpenCodeResult:
        """Roda uma tarefa no OpenCode e devolve o resultado resumido."""
        if self._lock is None:
            self._lock = asyncio.Lock()

        tarefa = (tarefa or "").strip()
        if not tarefa:
            return OpenCodeResult(ok=False, summary="", error="tarefa vazia")

        async with self._lock:
            self.em_andamento = tarefa
            try:
                res = await self._run_locked(tarefa, detalhes or "", files=files)
            finally:
                self.em_andamento = ""
            if res.session_id:
                self.ultima_sessao = res.session_id
            self.historico.append({
                "hora": time.strftime("%H:%M:%S"),
                "tarefa": tarefa,
                "ok": res.ok,
                "resumo": res.summary or res.error or "",
                "duracao": round(res.duration_s, 1),
                "sessao": res.session_id,
            })
            if len(self.historico) > 15:
                self.historico = self.historico[-15:]
            return res

    async def _run_locked(self, tarefa: str, detalhes: str, files: Optional[list[str]] = None) -> OpenCodeResult:
        prompt = self._compose_prompt(tarefa, detalhes)
        # Sem "--server": o CLI usa o serviço em segundo plano do OpenCode, que
        # cuida da própria autenticação (e o inicia se estiver parado).
        cmd = self._build_command(prompt, files=files)
        env = os.environ.copy()
        env.setdefault("PYTHONIOENCODING", "utf-8")

        popen_kwargs: dict = {}
        if os.name == "nt":
            popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        started = time.monotonic()
        self._log(f"[OpenCode] executando: {tarefa!r} (cwd={self.workdir})")

        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=self.workdir,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=env,
                **popen_kwargs,
            )
        except FileNotFoundError:
            return OpenCodeResult(
                ok=False,
                summary="",
                error=f"OpenCode CLI não encontrado ({config.OPENCODE_CLI!r}). Instale/verifique o PATH.",
            )
        except OSError as exc:
            return OpenCodeResult(ok=False, summary="", error=f"falha ao iniciar o OpenCode: {exc}")

        try:
            stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=self.timeout_s)
        except asyncio.TimeoutError:
            await self._terminate(proc)
            dur = time.monotonic() - started
            self._log(f"[OpenCode] tempo limite ({self.timeout_s}s) excedido; tarefa cancelada.")
            return OpenCodeResult(
                ok=False,
                summary="A tarefa passou do tempo limite e foi cancelada.",
                error="timeout",
                duration_s=dur,
            )

        dur = time.monotonic() - started
        stdout = _decode(stdout_b)
        stderr = _decode(stderr_b)
        exit_code = proc.returncode

        text_parts: list[str] = []
        tools: list[str] = []
        event_errors: list[str] = []
        session_id = ""

        for line in stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            if not line.startswith("{"):
                # Saída não-JSON (aviso, progresso): guarda como possível texto.
                if not line.startswith(("INFO", "WARN", "DEBUG")):
                    text_parts.append(line)
                continue
            try:
                evt = json.loads(line)
            except json.JSONDecodeError:
                text_parts.append(line)
                continue
            if not isinstance(evt, dict):
                continue
            etype = evt.get("type")
            part = evt.get("part") if isinstance(evt.get("part"), dict) else {}
            sid = evt.get("sessionID") or part.get("sessionID") or evt.get("sessionId")
            if isinstance(sid, str) and sid.startswith("ses_"):
                session_id = sid
            if etype == "text":
                txt = part.get("text") or evt.get("text") or ""
                if isinstance(txt, str) and txt.strip():
                    text_parts.append(txt.strip())
            elif etype == "tool_use":
                tool = part.get("tool") or evt.get("tool")
                if tool and tool not in tools:
                    tools.append(str(tool))
            elif etype == "error":
                err = evt.get("error") or evt.get("message") or evt
                if isinstance(err, dict):
                    err = err.get("message") or err.get("data") or err
                event_errors.append(str(err)[:400])

        raw_text = "\n".join(text_parts).strip()
        ok = exit_code == 0 and bool(raw_text) and not event_errors
        if exit_code == 0 and not raw_text and not event_errors:
            # O agente pode ter executado ferramentas sem texto final.
            ok = True

        summary = raw_text
        error = ""
        if not ok:
            if event_errors:
                error = "; ".join(event_errors)
            elif exit_code not in (0, None):
                tail = (stderr or stdout).strip().splitlines()[-3:]
                error = " | ".join(tail)[:400] or f"código de saída {exit_code}"
                if raw_text and not summary:
                    summary = raw_text
            else:
                error = "o OpenCode não retornou um texto final"

        if ok:
            summary = _clip(summary or "Tarefa concluída com sucesso.", config.OPENCODE_MAX_RESULT_CHARS)
        else:
            summary = _clip(summary or error, config.OPENCODE_MAX_RESULT_CHARS)

        self._log(
            f"[OpenCode] fim em {dur:.1f}s | ok={ok} | exit={exit_code} | "
            f"tools={tools or '-'} | resumo={summary[:160]!r}"
        )
        return OpenCodeResult(
            ok=ok,
            summary=summary,
            raw_text=raw_text,
            tools_used=tools,
            duration_s=dur,
            error=error,
            exit_code=exit_code,
            session_id=session_id,
        )

    @staticmethod
    async def _terminate(proc: asyncio.subprocess.Process) -> None:
        """Encerra o processo (e a árvore dele no Windows) após timeout."""
        try:
            if proc.returncode is None:
                if os.name == "nt" and proc.pid:
                    try:
                        killer = await asyncio.create_subprocess_exec(
                            "taskkill",
                            "/F",
                            "/T",
                            "/PID",
                            str(proc.pid),
                            stdout=asyncio.subprocess.DEVNULL,
                            stderr=asyncio.subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                        )
                        await asyncio.wait_for(killer.wait(), timeout=8)
                    except Exception:
                        proc.kill()
                else:
                    proc.kill()
            try:
                await asyncio.wait_for(proc.wait(), timeout=5)
            except Exception:
                pass
        except ProcessLookupError:
            pass
