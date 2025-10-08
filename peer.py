# -*- coding: utf-8 -*-

# ==============================================================================
#  UNIVERSIDADE TECNOLÓGICA FEDERAL DO PARANÁ (UTFPR)
#  Prof.ª Ana Cristina Barreiras Kochem Vendramin
#
#  Trabalho 2: Exclusão Mútua com PyRO
#  Implementação do Algoritmo de Ricart & Agrawala com adaptações.
#  Alunos: jezreel gonzalez e Gustavo Ruiz de Queiroz
# ==============================================================================

import sys
import threading
import time
import Pyro5.api
import Pyro5.nameserver
from pyroUtil import PyroService
from userInterface import UserInterface

if len(sys.argv) < 2 or sys.argv[1].upper() not in ["A", "B", "C", "D"]:
    print("Maneira de uso: python peer.py <ID_DO_PEER> (A, B, C ou D)")
    sys.exit(1)

PEER_ID = f"Peer{sys.argv[1].upper()}"
NOME_OBJETO = f"exclusao.{PEER_ID}"


TEMPO_MAXIMO_SC = 60
HEARTBEAT_INTERVALO = 5
HEARTBEAT_TIMEOUT = 30

# ==============================================================================
# CLASSE DO PEER
# ==============================================================================
@Pyro5.api.behavior(instance_mode="single")
class Peer:
    def __init__(self):
        self.mutex = threading.Lock()
        self.estado_atual = "RELEASED"
        self.horario_req = None
        self.fila_de_pedidos = []
        self.liberacoes_recebidas = set()
        self.cronometro_sc = None
        self.peers_ativos = set()
        self.ultimo_contato = {}

    @Pyro5.api.expose
    @Pyro5.api.oneway
    def receber_sinal(self, id_remetente):
        """Recebe um sinal de vida de outro peer e atualiza seu status."""
        with self.mutex:
            if id_remetente not in self.peers_ativos:
                print(f"\n[Heartbeat] Novo peer detectado na rede: {id_remetente}")
                self.peers_ativos.add(id_remetente)
            self.ultimo_contato[id_remetente] = time.time()

    @Pyro5.api.expose
    def requisicao_acesso(self, requisitante, horario_do_pedido):
        """Processa um pedido de acesso à SC de outro peer."""
        with self.mutex:
            if self.estado_atual == "HELD" or (self.estado_atual == "WANTED" and (self.horario_req < horario_do_pedido or (self.horario_req == horario_do_pedido and PEER_ID < requisitante))):
                print(f"[Pyro] Pedido de {requisitante} colocado em espera.")
                self.fila_de_pedidos.append(requisitante)
                return "WAIT"
            else:
                print(f"[Pyro] Permissão imediata concedida para {requisitante}.")
                return "OK"

    @Pyro5.api.expose
    @Pyro5.api.oneway
    def confirmar_liberacao(self, id_remetente):
        """Processa uma resposta 'OK' de outro peer."""
        pode_entrar = False
        with self.mutex:
            if self.estado_atual == "WANTED":
                self.liberacoes_recebidas.add(id_remetente)
                print(f"[INFO] Resposta 'OK' recebida de {id_remetente}. Total: {len(self.liberacoes_recebidas)} de {len(self.peers_ativos)} necessários.")
                if self.liberacoes_recebidas.issuperset(self.peers_ativos):
                    self.estado_atual = "HELD"
                    pode_entrar = True
        if pode_entrar:
            self.entrar_secao_critica()

    def sair_secao_critica(self, automatico=False):
        """Libera a Seção Crítica e notifica os peers na fila de espera."""
        peers_para_notificar = []
        with self.mutex:
            if self.estado_atual != "HELD":
                return
            origem = "automaticamente (tempo esgotado)" if automatico else "manualmente"
            print(f"\n<<< {PEER_ID} SAINDO da Seção Crítica {origem} >>>")
            self.estado_atual = "RELEASED"
            self.horario_req = None
            if self.cronometro_sc: self.cronometro_sc.cancel()
            
            peers_para_notificar = self.fila_de_pedidos[:]
            self.fila_de_pedidos.clear()

        if peers_para_notificar:
            print(f"Notificando {len(peers_para_notificar)} peers em espera: {peers_para_notificar}")
            for peer_id in peers_para_notificar:
                try:
                    proxy_peer = Pyro5.api.Proxy(f"PYRONAME:exclusao.{peer_id}")
                    proxy_peer.confirmar_liberacao(PEER_ID)
                except Exception as e:
                    print(f"Erro ao notificar {peer_id} com 'OK': {e}")

    def entrar_secao_critica(self):
        """Executa as ações ao entrar na Seção Crítica."""
        print(f"\n{'-'*50}\n>>> {PEER_ID} ENTROU na Seção Crítica! <<<\n{'-'*50}")
        print(f"O recurso será liberado automaticamente em {TEMPO_MAXIMO_SC} segundos.")
        with self.mutex:
            if self.cronometro_sc: self.cronometro_sc.cancel()
            self.cronometro_sc = threading.Timer(TEMPO_MAXIMO_SC, self.sair_secao_critica, args=[True])
            self.cronometro_sc.start()

# ==============================================================================
# INICIALIZAÇÃO DO PROGRAMA
# ==============================================================================
if __name__ == "__main__":
    try:
        ns = Pyro5.api.locate_ns()
    except Pyro5.errors.NamingError:
        print("[Sistema] Name Server não encontrado. Iniciando um servidor local.")
        threading.Thread(target=Pyro5.nameserver.start_ns_loop, daemon=True).start()
        time.sleep(1)

    handler = Peer()

    pyro_service = PyroService(
        handler,
        peer_id=PEER_ID,
        object_name=NOME_OBJETO,
        heartbeat_interval=HEARTBEAT_INTERVALO,
        heartbeat_timeout=HEARTBEAT_TIMEOUT,
    )

    threading.Thread(target=pyro_service.start_server, daemon=True).start()
    threading.Thread(target=pyro_service.heartbeat_loop, daemon=True).start()
    threading.Thread(target=pyro_service.failure_detector_loop, daemon=True).start()

    ui = UserInterface(handler, peer_id=PEER_ID, object_name=NOME_OBJETO)
    ui.run()