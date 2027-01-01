# -*- coding: utf-8 -*-
"""Som de apresentacao ao ligar: padrao, interruptor persistido e duracao do WAV."""
import sys
import tempfile
import types
import unittest
import wave
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import ajustes
import config
import extras
import main

RAIZ = Path(__file__).resolve().parent.parent


class TestConfigApresentacao(unittest.TestCase):
    def test_padrao_e_caminho(self):
        self.assertTrue(config.APRESENTACAO_SOM_PADRAO)
        self.assertEqual(config.APRESENTACAO_SOM_ARQUIVO.name, "som-apresentacao.wav")
        self.assertEqual(config.APRESENTACAO_SOM_ARQUIVO.parent.name, "Jarvis-leve")
        self.assertIs(ajustes.PADRAO["som_apresentacao"], True)


class TestInterruptor(unittest.TestCase):
    def _api(self):
        api = extras.Api.__new__(extras.Api)
        api._rt = types.SimpleNamespace(som_apresentacao=True)
        return api

    def test_alternar_persiste_e_aplica_no_runtime(self):
        api = self._api()
        salvo = {}
        with mock.patch.object(ajustes, "ler", return_value={"som_apresentacao": True}), \
             mock.patch.object(ajustes, "gravar", lambda d: salvo.update(d)):
            self.assertFalse(api.som_apresentacao(True))
        self.assertFalse(salvo["som_apresentacao"])
        self.assertFalse(api._rt.som_apresentacao)

    def test_string_false_interpretada(self):
        api = self._api()
        with mock.patch.object(ajustes, "ler", return_value={"som_apresentacao": "false"}):
            self.assertFalse(api.som_apresentacao())


class TestDuracaoWav(unittest.TestCase):
    def test_duracao_de_wav_temporario(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "x.wav"
            with wave.open(str(p), "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(24000)
                wav.writeframes(b"\x00\x00" * 24000)
            self.assertAlmostEqual(main._duracao_wav(p), 1.0)
        self.assertEqual(main._duracao_wav(RAIZ / "nao-existe.wav"), 0.0)


class TestVolumeApresentacao(unittest.TestCase):
    def _chunk(self, valor=10000, n=100):
        import struct
        return struct.pack(f"<{n}h", *([valor] * n))

    def _amplitude(self, tocados, sr=1000):
        import struct
        dados = main._aplicar_volume_apresentacao(self._chunk(), tocados, sr)
        return struct.unpack("<h", dados[:2])[0]

    def test_cheio_ate_6s_depois_25_e_10(self):
        self.assertEqual(self._amplitude(0), 10000)       # inicio: 100%
        self.assertEqual(self._amplitude(4000), 10000)    # 4s: ainda cheio
        self.assertEqual(self._amplitude(6000), 2500)     # 6s: 25%
        self.assertEqual(self._amplitude(10000), 2500)    # 10s: segue 25%
        self.assertEqual(self._amplitude(15000), 1000)    # 15s: 10%
        self.assertEqual(self._amplitude(20000), 1000)    # depois: segue 10%


class TestMenuApresentacao(unittest.TestCase):
    def test_botao_e_handler(self):
        html = (RAIZ / "paineis" / "paineis.html").read_text(encoding="utf-8")
        self.assertIn('data-x="apresentacao"', html)
        js = (RAIZ / "paineis" / "ajustes.js").read_text(encoding="utf-8")
        self.assertIn("b.dataset.x === 'apresentacao'", js)
        self.assertIn("pywebview.api.som_apresentacao(true)", js)


if __name__ == "__main__":
    unittest.main()
