# -*- coding: utf-8 -*-
"""Menu de configuracoes: abre ao lado do reator e tem a categoria Desmontar."""
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import arrastar
import extras

RAIZ = Path(__file__).resolve().parent.parent


def _texto(rel):
    return (RAIZ / rel).read_text(encoding="utf-8")


class TestMenuAoLadoDoReator(unittest.TestCase):
    def test_paineis_perguntam_retangulo_do_reator(self):
        js = _texto("paineis/ajustes.js")
        self.assertIn("reator_retangulo()", js)
        self.assertIn("x0 + r.largura + gap", js)
        self.assertIn("x0 - menu.offsetWidth - gap", js)  # retorno para a esquerda

    def test_python_expoe_retangulo_e_desmontar(self):
        py = _texto("extras.py")
        self.assertIn("def reator_retangulo(self)", py)
        self.assertIn("def desmontar_reator(self)", py)
        self.assertIn("disassembleBtn", py)

    def test_retangulo_converte_dpi(self):
        api = extras.Api.__new__(extras.Api)
        api._rt = types.SimpleNamespace(ui=types.SimpleNamespace(window=object()))
        ret = types.SimpleNamespace(left=1000, top=500, right=1440, bottom=1016)
        fake_u = types.SimpleNamespace(GetDpiForWindow=lambda h: 120)  # 125%
        with mock.patch.object(arrastar, "_area", return_value=ret), \
             mock.patch.object(arrastar, "_hwnd", return_value=123), \
             mock.patch.object(arrastar, "_u", fake_u):
            r = api.reator_retangulo()
        self.assertEqual(r, {"x": 800.0, "y": 400.0, "largura": 352.0, "altura": 412.8})

    def test_desmontar_clica_botao_do_avatar(self):
        chamadas = []
        janela = types.SimpleNamespace(evaluate_js=chamadas.append)
        api = extras.Api.__new__(extras.Api)
        api._rt = types.SimpleNamespace(ui=types.SimpleNamespace(window=janela))
        self.assertTrue(api.desmontar_reator())
        self.assertIn("disassembleBtn", chamadas[0])

    def test_categoria_desmontar_no_menu(self):
        html = _texto("paineis/paineis.html")
        self.assertIn('<div class="menu-cat">Desmontar Reator</div>', html)
        self.assertIn('data-x="desmontar"', html)
        self.assertLess(html.index("Desmontar Reator"), html.index("Personalizar Reator"))
        js = _texto("paineis/ajustes.js")
        self.assertIn("b.dataset.x === 'desmontar'", js)


if __name__ == "__main__":
    unittest.main()
