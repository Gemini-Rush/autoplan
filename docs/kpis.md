# Diccionario de indicadores (KPIs)

Todos se calculan con código (`aulaplan_agent/tools/analytics.py`), nunca con Gemini, y solo sobre resultados con lectura aprobada. Cada indicador muestra su numerador y su denominador. Versión de umbrales: **v1**.

| Clave | Indicador | Numerador / denominador |
|---|---|---|
| `coverage` | Cobertura de evaluación | Alumnos con evidencia suficiente / alumnos registrados |
| `mastery` / `mastery_now` | Dominio | Evaluados con nota ≥ 14 / evaluados válidos |
| `need` / `need_now` | Necesidad de refuerzo | Evaluados con nota < 14 / evaluados válidos |
| `mastery_gain` | Mejora del dominio | Diferencia en puntos porcentuales, mismos alumnos antes y ahora |
| `deficit_overcome` | Superación del déficit | Bajo el umbral antes que lo alcanzan ahora / bajo el umbral antes con seguimiento válido |
| `min_attention` | Atención mínima cubierta | Grupos que reciben su mínimo de minutos / grupos del plan |
| `top_error` | Error más frecuente | Alumnos con ese error / evaluados, primer examen |
| `teacher_corrections` | Correcciones docentes | Hojas en que el docente cambió la lectura de la IA / hojas leídas |

## Categorías

| Categoría | Nota |
|---|---|
| Entendió | 14 a 20 |
| En proceso | 11 a 13 |
| En déficit | 0 a 10 |
| Sin datos | Sin evidencia (hoja ilegible, ausente, sin examen) |

Dominio por habilidad: 70 % o más de aciertos en las preguntas de esa habilidad.

## Reglas

- Al agregar aulas se suman numeradores y denominadores; no se promedian porcentajes.
- La mejora observada no demuestra que la intervención la causó.
- En el CSV institucional se suprimen los conteos con denominador menor de 5.

## Columnas del CSV institucional

`period`, `classroom_code`, `skill_id`, `evaluated_n`, `mastery_n`, `paired_n`, `baseline_mastery_n`, `followup_mastery_n`, `planned_minutes`, `threshold_version`.
