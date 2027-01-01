# -*- coding: utf-8 -*-
"""Testes dos paineis/sensor: cache local e HTTP do sensor com a rede simulada."""
import io
import json
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import cpu_sensor_helper
import extras
import segredos


class TestGuardarCache(unittest.TestCase):
    CHAVE = "teste-guardar"

    def setUp(self):
        extras._cache.pop(self.CHAVE, None)

    def tearDown(self):
        extras._cache.pop(self.CHAVE, None)

    def test_reusa_dentro_da_janela(self):
        chamadas = []
        v1 = extras._guardar(self.CHAVE, 60, lambda: chamadas.append(1) or "valor")
        v2 = extras._guardar(self.CHAVE, 60, lambda: chamadas.append(1) or "outro")
        self.assertEqual((v1, v2, len(chamadas)), ("valor", "valor", 1))

    def test_falha_devolve_none_sem_quebrar(self):
        def boom():
            raise RuntimeError("falhou")

        self.assertIsNone(extras._guardar(self.CHAVE, 60, boom))


class _RespostaFake:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return b'{"tempCpu": 57}'


class TestTemperaturaCpu(unittest.TestCase):
    def test_consulta_sensor_com_token_do_segredos(self):
        capturado = {}

        def fake_urlopen(req, timeout=None):
            capturado["req"] = req
            return _RespostaFake()

        with mock.patch.object(extras.urllib.request, "urlopen", fake_urlopen):
            self.assertEqual(extras._temperatura_cpu(), 57.0)
        req = capturado["req"]
        self.assertEqual(req.full_url, "http://127.0.0.1:8125/temp")
        cabeca = next((v for k, v in req.headers.items() if k.lower() == "x-jarvis-token"), None)
        self.assertTrue(cabeca == segredos.token_sensor_cpu(), "token enviado difere do token do segredos")

    def test_sem_sensor_devolve_none(self):
        def fake_urlopen(req, timeout=None):
            raise urllib.error.URLError("sem sensor")

        with mock.patch.object(extras.urllib.request, "urlopen", fake_urlopen):
            self.assertIsNone(extras._temperatura_cpu())


class TestSensorHelper(unittest.TestCase):
    def _chamar(self, token):
        h = cpu_sensor_helper.Handler.__new__(cpu_sensor_helper.Handler)
        h.path = "/temp"
        h.headers = {"X-Jarvis-Token": token}
        h.wfile = io.BytesIO()
        codigos = []
        h.send_response = lambda code: codigos.append(code)
        h.send_header = lambda *a: None
        h.end_headers = lambda: None
        h.send_error = lambda code: codigos.append(code)
        antes = cpu_sensor_helper.STATE["tempCpu"]
        cpu_sensor_helper.STATE["tempCpu"] = 42.0
        try:
            h.do_GET()
        finally:
            cpu_sensor_helper.STATE["tempCpu"] = antes
        return codigos, h.wfile.getvalue()

    def test_token_do_helper_e_o_do_segredos(self):
        self.assertEqual(cpu_sensor_helper.TOKEN, segredos.token_sensor_cpu())

    def test_token_certo_responde_token_errado_404(self):
        codigos, corpo = self._chamar(cpu_sensor_helper.TOKEN)
        self.assertEqual(codigos, [200])
        self.assertEqual(json.loads(corpo)["tempCpu"], 42.0)
        codigos2, _ = self._chamar("token-errado")
        self.assertEqual(codigos2, [404])


if __name__ == "__main__":
    unittest.main()
