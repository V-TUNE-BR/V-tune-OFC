# -*- coding: utf-8 -*-
import socket


class UdpTelemetry:
    def __init__(self):
        self.enabled = False
        self._socket = None
        self._target = None
        self._host = None
        self._port = None

    def open(self, host, port):
        self.close()
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._socket = sock
        self._target = (host, port)
        self._host = host
        self._port = port
        self.enabled = True

    def close(self):
        try:
            if self._socket:
                self._socket.close()
        except Exception:
            pass
        self._socket = None
        self._target = None
        self._host = None
        self._port = None
        self.enabled = False

    def get_target(self):
        if self._host is None or self._port is None:
            return None
        return self._host, self._port

    def build_preview(self, values):
        values = values or {}
        parts = []
        for name, data in values.items():
            value, unit, _mem_type = data
            try:
                if isinstance(value, float):
                    value = round(value, 3)
            except Exception:
                pass
            if unit:
                parts.append(f"{name}={value} {unit}")
            else:
                parts.append(f"{name}={value}")
        return ";".join(parts)

    def send(self, values):
        if not self.enabled or not self._socket or not self._target:
            return False
        payload = self.build_preview(values)
        try:
            self._socket.sendto(payload.encode("utf-8"), self._target)
        except Exception:
            return False
        return True
