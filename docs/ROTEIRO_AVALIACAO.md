# Roteiro da avaliação — EP-3

Projeto: Serviço de Reserva de Estoque e Pedidos para E-commerce · Protocolo da turma **1.6.0**

## 1. Antes do dia
- [ ] Último commit no GitHub e **código-fonte entregue ao professor** (OBS 2).
- [ ] Protocolo da turma entregue (OBS 1) e ainda na versão **1.6.0** no repositório. Se mudou, revisar antes.
- [ ] Roteiro de testes (`docs/ROTEIRO_TESTES_EP3.md`) executado sem falhas.
- [ ] Teste com pelo menos um colega nos dois sentidos.

## 2. Preparação no laboratório
```powershell
python -m venv .venv
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
1. Apague um `servidor\ecommerce.db` antigo, se existir (começa limpo, com o ADM padrão).
2. **Terminal 1:** `python servidor/main.py` → http://127.0.0.1:5000 → porta (ex.: `8080`) → **Iniciar API**. Permitir no Firewall.
3. Passar aos colegas o IP e a porta do quadro **Informe aos clientes**.
4. **Terminal 2:** `python cliente/main.py` → http://127.0.0.1:5001 → IP e porta do servidor avaliado → **Conectar**.
5. Em servidor de colega, **criar uma conta comum** nele. Com o ADM dele (`adm@teste.com` / `admin123`), cadastrar um produto se não houver nenhum.

**Não alterar nem excluir o ADM padrão.** Usar sempre **Sair** antes de fechar uma aba.

## 3. Onde mostrar
| O quê | Onde |
|---|---|
| Enviado e recebido pelo cliente | botão **Comunicação** (canto inferior direito) |
| Recebido e respondido pelo servidor | painel → **Comunicação** |
| Usuários logados (item f) | painel → **Visão geral** |
| Reservas ativas, tempo restante e estoque (itens g–k) | painel → **Reservas** |

## 4. Cliente (a–e) — com uma conta **comum**
| Item | Onde | O que fazer | Esperado |
|---|---|---|---|
| a) interface gráfica | todas | navegar por Acesso, Produtos, Minhas reservas | telas carregam sozinhas, sem terminal |
| b) criar reserva | Produtos → Consultar → **Reservar** | quantidade e **Reservar** | Minhas reservas com os dados e o **tempo restante** contando (POST /orders → 201) |
| c) consultar pedido | Minhas reservas → **Consultar** | — | produto, descrição e quantidade (GET /orders/{id} → 200) |
| d) atualizar reserva | Minhas reservas → **Alterar quantidade** | nova quantidade → Salvar | quantidade nova; prazo não renova (PATCH → 200) |
| e) cancelar reserva | Minhas reservas → **Cancelar reserva** | confirmar | "Estoque de … atualizado: N" (DELETE → 204, seguido de GET /products/{id}) |

## 5. Servidor (f–l) — o colega usa o cliente dele com o nosso IP e porta
| Item | Requisição | Nossa resposta / onde ver |
|---|---|---|
| f) logados | — | Visão geral: entra e sai em até 2 s |
| g) criar reserva | POST /orders | 201 + `Location`; aparece em **Reservas** e o disponível cai |
| h) consultar | GET /orders/{id} | 200 com `produto`, `quantidade` e tempo restante |
| i) atualizar | PUT ou PATCH /orders/{id} | 200; 409 se faltar estoque |
| j) cancelar | DELETE /orders/{id} | 204; em **Reservas** o disponível volta na hora |
| k) corrida | vários POST /orders pelo último item | exatamente um 201 e os demais 409; disponível nunca negativo |
| l) RESTful | todas | recursos (`/orders`, `/products`…), verbos HTTP e códigos corretos; JSON; CORS |

Respostas de erro esperadas: 401 sem token; 403 para reserva de outro usuário, inexistente ou expirada
(inclusive para o ADM); 404 para `produtoId` inexistente; 400 para quantidade 0, negativa, decimal ou texto;
409 para estoque insuficiente.

**Demonstração do item k:** se o professor pedir, rode
`python -m unittest discover -s servidor -p "test_concorrencia.py" -v` (20 e 30 clientes simultâneos).

## 6. Se algo der diferente
**Não alterar o código.** Abrir a gaveta **Comunicação** (ou a página Comunicação do servidor), comparar com o protocolo 1.6.0 e mostrar ao professor de que lado está a divergência.
"Não foi possível conectar" → conferir IP, porta, API iniciada e Firewall do colega.

## 7. Checklist do momento
- [ ] Servidor iniciado; IP/porta informados.
- [ ] Cliente conectado ao servidor avaliado, com uma conta comum.
- [ ] Painel aberto em **Reservas** e em **Visão geral**.
- [ ] ADM padrão intacto. Nenhuma alteração de código.
