# Arquitectura

```mermaid
flowchart LR
    UI["Angular (frontend/)"] -->|/api JSON| API["FastAPI (backend/app)"]
    API --> DB[("SQLite")]
    API --> PRE["OpenCV + pypdf (preprocess)"]
    API --> AG["aulaplan_agent"]
    AG --> T1["correction · grouping · analytics · feedback (código)"]
    AG --> T2["optimizer (OR-Tools CP-SAT)"]
    AG --> T3["retrieval (RAG con página)"]
    AG --> GEM["Gemini (solo desde el servidor)"]
```

## Responsabilidades

| Capa | Hace | No hace |
|---|---|---|
| Gemini | Lee la foto (JSON con esquema), redacta material, decide qué herramienta llamar | Calcular notas, KPIs, grupos ni tiempos |
| Código | Corrige contra la clave, categoriza, agrupa, optimiza, valida, calcula KPIs | Inventar contenido |
| Docente | Aprueba lectura, grupos y material; puede deshacer todo | — |

## Estado de la sesión

El paso actual se **deriva** de las aprobaciones activas (`services.session_state`), no se guarda aparte. Deshacer una aprobación invalida en cascada lo que dependía de ella: lectura → grupos → material → seguimiento, y los planes quedan `valid = false`.

## Agente

`aulaplan_agent/agent.py` usa function calling real con dos herramientas: `optimize_schedule` y `search_material`. Si el plan es inviable, el agente explica el conflicto y pide autorización (`needs_authorization`) antes de cambiar condiciones. Cada llamada se guarda como `AgentEvent` y se muestra en «Actividad del agente».

`backend/app/agent_client.py` elige entre el cliente local y el remoto (Agent Platform, **por comprobar**). Al remoto se le enviaría un paquete de sesión por valor (md §13.1).

## Privacidad

- `StudentIdentity` guarda los nombres; a Gemini solo van códigos.
- La foto se prepara con una banda de nombre enmascarada antes de enviarla.
- El CSV institucional es agregado y suprime conteos con denominador menor de 5.
