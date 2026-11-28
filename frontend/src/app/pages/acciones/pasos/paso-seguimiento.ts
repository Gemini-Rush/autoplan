import { Component, computed, effect, inject, signal } from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { FollowupGroup, GROUP_COLORS, Sheet } from '../../../core/models';
import { signed } from '../../../shared/format';
import { SessionStore } from '../session.store';

@Component({
  selector: 'app-paso-seguimiento',
  imports: [RouterLink],
  templateUrl: './paso-seguimiento.html',
  styleUrl: './pasos.scss',
})
export class PasoSeguimiento {
  readonly store = inject(SessionStore);
  private router = inject(Router);
  readonly s = this.store.session;
  readonly groups = signal<FollowupGroup[]>([]);
  readonly closed = signal(false);
  readonly gi = signal(0);
  readonly sp = signal(1);
  readonly sheets = signal<Sheet[]>([]);
  readonly errorTypes = signal<Record<string, string>>({});
  readonly blockers = signal<string[]>([]);
  readonly busy = signal(false);
  readonly colors = GROUP_COLORS;
  readonly signed = signed;

  readonly g = computed(() => this.groups()[this.gi()] ?? null);
  readonly items = computed(() => this.sheets().flatMap((s) => s.responses));
  readonly approvedItems = computed(() => this.items().filter((r) => r.item_approved).length);
  readonly order: Record<string, number> = { 'Sin datos': 0, Baja: 1, Media: 2, Alta: 3 };
  readonly sorted = computed(() => [...this.sheets()].sort((a, b) => (this.order[a.confidence ?? 'Sin datos'] ?? 0) - (this.order[b.confidence ?? 'Sin datos'] ?? 0)));
  readonly prompts = computed(() => Object.fromEntries((this.s()?.questions ?? []).map((q) => [q.number, q.prompt])));

  constructor() {
    effect(() => {
      this.store.version();
      if (this.s()?.state.approvals['groups']) this.load();
    });
  }

  async load() {
    try {
      const r = await this.store.api.followup(this.store.id());
      this.groups.set(r.groups);
      this.closed.set(r.closed);
      await this.loadSheets();
    } catch (e) {
      this.store.fail(e);
    }
  }

  async loadSheets() {
    const g = this.g();
    if (!g) return;
    const r = await this.store.api.sheets(this.store.id(), 'followup', g.id);
    this.sheets.set(r.sheets);
    this.errorTypes.set(r.error_types);
  }

  pickGroup(i: number) {
    this.gi.set(i);
    this.sp.set(1);
    this.blockers.set([]);
    this.loadSheets();
  }

  goSub(k: number) {
    if (k === 3 && !this.g()?.reading_approved) return;
    this.sp.set(k);
  }

  async subir(ev: Event) {
    const input = ev.target as HTMLInputElement;
    const g = this.g();
    if (!input.files?.length || !g) return;
    this.busy.set(true);
    try {
      await this.store.api.upload(this.store.id(), 'followup', Array.from(input.files), g.id);
      this.store.toast('Hojas del seguimiento subidas.');
      await this.load();
    } catch (e) {
      this.store.fail(e);
    } finally {
      this.busy.set(false);
      input.value = '';
    }
  }

  async leer() {
    this.busy.set(true);
    try {
      const r = await this.store.api.read(this.store.id(), 'followup');
      this.store.toast(`Gemini leyó ${r.read} hojas del seguimiento.`);
      await this.load();
      await this.store.refresh();
    } catch (e) {
      this.store.fail(e);
      await this.store.refresh();
    } finally {
      this.busy.set(false);
    }
  }

  async toggleItem(sh: Sheet, q: number, on: boolean) {
    try {
      await this.store.api.editResponses(sh.id, [{ question_number: q, item_approved: on }]);
      await this.loadSheets();
    } catch (e) {
      this.store.fail(e);
    }
  }

  async corregir(sh: Sheet, q: number, field: 'answer' | 'procedure_type', v: string) {
    try {
      await this.store.api.editResponses(sh.id, [{ question_number: q, [field]: v }]);
      await this.loadSheets();
    } catch (e) {
      this.store.fail(e);
    }
  }

  async aprobarAltas() {
    const g = this.g();
    if (!g) return;
    const r = await this.store.api.approveHigh(this.store.id(), g.id);
    this.store.toast(`${r.approved_items} ejercicios de confianza alta aprobados.`);
    await this.loadSheets();
  }

  async aprobarLectura() {
    const g = this.g();
    if (!g) return;
    try {
      const r = await this.store.api.approveFollowupReading(this.store.id(), g.id);
      this.groups.set(r.groups);
      this.blockers.set([]);
      this.sp.set(3);
      this.store.toast('Lectura del grupo aprobada.', { undo: () => this.store.undo(`followup_reading:${g.id}`) });
      await this.store.refresh();
    } catch (e) {
      this.blockers.set(this.store.fail(e).blockers);
    }
  }

  async aprobarResultados() {
    const g = this.g();
    if (!g) return;
    try {
      const r = await this.store.api.approveFollowupResults(this.store.id(), g.id);
      this.groups.set(r.groups);
      this.store.toast('Resultados del grupo aprobados.', { undo: () => this.store.undo(`followup_results:${g.id}`) });
      await this.store.bump();
    } catch (e) {
      this.store.fail(e);
    }
  }

  async nuevoCiclo() {
    try {
      const s = await this.store.api.newCycle(this.store.id());
      this.router.navigate(['/sesiones', s.id]);
    } catch (e) {
      this.store.fail(e);
    }
  }

  est(g: FollowupGroup) {
    return g.results_approved ? '✓ Resultados aprobados' : g.reading_approved ? 'Lectura aprobada · ver resultados' : g.sheets ? `${g.sheets} de ${g.members} hojas` : 'Por evaluar';
  }
}
