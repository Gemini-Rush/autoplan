import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { Router } from '@angular/router';
import { ApiService, apiError } from '../../core/api.service';
import { Classroom } from '../../core/models';

/** Diálogo para crear un aula (con alumnos por código) o una sesión nueva. */
@Component({
  selector: 'app-nueva-dialog',
  imports: [FormsModule, MatDialogModule],
  template: `
    <h2 mat-dialog-title>{{ data.modo === 'aula' ? 'Nueva aula' : 'Nueva sesión' }}</h2>
    <mat-dialog-content class="stack">
      @if (data.modo === 'aula') {
        <div class="row">
          <label class="lbl grow">Nombre<input class="fld" [(ngModel)]="nombre" placeholder="3.° B" /></label>
          <label class="lbl" style="width: 120px">Código<input class="fld" [(ngModel)]="codigo" placeholder="3B" /></label>
        </div>
        <div class="row">
          <label class="lbl grow">Curso<input class="fld" [(ngModel)]="curso" placeholder="Matemática" /></label>
          <label class="lbl" style="width: 160px">Turno
            <select class="fld" [(ngModel)]="turno"><option>Mañana</option><option>Tarde</option></select>
          </label>
        </div>
        <label class="lbl">Alumnos: una línea por alumno, «código, nombre»
          <textarea class="fld" rows="6" [(ngModel)]="alumnos" placeholder="AL-01, Valeria Quispe"></textarea>
        </label>
        <p class="xs muted">Los nombres se guardan solo en el servidor. A Gemini solo le llegan los códigos.</p>
      } @else {
        <label class="lbl">Aula
          <select class="fld" [(ngModel)]="aulaId">
            @for (a of data.aulas; track a.id) { <option [ngValue]="a.id">{{ a.name }} · {{ a.course }}</option> }
          </select>
        </label>
        <label class="lbl">Tema de la sesión<input class="fld" [(ngModel)]="tema" placeholder="Fracciones: suma con distinto denominador" /></label>
        <label class="lbl">Fecha del examen<input class="fld" type="date" [(ngModel)]="fecha" /></label>
        <label class="lbl">Habilidades: una por línea, «CÓDIGO, nombre»
          <textarea class="fld" rows="4" [(ngModel)]="habilidades" placeholder="FRAC_SUMA, Suma con distinto denominador"></textarea>
        </label>
      }
      @if (error()) { <div class="notice bad" role="alert">{{ error() }}</div> }
    </mat-dialog-content>
    <mat-dialog-actions align="end">
      <button class="b ghost" mat-dialog-close>Cancelar</button>
      <button class="b primary" (click)="guardar()" [attr.aria-disabled]="busy()">{{ busy() ? 'Guardando…' : 'Crear' }}</button>
    </mat-dialog-actions>
  `,
})
export class NuevaDialog {
  readonly data = inject<{ modo: 'aula' | 'sesion'; aulas: Classroom[] }>(MAT_DIALOG_DATA);
  private ref = inject(MatDialogRef<NuevaDialog>);
  private api = inject(ApiService);
  private router = inject(Router);
  readonly error = signal<string | null>(null);
  readonly busy = signal(false);
  nombre = '';
  codigo = '';
  curso = '';
  turno = 'Mañana';
  alumnos = '';
  aulaId = this.data.aulas[0]?.id;
  tema = '';
  fecha = new Date().toISOString().slice(0, 10);
  habilidades = '';

  private pares(txt: string) {
    return txt.split('\n').map((l) => l.split(',').map((x) => x.trim())).filter((p) => p[0] && p[1]);
  }

  async guardar() {
    if (this.busy()) return;
    this.busy.set(true);
    try {
      if (this.data.modo === 'aula') {
        const students = this.pares(this.alumnos).map(([code, name]) => ({ code, name }));
        await this.api.createClassroom({ code: this.codigo, name: this.nombre, course: this.curso, shift: this.turno, students });
        this.ref.close(true);
      } else {
        const skills = this.pares(this.habilidades).map(([code, name]) => ({ code: code.toUpperCase(), name }));
        const s = await this.api.createSession(this.aulaId, { topic: this.tema, exam_date: this.fecha, skills });
        this.ref.close(true);
        this.router.navigate(['/sesiones', s.id]);
      }
    } catch (e) {
      this.error.set(apiError(e).message);
    } finally {
      this.busy.set(false);
    }
  }
}
