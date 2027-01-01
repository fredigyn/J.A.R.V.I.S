# -*- coding: utf-8 -*-
"""Testes de config.py: leitura simples do .env."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config

CHAVE = "JARVIS_TESTE_LOAD_DOTENV"


class TestLoadDotenv(unittest.TestCase):
    def setUp(self):
        os.environ.pop(CHAVE, None)

    def tearDown(self):
        os.environ.pop(CHAVE, None)

    def _env(self, texto):
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".env", delete=False) as f:
            f.write(texto)
            caminho = Path(f.name)
        self.addCleanup(lambda: caminho.unlink(missing_ok=True))
        return caminho

    def test_le_valor_removendo_aspas(self):
        config._load_dotenv(self._env(f'# comentario\n\n{CHAVE}="valor-teste"\nSEM_IGUAL\n'))
        self.assertEqual(os.environ[CHAVE], "valor-teste")

    def test_nao_sobrescreve_valor_existente(self):
        os.environ[CHAVE] = "ja-existe"
        config._load_dotenv(self._env(f"{CHAVE}=outro\n"))
        self.assertEqual(os.environ[CHAVE], "ja-existe")


if __name__ == "__main__":
    unittest.main()
