import { Component, computed, inject, signal } from '@angular/core';
import { MatDialog } from '@angular/material/dialog';
import { RouterLink } from '@angular/router';
import { ApiService, apiError } from '../../core/api.service';
import { Classroom, SessionSummaryItem } from '../../core/models';
import { shortDate } from '../../shared/format';
import { NuevaDialog } from './nueva-dialog';

const PASOS = ['Subir', 'Lectura', 'Grupos', 'Tiempo', 'Material', 'Seguimiento'];
type Agrupar = 'ninguno' | 'estado' | 'turno';

interface AulaVista {
  c: Classroom;
  sel: SessionSummaryItem;
  dots: { nombre: string; fecha: string; done: boolean; cur: boolean; k: number }[];
  cta: { label: string; link: unknown[]; query?: Record<string, number> };
  estado: string;
  chip: 'warn' | 'ok' | 'blue';
}

@Component({
  selector: 'app-mis-aulas',
  imports: [RouterLink],
  templateUrl: './mis-aulas.html',
  styleUrl: './mis-aulas.scss',
})
export class MisAulas {
  private api = inject(ApiService);
  private dialog = inject(MatDialog);
  readonly aulas = signal<Classroom[]>([]);
  readonly error = signal<string | null>(null);
  readonly loading = signal(true);
  readonly agrupar = signal<Agrupar>('ninguno');
  readonly selSes = signal<Record<number, number>>({});
  readonly agrOpts: [Agrupar, string][] = [['ninguno', 'Sin agrupar'], ['estado', 'Estado'], ['turno', 'Turno']];

  readonly vistas = computed<AulaVista[]>(() =>
    this.aulas().filter((c) => c.sessions.length).map((c) => {
      const idx = Math.min(this.selSes()[c.id] ?? 0, c.sessions.length - 1);
      const sel = c.sessions[idx];
      const st = sel.state;
      const dots = PASOS.map((nombre, i) => {
        const k = i + 1;
        const done = k < st.step;
        const cur = k === st.step;
        return { nombre, k, done, cur, fecha: st.step_dates[String(k)] ? shortDate(st.step_dates[String(k)]) : cur ? 'Hoy' : 'Pendiente' };
      });
      const ctas: Record<number, string> = { 1: 'Subir exámenes', 2: 'Revisar lectura', 3: 'Continuar: revisar grupos', 4: 'Continuar: plan de tiempo', 5: 'Continuar: crear material', 6: 'Ir al seguimiento' };
      const cta = st.step === 7
        ? { label: 'Ver comparación', link: ['/resumen'], query: { sesion: sel.id } }
        : { label: ctas[st.step], link: ['/sesiones', sel.id] };
      return { c, sel, dots, cta, estado: st.status_label, chip: st.waiting_approval ? 'warn' : st.step === 7 ? 'ok' : 'blue' };
    }),
  );

  readonly grupos = computed(() => {
    const vs = this.vistas();
    const a = this.agrupar();
    if (a === 'ninguno') return [{ titulo: '', aulas: vs }];
    const key = (v: AulaVista) => (a === 'estado' ? v.estado : 'Turno ' + v.c.shift.toLowerCase());
    return [...new Set(vs.map(key))].map((t) => ({ titulo: t, aulas: vs.filter((v) => key(v) === t) }));
  });

  constructor() {
    this.load();
  }

  async load() {
    try {
      this.aulas.set(await this.api.classrooms());
      this.error.set(null);
    } catch (e) {
      this.error.set(apiError(e).message);
    } finally {
      this.loading.set(false);
    }
  }

  pick(cid: number, i: number) {
    this.selSes.update((m) => ({ ...m, [cid]: i }));
  }

  nueva(modo: 'aula' | 'sesion') {
    this.dialog.open(NuevaDialog, { data: { modo, aulas: this.aulas() }, width: '560px', ariaModal: true })
      .afterClosed().subscribe((ok) => ok && this.load());
  }

  link(s: SessionSummaryItem) {
    return s.state.step === 7 ? ['/resumen'] : ['/sesiones', s.id];
  }
}
