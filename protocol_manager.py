import struct


class VtuneProtocol:
    """Protocolo binario padrao v-tune (memoria estilo MS)."""

    def __init__(self, memory_size=128):
        self.memory_size = memory_size
        self._rx_buffer = bytearray()

    def build_frame(self, msg_type, payload=b""):
        header = bytes([0xAA, 0x55, msg_type, len(payload)])
        checksum = (sum(header) + sum(payload)) & 0xFF
        return header + payload + bytes([checksum])

    def request_snapshot(self):
        return self.build_frame(0x20, b"")

    def build_write_frame(self, addr, payload):
        length = len(payload)
        frame_payload = struct.pack("<HB", addr, length) + payload
        return self.build_frame(0x11, frame_payload)

    def ingest(self, data):
        """Retorna lista de mensagens (msg_type, payload) decodificadas."""
        messages = []
        self._rx_buffer.extend(data)
        while True:
            if len(self._rx_buffer) < 4:
                break
            if not (self._rx_buffer[0] == 0xAA and self._rx_buffer[1] == 0x55):
                del self._rx_buffer[0]
                continue
            if len(self._rx_buffer) < 5:
                break
            length = self._rx_buffer[3]
            total = 4 + length + 1
            if len(self._rx_buffer) < total:
                break
            frame = bytes(self._rx_buffer[:total])
            del self._rx_buffer[:total]
            checksum = sum(frame[:-1]) & 0xFF
            if checksum != frame[-1]:
                continue
            msg_type = frame[2]
            payload = frame[4:-1]
            messages.append((msg_type, payload))
        return messages


class ProtocolFactory:
    @staticmethod
    def create(name, memory_size):
        # Por enquanto so existe o protocolo padrao
        return VtuneProtocol(memory_size=memory_size)
