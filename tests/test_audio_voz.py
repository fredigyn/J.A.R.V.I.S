# -*- coding: utf-8 -*-
"""Testes de audio/voz sem abrir microfone nem alto-falante."""
import queue
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import captura_audio
import gemini_live
from gemini_live import pcm16_rms
from voz_clonada import VozClonada


class TestReexportacaoAudio(unittest.TestCase):
    def test_gemini_reexporta_captura_audio(self):
        self.assertIs(gemini_live.MicCapture, captura_audio.MicCapture)
        self.assertIs(gemini_live.Speaker, captura_audio.Speaker)
        self.assertIs(gemini_live.pcm16_rms, captura_audio.pcm16_rms)


class TestPcmRms(unittest.TestCase):
    def test_vazio_e_silencio(self):
        self.assertEqual(pcm16_rms(b""), 0.0)
        self.assertEqual(pcm16_rms(struct.pack("<100h", *([0] * 100))), 0.0)

    def test_amplitude_conhecida(self):
        dados = struct.pack("<100h", *([16384] * 100))
        self.assertAlmostEqual(pcm16_rms(dados), 0.5, places=3)


def _voz_sem_threads():
    v = VozClonada.__new__(VozClonada)
    v._pendente = ""
    v._geracao = 0
    v._fila = queue.Queue()
    return v


class TestVozClonadaFila(unittest.TestCase):
    def test_separa_por_frase(self):
        v = _voz_sem_threads()
        v.alimentar("Um teste. Segundo trecho! ")
        self.assertEqual(v._fila.get_nowait()[1], "Um teste.")
        self.assertEqual(v._fila.get_nowait()[1], "Segundo trecho!")

    def test_fim_do_turno_e_limpeza(self):
        v = _voz_sem_threads()
        v.alimentar("com https://localhost/x **negrito** fim")
        v.fim_do_turno()
        texto = " ".join(v._fila.get_nowait()[1].split())
        self.assertEqual(texto, "com negrito fim")

    def test_chefe_vira_xefe_so_na_fala(self):
        v = _voz_sem_threads()
        v.alimentar("Chefe, o senhor pediu e o chefe confirmou.")
        v.fim_do_turno()
        self.assertEqual(v._fila.get_nowait()[1], "Xefe, o senhor pediu e o xefe confirmou.")

    def test_parar_descarta_fila(self):
        v = _voz_sem_threads()
        v.alimentar("Um. Dois. ")
        v.parar()
        self.assertTrue(v._fila.empty())


if __name__ == "__main__":
    unittest.main()
