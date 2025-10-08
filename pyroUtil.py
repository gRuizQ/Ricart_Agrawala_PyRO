
import time
import Pyro5.api


class PyroUtil:
    @staticmethod
    def iniciar_servidor_pyro(handler, nome_objeto_pyro):
        daemon = Pyro5.api.Daemon()
        ns = Pyro5.api.locate_ns()
        uri = daemon.register(handler)
        ns.register(nome_objeto_pyro, uri)
        print(f"[Thread Pyro] Servidor iniciado para {nome_objeto_pyro}.")
        daemon.requestLoop()

    @staticmethod
    def enviar_heartbeats(handler, peer_id, heartbeat_interval):
        ns = Pyro5.api.locate_ns()
        while True:
            time.sleep(heartbeat_interval)

            with handler.lock:
                peers_atuais = list(handler.peers_ativos)

            if not peers_atuais:
                continue

            for peer_atual_id in peers_atuais:
                try:
                    uri_peer = ns.lookup(f"peer.exclusao_mutua.{peer_atual_id}")
                    proxy_peer = Pyro5.api.Proxy(uri_peer)
                    proxy_peer.receber_heartbeat(peer_id)
                except Exception:
                    pass

    @staticmethod
    def verificar_falhas(handler, heartbeat_timeout):
        while True:
            time.sleep(heartbeat_timeout / 2)

            peers_a_remover = set()
            agora = time.time()
            entrar_agora = False

            with handler.lock:
                for peer_id, ultimo_hb in handler.ultimo_heartbeat.items():
                    if agora - ultimo_hb > heartbeat_timeout:
                        peers_a_remover.add(peer_id)

                if peers_a_remover:
                    print(f"\n[Detector de Falhas] Peers inativos detectados: {list(peers_a_remover)}")
                    handler.peers_ativos.difference_update(peers_a_remover)
                    for peer_id in peers_a_remover:
                        if peer_id in handler.ultimo_heartbeat:
                            del handler.ultimo_heartbeat[peer_id]
                        if handler.status == "WANTED":
                            handler.respostas_recebidas.add(peer_id)

                if handler.status == "WANTED" and handler.respostas_recebidas.issuperset(handler.peers_ativos):
                    handler.status = "HELD"
                    entrar_agora = True

            if entrar_agora:
                handler.executar_entrada_sc()

    @staticmethod
    def verificar_timeouts_de_pedido(handler, request_timeout):
        while True:
            time.sleep(request_timeout / 2)

            pedidos_expirados = set()
            entrar_agora = False
            agora = time.time()

            with handler.lock:
                if handler.status != "WANTED":
                    continue

                for peer_id, timestamp_envio in list(handler.pedidos_pendentes.items()):
                    if agora - timestamp_envio > request_timeout:
                        pedidos_expirados.add(peer_id)

                if pedidos_expirados:
                    print(f"\n[Request Timeout] Não houve resposta de {list(pedidos_expirados)} a tempo.")
                    for peer_id in pedidos_expirados:
                        if peer_id in handler.pedidos_pendentes:
                            del handler.pedidos_pendentes[peer_id]
                        handler.respostas_recebidas.add(peer_id)
                        handler.peers_ativos.discard(peer_id)

                if handler.respostas_recebidas.issuperset(handler.peers_ativos):
                    handler.status = "HELD"
                    entrar_agora = True

            if entrar_agora:
                handler.executar_entrada_sc()
