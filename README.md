# Ricart–Agrawala com Pyro5 (Exclusão Mútua Distribuída)

Este projeto implementa exclusão mútua distribuída usando o algoritmo Ricart–Agrawala com tolerância a falhas, construído sobre RPC com Pyro5. Cada processo (peer) abre uma janela GUI (Tkinter) e registra um objeto remoto no Name Server; os peers trocam mensagens de requisição/ok, enviam heartbeats e detectam falhas/timeout para garantir progresso mesmo quando há queda de processos.

## Visão Geral

- Cada instância `client.py` representa um peer com um `CLIENTE_ID` único.
- O objeto remoto é registrado no Name Server com o nome `cliente.exclusao_mutua.<ID>`.
- O algoritmo Ricart–Agrawala decide entrada em Seção Crítica (SC) por timestamp com desempate por `CLIENTE_ID`.
- Heartbeats periódicos atualizam o conjunto de peers ativos; peers sem heartbeat ou sem resposta a pedidos são removidos e tratados como “OK” implícito.
- Interface gráfica (GUI) permite: pedir entrada na SC, liberar SC e sair.

## Arquivos do sistema

- Interface gráfica `gui.py`.
- Utilitários Pyro/heartbeat/falhas/timeout concentrados em `pyroUtil.py` com métodos estáticos.
- `client.py` integra threads de Pyro e tolerância a falhas enquanto a GUI está aberta.

## Como o Pyro5 é usado

- `Pyro5.api.Daemon()` cria o servidor RPC local do peer.
- `Pyro5.api.locate_ns()` obtém o Name Server para registrar e descobrir peers.
- `ns.register(NOME_OBJETO_PYRO, uri)` registra o objeto remoto do peer.
- Métodos remotos são expostos com `@Pyro5.api.expose` em `ClienteHandle`:
  - `receber_pedido(requisitante_id, timestamp_req)`
  - `receber_ok(remetente_id)`
  - `receber_heartbeat(remetente_id)`
- Chamadas a outros peers são feitas via `Pyro5.api.Proxy(ns.lookup("cliente.exclusao_mutua.<peer_id>"))`.

## Fluxo do Algoritmo

- Pedido de entrada (opção 1):
  - Status muda para `WANTED`, guarda `timestamp_pedido` e envia `receber_pedido` a todos os `peers_ativos`.
  - O peer remoto responde `OK` se livre, ou `WAIT` se está em `HELD` ou tem prioridade (`WANTED` com timestamp menor ou desempate por ID).
  - Ao receber `OK`, o cliente acumula em `respostas_recebidas`. Quando `respostas_recebidas ⊇ peers_ativos`, entra na SC (`HELD`).
- Entrada na SC:
  - `executar_entrada_sc()` inicia um timer de auto-liberação de `TEMPO_MAXIMO_SC` segundos.
- Liberação (opção 2 ou auto):
  - Status volta para `RELEASED` e envia `receber_ok` para todos na `fila_pedidos`.
- Tolerância a falhas:
  - `enviar_heartbeats`: envia heartbeats a conhecidos; peers que respondem são marcados ativos.
  - `verificar_falhas`: remove peers sem heartbeat por `HEARTBEAT_TIMEOUT` e, se em `WANTED`, considera “OK” implícito.
  - `verificar_timeouts_de_pedido`: pedidos sem resposta por `REQUEST_TIMEOUT` viram “OK” implícito e removem peers lentos do conjunto ativo.

## Requisitos

- Python 3.8+
- Pyro5: `pip install Pyro5`

## Como Executar

1) Iniciar o Name Server (opção recomendada):

```
pyro5-ns
```

2) Iniciar peers (cada terminal abre sua própria janela GUI):

```
python client.py peerA
python client.py peerB
python client.py peerC
python client.py peerD
```

- Se o Name Server não estiver rodando, o próprio script tenta iniciar um Name Server local automaticamente.

### Usando as tasks (VS Code)

O arquivo `tasks.json` possui tarefas para subir o Name Server e quatro peers:

- `Run ns`: inicia `pyro5-ns`.
- `Run peerA`, `Run peerB`, `Run peerC`, `Run peerD`: iniciam `python client.py <ID>`.
- `Run All Microservices`: executa todos acima.

## Interface (GUI)

- Botões: “Pedir SC”, “Liberar SC” e “Sair”.
- A janela exibe o status atual do peer e a lista de peers ativos; essas informações são atualizadas periodicamente.
- Enquanto em `HELD`, um timer libera automaticamente após `TEMPO_MAXIMO_SC` segundos.

## Parâmetros (client.py)

- `TEMPO_MAXIMO_SC = 30` segundos
- `HEARTBEAT_INTERVALO = 15` segundos
- `HEARTBEAT_TIMEOUT = 45` segundos
- `REQUEST_TIMEOUT = 10` segundos

Ajuste estes valores no topo de `client.py` conforme necessário.

## Convenções e Descoberta de Peers

- Nome no Name Server: `cliente.exclusao_mutua.<ID>` (ex.: `cliente.exclusao_mutua.peerA`).
- Na inicialização, o peer lista `ns.list(prefix="cliente.exclusao_mutua.")` para descobrir outros peers.

## Métodos Remotos

- `receber_pedido(requisitante_id, timestamp_req)`:
  - Decide `OK` ou `WAIT` conforme `status` e prioridade (timestamp e `CLIENTE_ID`).
  - Se `WAIT`, o requisitante é enfileirado em `fila_pedidos`.
- `receber_ok(remetente_id)`:
  - Marca resposta recebida e pode conceder entrada se já tiver todos os `OK`.
- `receber_heartbeat(remetente_id)`:
  - Atualiza `peers_ativos` e `ultimo_heartbeat` para detecção de falhas.

## Observações e Limitações

- Tolerância a falhas é best-effort: peers sem heartbeat/resposta são removidos e tratados como “OK” implícito para evitar bloqueio.
- Não há persistência ou recuperação de estado após reinício.
- O sistema assume relógios razoavelmente sincronizados para ordenação por timestamp (típico em Ricart–Agrawala).

## Solução de Problemas

- “Não encontra Name Server”: garanta que `pyro5-ns` esteja rodando ou deixe o script iniciar automaticamente.
- Firewall: permita conexões locais/loopback para `python` e `pyro5-ns`.
- Portas ocupadas: pare instâncias antigas do `pyro5-ns` antes de subir outro.