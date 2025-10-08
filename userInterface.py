import sys
import time
from datetime import datetime
import Pyro5.api


class UserInterface:
    """Interface de usuário baseada em console para controle do peer."""

    def __init__(self, handler, peer_id: str, object_name: str):
        self.handler = handler
        self.peer_id = peer_id
        self.object_name = object_name

    def run(self):
        """Executa o loop da interface principal do programa."""
        time.sleep(1.5)

        try:
            ns = Pyro5.api.locate_ns()
            todos_os_peers = ns.list(prefix="exclusao.")
            peer_ids = {nome.split('.')[-1] for nome in todos_os_peers if nome != self.object_name}
            with self.handler.mutex:
                self.handler.peers_ativos.update(peer_ids)
                for peer_id in peer_ids:
                    self.handler.ultimo_contato[peer_id] = time.time()
            print(f"[Sistema] Peers detectados: {list(peer_ids) or 'Nenhum'}")
        except Exception as e:
            print(f"Erro ao buscar peers iniciais: {e}")

        while True:
            with self.handler.mutex:
                status = self.handler.estado_atual
                peers = sorted(list(self.handler.peers_ativos))

            print("\n" + "-"*50)
            print(f" PEER: {self.peer_id} | STATUS: {status}")
            print(f" Peers Ativos: {peers or 'Nenhum'}")
            print("-"*50)
            print("1 - Solicitar acesso à Seção Crítica ")
            print("2 - Disponibilizar a Seção Crítica (manualmente)")
            print("3 - Sair")
            print("-"*50)

            try:
                opcao = input("Digite uma opção: ").strip()
            except (EOFError, KeyboardInterrupt):
                opcao = '3'

            if opcao == '1':
                with self.handler.mutex:
                    if self.handler.estado_atual != "RELEASED":
                        print("Ação inválida: Você já está na fila ou na SC.")
                        continue
                    print("\n[Ação] Solicitando acesso à SC...")
                    self.handler.estado_atual = "WANTED"
                    self.handler.horario_req = datetime.now().timestamp()
                    self.handler.liberacoes_recebidas.clear()
                    peers_para_pedir = list(self.handler.peers_ativos)

                if not peers_para_pedir:
                    print("Nenhum outro peer na rede. Acesso concedido imediatamente.")
                    self.handler.entrar_secao_critica()
                    continue

                liberacoes_imediatas = set()
                print(f"Enviando pedidos para {len(peers_para_pedir)} peer(s): {peers_para_pedir}...")
                for peer_id in peers_para_pedir:
                    try:
                        proxy_peer = Pyro5.api.Proxy(f"PYRONAME:exclusao.{peer_id}")
                        resposta = proxy_peer.requisicao_acesso(self.peer_id, self.handler.horario_req)
                        if resposta == "OK":
                            liberacoes_imediatas.add(peer_id)
                    except Exception as e:
                        print(f"Erro ao contatar {peer_id} (será tratado pelo detector de falhas): {e}")

                if liberacoes_imediatas:
                    for peer_id in liberacoes_imediatas:
                        self.handler.confirmar_liberacao(peer_id)

                print("Esperando confirmação dos peers restantes...")

            elif opcao == '2':
                if self.handler.estado_atual != "HELD":
                    print("Ação inválida: Você não está na SC.")
                else:
                    self.handler.sair_secao_critica(automatico=False)

            elif opcao == '3':
                print("\nSaindo...")
                try:
                    ns = Pyro5.api.locate_ns()
                    ns.remove(self.object_name)
                except Exception:
                    pass
                if self.handler.cronometro_sc:
                    self.handler.cronometro_sc.cancel()
                sys.exit(0)