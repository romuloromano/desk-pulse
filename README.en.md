
# desk-pulse

A local-first system and hardware telemetry monitor built with Python (`psutil`).

Designed around a **client-agnostic architecture**: the collector exposes a deterministic set of JSON endpoints on the local network (`localhost` / `0.0.0.0`), allowing completely different frontends to consume the exact same payload without touching the collection logic.

## Origin & Evolution

The idea of repurposing an idle smartphone as a PC telemetry dashboard wasn't originally mine—I saw the concept, found the engineering challenge compelling, and decided to evolve it inside **desk-pulse**.

The goal was to cleanly decouple the **data producer** (the host PC) from the **consumer** (the display):

1. **Phase 1 (Terminal):** Deterministic Python collection with a terminal view and optional hardware sensor polling via LibreHardwareMonitor (port `8085`).
2. **Phase 2 (Smartphone / Web Dashboard):** Added a lightweight static page (`web/index.html`) served directly by Python, featuring dark mode, fullscreen toggle, *Wake Lock API*, and pure `<canvas>` sparklines—zero external frontend dependencies.
3. **Phase 3 (Background Startup):** Registered with Windows Task Scheduler via `pythonw.exe` to start silently on logon with no console window.
4. **Next Step (Dedicated Hardware):** The exact same `/telemetry` endpoint is ready to feed an **ESP32-S3** over Wi-Fi.

## Project Structure

```text
desk-pulse/
├── telemetry_collector.py   # Deterministic collector (psutil) + built-in HTTP server
├── config.json              # Host, port, collection interval, and alert rules
├── terminal_view.py         # Terminal display client
└── web/
    └── index.html           # Responsive smartphone dashboard (dark mode / fullscreen)
```

## Endpoints

| Endpoint                 | Description                                                                              |
| :----------------------- | :--------------------------------------------------------------------------------------- |
| `/` or `/index.html` | Dark-mode web dashboard with CPU & RAM sparklines                                        |
| `/telemetry`           | Real-time JSON snapshot (CPU, RAM, disks, network delta, top processes, sensors, alerts) |
| `/system-info`         | Static host metadata (OS, architecture, core counts, total RAM)                          |
| `/health`              | Lightweight health check (`{"status": "ok"}`)                                          |

## Quick Start

1. Make sure `config.json` uses `"host": "0.0.0.0"` and `"port": 8787` for local network access.
2. Run the collector:
   ```powershell
   python telemetry_collector.py
   ```
3. On a smartphone connected to the same Wi-Fi network, open `http://<HOST_LOCAL_IP>:8787` and tap **`[ ] Tela cheia`**.

> *Versão em português disponível em [`README.md`](README.md).*
