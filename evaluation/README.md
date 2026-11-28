# Evaluación

## Lo que ya se mide con pruebas automáticas

`make test` corre 16 pruebas en `backend/tests/`:

| Caso (md §22) | Prueba |
|---|---|
| Corrección contra la clave y redondeo | `test_tools.py` |
| Umbrales 14 / 11 y «sin datos» | `test_tools.py` |
| Grupos sin duplicados, 2 a 4 | `test_tools.py`, `test_api.py` |
| Plan factible y validado aparte | `test_tools.py` |
| Plan inviable con explicación | `test_tools.py`, `test_api.py` |
| Un plan inviable no invalida el plan válido anterior | `test_api.py` |
| Citas RAG solo a fragmentos recuperados | `test_tools.py` |
| Aritmética del material verificada | `test_tools.py` |
| KPIs agregados por suma de numeradores | `test_tools.py` |
| Aprobaciones y deshacer en cascada | `test_api.py` |
| Sin Gemini: 503 y nada inventado | `test_api.py` |

## Lo que falta medir (necesita `GEMINI_API_KEY` y fotos reales)

- Exactitud de extracción de la lectura frente a un ground truth revisado por un docente.
- Clasificación de errores frente a etiquetas revisadas.
- Calidad de recuperación (fragmento pertinente con su página).
- Éxito de las llamadas a herramientas y latencia del agente.

Guarda aquí el ground truth (`ground_truth/*.json`) y los resultados medidos (`resultados/*.md`). Reporta los resultados reales, aunque sean limitados.
