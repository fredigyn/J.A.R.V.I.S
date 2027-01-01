# -*- coding: utf-8 -*-
"""Documentacao: a tabela Arquivos do README nao pode ficar para tras do codigo."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

RAIZ = Path(__file__).resolve().parent.parent


class TestReadmeArquivos(unittest.TestCase):
    def setUp(self):
        self.readme = (RAIZ / "README.md").read_text(encoding="utf-8")

    def test_todos_modulos_python_na_tabela(self):
        for py in sorted(RAIZ.glob("*.py")):
            self.assertIn(f"`{py.name}`", self.readme, py.name)

    def test_pastas_e_arquivos_chave_na_tabela(self):
        for nome in [
            "`requirements-lock.txt`",
            "`iniciar_jarvis.vbs`",
            "`paineis/`",
            "`assets/avatar/`",
            "`tools/LibreHardwareMonitor/`",
            "`tests/`",
            "`AGENTS.md`",
            "`voz_clonada.py`",
            "`cpu_sensor_helper.py`",
        ]:
            self.assertIn(nome, self.readme)


if __name__ == "__main__":
    unittest.main()
