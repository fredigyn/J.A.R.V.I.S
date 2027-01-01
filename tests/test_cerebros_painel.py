# -*- coding: utf-8 -*-
"""Painel de cerebros: OpenCode no topo e logo oficial (nao o da DeepSeek)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

RAIZ = Path(__file__).resolve().parent.parent


def _texto(rel):
    return (RAIZ / rel).read_text(encoding="utf-8")


class TestOrdemCerebros(unittest.TestCase):
    def test_painel_vertical_opencode_primeiro(self):
        js = _texto("paineis/painel-cerebros.js")
        lista = js[js.index("const LISTA"):js.index("];", js.index("const LISTA"))]
        self.assertLess(lista.index("['opencode'"), lista.index("['chatgpt'"))

    def test_menu_horizontal_opencode_primeiro(self):
        js = _texto("paineis/avatar-paineis.js")
        lista = js[js.index("const LISTA_CEREBROS"):js.index("];", js.index("const LISTA_CEREBROS"))]
        self.assertLess(lista.index("['opencode'"), lista.index("['chatgpt'"))
        self.assertIn("1 · OpenCode", lista)
        self.assertNotIn("DeepSeek", lista)

    def test_select_config_opencode_primeiro(self):
        html = _texto("paineis/paineis.html")
        select = html[html.index('id="cfg-brain"'):html.index("</select>", html.index('id="cfg-brain"'))]
        self.assertLess(select.index('value="opencode"'), select.index('value="chatgpt"'))


class TestLogoOpencode(unittest.TestCase):
    def test_logo_oficial_sem_baleia_deepseek(self):
        js = _texto("paineis/avatar-paineis.js")
        linha = next(l for l in js.splitlines() if "const LOGO_OPENCODE" in l)
        self.assertIn("M22 24H2V0h20zM17 4.8H7v14.4h10z", linha)
        self.assertNotIn("M23.748", linha)

    def test_logo_3porcento_menor_e_branca(self):
        # Horizontal: 58% x 0,97 = 56,26%. Vertical: 1,35em x 0,97 = 1,3095em.
        rosto = _texto("paineis/avatar-rosto.css")
        self.assertIn('.cb-lg-opencode { display:block; width:56.26%; height:56.26%; fill:#fff; }', rosto)
        vertical = _texto("paineis/painel-cerebros.css")
        self.assertIn('#pn-cerebros [data-tipo="opencode"] .pc-ic{width:1.3095em;height:1.3095em;fill:#fff}', vertical)


if __name__ == "__main__":
    unittest.main()
