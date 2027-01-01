# -*- coding: utf-8 -*-
"""Teste do filtro de log que esconde chaves (main.py)."""
import logging
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import janela_avatar
import main


class TestAvatarAssets(unittest.TestCase):
    def test_imagens_e_sons_fora_do_html(self):
        raiz = Path(__file__).resolve().parent.parent
        html = (raiz / "avatar.html").read_text(encoding="utf-8")
        self.assertNotIn("data:", html)
        refs = sorted(set(re.findall(r"assets/avatar/[\w.-]+", html)))
        self.assertEqual(len(refs), 7)
        for ref in refs:
            self.assertTrue((raiz / ref).is_file(), ref)


class TestReexportacaoJanela(unittest.TestCase):
    def test_main_reexporta_janela_avatar(self):
        self.assertIs(main._apply_window_geometry, janela_avatar._apply_window_geometry)
        self.assertIs(main._enable_true_transparency, janela_avatar._enable_true_transparency)
        self.assertIs(main._ocultar_da_barra, janela_avatar._ocultar_da_barra)


class TestOcultarChaves(unittest.TestCase):
    def test_esconde_chave_e_limpa_args(self):
        secreto = "SEGREDO123456"
        registro = logging.LogRecord(
            "teste", logging.INFO, __file__, 1,
            "falhou key=%s de novo", (secreto,), None,
        )
        self.assertTrue(main._OcultarChaves().filter(registro))
        self.assertNotIn(secreto, registro.msg)
        self.assertIn("key=********", registro.msg)
        self.assertEqual(registro.args, ())

    def test_esconde_padrao_aiza(self):
        falso = "AIza" + "A" * 24
        registro = logging.LogRecord("teste", logging.INFO, __file__, 1, "chave " + falso, (), None)
        main._OcultarChaves().filter(registro)
        self.assertNotIn(falso, registro.msg)


if __name__ == "__main__":
    unittest.main()
