import time

from flask import Blueprint, jsonify, request

from autenticacao import sessao_autenticada
from banco import obter_conexao
from estoque import DURACAO_RESERVA, operacao_de_estoque, tempo_restante
from rotas_usuarios import ErroRequisicao
from validacao import ler_objeto_json, validar_atualizacao_reserva, validar_id_reserva, validar_reserva

rotas_reservas = Blueprint("reservas", __name__)

MAIOR_ID_DO_BANCO = 2**63 - 1

CONSULTA_RESERVA = """
SELECT o.id, o.usuario_id, o.quantidade, o.criada_em, o.expira_em,
       p.id AS produto_id, p.nome AS produto_nome, p.descricao AS produto_descricao
FROM orders o JOIN products p ON p.id = o.produto_id
"""


def formatar_instante(segundos):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(segundos))


def dados_reserva(reserva, instante):
    return {
        "id": reserva["id"],
        "produto": {"id": reserva["produto_id"], "nome": reserva["produto_nome"], "descricao": reserva["produto_descricao"]},
        "quantidade": reserva["quantidade"],
        "criadaEm": formatar_instante(reserva["criada_em"]),
        "expiraEm": formatar_instante(reserva["expira_em"]),
        "tempoRestanteSegundos": tempo_restante(reserva["expira_em"], instante),
    }


def buscar_reserva(id_reserva):
    if id_reserva > MAIOR_ID_DO_BANCO:
        return None
    return obter_conexao().execute(f"{CONSULTA_RESERVA} WHERE o.id = ?", (id_reserva,)).fetchone()


def buscar_reserva_do_dono(id_texto):
    usuario_id = sessao_autenticada()["usuario_id"]
    id_reserva = validar_id_reserva(id_texto)
    reserva = buscar_reserva(id_reserva)
    if reserva is None or reserva["usuario_id"] != usuario_id:
        raise ErroRequisicao(403, "Esta reserva não pertence a você ou não está mais ativa.")
    return reserva


def estoque_do_produto(produto_id):
    if produto_id > MAIOR_ID_DO_BANCO:
        return None
    linha = obter_conexao().execute("SELECT quantidade FROM products WHERE id = ?", (produto_id,)).fetchone()
    return None if linha is None else linha["quantidade"]


def alterar_estoque(produto_id, diferenca):
    obter_conexao().execute("UPDATE products SET quantidade = quantidade + ? WHERE id = ?", (diferenca, produto_id))


@rotas_reservas.get("/orders")
def listar_reservas():
    with operacao_de_estoque() as instante:
        usuario_id = sessao_autenticada()["usuario_id"]
        reservas = obter_conexao().execute(f"{CONSULTA_RESERVA} WHERE o.usuario_id = ? ORDER BY o.id", (usuario_id,)).fetchall()
        return jsonify([dados_reserva(reserva, instante) for reserva in reservas])


@rotas_reservas.post("/orders")
def criar_reserva():
    with operacao_de_estoque() as instante:
        usuario_id = sessao_autenticada()["usuario_id"]
        pedido = validar_reserva(ler_objeto_json(request))
        estoque = estoque_do_produto(pedido["produtoId"])
        if estoque is None:
            raise ErroRequisicao(404, "Produto não encontrado.")
        if pedido["quantidade"] > estoque:
            raise ErroRequisicao(409, f"Estoque insuficiente: há {estoque} unidade(s) disponível(is).")
        alterar_estoque(pedido["produtoId"], -pedido["quantidade"])
        criada_em = int(instante)
        cursor = obter_conexao().execute(
            "INSERT INTO orders (usuario_id, produto_id, quantidade, criada_em, expira_em) VALUES (?, ?, ?, ?, ?)",
            (usuario_id, pedido["produtoId"], pedido["quantidade"], criada_em, criada_em + DURACAO_RESERVA),
        )
        resposta = jsonify(dados_reserva(buscar_reserva(cursor.lastrowid), instante))
    resposta.headers["Location"] = f"/api/v1/orders/{cursor.lastrowid}"
    return resposta, 201


@rotas_reservas.get("/orders/<id_reserva>")
def ler_reserva(id_reserva):
    with operacao_de_estoque() as instante:
        return jsonify(dados_reserva(buscar_reserva_do_dono(id_reserva), instante))


def atualizar_quantidade(id_reserva):
    with operacao_de_estoque() as instante:
        reserva = buscar_reserva_do_dono(id_reserva)
        nova_quantidade = validar_atualizacao_reserva(ler_objeto_json(request))
        diferenca = nova_quantidade - reserva["quantidade"]
        estoque = estoque_do_produto(reserva["produto_id"])
        if diferenca > estoque:
            raise ErroRequisicao(409, f"Estoque insuficiente: há {estoque} unidade(s) disponível(is) para o aumento.")
        alterar_estoque(reserva["produto_id"], -diferenca)
        obter_conexao().execute("UPDATE orders SET quantidade = ? WHERE id = ?", (nova_quantidade, reserva["id"]))
        return jsonify(dados_reserva(buscar_reserva(reserva["id"]), instante))


@rotas_reservas.put("/orders/<id_reserva>")
def substituir_reserva(id_reserva):
    return atualizar_quantidade(id_reserva)


@rotas_reservas.patch("/orders/<id_reserva>")
def alterar_reserva(id_reserva):
    return atualizar_quantidade(id_reserva)


@rotas_reservas.delete("/orders/<id_reserva>")
def cancelar_reserva(id_reserva):
    with operacao_de_estoque():
        reserva = buscar_reserva_do_dono(id_reserva)
        alterar_estoque(reserva["produto_id"], reserva["quantidade"])
        obter_conexao().execute("DELETE FROM orders WHERE id = ?", (reserva["id"],))
    return "", 204
