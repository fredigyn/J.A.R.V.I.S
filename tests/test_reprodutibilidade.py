# -*- coding: utf-8 -*-
"""Reprodutibilidade: versoes travadas e instalador sem marca manual."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

RAIZ = Path(__file__).resolve().parent.parent


def _pins(arquivo):
    pins = {}
    for linha in (RAIZ / arquivo).read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#"):
            continue
        nome, _, versao = linha.partition("==")
        pins[nome.strip().lower()] = versao.strip()
    return pins


class TestReprodutibilidade(unittest.TestCase):
    def test_diretas_travadas_e_presentes_no_lock(self):
        diretas = _pins("requirements.txt")
        lock = _pins("requirements-lock.txt")
        self.assertTrue(diretas)
        for nome, versao in diretas.items():
            self.assertTrue(versao, f"{nome} sem versao travada")
            self.assertEqual(lock.get(nome), versao, nome)
        self.assertIn("pythonnet", diretas)  # usado pelo sensor de temperatura

    def test_instalador_usa_hash_do_lock(self):
        bat = (RAIZ / "iniciar_jarvis.bat").read_text(encoding="utf-8")
        self.assertIn("requirements-lock.txt", bat)
        self.assertIn("certutil -hashfile", bat)
        self.assertIn(".deps-%HASH%", bat)
        self.assertNotIn(".deps_v2", bat)
        self.assertNotIn("-r requirements.txt", bat)


if __name__ == "__main__":
    unittest.main()
