import sys
import time
from datetime import datetime
import Pyro5.api
import tkinter as tk
from tkinter import ttk


class InterfaceUsuario:
    def __init__(self, handler, peer_id, nome_objeto_pyro):
        self.handler = handler
        self.peer_id = peer_id
        self.nome_objeto_pyro = nome_objeto_pyro
        self.ns = None
        self.root = None
        self.status_var = None
        self.peers_var = None

    def run(self):
        time.sleep(2)
        self.ns = Pyro5.api.locate_ns()
        self._init_peers()
        self._build_gui()
        self._update_gui()
        self.root.mainloop()

    def _init_peers(self):
        try:
            todos_os_peers = self.ns.list(prefix="peer.exclusao_mutua.")
            peer_ids = {nome.split('.')[-1] for nome in todos_os_peers if nome != self.nome_objeto_pyro}
            with self.handler.lock:
                self.handler.peers_ativos.update(peer_ids)
                for peer_id in peer_ids:
                    self.handler.ultimo_heartbeat[peer_id] = time.time()
            print(f"Peers iniciais detectados: {list(peer_ids)}")
        except Exception as e:
            print(f"Erro ao buscar peers iniciais: {e}")

    def _build_gui(self):
        self.root = tk.Tk()
        self.root.title(f"Peer {self.peer_id} - Ricart-Agrawala")

        self.status_var = tk.StringVar()
        self.peers_var = tk.StringVar()

        frame = ttk.Frame(self.root, padding=12)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text=f"Peer: {self.peer_id}", font=("Segoe UI", 12, "bold")).pack(anchor="w")
        ttk.Label(frame, textvariable=self.status_var).pack(anchor="w", pady=(4, 8))
        ttk.Label(frame, text="Peers ativos:").pack(anchor="w")
        ttk.Label(frame, textvariable=self.peers_var).pack(anchor="w", pady=(0, 12))

        btns = ttk.Frame(frame)
        btns.pack(fill="x", pady=8)
        ttk.Button(btns, text="Pedir entrada na SC", command=self.pedir_sc).pack(side="left")
        ttk.Button(btns, text="Liberar SC", command=self.liberar_sc).pack(side="left", padx=8)
        ttk.Button(btns, text="Sair", command=self.sair).pack(side="right")

    def _update_gui(self):
        status = self.handler.status
        with self.handler.lock:
            peers = sorted(list(self.handler.peers_ativos)) if self.handler.peers_ativos else []
        self.status_var.set(f"Status: {status}")
        self.peers_var.set(", ".join(peers) if peers else "Nenhum")
        self.root.after(1000, self._update_gui)

    def pedir_sc(self):
        if self.handler.status != "RELEASED":
            print("Ação inválida: O peer já está na fila ou na SC.")
            return

        with self.handler.lock:
            print(f"\nPeer {self.peer_id} quer entrar na SC...")
            self.handler.status = "WANTED"
            self.handler.timestamp_pedido = datetime.now().timestamp()
            self.handler.respostas_recebidas.clear()
            self.handler.pedidos_pendentes.clear()
            peers_para_pedir = list(self.handler.peers_ativos)

        if not peers_para_pedir:
            print("Nenhum outro peer ativo encontrado. Entrando na SC diretamente.")
            with self.handler.lock:
                self.handler.status = "HELD"
            self.handler.executar_entrada_sc()
            return

        print(f"Enviando pedido para {len(peers_para_pedir)} peers: {peers_para_pedir}...")
        for peer_para_pedir_id in peers_para_pedir:
            with self.handler.lock:
                self.handler.pedidos_pendentes[peer_para_pedir_id] = time.time()

            try:
                uri_peer = self.ns.lookup(f"peer.exclusao_mutua.{peer_para_pedir_id}")
                proxy_peer = Pyro5.api.Proxy(uri_peer)
                resposta = proxy_peer.receber_pedido(self.peer_id, self.handler.timestamp_pedido)

                if resposta == "OK":
                    self.handler.receber_ok(peer_para_pedir_id)
                elif resposta == "WAIT":
                    print(f"Peer {peer_para_pedir_id} respondeu com 'WAIT'. Aguardando liberação.")
                    with self.handler.lock:
                        if peer_para_pedir_id in self.handler.pedidos_pendentes:
                            del self.handler.pedidos_pendentes[peer_para_pedir_id]

            except Exception as e:
                print(f"Erro ao contatar {peer_para_pedir_id}: {e}")

        print("Aguardando respostas...")

    def liberar_sc(self):
        if self.handler.status != "HELD":
            print("Ação inválida: O cliente não está na SC.")
            return

        if self.handler.timer_recurso and self.handler.timer_recurso.is_alive():
            self.handler.timer_recurso.cancel()
        self.handler.liberar_sc(automatico=False)

    def sair(self):
        print("\nSaindo do sistema...")
        if self.handler.timer_recurso and self.handler.timer_recurso.is_alive():
            self.handler.timer_recurso.cancel()
        try:
            self.ns.remove(self.nome_objeto_pyro)
        except Exception as e:
            print(f"Não foi possível desregistrar do Name Server: {e}")
        self.root.destroy()
        sys.exit(0)