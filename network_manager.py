import socket
import threading
import queue
import time


class NetworkManager(threading.Thread):
    """Gerenciador de conexao TCP em thread"""

    def __init__(self):
        super().__init__(daemon=True)
        self.host = "127.0.0.1"
        self.port = 5000
        self.connection = None
        self.running = False
        self.thread_running = False
        self._connect_lock = threading.Lock()
        self._connect_thread = None

        self.rx_queue = queue.Queue()
        self.tx_queue = queue.Queue()
        self.status_queue = queue.Queue()

    def set_target(self, host, port):
        self.host = host or "127.0.0.1"
        try:
            self.port = int(port)
        except Exception:
            self.port = 5000

    def connect(self):
        if not self.host or not self.port:
            self.status_queue.put(("ERROR", "Host ou porta nao disponivel"))
            return False

        if self.connection and self.running:
            self.status_queue.put(("CONNECTED", f"Conectado em {self.host}:{self.port}"))
            return True
        if self.connection and not self.running:
            try:
                self.connection.close()
            except Exception:
                pass
            self.connection = None

        if not self.thread_running:
            self.thread_running = True
            self.start()

        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(3.0)
            sock.connect((self.host, self.port))
            sock.setblocking(False)
            self.connection = sock
            self.running = True
            self.status_queue.put(("CONNECTED", f"Conectado em {self.host}:{self.port}"))
            return True
        except Exception as e:
            self.status_queue.put(("ERROR", str(e)))
            return False

    def connect_async(self):
        if self._connect_thread and self._connect_thread.is_alive():
            return False

        def _worker():
            with self._connect_lock:
                self.connect()

        self._connect_thread = threading.Thread(target=_worker, daemon=True)
        self._connect_thread.start()
        return True

    def disconnect(self):
        self.running = False
        if self.connection:
            try:
                self.connection.close()
            except Exception:
                pass
            self.connection = None
        self.status_queue.put(("DISCONNECTED", "Desconectado"))

    def send_data(self, data, is_hex=False):
        self.tx_queue.put((data, is_hex))

    def run(self):
        while self.thread_running:
            try:
                did_work = False
                if not self.tx_queue.empty() and self.running and self.connection:
                    data, is_hex = self.tx_queue.get_nowait()
                    try:
                        if is_hex:
                            bytes_data = bytes.fromhex(data)
                        else:
                            bytes_data = data.encode() if isinstance(data, str) else data
                        self.connection.sendall(bytes_data)
                        did_work = True
                    except Exception as e:
                        self._handle_socket_error(e, "Erro ao enviar")

                if self.running and self.connection:
                    try:
                        data = self.connection.recv(4096)
                        if data:
                            self.rx_queue.put(data)
                            did_work = True
                        else:
                            self._handle_socket_error("Conexao encerrada", "Desconectado")
                    except BlockingIOError:
                        pass
                    except Exception as e:
                        self._handle_socket_error(e, "Erro ao receber")

                if not did_work:
                    time.sleep(0.01)
            except Exception as e:
                self._handle_socket_error(e, "Erro na thread")
                time.sleep(0.1)

    def _handle_socket_error(self, exc, prefix):
        try:
            self.running = False
            if self.connection:
                try:
                    self.connection.close()
                except Exception:
                    pass
                self.connection = None
            self.status_queue.put(("ERROR", f"{prefix}: {exc}"))
        except Exception:
            pass
