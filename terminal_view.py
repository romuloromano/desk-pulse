import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime

URL = "http://localhost:8787/telemetry"
INTERVAL_SECONDS = 2.0

# Cores ANSI
RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
CYAN = "\033[96m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
RED = "\033[91m"
WHITE = "\033[97m"

# Largura interna do painel
INNER_W = 58


def enable_ansi_windows() -> None:
    """Garante suporte a cores ANSI no terminal do Windows."""
    if os.name == "nt":
        os.system("")


def color_for_percent(pct: float, warn: float = 70.0, crit: float = 85.0) -> str:
    if pct >= crit:
        return RED
    if pct >= warn:
        return YELLOW
    return GREEN


def make_bar(percent: float, width: int = 24, warn: float = 70.0, crit: float = 85.0) -> str:
    filled = max(0, min(width, int((percent / 100.0) * width)))
    color = color_for_percent(percent, warn, crit)
    bar_fill = "█" * filled
    bar_empty = "░" * (width - filled)
    return f"{color}{bar_fill}{DIM}{bar_empty}{RESET}"


def pad_line(text: str, visible_len: int) -> str:
    """Preenche espaços à direita levando em conta o comprimento visual real (sem códigos ANSI)."""
    padding = max(0, INNER_W - visible_len)
    return text + (" " * padding)


def format_local_time(iso_utc: str) -> str:
    try:
        dt = datetime.fromisoformat(iso_utc.replace("Z", "+00:00"))
        return dt.astimezone().strftime("%H:%M:%S")
    except ValueError:
        return iso_utc[:19]


def format_uptime(seconds: int | None) -> str:
    if seconds is None:
        return "--"
    days, rem = divmod(int(seconds), 86400)
    hours, rem = divmod(rem, 3600)
    mins, _ = divmod(rem, 60)
    if days > 0:
        return f"{days}d {hours:02d}h {mins:02d}m"
    return f"{hours:02d}h {mins:02d}m"


def format_rate(kbps: float) -> str:
    if kbps >= 1024.0:
        return f"{kbps / 1024.0:5.1f} MB/s"
    return f"{kbps:5.1f} KB/s"


def _shorten_sensor_name(full_key: str) -> str:
    """Pega apenas o último segmento do caminho do LibreHardwareMonitor (ex.: 'Core (Tctl/Tdie)')."""
    parts = [p.strip() for p in full_key.split(">") if p.strip()]
    return parts[-1][:14] if parts else full_key[:14]


def format_sensor_summary(sensors: dict, max_items: int = 2) -> str:
    """Formata um dicionário de sensores em um resumo curto que cabe na moldura."""
    items = list(sensors.items())[:max_items]
    summary = "  │  ".join(f"{_shorten_sensor_name(k)}: {v}" for k, v in items)
    return summary[: INNER_W - 9]


def fetch_telemetry() -> dict | None:
    try:
        with urllib.request.urlopen(URL, timeout=2.0) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return None


def render(data: dict) -> str:
    lines: list[str] = []
    top = f"{CYAN}╭{'─' * INNER_W}╮{RESET}"
    mid = f"{CYAN}├{'─' * INNER_W}┤{RESET}"
    bot = f"{CYAN}╰{'─' * INNER_W}╯{RESET}"

    # Cabeçalho
    title = " DESK-PULSE  •  Telemetria Local"
    local_time = format_local_time(data.get("timestamp", ""))
    header_visible = len(title) + len(local_time) + 1
    header_colored = (
        f" {BOLD}{CYAN}DESK-PULSE{RESET}  {DIM}•{RESET}  {WHITE}Telemetria Local{RESET}"
        + (" " * max(1, INNER_W - header_visible))
        + f"{DIM}{local_time}{RESET} "
    )

    lines.append(top)
    lines.append(f"{CYAN}│{RESET}{header_colored}{CYAN}│{RESET}")
    lines.append(mid)

    # CPU e RAM
    cpu = data["cpu_pct"]
    ram = data["ram_pct"]
    ram_used = data["ram_used_gb"]
    ram_total = data["ram_total_gb"]

    cpu_c = color_for_percent(cpu, warn=65, crit=85)
    ram_c = color_for_percent(ram, warn=65, crit=80)

    cpu_txt = f" CPU   [{make_bar(cpu, 24, 65, 85)}] {cpu_c}{cpu:5.1f}%{RESET}"
    cpu_len = 7 + 1 + 24 + 1 + 1 + 6
    lines.append(f"{CYAN}│{RESET}{pad_line(cpu_txt, cpu_len)}{CYAN}│{RESET}")

    ram_info = f"({ram_used:.1f}/{ram_total:.1f} GB)"
    ram_txt = f" RAM   [{make_bar(ram, 24, 65, 80)}] {ram_c}{ram:5.1f}%{RESET} {DIM}{ram_info}{RESET}"
    ram_len = 7 + 1 + 24 + 1 + 1 + 6 + 1 + len(ram_info)
    lines.append(f"{CYAN}│{RESET}{pad_line(ram_txt, ram_len)}{CYAN}│{RESET}")

    # Todos os discos detectados
    disks = data.get("disks") or [
        {"mount": "DISK", "percent": data["disk_pct"], "used_gb": None, "total_gb": None}
    ]
    for d in disks:
        pct = d["percent"]
        mount = f"{d['mount']:<5}"
        d_c = color_for_percent(pct, warn=75, crit=90)
        if d.get("total_gb") is not None:
            info = f"({d['used_gb']:.0f}/{d['total_gb']:.0f} GB)"
            txt = f" {mount} [{make_bar(pct, 24, 75, 90)}] {d_c}{pct:5.1f}%{RESET} {DIM}{info}{RESET}"
            vis_len = 7 + 1 + 24 + 1 + 1 + 6 + 1 + len(info)
        else:
            txt = f" {mount} [{make_bar(pct, 24, 75, 90)}] {d_c}{pct:5.1f}%{RESET}"
            vis_len = 7 + 1 + 24 + 1 + 1 + 6
        lines.append(f"{CYAN}│{RESET}{pad_line(txt, vis_len)}{CYAN}│{RESET}")

    # Rede e Uptime
    net = data.get("network")
    uptime_str = format_uptime(data.get("uptime_seconds"))
    if net is not None:
        down_s = format_rate(net.get("down_kbps", 0.0))
        up_s = format_rate(net.get("up_kbps", 0.0))
        raw_net = f" NET   ↓ {down_s}  ↑ {up_s}   │  UP: {uptime_str}"
        colored_net = (
            f" {WHITE}NET{RESET}   {GREEN}↓{RESET} {down_s}  {CYAN}↑{RESET} {up_s}"
            f"   {DIM}│{RESET}  {DIM}UP:{RESET} {WHITE}{uptime_str}{RESET}"
        )
        lines.append(f"{CYAN}│{RESET}{pad_line(colored_net, len(raw_net))}{CYAN}│{RESET}")
    else:
        raw_up = f" UP    {uptime_str}"
        lines.append(f"{CYAN}│{RESET}{pad_line(raw_up, len(raw_up))}{CYAN}│{RESET}")

    # Ganchos opcionais (GPU / Temperaturas - estilo CPU-Z via LibreHardwareMonitor)
    gpu = data.get("gpu")
    if isinstance(gpu, dict) and gpu:
        summary = format_sensor_summary(gpu)
        raw_gpu = f" GPU   {summary}"
        colored_gpu = f" {WHITE}GPU{RESET}   {CYAN}{summary}{RESET}"
        lines.append(f"{CYAN}│{RESET}{pad_line(colored_gpu, len(raw_gpu))}{CYAN}│{RESET}")

    temps = data.get("temperatures")
    if isinstance(temps, dict) and temps:
        summary = format_sensor_summary(temps)
        raw_temp = f" TEMP  {summary}"
        colored_temp = f" {WHITE}TEMP{RESET}  {YELLOW}{summary}{RESET}"
        lines.append(f"{CYAN}│{RESET}{pad_line(colored_temp, len(raw_temp))}{CYAN}│{RESET}")

    # Top Processos (RAM)
    lines.append(mid)
    proc_title = f" {BOLD}{WHITE}Top Processos (RAM){RESET}"
    lines.append(f"{CYAN}│{RESET}{pad_line(proc_title, len(' Top Processos (RAM)'))}{CYAN}│{RESET}")

    for idx, proc in enumerate(data.get("top_processes", []), start=1):
        name = proc["name"][:34]
        mb = proc["ram_mb"]
        mb_color = YELLOW if mb >= 1024 else WHITE
        raw = f"   {idx}. {name:<34} {mb:>8.1f} MB"
        colored = f"   {DIM}{idx}.{RESET} {name:<34} {mb_color}{mb:>8.1f}{RESET} {DIM}MB{RESET}"
        lines.append(f"{CYAN}│{RESET}{pad_line(colored, len(raw))}{CYAN}│{RESET}")

    # Top Processos (CPU)
    top_cpu = data.get("top_cpu_processes")
    if top_cpu:
        lines.append(mid)
        cpu_title = f" {BOLD}{WHITE}Top Processos (CPU){RESET}"
        lines.append(f"{CYAN}│{RESET}{pad_line(cpu_title, len(' Top Processos (CPU)'))}{CYAN}│{RESET}")
        for idx, proc in enumerate(top_cpu, start=1):
            name = proc["name"][:34]
            pct = proc["cpu_pct"]
            pct_color = RED if pct >= 50 else (YELLOW if pct >= 20 else WHITE)
            raw = f"   {idx}. {name:<34} {pct:>8.1f}  %"
            colored = f"   {DIM}{idx}.{RESET} {name:<34} {pct_color}{pct:>8.1f}{RESET} {DIM} %{RESET}"
            lines.append(f"{CYAN}│{RESET}{pad_line(colored, len(raw))}{CYAN}│{RESET}")

    # Alertas
    lines.append(mid)
    alerts = data.get("alerts", [])
    if alerts:
        alert_hdr = f" {BOLD}{RED}ALERTAS ATIVOS ({len(alerts)}){RESET}"
        lines.append(f"{CYAN}│{RESET}{pad_line(alert_hdr, len(f' ALERTAS ATIVOS ({len(alerts)})'))}{CYAN}│{RESET}")
        for alert in alerts:
            msg = f"   ▲ {alert['message']}"[: INNER_W - 1]
            lines.append(f"{CYAN}│{RESET}{RED}{pad_line(msg, len(msg))}{RESET}{CYAN}│{RESET}")
    else:
        ok_txt = f" {GREEN}●{RESET} {WHITE}Status: OK{RESET} {DIM}(nenhum alerta ativo){RESET}"
        ok_len = len(" ● Status: OK (nenhum alerta ativo)")
        lines.append(f"{CYAN}│{RESET}{pad_line(ok_txt, ok_len)}{CYAN}│{RESET}")

    lines.append(bot)
    lines.append(f" {DIM}Ctrl+C para encerrar  •  Atualização: {INTERVAL_SECONDS:.0f}s{RESET}")
    return "\n".join(lines)


def main() -> None:
    enable_ansi_windows()
    sys.stdout.write("\033[?1049h\033[?25l")
    sys.stdout.flush()

    try:
        while True:
            data = fetch_telemetry()
            output = "\033[H\033[J"
            if data is None:
                output += f"{YELLOW}[desk-pulse] Aguardando coletor em http://localhost:8787 ...{RESET}"
            else:
                output += render(data)
            sys.stdout.write(output)
            sys.stdout.flush()
            time.sleep(INTERVAL_SECONDS)
    except KeyboardInterrupt:
        pass
    finally:
        sys.stdout.write("\033[?25h\033[?1049l\n[desk-pulse] Viewer encerrado.\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()