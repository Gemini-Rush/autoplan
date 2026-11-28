# AulaPlan

**De la foto del examen al plan de clase por grupos.** AulaPlan corrige, diagnostica, agrupa, crea material y mide la mejora. El docente aprueba cada paso importante.

> Gemini interpreta, recupera y redacta. El código verifica, calcula y optimiza. El docente aprueba.

Monorepo con `frontend/` (Angular) y `backend/` (FastAPI), más el paquete `aulaplan_agent/` con las herramientas del agente.

## Estado real de cada integración

| Integración | Estado | Notas |
|---|---|---|
| Flujo completo (Mis aulas, Acciones en 6 pasos, Resumen, Crear examen) | **Implementada** | Tres aprobaciones, todas deshacibles en cascada. |
| Diagnóstico y KPIs (umbrales 14–20 / 11–13 / 0–10) | **Implementada** | Solo código; cada KPI con numerador y denominador. |
| Grupos (2 a 4, nombre por motivo, arrastrar alumnos) | **Implementada** | `aulaplan_agent/tools/grouping.py`. |
| Plan de tiempo con OR-Tools CP-SAT | **Implementada** | Explica los casos inviables y se valida aparte (`validate_schedule`). |
| Calidad de imagen con OpenCV (nitidez, luz, QR, banda de nombre) | **Implementada** | `backend/app/preprocess/quality.py`. |
| RAG sobre los PDF de la sesión con página citada | **Implementada (léxica)** | TF-IDF sin clave. Con `GEMINI_API_KEY` usa embeddings de Gemini. |
| Exportación CSV para el informe institucional | **Implementada** | Agregada, sin nombres, con supresión de grupos menores de 5. |
| Lectura de fotos con Gemini (multimodal + JSON con esquema) | **Requiere `GEMINI_API_KEY`** | Sin clave, el endpoint responde 503 con el motivo. No se inventan lecturas. |
| Material con Gemini (fichas, examen, infografía, audio TTS) | **Requiere `GEMINI_API_KEY`** | Las citas a fragmentos no recuperados se descartan. |
| Agente con function calling (`optimize_schedule`, `search_material`) | **Requiere `GEMINI_API_KEY`** | Los eventos del panel «Actividad del agente» son reales; no se simulan. |
| Agent Platform (agente remoto) | **Por comprobar** | `RemoteAgentClient` es un stub que falla con un mensaje claro. |
| Gemini Enterprise (informe institucional) | **Por comprobar** | Ver `enterprise/`: instrucciones, diccionario y CSV de ejemplo. |
| Quechua, aimara, braille; vista dirección/UGEL | **Futura** | Fuera de alcance. |

Los datos de demo (`data/demo_dataset.json`) son **ficticios** y se marcan con `source = demo_dataset`. Las lecturas de demo nunca se presentan como lecturas de Gemini.

## Cómo correrlo

Requisitos: Python 3.11+ y Node 20+.

```bash
make install          # venv del backend + npm install
cp .env.example backend/.env   # y pon tu GEMINI_API_KEY (opcional)
make seed             # carga 4 aulas de demo (borra la BD local)
make backend          # http://localhost:8000  (docs en /docs)
make frontend         # http://localhost:4200  (proxy /api → :8000)
make test             # pruebas del backend
```

Sin `make`, los comandos equivalentes están en el `Makefile`.

### Aulas de demo

| Aula | Alumnos | Dónde está |
|---|---|---|
| 3.° B · Fracciones | 18 | Paso 3: grupos por aprobar. Incluye 2 alumnos sin nota. |
| 5.° C · Ecuaciones | 20 | Paso 2: lectura con hojas dudosas por revisar. |
| 4.° A · Áreas | 22 | Paso 6: seguimiento. |
| 1.° B · Tendencia central | 19 | Ciclo cerrado, con antes y ahora. |

## Estructura

```text
aulaplan/
├── frontend/          Angular 22 (signals, CDK stepper, cdkDropList, Material dialog/snackbar)
├── backend/           FastAPI + SQLAlchemy (SQLite)
│   ├── app/api/       sesiones, grupos, plan, material, seguimiento, resumen, exámenes
│   ├── app/preprocess OpenCV y extracción de PDF
│   ├── app/files      PDF, Word, PNG/JPG, TXT
│   └── tests/
├── aulaplan_agent/    agente, prompts versionados, esquemas y herramientas
├── data/              dataset y PDF de demo (ficticios)
├── docs/              arquitectura, contratos, KPIs, privacidad
├── enterprise/        material para Gemini Enterprise (por comprobar)
├── evaluation/        casos de prueba y resultados medidos
├── deployment/        notas de despliegue sin secretos
└── scripts/           seed y generación de PDF de demo
```

## Reglas que el código hace cumplir

- A Gemini solo van **códigos de alumno**; los nombres viven en una tabla aparte y nunca salen del servidor.
- Sin evidencia, el alumno queda en **«sin datos»**: no cuenta en promedios ni grupos.
- Toda salida de Gemini se valida contra un esquema JSON antes de guardarse.
- Las descargas de material y exámenes solo se activan después de aprobarlos.
- La mejora observada entre exámenes no demuestra que la intervención la causó, y la interfaz lo dice.
