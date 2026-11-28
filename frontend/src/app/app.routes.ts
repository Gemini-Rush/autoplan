import { Routes } from '@angular/router';

export const routes: Routes = [
  { path: '', title: 'Mis aulas · AulaPlan', loadComponent: () => import('./pages/mis-aulas/mis-aulas').then((m) => m.MisAulas) },
  { path: 'sesiones/:id', title: 'Acciones · AulaPlan', loadComponent: () => import('./pages/acciones/acciones').then((m) => m.Acciones) },
  { path: 'acciones', redirectTo: '', pathMatch: 'full' },
  { path: 'resumen', title: 'Resumen · AulaPlan', loadComponent: () => import('./pages/resumen/resumen').then((m) => m.Resumen) },
  { path: 'examenes', title: 'Crear examen · AulaPlan', loadComponent: () => import('./pages/examenes/examenes').then((m) => m.Examenes) },
  { path: '**', redirectTo: '' },
];
