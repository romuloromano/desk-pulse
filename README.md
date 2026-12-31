# desk-pulse

Monitor de telemetria de sistema e hardware *local-first* desenvolvido em Python (`psutil`).

Construído sob uma arquitetura **agnóstica ao cliente**: o coletor expõe um conjunto determinístico de endpoints JSON na rede local (`localhost` / `0.0.0.0`), permitindo que diferentes interfaces consumam exatamente os mesmos dados sem alterar a lógica de coleta.

## Origem e Evolução do Projeto

A ideia de reaproveitar um smartphone parado como monitor de telemetria não nasceu comigo — vi a proposta, achei o desafio técnico interessante e decidi evoluí-la dentro do **desk-pulse**.

O foco foi desacoplar totalmente o **produtor de dados** (o PC) do **consumidor** (a tela):

1. **Fase 1 (Terminal):** Coleta determinística em Python com visualização em terminal e suporte opcional a sensores via LibreHardwareMonitor (porta `8085`).
2. **Fase 2 (Smartphone / Web PWA):** Adição de um painel estático leve (`web/index.html`) servido pelo próprio Python, com modo tela cheia, *Wake Lock API* e mini-gráficos (*sparklines*) em `<canvas>` puro — sem bibliotecas externas.
3. **Fase 3 (Execução invisível):** Registro no Agendador de Tarefas do Windows com `pythonw.exe` para subir silenciosamente no boot.
4. **Próximo passo (Hardware dedicado):** O mesmo endpoint `/telemetry` já está pronto para alimentar um **ESP32-S3** na rede local.

## Estrutura do Projeto

```text
desk-pulse/
├── telemetry_collector.py   # Coleta determinística (psutil) + servidor HTTP embutido
├── config.json              # Host, porta, intervalo e regras de alerta
├── terminal_view.py         # Visualização no terminal
└── web/
    └── index.html           # Dashboard responsivo para smartphone (PWA/Fullscreen)
```

## Endpoints Disponíveis

| Endpoint                 | Descrição                                                                         |
| :----------------------- | :---------------------------------------------------------------------------------- |
| `/` ou `/index.html` | Painel web em modo escuro com *sparklines* de CPU e RAM                           |
| `/telemetry`           | Snapshot JSON em tempo real (CPU, RAM, discos, rede, processos, sensores e alertas) |
| `/system-info`         | Informações estáticas do host (SO, arquitetura, núcleos, RAM total)             |
| `/health`              | Verificação simples de disponibilidade (`{"status": "ok"}`)                     |

## Como Executar

1. Garanta que o `config.json` esteja com `"host": "0.0.0.0"` e `"port": 8787` para acesso na rede local privada.
2. Inicie o coletor:
   ```powershell
   python telemetry_collector.py
   ```
3. No smartphone (conectado ao mesmo Wi-Fi), acesse `http://<IP_LOCAL_DO_PC>:8787` e toque em **`[ ] Tela cheia`**.

> *English version available in [`README.en.md`](README.en.md).*
