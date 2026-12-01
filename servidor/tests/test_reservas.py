import os
import re
import sqlite3
import tempfile
import unittest
from contextlib import closing
from unittest import mock

import estoque
from api import CABECALHOS_CORS, criar_api
from banco import ADM_PADRAO
from log_requisicoes import LogRequisicoes

FORMATO_INSTANTE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
INICIO = 1_800_000_000.25


class Relogio:
    def __init__(self):
        self.instante = INICIO

    def __call__(self):
        return self.instante


class BaseReservas(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.caminho_banco = os.path.join(self.pasta.name, "teste.db")
        self.relogio = Relogio()
        self.patch = mock.patch.object(estoque, "agora", self.relogio)
        self.patch.start()
        self.cliente = criar_api(LogRequisicoes(), self.caminho_banco).test_client()
        self.adm = self.login(ADM_PADRAO["email"], ADM_PADRAO["senha"])
        self.id_a = self.cadastrar_usuario("Usuario A", "usuario.a@teste.com")
        self.cadastrar_usuario("Usuario B", "usuario.b@teste.com")
        self.a = self.login("usuario.a@teste.com", "senha123")
        self.b = self.login("usuario.b@teste.com", "senha123")
        self.p = self.cadastrar_produto("Produto P", 10)

    def tearDown(self):
        self.patch.stop()
        self.pasta.cleanup()

    def cadastrar_usuario(self, nome, email):
        return self.cliente.post("/api/v1/users", json={"nome": nome, "email": email, "senha": "senha123"}).get_json()["id"]

    def login(self, email, senha):
        dados = self.cliente.post("/api/v1/sessions", json={"email": email, "senha": senha}).get_json()
        return {"Authorization": f"Bearer {dados['token']}", "sessao": dados["id"]}

    def h(self, quem):
        return {"Authorization": quem["Authorization"]}

    def cadastrar_produto(self, nome, quantidade):
        corpo = {"nome": nome, "descricao": "Produto de teste", "quantidade": quantidade}
        return self.cliente.post("/api/v1/products", json=corpo, headers=self.h(self.adm)).get_json()["id"]

    def estoque(self, produto=None):
        r = self.cliente.get(f"/api/v1/products/{produto or self.p}", headers=self.h(self.adm))
        return r.get_json()["quantidade"]

    def definir_estoque(self, quantidade, produto=None):
        self.cliente.patch(f"/api/v1/products/{produto or self.p}", json={"quantidade": quantidade}, headers=self.h(self.adm))

    def reservar(self, quem, quantidade, produto=None, **extra):
        corpo = {"produtoId": produto or self.p, "quantidade": quantidade, **extra}
        return self.cliente.post("/api/v1/orders", json=corpo, headers=self.h(quem))

    def assertErro(self, resposta, status):
        self.assertEqual(resposta.status_code, status, resposta.get_data(as_text=True))
        self.assertEqual(list(resposta.get_json()), ["mensagem"])
        for nome, valor in CABECALHOS_CORS.items():
            self.assertEqual(resposta.headers.get(nome), valor)


class TestCriar(BaseReservas):
    def test_c01_c02_cria_e_desconta_o_estoque(self):
        r = self.reservar(self.a, 2)
        self.assertEqual(r.status_code, 201)
        dados = r.get_json()
        self.assertEqual(r.headers["Location"], f"/api/v1/orders/{dados['id']}")
        self.assertEqual(set(dados), {"id", "produto", "quantidade", "criadaEm", "expiraEm", "tempoRestanteSegundos"})
        self.assertEqual(dados["produto"], {"id": self.p, "nome": "Produto P", "descricao": "Produto de teste"})
        self.assertEqual(dados["quantidade"], 2)
        self.assertRegex(dados["criadaEm"], FORMATO_INSTANTE)
        self.assertEqual((dados["criadaEm"], dados["expiraEm"]), ("2027-01-15T08:00:00Z", "2027-01-15T08:03:00Z"))
        self.assertEqual(dados["tempoRestanteSegundos"], 180)
        self.assertEqual(r.headers["Access-Control-Allow-Origin"], "*")
        self.assertEqual(self.estoque(), 8)

    def test_c03_adm_tambem_reserva(self):
        self.assertEqual(self.reservar(self.adm, 1).status_code, 201)

    def test_c04_a_c06_estoque_exato_insuficiente_e_zero(self):
        self.definir_estoque(5)
        self.assertEqual(self.reservar(self.a, 5).status_code, 201)
        self.assertEqual(self.estoque(), 0)
        self.assertErro(self.reservar(self.a, 1), 409)
        self.definir_estoque(3)
        self.assertErro(self.reservar(self.a, 4), 409)
        self.assertEqual(self.estoque(), 3)

    def test_c07_produto_inexistente(self):
        self.assertErro(self.reservar(self.a, 1, produto=999), 404)
        self.assertErro(self.reservar(self.a, 1, produto=2**70), 404)

    def test_c08_c09_c10_c12_corpo_invalido(self):
        for valor in (0, -1, 1.5, "7", None, True):
            self.assertErro(self.cliente.post("/api/v1/orders", json={"produtoId": valor, "quantidade": 1}, headers=self.h(self.a)), 400)
        self.assertErro(self.cliente.post("/api/v1/orders", json={"quantidade": 1}, headers=self.h(self.a)), 400)
        for valor in (0, -1, 1.5, "2", None, 1_000_001, False):
            self.assertErro(self.reservar(self.a, valor), 400)
        self.assertErro(self.cliente.post("/api/v1/orders", json={"produtoId": self.p}, headers=self.h(self.a)), 400)
        self.assertErro(self.cliente.post("/api/v1/orders", data='{"produtoId": 1,', content_type="application/json", headers=self.h(self.a)), 400)
        self.assertErro(self.cliente.post("/api/v1/orders", json=[1], headers=self.h(self.a)), 400)
        self.assertErro(self.reservar(self.a, 0, produto=999), 400)
        self.assertEqual(self.estoque(), 10)

    def test_c11_sem_token(self):
        self.assertErro(self.cliente.post("/api/v1/orders", json={"produtoId": self.p, "quantidade": 1}), 401)
        self.assertErro(self.cliente.post("/api/v1/orders", json={}, headers={"Authorization": "Bearer inventado"}), 401)

    def test_c13_c14_campos_extras_e_reservas_independentes(self):
        r1 = self.reservar(self.a, 1, observacao="teste")
        r2 = self.reservar(self.a, 1)
        self.assertEqual((r1.status_code, r2.status_code), (201, 201))
        self.assertNotEqual(r1.get_json()["id"], r2.get_json()["id"])


class TestConsultarEListar(BaseReservas):
    def setUp(self):
        super().setUp()
        self.criada = self.reservar(self.a, 2).get_json()
        self.url = f"/api/v1/orders/{self.criada['id']}"

    def test_r01_dono_consulta_e_tempo_diminui(self):
        self.relogio.instante += 30
        r = self.cliente.get(self.url, headers=self.h(self.a))
        self.assertEqual(r.status_code, 200)
        dados = r.get_json()
        self.assertEqual({k: dados[k] for k in ("id", "produto", "quantidade", "criadaEm", "expiraEm")},
                         {k: self.criada[k] for k in ("id", "produto", "quantidade", "criadaEm", "expiraEm")})
        self.assertEqual(dados["tempoRestanteSegundos"], 150)

    def test_tempo_arredondado_para_cima(self):
        self.relogio.instante += 30.5
        self.assertEqual(self.cliente.get(self.url, headers=self.h(self.a)).get_json()["tempoRestanteSegundos"], 150)

    def test_r02_a_r06_permissoes_e_formatos(self):
        self.assertErro(self.cliente.get(self.url, headers=self.h(self.b)), 403)
        self.assertErro(self.cliente.get(self.url, headers=self.h(self.adm)), 403)
        for quem in (self.a, self.adm):
            self.assertErro(self.cliente.get("/api/v1/orders/999", headers=self.h(quem)), 403)
        self.assertErro(self.cliente.get(f"/api/v1/orders/{2**70}", headers=self.h(self.a)), 403)
        for id_ in ("abc", "1.5", "-1"):
            self.assertErro(self.cliente.get(f"/api/v1/orders/{id_}", headers=self.h(self.a)), 400)
        self.assertErro(self.cliente.get(self.url), 401)
        self.assertErro(self.cliente.get("/api/v1/orders/abc"), 401)

    def test_r07_lista_so_as_proprias_em_ordem(self):
        segunda = self.reservar(self.a, 1).get_json()
        r = self.cliente.get("/api/v1/orders", headers=self.h(self.a))
        self.assertEqual(r.status_code, 200)
        self.assertEqual([o["id"] for o in r.get_json()], [self.criada["id"], segunda["id"]])
        self.assertEqual(self.cliente.get("/api/v1/orders", headers=self.h(self.b)).get_json(), [])
        self.assertEqual(self.cliente.get("/api/v1/orders", headers=self.h(self.adm)).get_json(), [])
        self.assertErro(self.cliente.get("/api/v1/orders"), 401)

    def test_r08_reserva_mostra_dados_atuais_do_produto(self):
        self.cliente.patch(f"/api/v1/products/{self.p}", json={"nome": "Produto P renomeado"}, headers=self.h(self.adm))
        self.assertEqual(self.cliente.get(self.url, headers=self.h(self.a)).get_json()["produto"]["nome"], "Produto P renomeado")


class TestAtualizar(BaseReservas):
    def setUp(self):
        super().setUp()
        self.criada = self.reservar(self.a, 2).get_json()
        self.url = f"/api/v1/orders/{self.criada['id']}"

    def atualizar(self, metodo, corpo, quem=None):
        return getattr(self.cliente, metodo)(self.url, json=corpo, headers=self.h(quem or self.a))

    def test_u01_a_u05_e_u10(self):
        self.relogio.instante += 20
        r = self.atualizar("put", {"quantidade": 3})
        self.assertEqual((r.status_code, r.get_json()["quantidade"]), (200, 3))
        self.assertEqual((r.get_json()["criadaEm"], r.get_json()["expiraEm"]), (self.criada["criadaEm"], self.criada["expiraEm"]))
        self.assertEqual(self.estoque(), 7)
        self.assertEqual(self.atualizar("patch", {"quantidade": 2}).status_code, 200)
        self.assertEqual(self.estoque(), 8)
        self.assertEqual(self.atualizar("patch", {"quantidade": 3}).status_code, 200)
        self.assertEqual(self.estoque(), 7)
        self.assertEqual(self.atualizar("put", {"quantidade": 1}).get_json()["quantidade"], 1)
        self.assertEqual(self.estoque(), 9)
        self.assertEqual(self.atualizar("put", {"quantidade": 1}).status_code, 200)
        self.assertEqual(self.estoque(), 9)
        self.assertErro(self.atualizar("patch", {"quantidade": 11}), 409)
        self.assertEqual(self.cliente.get(self.url, headers=self.h(self.a)).get_json()["quantidade"], 1)
        self.assertEqual(self.estoque(), 9)
        self.assertEqual(self.atualizar("patch", {"quantidade": 10}).status_code, 200)
        self.assertEqual(self.estoque(), 0)
        dados = self.cliente.get(self.url, headers=self.h(self.a)).get_json()
        self.assertEqual((dados["criadaEm"], dados["expiraEm"], dados["tempoRestanteSegundos"]), (self.criada["criadaEm"], self.criada["expiraEm"], 160))

    def test_u06_corpo_invalido(self):
        for metodo in ("put", "patch"):
            for valor in (0, "2", 1.5, None, True):
                self.assertErro(self.atualizar(metodo, {"quantidade": valor}), 400)
            self.assertErro(self.atualizar(metodo, {}), 400)
        self.assertEqual(self.estoque(), 8)

    def test_u07_produto_id_ignorado(self):
        q = self.cadastrar_produto("Produto Q", 5)
        r = self.atualizar("put", {"produtoId": q, "quantidade": 2})
        self.assertEqual((r.status_code, r.get_json()["produto"]["id"]), (200, self.p))
        self.assertEqual(self.estoque(q), 5)

    def test_u08_u09_permissao_antes_do_corpo(self):
        self.assertErro(self.atualizar("put", {"quantidade": 0}, quem=self.b), 403)
        self.assertErro(self.atualizar("put", {"quantidade": 1}, quem=self.adm), 403)
        self.assertErro(self.cliente.put("/api/v1/orders/999", json={"quantidade": 1}, headers=self.h(self.a)), 403)
        self.assertErro(self.cliente.patch("/api/v1/orders/abc", json={}, headers=self.h(self.a)), 400)
        self.assertErro(self.cliente.patch(self.url, json={}), 401)


class TestCancelar(BaseReservas):
    def setUp(self):
        super().setUp()
        self.criada = self.reservar(self.a, 2).get_json()
        self.url = f"/api/v1/orders/{self.criada['id']}"

    def test_d01_a_d03(self):
        r = self.cliente.delete(self.url, headers=self.h(self.a))
        self.assertEqual((r.status_code, r.data), (204, b""))
        self.assertEqual(r.headers["Access-Control-Allow-Origin"], "*")
        self.assertEqual(self.estoque(), 10)
        self.assertErro(self.cliente.delete(self.url, headers=self.h(self.a)), 403)
        self.assertErro(self.cliente.get(self.url, headers=self.h(self.a)), 403)
        self.assertEqual(self.cliente.get("/api/v1/orders", headers=self.h(self.a)).get_json(), [])

    def test_d04_d05(self):
        self.assertErro(self.cliente.delete(self.url, headers=self.h(self.b)), 403)
        self.assertErro(self.cliente.delete(self.url, headers=self.h(self.adm)), 403)
        self.assertEqual(self.cliente.get(self.url, headers=self.h(self.a)).status_code, 200)
        self.assertErro(self.cliente.delete("/api/v1/orders/abc", headers=self.h(self.a)), 400)
        self.assertErro(self.cliente.delete(self.url), 401)
        self.assertEqual(self.estoque(), 8)


class TestExpirar(BaseReservas):
    def test_x01_a_x03(self):
        criada = self.reservar(self.a, 2).get_json()
        url = f"/api/v1/orders/{criada['id']}"
        self.relogio.instante = INICIO + 179.5
        self.assertEqual(self.cliente.get(url, headers=self.h(self.a)).get_json()["tempoRestanteSegundos"], 1)
        self.assertEqual(len(self.cliente.get("/api/v1/orders", headers=self.h(self.a)).get_json()), 1)
        self.assertEqual(self.estoque(), 8)
        self.relogio.instante = 1_800_000_180
        self.assertErro(self.cliente.get(url, headers=self.h(self.a)), 403)
        self.assertErro(self.cliente.put(url, json={"quantidade": 1}, headers=self.h(self.a)), 403)
        self.assertErro(self.cliente.delete(url, headers=self.h(self.a)), 403)
        self.assertEqual(self.cliente.get("/api/v1/orders", headers=self.h(self.a)).get_json(), [])
        self.assertEqual(self.estoque(), 10)

    def test_expiracao_aparece_na_listagem_de_produtos(self):
        self.reservar(self.a, 4)
        self.relogio.instante += 181
        lista = self.cliente.get("/api/v1/products", headers=self.h(self.a)).get_json()
        self.assertEqual(lista[0]["quantidade"], 10)


class TestEfeitosCruzados(BaseReservas):
    def consultar(self, sql, parametros=()):
        with closing(sqlite3.connect(self.caminho_banco)) as c:
            return c.execute(sql, parametros).fetchall()

    def test_e01_remover_usuario_devolve_o_estoque(self):
        self.reservar(self.a, 3)
        q = self.cadastrar_produto("Produto Q", 5)
        self.reservar(self.a, 2, produto=q)
        self.reservar(self.b, 1)
        self.assertEqual(self.cliente.delete(f"/api/v1/users/{self.id_a}", headers=self.h(self.adm)).status_code, 204)
        self.assertEqual((self.estoque(), self.estoque(q)), (9, 5))
        self.assertErro(self.cliente.get("/api/v1/orders", headers=self.h(self.a)), 401)
        self.assertEqual(len(self.consultar("SELECT id FROM orders")), 1)

    def test_e02_e06_remover_produto_cancela_reservas(self):
        q = self.cadastrar_produto("Produto Q", 5)
        r = self.reservar(self.a, 2, produto=q).get_json()
        self.assertEqual(self.cliente.delete(f"/api/v1/products/{q}", headers=self.h(self.adm)).status_code, 204)
        self.assertErro(self.cliente.get(f"/api/v1/orders/{r['id']}", headers=self.h(self.a)), 403)
        self.assertEqual(self.cliente.get("/api/v1/orders", headers=self.h(self.a)).get_json(), [])
        self.assertErro(self.reservar(self.a, 1, produto=q), 404)

    def test_e03_e05_logout_e_varias_sessoes(self):
        r = self.reservar(self.a, 1).get_json()
        self.cliente.delete(f"/api/v1/sessions/{self.a['sessao']}", headers=self.h(self.a))
        a2 = self.login("usuario.a@teste.com", "senha123")
        a3 = self.login("usuario.a@teste.com", "senha123")
        lista2 = self.cliente.get("/api/v1/orders", headers=self.h(a2)).get_json()
        self.assertEqual([o["id"] for o in lista2], [r["id"]])
        self.assertEqual([o["id"] for o in self.cliente.get("/api/v1/orders", headers=self.h(a3)).get_json()], [r["id"]])

    def test_e04_e07_adm_define_estoque_sem_mexer_nas_reservas(self):
        r = self.reservar(self.a, 2).get_json()
        self.assertEqual(self.estoque(), 8)
        self.cliente.put(f"/api/v1/products/{self.p}", json={"nome": "Produto P", "descricao": "", "quantidade": 50}, headers=self.h(self.adm))
        self.assertEqual(self.estoque(), 50)
        self.assertEqual(self.cliente.get(f"/api/v1/orders/{r['id']}", headers=self.h(self.a)).get_json()["quantidade"], 2)
        self.cliente.delete(f"/api/v1/orders/{r['id']}", headers=self.h(self.a))
        self.assertEqual(self.estoque(), 52)


class TestMetodos(BaseReservas):
    def test_m01_m03(self):
        for url in ("/api/v1/orders", "/api/v1/orders/1"):
            r = self.cliente.options(url)
            self.assertEqual((r.status_code, r.data), (204, b""))
            for nome, valor in CABECALHOS_CORS.items():
                self.assertEqual(r.headers.get(nome), valor)
        self.assertErro(self.cliente.delete("/api/v1/orders", headers=self.h(self.a)), 405)
        self.assertErro(self.cliente.post("/api/v1/orders/1", json={}, headers=self.h(self.a)), 405)

    def test_g02_produtos_sem_campos_de_reserva(self):
        self.reservar(self.a, 1)
        [produto] = self.cliente.get("/api/v1/products", headers=self.h(self.a)).get_json()
        self.assertEqual(set(produto), {"id", "nome", "descricao", "quantidade"})


if __name__ == "__main__":
    unittest.main()
