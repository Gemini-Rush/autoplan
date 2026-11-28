# Informe institucional con Gemini Enterprise (por comprobar)

Esta integración **no está comprobada**: depende de que la institución tenga Gemini Enterprise habilitado y permisos para cargar archivos. AulaPlan solo prepara la exportación.

## Qué contiene esta carpeta

- `ejemplo_kpis_1B.csv`: exportación real del aula de demo 1.° B (botón «Exportar informe institucional» en Resumen). Agregada por habilidad, sin nombres, fotos ni registros individuales.
- `diccionario_kpis.md`: definición de cada indicador y de cada columna.
- `instrucciones.md`: instrucción propuesta para el asistente.

## Flujo

1. El docente exporta el CSV desde Resumen.
2. El coordinador lo carga en Gemini Enterprise junto con el diccionario. Es una transferencia manual, no una sincronización.
3. Gemini Enterprise prepara un borrador de informe.
4. El coordinador revisa el borrador antes de enviarlo a dirección.
