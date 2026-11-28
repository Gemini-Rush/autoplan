import { Component, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { Router } from '@angular/router';
import { ApiService, apiError } from '../../core/api.service';
import { CATEGORY_LABEL, Category, Classroom, CourseRow, Summary } from '../../core/models';
import { download, signed } from '../../shared/format';

type Vista = 'alumno' | 'tema' | 'curso';

@Component({
  selector: 'app-resumen',
  templateUrl: './resumen.html',
  styleUrl: './resumen.scss',
})
export class Resumen {
  readonly sesion = input<string | undefined>();
  private api = inject(ApiService);
  private router = inject(Router);
  readonly aulas = signal<Classroom[]>([]);
  readonly sid = signal<number | null>(null);
  readonly data = signal<Summary | null>(null);
  readonly courses = signal<{ rows: CourseRow[]; total: Record<string, number> | null } | null>(null);
  readonly error = signal<string | null>(null);
  readonly vista = signal<Vista>('alumno');
  readonly fg = signal('todos');
  readonly fe = signal('todos');
  readonly sel = signal<string | null>(null);
  readonly exportado = signal(false);
  readonly signed = signed;
  readonly catLabel = CATEGORY_LABEL;
  readonly cats: Category[] = ['entendio', 'en_proceso', 'en_deficit', 'sin_datos'];
  readonly catColor: Record<Category, string> = { entendio: '#0B6B5D', en_proceso: '#C98A1B', en_deficit: '#A33A24', sin_datos: '#9A8F80' };

  readonly aula = computed(() => this.aulas().find((c) => c.sessions.some((s) => s.id === this.sid())) ?? null);
  readonly filas = computed(() => (this.data()?.students ?? []).filter((r) =>
    (this.fg() === 'todos' || String(r.group_id ?? -1) === this.fg()) && (this.fe() === 'todos' || r.category === this.fe())));
  readonly det = computed(() => {
    const st = this.data()?.students ?? [];
    return st.find((r) => r.code === this.sel()) ?? st.find((r) => r.category === 'en_deficit') ?? st[0] ?? null;
  });
  readonly dist = computed(() => {
    const d = this.data()?.distribution;
    if (!d) return [];
    return this.cats.map((c) => ({ c, n: d[c] ?? 0 }));
  });
  readonly distTxt = computed(() => this.dist().map((d) => `${d.n} ${this.catLabel[d.c].toLowerCase()}`).join(' · '));

  constructor() {
    this.api.classrooms().then((a) => {
      this.aulas.set(a);
      if (this.sid() == null) {
        const first = a.flatMap((c) => c.sessions)[0];
        if (first) this.setSession(first.id);
      }
    }).catch((e) => this.error.set(apiError(e).message));
    this.api.courses().then((c) => this.courses.set(c)).catch(() => undefined);
    effect(() => {
      const q = this.sesion();
      if (q) untracked(() => this.setSession(Number(q), false));
    });
  }

  async setSession(id: number, nav = true) {
    if (this.sid() === id && this.data()) return;
    this.sid.set(id);
    this.sel.set(null);
    this.exportado.set(false);
    if (nav) this.router.navigate([], { queryParams: { sesion: id }, replaceUrl: true });
    try {
      this.data.set(await this.api.summary(id));
      this.error.set(null);
    } catch (e) {
      this.error.set(apiError(e).message);
    }
  }

  setAula(cid: string) {
    const c = this.aulas().find((x) => x.id === Number(cid));
    if (c?.sessions[0]) this.setSession(c.sessions[0].id);
  }

  limpiar() {
    this.fg.set('todos');
    this.fe.set('todos');
  }

  exportar() {
    const id = this.sid();
    if (!id) return;
    download(this.api.exportUrl(id));
    this.exportado.set(true);
  }

  pct(a: number | null | undefined, b: number | null | undefined) {
    return a != null && b ? Math.round((a / b) * 100) : null;
  }

  frac(a: number | null | undefined, b: number | null | undefined) {
    const p = this.pct(a, b);
    return p == null ? 'Pendiente' : `${p}% (${a}/${b})`;
  }

  gain(r: CourseRow) {
    if (r.mastery_now == null || !r.paired) return '—';
    const d = (this.pct(r.mastery_now, r.paired) ?? 0) - (this.pct(r.mastery_before, r.paired) ?? 0);
    return (d >= 0 ? '+' : '') + d + ' pp';
  }

  kpiColor(key: string) {
    return ['need_now', 'top_error'].includes(key) ? 'var(--bad-fg)' : ['mastery_now', 'mastery_gain'].includes(key) ? 'var(--primary-dark)' : 'var(--ink)';
  }

  skillBar(p: number) {
    return p >= 70 ? '#0B6B5D' : p >= 55 ? '#C98A1B' : '#A33A24';
  }

  skillKeys(r: Record<string, number> | null | undefined) {
    return r ? Object.keys(r) : [];
  }
}
