import math
import threading
import time
from contextlib import contextmanager

from banco import obter_conexao

DURACAO_RESERVA = 180

# Uma única trava para todo o processo: conferir e descontar o estoque precisa ser indivisível.
TRAVA_ESTOQUE = threading.Lock()


def agora():
    return time.time()


def expirar_reservas(conexao, instante):
    vencidas = conexao.execute(
        "SELECT produto_id, SUM(quantidade) AS total FROM orders WHERE expira_em <= ? GROUP BY produto_id",
        (instante,),
    ).fetchall()
    for linha in vencidas:
        conexao.execute("UPDATE products SET quantidade = quantidade + ? WHERE id = ?", (linha["total"], linha["produto_id"]))
    conexao.execute("DELETE FROM orders WHERE expira_em <= ?", (instante,))


def devolver_reservas_do_usuario(conexao, usuario_id):
    conexao.execute(
        "UPDATE products SET quantidade = quantidade + "
        "(SELECT SUM(o.quantidade) FROM orders o WHERE o.produto_id = products.id AND o.usuario_id = ?) "
        "WHERE id IN (SELECT produto_id FROM orders WHERE usuario_id = ?)",
        (usuario_id, usuario_id),
    )
    conexao.execute("DELETE FROM orders WHERE usuario_id = ?", (usuario_id,))


def tempo_restante(expira_em, instante):
    return max(1, min(DURACAO_RESERVA, math.ceil(expira_em - instante)))


@contextmanager
def operacao_de_estoque():
    conexao = obter_conexao()
    with TRAVA_ESTOQUE:
        instante = agora()
        try:
            expirar_reservas(conexao, instante)
            yield instante
            conexao.commit()
        except BaseException:
            conexao.rollback()
            raise
