import { Component, computed, effect, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { GROUP_COLORS, Plan, TimelineItem } from '../../../core/models';
import { shortDate } from '../../../shared/format';
import { SessionStore } from '../session.store';

const STATUS: Record<string, string> = { OPTIMAL: 'Óptimo', FEASIBLE: 'Factible (sin probar óptimo)', INFEASIBLE: 'Inviable', UNKNOWN: 'Sin respuesta a tiempo', MODEL_INVALID: 'Modelo inválido' };

@Component({
  selector: 'app-paso-plan',
  imports: [FormsModule],
  templateUrl: './paso-plan.html',
  styleUrl: './pasos.scss',
})
export class PasoPlan {
  readonly store = inject(SessionStore);
  readonly s = this.store.session;
  readonly plans = signal<Plan[]>([]);
  readonly timeline = signal<TimelineItem[]>([]);
  readonly busy = signal(false);
  readonly agentMsg = signal<string | null>(null);
  readonly colors = GROUP_COLORS;
  readonly shortDate = shortDate;
  form = { class_date: '', label: 'Clase de refuerzo 1', duration_minutes: 90, min_minutes: 15, closing_minutes: 10, priority_mode: 'need' };
  pedido = 'Necesito 60 minutos para esta clase. Si no cabe, explícame el conflicto.';

  /** El último intento (válido o no) se muestra; si fue inviable, el plan válido anterior sigue vigente. */
  readonly last = computed(() => this.plans()[0] ?? null);
  readonly vigente = computed(() => this.plans().find((p) => p.valid) ?? null);
  readonly shown = computed(() => (this.last()?.valid ? this.last() : this.vigente()));
  readonly ticks = computed(() => {
    const d = this.shown()?.request.duration_minutes ?? 90;
    const step = d > 60 ? 15 : 5;
    return Array.from({ length: Math.floor(d / step) + 1 }, (_, i) => i * step);
  });
  readonly groupsApproved = computed(() => !!this.s()?.state.approvals['groups']);

  constructor() {
    effect(() => {
      this.store.version();
      if (this.groupsApproved()) this.load();
    });
  }

  async load() {
    try {
      const r = await this.store.api.plans(this.store.id());
      this.plans.set(r.plans);
      this.timeline.set(r.timeline);
      const v = r.plans.find((p) => p.valid);
      if (v) {
        this.form.duration_minutes = v.request.duration_minutes;
        this.form.closing_minutes = v.request.closing_minutes;
        this.form.priority_mode = v.request.priority_mode;
        this.form.class_date = v.class_date ?? '';
        this.form.min_minutes = v.request.groups[0]?.min_minutes ?? 15;
      }
    } catch (e) {
      this.store.fail(e);
    }
  }

  private body() {
    return { ...this.form, class_date: this.form.class_date || null };
  }

  async generar() {
    this.busy.set(true);
    try {
      const p = await this.store.api.createPlan(this.store.id(), this.body());
      this.store.toast(p.status === 'INFEASIBLE' ? 'OR-Tools: inviable. Revisa el conflicto.' : `Plan ${STATUS[p.status].toLowerCase()}: ${p.request.duration_minutes} min.`);
      await this.store.bump();
    } catch (e) {
      this.store.fail(e);
    } finally {
      this.busy.set(false);
    }
  }

  async agente() {
    this.busy.set(true);
    this.agentMsg.set(null);
    try {
      const r = await this.store.api.agentPlan(this.store.id(), { ...this.body(), message: this.pedido });
      this.agentMsg.set(r.message || (r.plan ? 'El agente ejecutó el solver.' : 'El agente no devolvió texto.'));
      await this.store.bump();
    } catch (e) {
      this.agentMsg.set(this.store.fail(e).message);
      await this.store.refresh();
    } finally {
      this.busy.set(false);
    }
  }

  status(p: Plan) {
    return STATUS[p.status] ?? p.status;
  }

  pct(a: number, p: Plan) {
    return (a / p.request.duration_minutes) * 100;
  }

  blocks(p: Plan, gid: number) {
    return p.result.blocks.filter((b) => b.group_id === gid);
  }
}
