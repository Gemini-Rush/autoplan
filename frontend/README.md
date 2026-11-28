# AulaPlan · frontend

Angular 22 con componentes standalone, signals y control de flujo `@if`/`@for`.

```bash
npm install
npx ng serve      # http://localhost:4200, con proxy de /api a http://localhost:8000
npx ng build
```

- `src/app/pages/mis-aulas`: lista de aulas y sesiones con su estado.
- `src/app/pages/acciones`: stepper de 6 pasos (CdkStepper propio) con las tres aprobaciones.
- `src/app/pages/resumen`: indicadores por alumno, por tema y por curso.
- `src/app/pages/examenes`: crear examen desde los PDF del curso.
- `src/app/core/api.service.ts`: todas las llamadas al backend.
- Estilos y tokens del diseño en `src/styles.scss`.
