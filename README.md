# FX-Pulse Cloud Agent 🤖☁️

Agente automatizado en Python diseñado para ejecutarse en la nube (Docker / Cloud Run / Fly.io / VPS Linux), evaluar señales cuantitativas compatibles con **FX-Pulse** y gestionar órdenes hacia **Pepperstone (vía cTrader Open API)** bajo controles estrictos de riesgo.

> ⚠️ **Aviso importante:** Este proyecto arranca por defecto en modo `DRY_RUN=true` y `EXECUTION_MODE=demo`. Nunca operes con dinero real sin haber probado el agente durante varias semanas en una cuenta **Pepperstone Demo**.

---

## Arquitectura del repositorio

```text
fx-pulse-cloud-agent/
├── Dockerfile               # Contenedor Linux listo para Cloud Run / ECS / Railway / VPS
├── .env.example             # Variables de entorno y límites de riesgo (sin secretos)
├── requirements.txt
├── src/
│   ├── config.py            # Configuración validada y bloqueo de seguridad para modo live
│   ├── fx_pair.py           # Convención de pares FX (BUY vs SELL en lenguaje humano)
│   ├── risk_guard.py        # Reglas duras de riesgo, kill switch, spread y tamaño de lote
│   ├── broker_client.py     # Adaptador Dry-Run y base para Pepperstone cTrader Open API
│   ├── notifier.py          # Alertas en español por consola / Telegram
│   └── agent.py             # Ciclo principal del worker en la nube (--once o continuo)
└── tests/
    └── test_agent.py        # Pruebas unitarias de riesgo, kill switch y convención FX
```

---

## Controles de seguridad incluidos

1. **Modo Simulación (`DRY_RUN=true`) por defecto:** No envía órdenes reales al broker mientras pruebas la lógica.
2. **Bloqueo para cuenta real:** Incluso si cambias `EXECUTION_MODE=live`, el agente se niega a arrancar a menos que configures explícitamente `ALLOW_LIVE_TRADING=I_UNDERSTAND_THE_RISKS`.
3. **Stop Loss y Take Profit obligatorios:** Toda orden exige niveles de salida enviados junto con la entrada.
4. **Interruptor de emergencia (*Kill Switch*):** Bloquea nuevas entradas automáticamente si la pérdida diaria alcanza `MAX_DAILY_LOSS_PCT` o si hay 3 errores consecutivos de conexión.
5. **Control de spread, lotes y duplicados:** Rechaza operar si el spread del broker supera `MAX_SPREAD_BPS`, limita el lote a `MAX_LOT_SIZE` y respeta un tiempo de espera (`COOLDOWN_MINUTES`) por par.

---

## Cómo probarlo localmente

```bash
cp .env.example .env
python -m unittest discover -s tests -v
python -m src.agent --once
```

## Cómo desplegarlo en la nube con Docker

```bash
docker build -t fx-pulse-cloud-agent .
docker run --rm --env-file .env fx-pulse-cloud-agent
```

Para conectarlo con **Pepperstone Demo**:
1. Abre una cuenta Demo en Pepperstone eligiendo la plataforma **cTrader**.
2. Registra una aplicación en **cTrader Open API** para obtener `CTRADER_CLIENT_ID`, `CTRADER_CLIENT_SECRET`, `CTRADER_ACCESS_TOKEN` y tu `CTRADER_ACCOUNT_ID` demo.
3. Configura esas credenciales en el gestor de secretos de tu nube (Google Secret Manager, AWS Secrets Manager, Railway/Fly Secrets) y nunca las subas a GitHub.
