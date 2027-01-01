# -*- coding: utf-8 -*-
"""Gitignore estreito: segredo de verdade fica fora, nome com token e codigo normal."""
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

RAIZ = Path(__file__).resolve().parent.parent


def _ignorado(caminho):
    r = subprocess.run(
        ["git", "-C", str(RAIZ), "check-ignore", "--no-index", "-q", "--", caminho],
        capture_output=True,
    )
    return r.returncode == 0


@unittest.skipUnless((RAIZ / ".git").exists(), "sem repositorio git para consultar")
class TestGitignore(unittest.TestCase):
    def test_ignorados_de_verdade(self):
        for caminho in [
            ".env",
            ".env.local",
            "jarvis.log",
            "camadas_salvas.js",
            "chrome-perfil/Sessao",
            "chrome-perfil-claude/Sessao",
            "secrets/chave.txt",
            "pasta/secrets/chave.txt",
            "credentials/chave.txt",
            "token-sensor-cpu.dpapi",
        ]:
            self.assertTrue(_ignorado(caminho), caminho)

    def test_nomes_comuns_nao_sao_ignorados(self):
        for caminho in [
            "token_contador.py",
            "calcula_token.py",
            "secret_issue.py",
            "credential_helper.py",
            "api_key_utils.py",
            ".env.example",
        ]:
            self.assertFalse(_ignorado(caminho), caminho)


if __name__ == "__main__":
    unittest.main()
