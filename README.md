# Exclusão Mútua com PyRO — Ricart & Agrawala

Projeto acadêmico que implementa o algoritmo de Ricart & Agrawala para exclusão mútua distribuída usando PyRO (Python Remote Objects). Cada processo é um "peer" que coordena acesso a uma Seção Crítica (SC) por meio de mensagens RPC e relógio lógico de requisição.

## Visão Geral
- `peer.py`: processo principal do peer, define a classe `Peer` e inicializa serviços e interface.
- `pyroUtil.py`: classe `PyroService` com servidor PyRO, heartbeat e detector de falhas.
- `userInterface.py`: classe `UserInterface` com menu de console para solicitar/liberar SC.

O sistema usa um Name Server do PyRO para registrar cada peer em `PYRONAME:exclusao.PeerX`, onde `X ∈ {A, B, C, D}`.

## Arquitetura
- Algoritmo Ricart & Agrawala com estados `RELEASED`, `WANTED`, `HELD`.
- Requisições com timestamp (`horario_req`) e desempate por ID (`PEER_ID`).
- Heartbeat periódico para descoberta e liveness de peers.
- Detector de falhas remove peers inativos e permite progresso quando necessário.

Principais constantes no `peer.py`:
- `TEMPO_MAXIMO_SC`: tempo máximo na SC antes de liberação automática (default: 60s).
- `HEARTBEAT_INTERVALO`: intervalo de envio de sinais de vida (default: 5s).
- `HEARTBEAT_TIMEOUT`: tempo para considerar um peer inativo (default: 30s).

## Requisitos
- Python 3.9+ (testado com 3.13).
- Dependências: `Pyro5`.

Instale:
```bash
pip install Pyro5
```

O programa tenta localizar o Name Server e, se não encontrar, inicia um local automaticamente.

Opcional: iniciar manualmente o Name Server em outro terminal:
```bash
python -m Pyro5.nameserver
```

## Execução
Abra terminais separados e execute até quatro peers com seus IDs:
```bash
python peer.py A
python peer.py B
python peer.py C
python peer.py D
```

Cada peer exibirá um menu:
1. Solicitar acesso à Seção Crítica
2. Disponibilizar a Seção Crítica (manualmente)
3. Sair

### Fluxo típico
- Inicie pelo menos dois peers (ex.: `A` e `B`).
- Em um peer, escolha `1` para solicitar acesso à SC.
- O peer aguarda respostas `OK` dos demais e entra na SC quando autorizado.
- A SC é liberada automaticamente após `TEMPO_MAXIMO_SC` ou manualmente via opção `2`.

## Detalhes de Implementação
- `PyroService.start_server()`: registra o objeto `Peer` no Name Server e inicia o loop do daemon.
- `PyroService.heartbeat_loop()`: localiza peers e envia `receber_sinal()` para manter liveness.
- `PyroService.failure_detector_loop()`: remove peers inativos após `HEARTBEAT_TIMEOUT` e, se em `WANTED`, avança quando todos necessários responderam ou ficaram inativos.
- `UserInterface.run()`: exibe o menu, coordena requisições e liberações chamando métodos do `Peer`.
- `Peer.requisicao_acesso()`: decide `OK` ou `WAIT` conforme estado e prioridade pelo timestamp e ID.
- `Peer.confirmar_liberacao()`: contabiliza autorizações e entra na SC quando todas necessárias forem recebidas.

## Estrutura de Pastas
```
├── peer.py
├── pyroUtil.py
└── userInterface.py
```

## Configuração
Edite as constantes no início de `peer.py` para ajustar tempos de heartbeat, timeout e duração da SC.

## Dicas e Troubleshooting
- Se o Name Server não estiver acessível, o programa cria um local automaticamente (mensagem: "Name Server não encontrado. Iniciando um servidor local.").
- Em ambientes com firewall, abrir múltiplos peers pode exigir permissões de rede locais.
- Se apenas um peer estiver rodando, ao solicitar SC ele entra imediatamente (não há concorrência).
- Para encerrar com limpeza, use a opção `3` para remover o registro do Name Server.