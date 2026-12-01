import os
import random
import socket
import tempfile
import threading
import unittest

import requests
from werkzeug.serving import make_server

from api import criar_api
from banco import ADM_PADRAO
from log_requisicoes import LogRequisicoes


def porta_livre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class TestConcorrencia(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pasta = tempfile.TemporaryDirectory()
        app = criar_api(LogRequisicoes(), os.path.join(cls.pasta.name, "teste.db"))
        cls.servidor = make_server("127.0.0.1", porta_livre(), app, threaded=True)
        cls.base = f"http://127.0.0.1:{cls.servidor.server_port}/api/v1"
        cls.thread = threading.Thread(target=cls.servidor.serve_forever, daemon=True)
        cls.thread.start()
        cls.adm = cls.entrar(ADM_PADRAO["email"], ADM_PADRAO["senha"])
        requests.post(f"{cls.base}/users", json={"nome": "Usuario A", "email": "usuario.a@teste.com", "senha": "senha123"}, timeout=5)
        cls.a = cls.entrar("usuario.a@teste.com", "senha123")
        corpo = {"nome": "Produto P", "descricao": "", "quantidade": 1}
        cls.p = requests.post(f"{cls.base}/products", json=corpo, headers=cls.adm, timeout=5).json()["id"]

    @classmethod
    def tearDownClass(cls):
        cls.servidor.shutdown()
        cls.servidor.server_close()
        cls.pasta.cleanup()

    @classmethod
    def entrar(cls, email, senha):
        token = requests.post(f"{cls.base}/sessions", json={"email": email, "senha": senha}, timeout=5).json()["token"]
        return {"Authorization": f"Bearer {token}"}

    def setUp(self):
        for reserva in requests.get(f"{self.base}/orders", headers=self.a, timeout=5).json():
            requests.delete(f"{self.base}/orders/{reserva['id']}", headers=self.a, timeout=5)

    def definir_estoque(self, quantidade):
        requests.patch(f"{self.base}/products/{self.p}", json={"quantidade": quantidade}, headers=self.adm, timeout=5)

    def estoque(self):
        return requests.get(f"{self.base}/products/{self.p}", headers=self.adm, timeout=5).json()["quantidade"]

    def em_paralelo(self, tarefas):
        largada = threading.Barrier(len(tarefas))
        resultados = [None] * len(tarefas)

        def executar(indice, tarefa):
            with requests.Session() as sessao:
                largada.wait()
                resultados[indice] = tarefa(sessao)

        threads = [threading.Thread(target=executar, args=(i, t)) for i, t in enumerate(tarefas)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
        return resultados

    def reservar(self, quantidade):
        return lambda sessao: sessao.post(f"{self.base}/orders", json={"produtoId": self.p, "quantidade": quantidade}, headers=self.a, timeout=15).status_code

    def test_k01_ultimo_item_com_20_clientes(self):
        for _ in range(5):
            self.setUp()
            self.definir_estoque(1)
            codigos = self.em_paralelo([self.reservar(1)] * 20)
            self.assertEqual(sorted(codigos), [201] + [409] * 19)
            self.assertEqual(self.estoque(), 0)

    def test_k02_dez_itens_com_30_clientes(self):
        for _ in range(3):
            self.setUp()
            self.definir_estoque(10)
            codigos = self.em_paralelo([self.reservar(1)] * 30)
            self.assertEqual((codigos.count(201), codigos.count(409)), (10, 20))
            self.assertEqual(self.estoque(), 0)

    def test_k03_cancelamento_simultaneo_devolve_uma_vez(self):
        self.definir_estoque(10)
        reserva = requests.post(f"{self.base}/orders", json={"produtoId": self.p, "quantidade": 2}, headers=self.a, timeout=5).json()
        cancelar = lambda sessao: sessao.delete(f"{self.base}/orders/{reserva['id']}", headers=self.a, timeout=15).status_code
        codigos = self.em_paralelo([cancelar] * 5)
        self.assertEqual(sorted(codigos), [204] + [403] * 4)
        self.assertEqual(self.estoque(), 10)

    def test_k04_operacoes_misturadas_mantem_o_total(self):
        self.definir_estoque(10)
        leituras = []

        def misturado(sessao):
            for _ in range(6):
                r = sessao.post(f"{self.base}/orders", json={"produtoId": self.p, "quantidade": random.randint(1, 3)}, headers=self.a, timeout=15)
                leituras.append(sessao.get(f"{self.base}/products/{self.p}", headers=self.a, timeout=15).json()["quantidade"])
                if r.status_code == 201 and random.random() < 0.5:
                    sessao.delete(f"{self.base}/orders/{r.json()['id']}", headers=self.a, timeout=15)
            return True

        self.em_paralelo([misturado] * 12)
        ativas = requests.get(f"{self.base}/orders", headers=self.a, timeout=5).json()
        self.assertEqual(self.estoque() + sum(o["quantidade"] for o in ativas), 10)
        self.assertTrue(leituras)
        self.assertTrue(all(valor >= 0 for valor in leituras))


if __name__ == "__main__":
    unittest.main()
