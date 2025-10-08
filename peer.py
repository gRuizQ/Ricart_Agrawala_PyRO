import sys
import threading
import time
import Pyro5.api
from pyroUtil import PyroUtil
from gui import InterfaceUsuario

if len(sys.argv) < 2:
    print("Uso: python peer_tolerante_falhas.py <SEU_ID>")
    sys.exit(1)

PEER_ID = sys.argv[1]
NOME_OBJETO_PYRO = f"peer.exclusao_mutua.{PEER_ID}"

TEMPO_MAXIMO_SC = 30
HEARTBEAT_INTERVALO = 15
HEARTBEAT_TIMEOUT = 45
REQUEST_TIMEOUT = 10 

@Pyro5.api.behavior(instance_mode="single")
class PeerHandle(object):
    def __init__(self):
        self.lock = threading.Lock()
        self.status = "RELEASED"
        self.timestamp_pedido = None
        self.fila_pedidos = []
        self.respostas_recebidas = set()
        self.timer_recurso = None
        self.peers_ativos = set()
        self.ultimo_heartbeat = {}
        self.pedidos_pendentes = {}

    @Pyro5.api.expose
    def receber_pedido(self, requisitante_id, timestamp_req):
        with self.lock:
            print(f"[Thread Pyro] Recebeu pedido de {requisitante_id} com timestamp {timestamp_req}")
            
            if requisitante_id not in self.peers_ativos:
                print(f"[Thread Pyro] Ignorando pedido de peer desconhecido ou inativo: {requisitante_id}")
                return "IGNORED"

            if self.status == "HELD" or (self.status == "WANTED" and (self.timestamp_pedido < timestamp_req or (self.timestamp_pedido == timestamp_req and CLIENTE_ID < requisitante_id))):
                print(f"[Thread Pyro] Status é {self.status}. Colocando {requisitante_id} na fila.")
                self.fila_pedidos.append(requisitante_id)
                return "WAIT"
            else:
                print(f"[Thread Pyro] Status é {self.status}. Respondendo 'OK' para {requisitante_id}.")
                return "OK"

    @Pyro5.api.expose
    def receber_ok(self, remetente_id):
        entrar_agora = False
        with self.lock:
            if self.status == "WANTED":
                print(f"[Thread Pyro] Recebeu 'OK' do peer {remetente_id}.")
                self.respostas_recebidas.add(remetente_id)
                if remetente_id in self.pedidos_pendentes:
                    del self.pedidos_pendentes[remetente_id]
                
                if self.respostas_recebidas.issuperset(self.peers_ativos):
                    self.status = "HELD"
                    entrar_agora = True
        
        if entrar_agora:
            self.executar_entrada_sc()

        return "ACK"

    @Pyro5.api.expose
    def receber_heartbeat(self, remetente_id):
        with self.lock:
            print(f"[Heartbeat] recebido de: {remetente_id}")
            if remetente_id not in self.peers_ativos:
                print(f"[Heartbeat] Peer novo ou reconectado detectado: {remetente_id}")
                self.peers_ativos.add(remetente_id)
            self.ultimo_heartbeat[remetente_id] = time.time()
        return "ACK"

    def liberar_sc(self, automatico=False):
        with self.lock:
            if self.status != "HELD":
                return

            origem = "automaticamente (tempo expirou)" if automatico else "manualmente"
            print(f"\nPeer {PEER_ID} saindo da SC {origem}...")
            
            self.status = "RELEASED"
            self.timestamp_pedido = None
            self.pedidos_pendentes.clear()

            if not self.fila_pedidos:
                return

            print(f"Notificando {len(self.fila_pedidos)} peers na fila de espera...")
            ns = Pyro5.api.locate_ns()
            peers_na_fila = self.fila_pedidos[:]
            self.fila_pedidos.clear()

        for requisitante_id in peers_na_fila:
            if requisitante_id in self.peers_ativos:
                try:
                    uri_peer = ns.lookup(f"peer.exclusao_mutua.{requisitante_id}")
                    proxy_peer = Pyro5.api.Proxy(uri_peer)
                    proxy_peer.receber_ok(PEER_ID)
                    print(f"Notificou {requisitante_id} com 'OK'")
                except Exception as e:
                    print(f"Erro ao notificar {requisitante_id} (pode ter falhado): {e}")

    def executar_entrada_sc(self):
        print("\n\n[AUTO] Acesso à SC concedido!")
        print(f"Recurso obtido. O acesso expira em {TEMPO_MAXIMO_SC} segundos.")
        print(">>> Pressione Enter para atualizar o menu. <<<")
        
        with self.lock:
            if self.timer_recurso and self.timer_recurso.is_alive():
                self.timer_recurso.cancel()
            self.timer_recurso = threading.Timer(TEMPO_MAXIMO_SC, self.liberar_sc, args=[True])
            self.timer_recurso.start()
            
if __name__ == "__main__":
    try:
        Pyro5.api.locate_ns()
    except Pyro5.errors.NamingError:
        print("Iniciando um Name Server local...")
        threading.Thread(target=Pyro5.nameserver.start_ns_loop, daemon=True).start()
        time.sleep(1)

    peer_handler = PeerHandle()

    threading.Thread(target=PyroUtil.iniciar_servidor_pyro, args=(peer_handler, NOME_OBJETO_PYRO), daemon=True).start()
    threading.Thread(target=PyroUtil.enviar_heartbeats, args=(peer_handler, PEER_ID, HEARTBEAT_INTERVALO), daemon=True).start()
    threading.Thread(target=PyroUtil.verificar_falhas, args=(peer_handler, HEARTBEAT_TIMEOUT), daemon=True).start()
    threading.Thread(target=PyroUtil.verificar_timeouts_de_pedido, args=(peer_handler, REQUEST_TIMEOUT), daemon=True).start()
    
    gui = InterfaceUsuario(peer_handler, PEER_ID, NOME_OBJETO_PYRO)
    gui.run()