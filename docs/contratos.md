# Contratos de la API

Todas las rutas cuelgan de `/api`. La documentación interactiva está en `http://localhost:8000/docs`.

| Método | Ruta | Archivo |
|---|---|---|
| GET | `/health` | `classrooms.py` |
| GET | `/classrooms` | `classrooms.py` |
| POST | `/classrooms` | `classrooms.py` |
| GET | `/classrooms/{cid}/students` | `classrooms.py` |
| POST | `/classrooms/{cid}/sessions` | `classrooms.py` |
| GET | `/exams` | `exams.py` |
| GET | `/classrooms/{cid}/documents` | `exams.py` |
| POST | `/exams/generate` | `exams.py` |
| PATCH | `/exams/{eid}` | `exams.py` |
| POST | `/exams/{eid}/approve` | `exams.py` |
| DELETE | `/exams/{eid}/approve` | `exams.py` |
| POST | `/exams/{eid}/duplicate` | `exams.py` |
| GET | `/exams/{eid}/download` | `exams.py` |
| GET | `/sessions/{sid}/followup` | `followup.py` |
| POST | `/sessions/{sid}/followup/{gid}/approve-high` | `followup.py` |
| POST | `/sessions/{sid}/followup/{gid}/approve-reading` | `followup.py` |
| POST | `/sessions/{sid}/followup/{gid}/approve-results` | `followup.py` |
| POST | `/sessions/{sid}/new-cycle` | `followup.py` |
| GET | `/sessions/{sid}/groups` | `groups.py` |
| POST | `/sessions/{sid}/groups/propose` | `groups.py` |
| PUT | `/sessions/{sid}/groups` | `groups.py` |
| POST | `/sessions/{sid}/materials` | `materials.py` |
| GET | `/sessions/{sid}/materials` | `materials.py` |
| PATCH | `/materials/{mid}` | `materials.py` |
| POST | `/materials/{mid}/approve` | `materials.py` |
| DELETE | `/materials/{mid}/approve` | `materials.py` |
| GET | `/materials/{mid}/download` | `materials.py` |
| POST | `/sessions/{sid}/plans` | `plan.py` |
| GET | `/sessions/{sid}/plans` | `plan.py` |
| POST | `/sessions/{sid}/agent/plan` | `plan.py` |
| GET | `/sessions/{sid}` | `sessions.py` |
| PATCH | `/sessions/{sid}` | `sessions.py` |
| PUT | `/sessions/{sid}/key` | `sessions.py` |
| POST | `/sessions/{sid}/uploads` | `sessions.py` |
| GET | `/sessions/{sid}/sheets` | `sessions.py` |
| PATCH | `/sheets/{sheet_id}` | `sessions.py` |
| GET | `/sheets/{sheet_id}/image` | `sessions.py` |
| PUT | `/sheets/{sheet_id}/responses` | `sessions.py` |
| POST | `/sessions/{sid}/read` | `sessions.py` |
| POST | `/sessions/{sid}/approvals/{kind}` | `sessions.py` |
| DELETE | `/sessions/{sid}/approvals/{kind}` | `sessions.py` |
| POST | `/sessions/{sid}/skip-reinforcement` | `sessions.py` |
| DELETE | `/sessions/{sid}/skip-reinforcement` | `sessions.py` |
| GET | `/sessions/{sid}/events` | `sessions.py` |
| GET | `/sessions/{sid}/diagnosis` | `sessions.py` |
| GET | `/sessions/{sid}/summary` | `summary.py` |
| GET | `/summary/courses` | `summary.py` |
| GET | `/sessions/{sid}/export.csv` | `summary.py` |

## Contratos del agente

Los esquemas Pydantic de `aulaplan_agent/schemas.py` son el contrato entre el backend y las herramientas: `SheetReading`, `ScheduleRequest`/`ScheduleResult`, `RetrievalResult`, `MaterialContent`, `AgentEventOut`. Las salidas de Gemini se piden con `response_schema` y se vuelven a validar con Pydantic; un campo inválido produce `GeminiInvalidOutput` y no se guarda nada.

## Errores

- `503`: Gemini no está configurado o no respondió. El mensaje dice el motivo real.
- `409`: falta una aprobación previa o datos (por ejemplo, PDF de la sesión).
- `422`: el cuerpo no cumple el esquema.
