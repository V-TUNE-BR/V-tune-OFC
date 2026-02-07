import threading
import queue
import time
try:
    import serial
    import serial.tools.list_ports
except ImportError:
    serial = None


class SerialManager(threading.Thread):
    """Gerenciador de conexão serial em thread"""
    
    def __init__(self, baud_rate=9600):
        super().__init__(daemon=True)
        self.baud_rate = baud_rate
        self.port = None
        self.connection = None
        self.running = False
        self.thread_running = False
        self._connect_lock = threading.Lock()
        self._connect_thread = None
        
        # Filas de comunicação
        self.rx_queue = queue.Queue()  # Dados recebidos
        self.tx_queue = queue.Queue()  # Dados para enviar
        self.status_queue = queue.Queue()  # Status da conexão
    
    def set_port(self, port):
        """Define a porta serial"""
        self.port = port
    
    def connect(self):
        """Conecta à porta serial"""
        if not self.port or not serial:
            self.status_queue.put(("ERROR", "Porta ou serial não disponível"))
            return False

        if self.connection and self.running:
            self.status_queue.put(("CONNECTED", f"Conectado em {self.port}"))
            return True
        if self.connection and not self.running:
            try:
                self.connection.close()
            except Exception:
                pass
            self.connection = None
        
        # Iniciar thread se não está rodando
        if not self.thread_running:
            self.thread_running = True
            self.start()
        
        try:
            self.connection = serial.Serial(
                port=self.port,
                baudrate=self.baud_rate,
                timeout=0
            )
            self.running = True
            self.status_queue.put(("CONNECTED", f"Conectado em {self.port}"))
            return True
        except Exception as e:
            self.status_queue.put(("ERROR", str(e)))
            return False

    def connect_async(self):
        """Conecta em background para nÃ£o travar a UI"""
        if not self.port or not serial:
            self.status_queue.put(("ERROR", "Porta ou serial nÃ£o disponÃ­vel"))
            return False
        if self._connect_thread and self._connect_thread.is_alive():
            return False

        def _worker():
            with self._connect_lock:
                self.connect()

        self._connect_thread = threading.Thread(target=_worker, daemon=True)
        self._connect_thread.start()
        return True
    
    def disconnect(self):
        """Desconecta da porta serial"""
        self.running = False
        if self.connection:
            try:
                self.connection.close()
            except:
                pass
            self.connection = None
        self.status_queue.put(("DISCONNECTED", "Desconectado"))
    
    def send_data(self, data, is_hex=False):
        """Envia dados pela porta serial"""
        self.tx_queue.put((data, is_hex))
    
    def run(self):
        """Loop principal em thread"""
        while self.thread_running:
            try:
                did_work = False
                # Processar envios
                if not self.tx_queue.empty() and self.running and self.connection:
                    data, is_hex = self.tx_queue.get_nowait()
                    try:
                        if is_hex:
                            # Converter hex string para bytes
                            bytes_data = bytes.fromhex(data)
                        else:
                            # ASCII/texto
                            bytes_data = data.encode() if isinstance(data, str) else data
                        
                        self.connection.write(bytes_data)
                        did_work = True
                    except Exception as e:
                        try:
                            self.running = False
                            if self.connection:
                                try:
                                    self.connection.close()
                                except Exception:
                                    pass
                                self.connection = None
                        finally:
                            self.status_queue.put(("ERROR", f"Erro ao enviar: {str(e)}"))
                
                # Processar recebimentos
                if self.running and self.connection and self.connection.in_waiting > 0:
                    try:
                        data = self.connection.read(self.connection.in_waiting)
                        if data:
                            self.rx_queue.put(data)
                            did_work = True
                    except Exception as e:
                        try:
                            self.running = False
                            if self.connection:
                                try:
                                    self.connection.close()
                                except Exception:
                                    pass
                                self.connection = None
                        finally:
                            self.status_queue.put(("ERROR", f"Erro ao receber: {str(e)}"))
                
                if not did_work:
                    time.sleep(0.01)  # Pequeno delay para não travar CPU
            except Exception as e:
                try:
                    # Evita loop infinito de erro
                    msg = str(e)
                    self.running = False
                    if self.connection:
                        try:
                            self.connection.close()
                        except Exception:
                            pass
                        self.connection = None
                    if "ClearCommError failed" in msg or "O dispositivo n" in msg:
                        self.status_queue.put(("DISCONNECTED", "Desconectado"))
                    else:
                        self.status_queue.put(("ERROR", f"Erro na thread: {msg}"))
                except Exception:
                    pass
                time.sleep(0.1)
    
    @staticmethod
    def list_ports(allowed_vid_pid=None):
        """Lista portas seriais disponíveis"""
        if not serial:
            return []
        
        ports = []
        try:
            for port_info in serial.tools.list_ports.comports():
                if allowed_vid_pid:
                    vid = port_info.vid
                    pid = port_info.pid
                    if vid is None or pid is None:
                        continue
                    if (vid, pid) not in allowed_vid_pid:
                        continue
                ports.append({
                    "port": port_info.device,
                    "name": port_info.description
                })
        except:
            pass
        
        return ports
