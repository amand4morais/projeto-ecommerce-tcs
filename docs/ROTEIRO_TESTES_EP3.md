# Roteiro de testes — EP-3 (reservas)

Roteiro único para testar tudo o que foi feito na EP-3, de uma vez. Siga na ordem.
Todos os comandos rodam na **raiz do projeto**, com a `.venv` ativa.

## 0. Preparação
1. Copie os arquivos das entregas 8.1 a 8.4 para o projeto.
2. **Não é preciso apagar o `servidor/ecommerce.db`**: a tabela de reservas é criada sozinha.
   Para começar do zero, apague-o com o servidor parado.
3. Se o cliente ou o servidor estiverem abertos, **pare e inicie de novo** e use **Ctrl+F5** no navegador.

## 1. Testes automatizados (≈ 1 minuto)
```powershell
python -m unittest discover -s servidor
python -m unittest discover -s cliente
```
Esperado: **148 OK** no servidor e **17 OK** no cliente.
Os testes de concorrência (`test_concorrencia.py`) sobem um servidor de verdade e disparam
20 e 30 pedidos simultâneos; o traceback "detalhe interno que não pode vazar" é esperado.

Para ver só a concorrência, com os nomes dos casos:
```powershell
python -m unittest discover -s servidor -p "test_concorrencia.py" -v
```

## 2. Subir tudo
- **Terminal 1:** `python servidor/main.py` → http://127.0.0.1:5000 → porta `8080` → **Iniciar API**.
- **Terminal 2:** `python cliente/main.py` → http://127.0.0.1:5001 → IP `127.0.0.1`, porta `8080` → **Conectar**.
- Abra também o painel do servidor na aba **Reservas** (http://127.0.0.1:5000/reservas).

## 3. Preparar dados
1. Entre com o ADM (`adm@teste.com` / `admin123`) → **Produtos** → **Novo produto**:
   - "Camarote Sexta", quantidade `10`;
   - "Pista Premium", quantidade `1` (para o teste do último item).
2. **Sair**. Crie uma conta comum (ex.: `maria@exemplo.com` / `Senha123`) e entre com ela.

## 4. Cliente — itens a a e (com a conta comum)
| # | Onde | Ação | Esperado |
|---|---|---|---|
| 1 | Produtos | **Consultar** "Camarote Sexta" | estoque 10 e o quadro **Reservar por 3 minutos** |
| 2 | Produtos | quantidade `20` → **Reservar** | mensagem de estoque insuficiente (409); estoque continua 10 |
| 3 | Produtos | quantidade `0` → **Reservar** | mensagem de quantidade inválida (400) |
| 4 | Produtos | quantidade `2` → **Reservar** (**item b**) | vai para **Minhas reservas** com "Reserva Nº X criada"; painel à direita com produto, quantidade, criada/expira e o **tempo restante contando** a partir de 3:00 |
| 5 | Painel do servidor → Reservas | — | a reserva aparece com o tempo diminuindo; "Camarote Sexta" com disponível 8 e reservado 2 |
| 6 | Minhas reservas | **Consultar** na reserva (**item c**) | "Reserva Nº X consultada no servidor"; detalhes do produto e quantidade |
| 7 | Minhas reservas | **Salvar** sem mudar | "Nenhuma alteração para enviar." |
| 8 | Minhas reservas | nova quantidade `3` → **Salvar** (**item d**) | quantidade 3 e "o prazo continua o mesmo" (o tempo **não** volta a 3:00) |
| 9 | Minhas reservas | nova quantidade `50` → **Salvar** | estoque insuficiente (409); continua 3 |
| 10 | Minhas reservas | **Cancelar reserva** → **Manter** | nada muda |
| 11 | Minhas reservas | **Cancelar reserva** → confirmar (**item e**) | "Reserva cancelada. Estoque de Camarote Sexta atualizado: 10 unidade(s)." |
| 12 | Painel → Reservas | — | a reserva sumiu; disponível volta a 10 |
| 13 | Comunicação (gaveta) | — | POST /orders 201, GET /orders/{id} 200, PATCH 200, 409, DELETE 204, GET /products/{id} 200 |

## 5. Expiração (≈ 3 minutos)
1. Reserve 1 unidade de "Camarote Sexta" e deixe a página **Minhas reservas** aberta.
2. Ao chegar a 0:00, a reserva some do cliente com a mensagem de que expirou.
3. No painel → Reservas, a reserva some e o disponível volta ao valor anterior.
4. Em **Produtos**, **Consultar** mostra o estoque de volta.

## 6. Último item e concorrência (item k)
1. Abra uma **janela anônima** com o cliente, conecte e entre com **outra** conta comum.
2. Nas duas janelas, consulte "Pista Premium" (estoque 1).
3. Reserve 1 unidade na primeira janela → 201. Na segunda → **409 (estoque insuficiente)**.
4. O teste de muitos clientes ao mesmo tempo é o `test_concorrencia.py` (seção 1):
   com 1 unidade e 20 pedidos simultâneos, **exatamente 1** consegue; com 10 unidades e 30 pedidos, exatamente 10.

## 7. Regras de dono e efeitos cruzados
| Ação | Esperado |
|---|---|
| Com o **ADM**, abrir **Minhas reservas** | lista vazia: o ADM não vê as reservas da Maria |
| Maria reserva 2 unidades; ADM vai em **Usuários** e exclui a Maria | no painel → Reservas, a reserva some e o estoque volta na hora |
| Uma conta reserva um produto; ADM **exclui o produto** | a reserva some da lista do dono (ao atualizar) |
| Maria reserva, clica em **Sair** e entra de novo | a reserva continua lá (logout não cancela) |
| ADM edita a quantidade de um produto que tem reserva ativa | o estoque vira o valor digitado e a reserva continua ativa |

## 8. Servidor — item f e regressão
- **Visão geral:** os logados aparecem e somem ao clicar em **Sair** (item f).
- **Comunicação:** as requisições de `/orders` aparecem com o corpo recebido e o respondido.
- Refaça rapidamente o fluxo da EP-2 (Usuários: ver, editar, excluir; Produtos: cadastrar, editar, excluir) para confirmar que nada quebrou.

Se tudo passar, faça os commits na ordem das entregas (mensagens no chat).
