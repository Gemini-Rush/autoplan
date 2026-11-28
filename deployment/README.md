# Despliegue

Sin secretos en el repositorio: la clave va en variables de entorno.

## Local

Ver el README de la raíz (`make install`, `make seed`, `make backend`, `make frontend`).

## Servidor (propuesta, no comprobada)

- **Backend:** `uvicorn app.main:app --host 0.0.0.0 --port 8000` desde `backend/`, con `GEMINI_API_KEY` y `CORS_ORIGINS` en el entorno. El servidor no guarda estado en memoria; el estado vive en la base de datos y en `STORAGE_DIR`.
- **Frontend:** `npx ng build` y servir `frontend/dist/frontend/browser` como sitio estático, con `/api` redirigido al backend.
- **Base de datos:** SQLite sirve para la demo. Para varias instancias, cambiar `DATABASE_URL` a PostgreSQL.
- **Agent Platform:** poner `AGENT_MODE=remote` y `REMOTE_AGENT_URL` cuando el despliegue remoto esté comprobado. Hoy el cliente remoto falla con un mensaje claro.
