# -*- coding: utf-8 -*-
"""Orb: 60 fps no modo ativado (30 picotava a rotacao e nao economizou CPU), 24 no repouso."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

RAIZ = Path(__file__).resolve().parent.parent


class TestFpsOrb(unittest.TestCase):
    def setUp(self):
        self.html = (RAIZ / "avatar.html").read_text(encoding="utf-8")

    def test_travas_em_60fps(self):
        self.assertIn("(window.__jarvisFpsAtivo || 60)", self.html)
        self.assertIn("const OUTER_STEP = 1000 / 60;", self.html)
        self.assertIn("const SYNTH_STEP = 1000 / 60;", self.html)

    def test_sem_30_nos_loops(self):
        self.assertNotIn("const OUTER_STEP = 1000 / 30;", self.html)
        self.assertNotIn("const SYNTH_STEP = 1000 / 30;", self.html)
        self.assertNotIn("(window.__jarvisFpsAtivo || 30)", self.html)

    def test_repouso_segue_24(self):
        self.assertIn("(window.__jarvisFpsRepouso || 24)", self.html)

    def test_volumes_dos_sons_de_animacao(self):
        self.assertIn('mode === "repouso" ? 0.4 : mode === "trabalhando" ? 0.25 : 0.4', self.html)

    def test_cache_pausa_invalida_na_troca_de_modo(self):
        self.assertIn("cachePausa = new WeakMap()", self.html)
        self.assertIn('attributeFilter: ["class"]', self.html)

    def test_animacao_iniciar_separada_da_rotacao_natural(self):
        self.assertIn('classList.contains("trans-iniciar")', self.html)
        self.assertIn("const giros = new Map()", self.html)
        self.assertIn("giros.forEach", self.html)


if __name__ == "__main__":
    unittest.main()
