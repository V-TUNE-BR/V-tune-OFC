import configparser
import queue
import struct
from datetime import datetime
from serial_manager import SerialManager
from network_manager import NetworkManager
from protocol_manager import ProtocolFactory


class CommController:
    def __init__(self, app, on_status=None, on_dash_update=None):
        self.app = app
        self.on_status = on_status
        self.on_dash_update = on_dash_update
        self.on_snapshot = None
        self.on_pull_progress = None
        self.on_push_progress = None

        self.serial = SerialManager(baud_rate=9600)
        self.network = NetworkManager()
        self._transport = self.serial
        self._connection_type = "serial"
        self._protocol = None
        self._protocol_name = "vtune"
        self._fps = 1
        self._memory_size = 128

        self._dash_map = {}
        self._items_def = {}
        self._project_path = None

        self._dash_stream_running = False
        self._poller_started = False
        self._raw_log_queue = queue.Queue()
        self._last_snapshot = None
        self._pending_pull_all = False

    def list_ports(self, allowed_vid_pid=None):
        return SerialManager.list_ports(allowed_vid_pid)

    def set_connection_type(self, conn_type):
        conn_type = (conn_type or "serial").strip().lower()
        if conn_type not in ("serial", "wireless", "network"):
            conn_type = "serial"
        if conn_type == self._connection_type:
            return
        try:
            if getattr(self._transport, "running", False):
                self._transport.disconnect()
        except Exception:
            pass
        self._connection_type = "wireless" if conn_type in ("wireless", "network") else "serial"
        self._transport = self.network if self._connection_type == "wireless" else self.serial

    def get_connection_type(self):
        return self._connection_type

    def set_network_target(self, host, port):
        self.network.set_target(host, port)

    def set_project_path(self, path):
        self._project_path = path

    def set_items_def(self, items_def):
        self._items_def = items_def or {}

    def set_dash_map(self, dash_map):
        self._dash_map = dash_map or {}

    def set_protocol(self, name, fps, memory_size):
        self._protocol_name = (name or "vtune").strip().lower()
        self._fps = max(1, int(fps) if fps else 1)
        self._memory_size = int(memory_size) if memory_size else 128
        self._protocol = ProtocolFactory.create(self._protocol_name, self._memory_size)

    def set_port(self, port):
        if self._connection_type == "serial":
            self.serial.set_port(port)

    def set_baud(self, baud):
        if self._connection_type == "serial":
            self.serial.baud_rate = int(baud)

    def connect_async(self):
        return self._transport.connect_async()

    def disconnect(self):
        self._transport.disconnect()

    def is_connected(self):
        return bool(getattr(self._transport, "running", False))

    def is_connecting(self):
        thread = getattr(self._transport, "_connect_thread", None)
        return bool(thread and thread.is_alive())

    def send_raw(self, data, is_hex=False):
        try:
            if is_hex and isinstance(data, str):
                self._log_tx(bytes.fromhex(data))
            else:
                self._log_tx(data)
        except Exception:
            pass
        self._transport.send_data(data, is_hex)

    def start(self):
        if self._poller_started:
            return
        self._poller_started = True

        def poll():
            try:
                transport = self._transport
                while not transport.status_queue.empty():
                    status, msg = transport.status_queue.get_nowait()
                    if self.on_status:
                        self.on_status(status, msg)

                while not transport.rx_queue.empty():
                    data = transport.rx_queue.get_nowait()
                    self._raw_log_queue.put(data)
                    self._process_rx_bytes(data)

                if self.app.winfo_exists():
                    self.app.after(200, poll)
            except Exception:
                if self.app.winfo_exists():
                    self.app.after(200, poll)

        poll()

    def start_dash_stream(self):
        if self._dash_stream_running:
            return
        self._dash_stream_running = True

        def tick():
            if not self._dash_stream_running:
                return
            if self.is_connected():
                self.request_snapshot()
            if self.app.winfo_exists():
                interval_ms = int(1000 / self._fps)
                self.app.after(interval_ms, tick)

        tick()

    def stop_dash_stream(self):
        self._dash_stream_running = False

    def request_snapshot(self):
        if not self._protocol:
            self._protocol = ProtocolFactory.create(self._protocol_name, self._memory_size)
        frame = self._protocol.request_snapshot()
        self._send_frame(frame, is_dash=True)

    def write_mem(self, addr, payload):
        if not self._protocol:
            self._protocol = ProtocolFactory.create(self._protocol_name, self._memory_size)
        frame = self._protocol.build_write_frame(addr, payload)
        self._send_frame(frame, is_dash=False)

    def write_mem_chunked(self, addr, payload, chunk_size=48):
        if payload is None:
            return
        offset = 0
        total = len(payload)
        while offset < total:
            chunk = payload[offset:offset + chunk_size]
            self.write_mem(addr + offset, chunk)
            offset += len(chunk)

    def pull_all_configs(self):
        # Vai usar o proximo snapshot recebido
        self._pending_pull_all = True
        if self.on_pull_progress:
            self.on_pull_progress({"phase": "request", "done": False})
        self.request_snapshot()

    def push_all_configs(self):
        if not self._project_path:
            return
        config = configparser.ConfigParser()
        config.read(self._project_path, encoding="utf-8")
        items = []
        for item_id, item_def in self._items_def.items():
            mem = item_def.get("mem")
            if not mem:
                continue
            if item_def.get("type") == "TABLE":
                if "CONFIG" not in config or item_id not in config["CONFIG"]:
                    continue
                raw_value = config["CONFIG"].get(item_id)
                if raw_value is None:
                    continue
                items.append((item_id, item_def, raw_value))
            else:
                section_name = f"DATA:{item_id}"
                if not config.has_section(section_name):
                    continue
                raw_value = config.get(section_name, "value", fallback=None)
                if raw_value is None:
                    continue
                items.append((item_id, item_def, raw_value))

        total = len(items)
        sent = 0
        for item_id, item_def, raw_value in items:
            if item_def.get("type") == "TABLE":
                payload = self._encode_table_for_mem(raw_value, item_def)
                display_value = "table"
            else:
                payload = self._encode_value_for_mem(raw_value, item_def)
                display_value = raw_value
            if payload is None:
                continue
            self.write_mem_chunked(item_def.get("mem", {}).get("addr", 0), payload)
            sent += 1
            if self.on_push_progress:
                self.on_push_progress({"phase": "send", "done": False, "current": sent, "total": total, "item": item_id, "value": display_value})
        if self.on_push_progress:
            self.on_push_progress({"phase": "done", "done": True, "current": sent, "total": total})

    def diff_configs(self):
        if not self._last_snapshot or not self._project_path:
            return []
        config = configparser.ConfigParser()
        config.read(self._project_path, encoding="utf-8")
        diffs = []
        for item_id, item_def in self._items_def.items():
            mem = item_def.get("mem")
            if not mem:
                continue
            if item_def.get("type") == "TABLE":
                ecu_table = self._decode_table_from_payload(self._last_snapshot, item_def)
                if ecu_table is None:
                    continue
                local_table = None
                if "CONFIG" in config and item_id in config["CONFIG"]:
                    local_table = config["CONFIG"].get(item_id)
                if local_table is None:
                    continue
                if str(local_table).strip() != ecu_table:
                    diffs.append((item_id, "local != ecu", "tabela"))
            else:
                ecu_val = self._read_from_payload(self._last_snapshot, mem.get("addr", 0), mem.get("type", "U8"))
                if ecu_val is None:
                    continue
                ecu_val = ecu_val * mem.get("scale", 1.0) + mem.get("offset", 0.0)

                section_name = f"DATA:{item_id}"
                local_val = None
                if config.has_section(section_name):
                    local_val = config.get(section_name, "value", fallback=None)
                if local_val is None:
                    continue
                try:
                    local_val_num = float(local_val)
                except Exception:
                    local_val_num = local_val
                if local_val_num != ecu_val:
                    diffs.append((item_id, local_val, ecu_val))
        return diffs

    def apply_item_save(self, item_id, item_def, saved):
        mem = item_def.get("mem")
        if not mem:
            return
        if not self.is_connected():
            return
        if "value" not in saved:
            return
        payload = self._encode_value_for_mem(saved.get("value"), item_def)
        if payload is None:
            return
        self.write_mem(mem.get("addr", 0), payload)
        self.request_snapshot()

    def apply_table_save(self, item_id, item_def, saved):
        mem = item_def.get("mem")
        if not mem:
            return
        if not self.is_connected():
            return
        payload = self._encode_table_for_mem(saved, item_def)
        if payload is None:
            return
        self.write_mem_chunked(mem.get("addr", 0), payload)
        self.request_snapshot()

    def read_raw_log(self):
        if self._raw_log_queue.empty():
            return None
        return self._raw_log_queue.get_nowait()

    def get_last_value(self, mem):
        if not mem or not self._last_snapshot:
            return None
        try:
            value = self._read_from_payload(self._last_snapshot, mem.get("addr", 0), mem.get("type", "U8"))
        except Exception:
            return None
        if value is None:
            return None
        try:
            return value * mem.get("scale", 1.0) + mem.get("offset", 0.0)
        except Exception:
            return value

    def _process_rx_bytes(self, data):
        if not self._protocol:
            self._protocol = ProtocolFactory.create(self._protocol_name, self._memory_size)
        for msg_type, payload in self._protocol.ingest(data):
            self._handle_frame(msg_type, payload)

    def _handle_frame(self, msg_type, payload):
        self._log_rx(msg_type, payload)
        if msg_type == 0x01:  # snapshot
            self._last_snapshot = payload
            if self._pending_pull_all and self._project_path:
                self._pending_pull_all = False
                applied = self._write_snapshot_to_project(payload)
                if self.on_pull_progress:
                    if applied:
                        total = len(applied)
                        for idx, (item_id, value) in enumerate(applied, start=1):
                            self.on_pull_progress({
                                "phase": "item",
                                "done": False,
                                "item": item_id,
                                "value": value,
                                "current": idx,
                                "total": total
                            })
                    self.on_pull_progress({"phase": "done", "done": True})
            if self.on_dash_update:
                self.on_dash_update(self._decode_dash_values(payload))
            if self.on_snapshot:
                try:
                    self.on_snapshot(payload)
                except Exception:
                    pass

    def _decode_dash_values(self, payload):
        result = {}
        for name, mem in self._dash_map.items():
            value = self._read_from_payload(payload, mem.get("addr", 0), mem.get("type", "U8"))
            if value is None:
                continue
            value = value * mem.get("scale", 1.0) + mem.get("offset", 0.0)
            unit = mem.get("unit", "")
            result[name] = (value, unit, mem.get("type", "U8"))
        return result

    def _send_frame(self, frame, is_dash=False):
        try:
            if not is_dash:
                self._log_tx(frame)
        except Exception:
            pass
        self._transport.send_data(frame, False)

    def _log_tx(self, data):
        if data is None:
            return
        try:
            if isinstance(data, bytes):
                hex_data = data.hex()
            elif isinstance(data, str):
                hex_data = data.encode().hex()
            else:
                hex_data = bytes(data).hex()
            print(f"[COMM TX] {hex_data}")
        except Exception:
            pass

    def _log_rx(self, msg_type, payload):
        if msg_type == 0x01:
            return
        try:
            hex_payload = payload.hex() if isinstance(payload, (bytes, bytearray)) else str(payload)
            print(f"[COMM RX] type=0x{msg_type:02X} payload={hex_payload}")
        except Exception:
            pass

    def _write_snapshot_to_project(self, payload):
        config = configparser.ConfigParser()
        config.read(self._project_path, encoding="utf-8")
        applied = []
        for item_id, item_def in self._items_def.items():
            mem = item_def.get("mem")
            if not mem:
                continue
            if item_def.get("type") == "TABLE":
                table_json = self._decode_table_from_payload(payload, item_def)
                if table_json is None:
                    continue
                if "CONFIG" not in config:
                    config["CONFIG"] = {}
                config["CONFIG"][item_id] = table_json
                applied.append((item_id, "table"))
            else:
                value = self._read_from_payload(payload, mem.get("addr", 0), mem.get("type", "U8"))
                if value is None:
                    continue
                value = value * mem.get("scale", 1.0) + mem.get("offset", 0.0)
                section_name = f"DATA:{item_id}"
                if not config.has_section(section_name):
                    config.add_section(section_name)
                config.set(section_name, "value", str(value))
                applied.append((item_id, value))
        with open(self._project_path, "w", encoding="utf-8") as f:
            config.write(f)
        return applied

    def _encode_value_for_mem(self, raw_value, value_def):
        mem = value_def.get("mem")
        if not mem:
            return None
        mem_type = mem.get("type", "U8")
        scale = mem.get("scale", 1.0)
        offset = mem.get("offset", 0.0)
        value_type = value_def.get("type", "text")
        options = value_def.get("options", [])

        def _get_limits():
            min_val = value_def.get("min", None)
            max_val = value_def.get("max", None)
            if mem:
                if min_val is None:
                    min_val = mem.get("min", None)
                if max_val is None:
                    max_val = mem.get("max", None)
            return min_val, max_val

        def _clamp(num):
            min_val, max_val = _get_limits()
            try:
                val = float(num)
            except Exception:
                return num
            if min_val is not None:
                try:
                    val = max(val, float(min_val))
                except Exception:
                    pass
            if max_val is not None:
                try:
                    val = min(val, float(max_val))
                except Exception:
                    pass
            return val

        try:
            if value_type == "checkbox":
                num = 1 if str(raw_value).lower() in ("true", "1", "sim", "yes") else 0
            elif value_type == "combobox":
                option_values = value_def.get("option_values") or []
                if option_values and options and len(option_values) == len(options):
                    if str(raw_value) in [str(v) for v in option_values]:
                        num = float(raw_value)
                    elif raw_value in options:
                        num = float(option_values[options.index(raw_value)])
                    else:
                        num = float(option_values[0])
                else:
                    num = options.index(raw_value) if raw_value in options else 0
            elif value_type == "color":
                parts = [p.strip() for p in str(raw_value).split(",") if p.strip()]
                vals = []
                for p in parts[:4]:
                    try:
                        vals.append(int(float(p)))
                    except Exception:
                        vals.append(0)
                while len(vals) < 3:
                    vals.append(0)
                r = max(0, min(255, vals[0]))
                g = max(0, min(255, vals[1]))
                b = max(0, min(255, vals[2]))
                if len(vals) >= 4:
                    a = max(0, min(255, vals[3]))
                    num = (a << 24) | (r << 16) | (g << 8) | b
                else:
                    num = (r << 16) | (g << 8) | b
            elif value_type == "rtc":
                if isinstance(raw_value, str) and ":" in raw_value:
                    raw = raw_value.strip()
                    dt = None
                    if "-" in raw and " " in raw:
                        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
                            try:
                                dt = datetime.strptime(raw, fmt)
                                break
                            except Exception:
                                continue
                    if dt:
                        num = int(dt.timestamp())
                    else:
                        parts = [p.strip() for p in raw.split(":")]
                        h = int(parts[0]) if len(parts) > 0 else 0
                        m = int(parts[1]) if len(parts) > 1 else 0
                        s = int(parts[2]) if len(parts) > 2 else 0
                        h = max(0, min(23, h))
                        m = max(0, min(59, m))
                        s = max(0, min(59, s))
                        num = h * 3600 + m * 60 + s
                else:
                    num = float(raw_value)
            else:
                num = float(raw_value)
            num = _clamp(num)
            if mem_type in ("U8", "S8", "U16", "S16", "U32", "S32"):
                num = int(round((num - offset) / scale))
        except Exception:
            return None

        try:
            if mem_type == "U8":
                return struct.pack("<B", max(0, min(255, num)))
            if mem_type == "S8":
                return struct.pack("<b", max(-128, min(127, num)))
            if mem_type == "U16":
                return struct.pack("<H", max(0, min(65535, num)))
            if mem_type == "S16":
                return struct.pack("<h", max(-32768, min(32767, num)))
            if mem_type == "U32":
                return struct.pack("<I", max(0, min(4294967295, num)))
            if mem_type == "S32":
                return struct.pack("<i", max(-2147483648, min(2147483647, num)))
        except Exception:
            return None
        return None

    def encode_value_payload(self, raw_value, value_def):
        return self._encode_value_for_mem(raw_value, value_def)

    def encode_table_payload(self, raw_value, item_def):
        return self._encode_table_for_mem(raw_value, item_def)

    def _encode_table_for_mem(self, raw_value, item_def):
        mem = item_def.get("mem")
        if not mem:
            return None
        mem_type = mem.get("type", "U8")
        scale = mem.get("scale", 1.0)
        offset = mem.get("offset", 0.0)
        try:
            import json
            if isinstance(raw_value, str):
                table_data = json.loads(raw_value)
            else:
                table_data = raw_value
        except Exception:
            return None

        rows = item_def.get("rows", 8)
        cols = item_def.get("cols", 16)
        min_val = item_def.get("min", None)
        max_val = item_def.get("max", None)
        if mem:
            if min_val is None:
                min_val = mem.get("min", None)
            if max_val is None:
                max_val = mem.get("max", None)

        def _clamp(num):
            try:
                val = float(num)
            except Exception:
                return 0
            if min_val is not None:
                try:
                    val = max(val, float(min_val))
                except Exception:
                    pass
            if max_val is not None:
                try:
                    val = min(val, float(max_val))
                except Exception:
                    pass
            return val

        payload = bytearray()
        for r in range(rows):
            for c in range(cols):
                key = f"{r}_{c}"
                value = table_data.get(key, 0)
                try:
                    num = float(value)
                except Exception:
                    num = 0
                num = _clamp(num)
                num = int(round((num - offset) / scale))
                packed = self._pack_num(mem_type, num)
                if packed is None:
                    return None
                payload.extend(packed)
        return bytes(payload)

    def _decode_table_from_payload(self, payload, item_def):
        mem = item_def.get("mem")
        if not mem:
            return None
        mem_type = mem.get("type", "U8")
        scale = mem.get("scale", 1.0)
        offset = mem.get("offset", 0.0)
        addr = mem.get("addr", 0)
        rows = item_def.get("rows", 8)
        cols = item_def.get("cols", 16)
        size = self._mem_size(mem_type)
        if size is None:
            return None
        total = rows * cols * size
        if addr + total > len(payload):
            return None
        data = {}
        index = 0
        for r in range(rows):
            for c in range(cols):
                raw = self._read_scalar(payload, addr + index, mem_type)
                if raw is None:
                    return None
                value = raw * scale + offset
                data[f"{r}_{c}"] = value
                index += size
        try:
            import json
            return json.dumps(data)
        except Exception:
            return None

    def _mem_size(self, mem_type):
        return {
            "U8": 1, "S8": 1,
            "U16": 2, "S16": 2,
            "U32": 4, "S32": 4
        }.get(mem_type)

    def _pack_num(self, mem_type, num):
        try:
            if mem_type == "U8":
                return struct.pack("<B", max(0, min(255, num)))
            if mem_type == "S8":
                return struct.pack("<b", max(-128, min(127, num)))
            if mem_type == "U16":
                return struct.pack("<H", max(0, min(65535, num)))
            if mem_type == "S16":
                return struct.pack("<h", max(-32768, min(32767, num)))
            if mem_type == "U32":
                return struct.pack("<I", max(0, min(4294967295, num)))
            if mem_type == "S32":
                return struct.pack("<i", max(-2147483648, min(2147483647, num)))
        except Exception:
            return None
        return None

    def _read_scalar(self, payload, addr, mem_type):
        size = self._mem_size(mem_type)
        if size is None:
            return None
        if addr < 0 or addr + size > len(payload):
            return None
        try:
            if mem_type == "U8":
                return payload[addr]
            if mem_type == "S8":
                return struct.unpack_from("<b", payload, addr)[0]
            if mem_type == "U16":
                return struct.unpack_from("<H", payload, addr)[0]
            if mem_type == "S16":
                return struct.unpack_from("<h", payload, addr)[0]
            if mem_type == "U32":
                return struct.unpack_from("<I", payload, addr)[0]
            if mem_type == "S32":
                return struct.unpack_from("<i", payload, addr)[0]
        except Exception:
            return None
        return None

    def _read_from_payload(self, payload, addr, mem_type):
        return self._read_scalar(payload, addr, mem_type)
