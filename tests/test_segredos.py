# -*- coding: utf-8 -*-
"""Testes de segredos.py: DPAPI do Windows e token do sensor fora do código."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import segredos


class TestSegredos(unittest.TestCase):
    def test_proteger_abrir_roundtrip(self):
        protegido = segredos.proteger("valor-de-teste")
        self.assertTrue(protegido.startswith(segredos.MARCA))
        self.assertNotIn("valor-de-teste", protegido)
        self.assertEqual(segredos.abrir(protegido), "valor-de-teste")

    def test_abrir_texto_comum_devolvendo_igual(self):
        self.assertEqual(segredos.abrir("texto-antigo"), "texto-antigo")

    def test_token_sensor_estavel_e_protegido(self):
        t1 = segredos.token_sensor_cpu()
        t2 = segredos.token_sensor_cpu()
        self.assertEqual(t1, t2)
        self.assertGreaterEqual(len(t1), 40)
        bruto = segredos._caminho_token_sensor_cpu().read_text(encoding="utf-8").strip()
        self.assertTrue(bruto.startswith(segredos.MARCA))
        self.assertNotIn(t1, bruto)
        self.assertEqual(segredos.abrir(bruto), t1)


if __name__ == "__main__":
    unittest.main()
