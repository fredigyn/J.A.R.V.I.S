# -*- coding: utf-8 -*-
"""Captura e reprodução de áudio PCM (microfone 16 kHz, alto-falante 24 kHz).

Extraído de gemini_live.py sem mudança de comportamento; gemini_live reexporta
pcm16_rms, MicCapture e Speaker para manter o código antigo funcionando.
"""
from __future__ import annotations

import asyncio
import contextlib
import threading
from typing import Any, Callable, Optional

import numpy as np
import sounddevice as sd

LevelFn = Callable[[float], None]  # nivel 0..1


def pcm16_rms(data: bytes) -> float:
    """RMS normalizado (0..1) de amostras PCM 16-bit little-endian."""
    if not data:
        return 0.0
    samples = np.frombuffer(data, dtype="<i2")
    if samples.size == 0:
        return 0.0
    x = samples.astype(np.float32) / 32768.0
    return float(np.sqrt(np.mean(x * x)))


class MicCapture:
    """Captura o microfone em 16 kHz mono PCM16 e entrega blocos ao loop asyncio."""

    def __init__(
        self,
        loop: asyncio.AbstractEventLoop,
        on_block: Callable[[bytes, float], None],
        samplerate: int = 16000,
        blocksize: int = 512,
        device: Any = None,
    ) -> None:
        self._loop = loop
        self._on_block = on_block
        self._samplerate = samplerate
        self._blocksize = blocksize
        self._device = device
        self._stream: Optional[sd.RawInputStream] = None
        self._closed = False

    def open(self) -> None:
        self._closed = False
        self._stream = sd.RawInputStream(
            samplerate=self._samplerate,
            channels=1,
            dtype="int16",
            blocksize=self._blocksize,
            device=self._device,
            callback=self._callback,
        )
        self._stream.start()

    def _callback(self, indata, frames, time_info, status) -> None:  # roda na thread do PortAudio
        if self._closed:
            return
        try:
            data = bytes(indata)
            rms = pcm16_rms(data)
            self._loop.call_soon_threadsafe(self._on_block, data, rms)
        except Exception:
            # nunca deixar uma exceção escapar para o callback de áudio
            pass

    def close(self) -> None:
        self._closed = True
        stream, self._stream = self._stream, None
        if stream is not None:
            with contextlib.suppress(Exception):
                stream.stop()
            with contextlib.suppress(Exception):
                stream.close()


class Speaker:
    """Toca PCM16 24 kHz em streaming com buffer thread-safe e flush imediato (barge-in)."""

    def __init__(
        self,
        samplerate: int = 24000,
        on_level: Optional[LevelFn] = None,
        device: Any = None,
        max_buffer_seconds: float = 12.0,
    ) -> None:
        self._samplerate = samplerate
        self._on_level = on_level
        self._device = device
        self._lock = threading.Lock()
        self._buf = bytearray()
        self._max_bytes = int(samplerate * 2 * max_buffer_seconds)
        self._stream: Optional[sd.RawOutputStream] = None

    def start(self) -> None:
        self._stream = sd.RawOutputStream(
            samplerate=self._samplerate,
            channels=1,
            dtype="int16",
            callback=self._callback,
            device=self._device,
            latency="low",
        )
        self._stream.start()

    def _callback(self, outdata, frames, time_info, status) -> None:  # thread do PortAudio
        need = frames * 2
        with self._lock:
            available = len(self._buf)
            n = need if available >= need else available
            chunk = bytes(self._buf[:n]) if n else b""
            if n:
                del self._buf[:n]
        if n:
            outdata[:n] = chunk
        if n < need:
            outdata[n:need] = b"\x00" * (need - n)
        if self._on_level is not None:
            try:
                self._on_level(pcm16_rms(chunk) if n else 0.0)
            except Exception:
                pass

    def enqueue(self, pcm: bytes) -> None:
        if not pcm:
            return
        with self._lock:
            overflow = len(self._buf) + len(pcm) - self._max_bytes
            if overflow > 0:
                # descarta o áudio mais antigo para manter a latência baixa
                del self._buf[:overflow]
            self._buf.extend(pcm)

    def flush(self) -> None:
        with self._lock:
            self._buf.clear()

    @property
    def buffered_seconds(self) -> float:
        with self._lock:
            return len(self._buf) / float(self._samplerate * 2)

    def stop(self) -> None:
        stream, self._stream = self._stream, None
        self.flush()
        if stream is not None:
            with contextlib.suppress(Exception):
                stream.abort()
            with contextlib.suppress(Exception):
                stream.stop()
            with contextlib.suppress(Exception):
                stream.close()


