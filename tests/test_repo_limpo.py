# -*- coding: utf-8 -*-
"""Higiene do repositorio: sensor enxuto, sem duplicado, imagens dos paineis otimizadas."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

RAIZ = Path(__file__).resolve().parent.parent

DLL_SENSOR = {
    "LibreHardwareMonitorLib.dll",
    "System.Memory.dll",
    "System.Runtime.CompilerServices.Unsafe.dll",
    "System.Buffers.dll",
    "System.Numerics.Vectors.dll",
    "Microsoft.Bcl.HashCode.dll",
    "System.Threading.Tasks.Extensions.dll",
    "RAMSPDToolkit-NDD.dll",
    "HidSharp.dll",
    "DiskInfoToolkit.dll",
    "BlackSharp.Core.dll",
}


class TestToolsSensor(unittest.TestCase):
    def test_soficheiro_de_runtime_necessario(self):
        pasta = RAIZ / "tools" / "LibreHardwareMonitor"
        arquivos = {p.name for p in pasta.rglob("*") if p.is_file()}
        self.assertEqual(arquivos, DLL_SENSOR)


class TestImagensPaineis(unittest.TestCase):
    def test_convertidos_existem_e_pngs_antigos_sumiram(self):
        webps = [
            "paineis/bitcoin-painel.webp",
            "paineis/cerebro-painel.webp",
            "paineis/configuracoes.webp",
            "paineis/mic-aberto.webp",
            "assets/temperatura/moldura.webp",
            "assets/nanobanana/painel.webp",
            "assets/sistema/moldura.webp",
        ]
        for rel in webps:
            self.assertTrue((RAIZ / rel).is_file(), rel)
            self.assertFalse((RAIZ / rel.replace(".webp", ".png")).is_file(), rel)

    def test_duplicado_resultado_eliminado(self):
        self.assertFalse((RAIZ / "paineis" / "resultado-painel.png").is_file())
        self.assertFalse((RAIZ / "paineis" / "resultado-painel.webp").is_file())
        js = (RAIZ / "paineis" / "avatar-paineis.js").read_text(encoding="utf-8")
        self.assertNotIn("resultado-painel", js)
        self.assertIn("assets/sistema/moldura.webp", js)

    def test_sem_referencia_aos_pngs_antigos(self):
        antigos = [
            "bitcoin-painel.png", "cerebro-painel.png", "configuracoes.png",
            "mic-aberto.png", "temperatura/moldura.png", "sistema/moldura.png",
            "nanobanana/painel.png",
        ]
        for arq in (RAIZ / "paineis").glob("*.*"):
            if arq.suffix not in (".js", ".css", ".html"):
                continue
            texto = arq.read_text(encoding="utf-8", errors="ignore")
            for antigo in antigos:
                self.assertNotIn(antigo, texto, f"{antigo} em {arq.name}")


if __name__ == "__main__":
    unittest.main()
