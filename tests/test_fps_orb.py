# -*- coding: utf-8 -*-
"""Orb travado em 30 fps no modo ativado (24 no repouso) para economizar GPU/CPU."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

RAIZ = Path(__file__).resolve().parent.parent


class TestFpsOrb(unittest.TestCase):
    def setUp(self):
        self.html = (RAIZ / "avatar.html").read_text(encoding="utf-8")

    def test_travas_em_30fps(self):
        self.assertIn("(window.__jarvisFpsAtivo || 30)", self.html)
        self.assertIn("const OUTER_STEP = 1000 / 30;", self.html)
        self.assertIn("const SYNTH_STEP = 1000 / 30;", self.html)

    def test_sem_60_nos_loops(self):
        self.assertNotIn("const OUTER_STEP = 1000 / 60;", self.html)
        self.assertNotIn("const SYNTH_STEP = 1000 / 60;", self.html)
        self.assertNotIn("(window.__jarvisFpsAtivo || 60)", self.html)

    def test_repouso_segue_24(self):
        self.assertIn("(window.__jarvisFpsRepouso || 24)", self.html)


if __name__ == "__main__":
    unittest.main()
