# -*- coding: utf-8 -*-
"""Testes das pontes com os navegadores: só lógica pura, sem abrir Chrome."""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config
from claude_cdp_bridge import perfil_claude, porta_claude
from janela_cerebro import _opencode_url
from opencode_bridge import _clip, _decode


class TestOpencodeTexto(unittest.TestCase):
    def test_decode(self):
        self.assertEqual(_decode(b""), "")
        self.assertEqual(_decode("café".encode("utf-8")), "café")
        self.assertEqual(_decode(b"caf\xe9"), "café")  # cp1252 de reserva

    def test_clip(self):
        self.assertEqual(_clip("  oi  ", 10), "oi")
        self.assertEqual(_clip("abcdef", 0), "abcdef")  # limite 0 = nao corta
        cortado = _clip("a" * 20, 10)
        self.assertTrue(cortado.endswith("…"))
        self.assertLessEqual(len(cortado), 10)

    def test_url_opencode(self):
        url = _opencode_url("ses_123", "http://127.0.0.1:4097", "")
        self.assertEqual(url, "http://127.0.0.1:4097/?session=ses_123")
        url2 = _opencode_url("", "http://127.0.0.1:4097", "segredo-teste")
        self.assertEqual(url2, "http://127.0.0.1:4097/?password=segredo-teste")


class TestCerebrosChrome(unittest.TestCase):
    def test_portas_claude(self):
        self.assertEqual(porta_claude("claude"), 9223)
        self.assertEqual(porta_claude("claude-5"), 9227)
        self.assertEqual(porta_claude("desconhecido"), 9223)

    def test_perfil_claude_irmao_do_chatgpt(self):
        esperado = Path(config.CHATGPT_PROFILE_DIR).parent / "chrome-perfil-claude-3"
        self.assertEqual(perfil_claude("claude-3"), esperado)
        if "JARVIS_CHATGPT_PROFILE" not in os.environ:
            # Padrao atual: perfis fora do projeto, em %APPDATA%\Jarvis-leve.
            self.assertEqual(esperado.parent.name, "Jarvis-leve")
            self.assertNotEqual(esperado.parent.parent, config.BASE_DIR)


if __name__ == "__main__":
    unittest.main()
