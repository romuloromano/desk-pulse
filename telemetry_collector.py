import json
import platform
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import psutil

CONFIG_PATH = Path(__file__).parent / "config.json"
WEB_INDEX = Path(__file__).parent / "web" / "index.html"
LHM_URL = "http://localhost:8085/data.json"

# Estado em memória para calcular a taxa de rede (bytes/s) entre chamadas
_last_net_sample: dict | None = None


def load_config() -> dict:
    with CONFIG_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def get_system_info() -> dict:
    """Informações estáticas (carregadas uma vez na inicialização)."""
    mem = psutil.virtual_memory()
    return {
        "hostname": platform.node(),
        "os": f"{platform.system()} {platform.release()}",
        "architecture": platform.machine(),
        "cpu_cores_physical": psutil.cpu_count(logical=False),
        "cpu_cores_logical": psutil.cpu_count(logical=True),
        "ram_total_gb": round(mem.total / (1024 ** 3), 2),
        # Ganchos agnósticos para upgrades futuros (CPU-Z / WMI / GPU)
        "gpu_model": None,
        "motherboard": None,
    }


def get_uptime_seconds() -> int:
    """Retorna há quantos segundos o PC está ligado."""
    return max(0, int(time.time() - psutil.boot_time()))


def get_network_metrics() -> dict:
    """Calcula a taxa de download e upload em KB/s usando delta entre coletas."""
    global _last_net_sample
    now = time.monotonic()
    counters = psutil.net_io_counters()

    if _last_net_sample is None:
        _last_net_sample = {
            "time": now,
            "bytes_sent": counters.bytes_sent,
            "bytes_recv": counters.bytes_recv,
        }
        return {"down_kbps": 0.0, "up_kbps": 0.0}

    elapsed = now - _last_net_sample["time"]
    if elapsed <= 0:
        return {"down_kbps": 0.0, "up_kbps": 0.0}

    down_bps = max(0, counters.bytes_recv - _last_net_sample["bytes_recv"]) / elapsed
    up_bps = max(0, counters.bytes_sent - _last_net_sample["bytes_sent"]) / elapsed

    _last_net_sample = {
        "time": now,
        "bytes_sent": counters.bytes_sent,
        "bytes_recv": counters.bytes_recv,
    }

    return {
        "down_kbps": round(down_bps / 1024.0, 1),
        "up_kbps": round(up_bps / 1024.0, 1),
    }


def get_top_processes(limit: int = 3) -> tuple[list[dict], list[dict]]:
    """Retorna (top_ram, top_cpu) em uma única varredura de processos."""
    ram_list = []
    cpu_list = []
    cpu_count = psutil.cpu_count(logical=True) or 1

    for proc in psutil.process_iter(attrs=["pid", "name", "memory_info", "cpu_percent"]):
        try:
            info = proc.info
            name = info.get("name") or "unknown"
            pid = info["pid"]

            # Ignora o processo ocioso do sistema no Windows para não poluir o Top CPU
            if pid == 0 or name.lower() in {"system idle process", "idle"}:
                continue

            mem_info = info.get("memory_info")
            if mem_info:
                ram_mb = round(mem_info.rss / (1024 ** 2), 1)
                ram_list.append({
                    "pid": pid,
                    "name": name,
                    "ram_mb": ram_mb,
                })

            raw_cpu = info.get("cpu_percent") or 0.0
            norm_cpu = round(raw_cpu / cpu_count, 1)
            cpu_list.append({
                "pid": pid,
                "name": name,
                "cpu_pct": norm_cpu,
            })
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue

    ram_list.sort(key=lambda p: p["ram_mb"], reverse=True)
    cpu_list.sort(key=lambda p: p["cpu_pct"], reverse=True)
    return ram_list[:limit], cpu_list[:limit]


def get_disks_usage() -> list[dict]:
    """Detecta e retorna o uso de todos os discos/partições físicos montados."""
    disks = []
    seen = set()
    for part in psutil.disk_partitions(all=False):
        if not part.fstype or part.mountpoint in seen:
            continue
        seen.add(part.mountpoint)
        try:
            usage = psutil.disk_usage(part.mountpoint)
            label = part.mountpoint.rstrip("\\") if platform.system() == "Windows" else part.mountpoint
            disks.append({
                "mount": label,
                "used_gb": round(usage.used / (1024 ** 3), 1),
                "total_gb": round(usage.total / (1024 ** 3), 1),
                "percent": round(usage.percent, 1),
            })
        except (PermissionError, OSError):
            continue
    return disks


def _fetch_lhm_sensors() -> dict | None:
    """Tenta ler a árvore JSON do LibreHardwareMonitor (opcional, timeout curto)."""
    try:
        with urllib.request.urlopen(LHM_URL, timeout=0.3) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
        return None


def _extract_lhm_values(node: dict, out: dict, path: str = "") -> None:
    text = node.get("Text", "")
    full_path = f"{path} > {text}" if path else text
    val = node.get("Value", "")
    if val and node.get("Type") == "Temperature":
        out["temperatures"][full_path] = val
    elif val and node.get("Type") == "Clock" and "CPU" in full_path:
        out["clocks"][full_path] = val
    elif val and node.get("Type") == "Load" and "GPU" in full_path:
        out["gpu"][full_path] = val
    for child in node.get("Children", []):
        _extract_lhm_values(child, out, full_path)


def collect_hardware_sensors() -> tuple[dict | None, dict | None]:
    """
    Retorna (gpu_metrics, temperatures) de forma agnóstica:
    - No Windows: usa LibreHardwareMonitor se o Web Server estiver ativo na porta 8085.
    - No Linux: usa psutil.sensors_temperatures() como fallback.
    """
    lhm = _fetch_lhm_sensors()
    if lhm is not None:
        parsed = {"temperatures": {}, "clocks": {}, "gpu": {}}
        _extract_lhm_values(lhm, parsed)
        temps = parsed["temperatures"] or None
        gpu = parsed["gpu"] or None
        return gpu, temps

    # Fallback nativo (Linux)
    if hasattr(psutil, "sensors_temperatures"):
        try:
            raw = psutil.sensors_temperatures()
            if raw:
                temps = {
                    sensor: f"{round(entries[0].current, 1)} °C"
                    for sensor, entries in raw.items()
                    if entries
                }
                return None, temps
        except Exception:
            pass

    return None, None


def evaluate_alerts(
    cpu_pct: float,
    ram_pct: float,
    disks: list[dict],
    top_procs: list[dict],
    rules: dict,
) -> list[dict]:
    """Avaliação 100% determinística dos gatilhos de alerta."""
    alerts = []

    if cpu_pct >= rules["cpu_percent_threshold"]:
        alerts.append({"level": "warn", "type": "cpu", "message": f"CPU alta: {cpu_pct}%"})

    if ram_pct >= rules["ram_percent_threshold"]:
        alerts.append({"level": "warn", "type": "ram", "message": f"RAM alta: {ram_pct}%"})

    disk_limit = rules["disk_percent_threshold"]
    for d in disks:
        if d["percent"] >= disk_limit:
            alerts.append({
                "level": "warn",
                "type": "disk",
                "message": f"Disco {d['mount']} quase cheio: {d['percent']}%",
            })

    proc_limit = rules["process_ram_mb_threshold"]
    for p in top_procs:
        if p["ram_mb"] >= proc_limit:
            alerts.append({
                "level": "warn",
                "type": "process_ram",
                "process": p["name"],
                "message": f"{p['name']} usando {p['ram_mb']} MB de RAM",
            })

    return alerts


def collect_telemetry(config: dict) -> dict:
    cpu_pct = round(psutil.cpu_percent(interval=0.2), 1)
    mem = psutil.virtual_memory()
    ram_pct = round(mem.percent, 1)

    disks = get_disks_usage()
    disk_pct = max((d["percent"] for d in disks), default=0.0)

    limit = config["collection"]["top_processes"]
    top_ram, top_cpu = get_top_processes(limit)
    alerts = evaluate_alerts(cpu_pct, ram_pct, disks, top_ram, config["alerts"])
    gpu_metrics, temps = collect_hardware_sensors()

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "uptime_seconds": get_uptime_seconds(),
        "cpu_pct": cpu_pct,
        "ram_pct": ram_pct,
        "ram_used_gb": round(mem.used / (1024 ** 3), 2),
        "ram_total_gb": round(mem.total / (1024 ** 3), 2),
        "disk_pct": disk_pct,
        "disks": disks,
        "network": get_network_metrics(),
        "top_processes": top_ram,
        "top_cpu_processes": top_cpu,
        "gpu": gpu_metrics,
        "temperatures": temps,
        "alerts": alerts,
    }


def make_handler(config: dict, system_info: dict):
    class TelemetryHandler(BaseHTTPRequestHandler):
        def _send_json(self, payload: dict, status: int = 200):
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_html(self, file_path: Path):
            if not file_path.exists():
                self._send_json({"error": "index_not_found"}, status=404)
                return
            body = file_path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path in {"/", "/index.html"}:
                self._send_html(WEB_INDEX)
            elif self.path == "/system-info":
                self._send_json(system_info)
            elif self.path == "/telemetry":
                self._send_json(collect_telemetry(config))
            elif self.path == "/health":
                self._send_json({"status": "ok"})
            else:
                self._send_json({"error": "not_found"}, status=404)

        def log_message(self, format, *args):
            return

    return TelemetryHandler


def main():
    config = load_config()
    system_info = get_system_info()
    host = config["server"]["host"]
    port = config["server"]["port"]

    # Aquecimento inicial de CPU, Rede e cpu_percent por processo
    psutil.cpu_percent(interval=None)
    get_network_metrics()
    for p in psutil.process_iter():
        try:
            p.cpu_percent(interval=None)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    server = ThreadingHTTPServer((host, port), make_handler(config, system_info))
    print(f"[desk-pulse] Rodando em http://{host}:{port}")
    print(f"[desk-pulse] Painel Web: / | Endpoints: /health | /system-info | /telemetry")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[desk-pulse] Encerrado.")
        server.server_close()


if __name__ == "__main__":
    main()