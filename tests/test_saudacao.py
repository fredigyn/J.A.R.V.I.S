# -*- coding: utf-8 -*-
"""Saudacao inicial: so depois do fim da animacao de ligar do reator."""
import asyncio
import re
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config
from gemini_live import GeminiLiveSession

RAIZ = Path(__file__).resolve().parent.parent


class TestTratamentoChefe(unittest.TestCase):
    def test_instrucao_usa_grafia_fonetica_na_fala(self):
        self.assertIn('"xefe"', config.SYSTEM_INSTRUCTION)
        self.assertIn("quiche", config.SYSTEM_INSTRUCTION)


class TestSaudacaoAposAnimacao(unittest.TestCase):
    def test_duracao_config_bate_com_avatar(self):
        html = (RAIZ / "avatar.html").read_text(encoding="utf-8")
        m = re.search(r"TRANS_DURATIONS = \{[^}]*ligado:\s*([\d.]+)", html)
        self.assertIsNotNone(m)
        # Saudacao antecipada em 1s do fim da animacao de ligar (4,3s -> 3,3s).
        self.assertAlmostEqual(config.GREET_AFTER_ANIM_S, float(m.group(1)) - 1.0)

    def test_envio_espera_liberacao(self):
        async def main():
            s = GeminiLiveSession.__new__(GeminiLiveSession)
            s._ws = object()
            s._turn_complete = asyncio.Event()
            s._turn_complete.set()
            s._out_turn_done = False
            s._in_turn_done = False
            s._saudacao_liberar_em = time.monotonic() + 0.35
            enviados = []

            async def fake_send(ws, payload):
                enviados.append((time.monotonic(), payload))

            s._send = fake_send
            t0 = time.monotonic()
            await s._send_greeting()
            return t0, enviados

        t0, enviados = asyncio.run(main())
        self.assertEqual(len(enviados), 1)
        self.assertGreaterEqual(enviados[0][0] - t0, 0.3)
        texto = enviados[0][1]["clientContent"]["turns"][0]["parts"][0]["text"]
        self.assertIn("sessão de voz", texto)

    def test_sem_carimbo_volta_ao_rapido(self):
        async def main():
            s = GeminiLiveSession.__new__(GeminiLiveSession)
            s._ws = object()
            s._turn_complete = asyncio.Event()
            s._turn_complete.set()
            s._out_turn_done = False
            s._in_turn_done = False
            s._saudacao_liberar_em = 0.0
            s._send = lambda ws, payload: _coro(payload)
            await s._send_greeting()

        async def _coro(payload):
            return None

        t0 = time.monotonic()
        asyncio.run(main())
        self.assertLess(time.monotonic() - t0, 0.3)


if __name__ == "__main__":
    unittest.main()
