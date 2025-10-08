import time
import Pyro5.api
import Pyro5.errors


class PyroService:
    """Serviços de rede PyRO (servidor, heartbeat e detector de falhas)."""

    def __init__(self, handler, peer_id: str, object_name: str, heartbeat_interval: int, heartbeat_timeout: int):
        self.handler = handler
        self.peer_id = peer_id
        self.object_name = object_name
        self.heartbeat_interval = heartbeat_interval
        self.heartbeat_timeout = heartbeat_timeout

    def start_server(self):
        """Inicia o servidor Pyro para este peer, registrando-o no Name Server."""
        daemon = Pyro5.api.Daemon()
        ns = Pyro5.api.locate_ns()
        uri = daemon.register(self.handler)
        ns.register(self.object_name, uri)
        print(f"[Sistema] Servidor Pyro rodando para {self.peer_id}.")
        daemon.requestLoop()

    def heartbeat_loop(self):
        """Envia periodicamente sinais de vida aos demais peers registrados."""
        ns = None
        while True:
            time.sleep(self.heartbeat_interval)
            try:
                if ns is None:
                    ns = Pyro5.api.locate_ns()

                todos_os_peers = ns.list(prefix="exclusao.")
                peer_ids = {nome.split('.')[-1] for nome in todos_os_peers if nome != self.object_name}

                for peer_id in peer_ids:
                    try:
                        proxy_peer = Pyro5.api.Proxy(f"PYRONAME:exclusao.{peer_id}")
                        proxy_peer.receber_sinal(self.peer_id)
                    except Exception:
                        pass
            except Pyro5.errors.NamingError:
                print("[Heartbeat] Aguardando Name Server ficar pronto...")
                ns = None
                time.sleep(1)

    def failure_detector_loop(self):
        """Verifica periodicamente peers que pararam de enviar sinais de vida."""
        while True:
            time.sleep(self.heartbeat_timeout)

            peers_a_remover = set()
            agora = time.time()
            pode_entrar = False

            with self.handler.mutex:
                for peer_id, ultimo_contato in self.handler.ultimo_contato.items():
                    if peer_id in self.handler.peers_ativos and agora - ultimo_contato > self.heartbeat_timeout:
                        peers_a_remover.add(peer_id)

                if peers_a_remover:
                    print(f"\n[Falhas] Peers inativos detectados: {list(peers_a_remover)}")
                    self.handler.peers_ativos.difference_update(peers_a_remover)
                    for peer_id in peers_a_remover:
                        if peer_id in self.handler.ultimo_contato:
                            del self.handler.ultimo_contato[peer_id]

                    if self.handler.estado_atual == "WANTED":
                        self.handler.liberacoes_recebidas.update(peers_a_remover)
                        if self.handler.liberacoes_recebidas.issuperset(self.handler.peers_ativos):
                            self.handler.estado_atual = "HELD"
                            pode_entrar = True

            if pode_entrar:
                self.handler.entrar_secao_critica()