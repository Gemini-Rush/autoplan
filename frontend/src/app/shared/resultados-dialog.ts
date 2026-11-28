import { Component, computed, inject, signal } from '@angular/core';
import { MAT_DIALOG_DATA, MatDialogModule } from '@angular/material/dialog';
import { ApiService, apiError } from '../core/api.service';
import { StudentRow } from '../core/models';
import { signed } from './format';

/** Resultados por grupo: diálogo amplio con la columna «Qué le falta o qué logró». */
@Component({
  selector: 'app-resultados-dialog',
  imports: [MatDialogModule],
  template: `
    <h2 mat-dialog-title>Resultados · {{ data.title }}</h2>
    <mat-dialog-content>
      @if (error()) { <div class="notice bad">{{ error() }}</div> }
      <div class="scroll-x">
        <table class="tbl" aria-label="Resultados por alumno">
          <thead><tr><th>Código</th><th>Nombre</th><th>Nota</th><th>Estado</th><th>Qué le falta o qué logró</th></tr></thead>
          <tbody>
            @for (r of rows(); track r.code) {
              <tr [class.missing]="r.category === 'sin_datos'">
                <td class="bold">{{ r.code }}</td><td>{{ r.name }}</td>
                <td>{{ (r.now ?? r.before) ?? '—' }}@if (r.delta != null) { <span class="xs muted"> ({{ signed(r.delta) }})</span> }</td>
                <td><span class="chip" [class]="r.category">{{ r.category_label }}</span></td>
                <td class="small">{{ r.feedback }}</td>
              </tr>
            }
          </tbody>
        </table>
      </div>
      <p class="xs muted" style="margin-top: 10px">Calculado con código sobre la lectura aprobada. «Sin datos» no recibe nota inventada.</p>
    </mat-dialog-content>
    <mat-dialog-actions align="end"><button class="b ghost" mat-dialog-close>Cerrar</button></mat-dialog-actions>
  `,
})
export class ResultadosDialog {
  readonly data = inject<{ sessionId: number; groupId: number | null; title: string }>(MAT_DIALOG_DATA);
  private api = inject(ApiService);
  readonly all = signal<StudentRow[]>([]);
  readonly error = signal<string | null>(null);
  readonly rows = computed(() => (this.data.groupId == null ? this.all() : this.all().filter((r) => r.group_id === this.data.groupId)));
  readonly signed = signed;

  constructor() {
    this.api.diagnosis(this.data.sessionId).then((r) => this.all.set(r.students)).catch((e) => this.error.set(apiError(e).message));
  }
}
