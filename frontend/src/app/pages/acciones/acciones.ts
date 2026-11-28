import { CdkStep } from '@angular/cdk/stepper';
import { Component, computed, effect, inject, input, numberAttribute, untracked, viewChild } from '@angular/core';
import { MatExpansionModule } from '@angular/material/expansion';
import { RouterLink } from '@angular/router';
import { AulaStepper, StepMeta } from './aula-stepper';
import { PasoGrupos } from './pasos/paso-grupos';
import { PasoLectura } from './pasos/paso-lectura';
import { PasoMaterial } from './pasos/paso-material';
import { PasoPlan } from './pasos/paso-plan';
import { PasoSeguimiento } from './pasos/paso-seguimiento';
import { PasoSubir } from './pasos/paso-subir';
import { SessionStore } from './session.store';
import { AgentActivity } from '../../shared/agent-activity';

const NOMBRES = ['Subir', 'Revisar lectura', 'Grupos', 'Plan de refuerzo', 'Material', 'Seguimiento'];
const APR: Record<number, [string, string]> = { 2: ['Aprobación 1', 'reading'], 3: ['Aprobación 2', 'groups'], 5: ['Aprobación 3', 'material'] };
const SIGUE: Record<number, string> = { 1: 'Siguiente: revisar lectura', 2: 'Siguiente: grupos', 3: 'Siguiente: plan de refuerzo', 4: 'Siguiente: material', 5: 'Siguiente: seguimiento' };

@Component({
  selector: 'app-acciones',
  imports: [RouterLink, CdkStep, AulaStepper, MatExpansionModule, PasoSubir, PasoLectura, PasoGrupos, PasoPlan, PasoMaterial,
    PasoSeguimiento, AgentActivity],
  providers: [SessionStore],
  templateUrl: './acciones.html',
})
export class Acciones {
  readonly id = input.required({ transform: numberAttribute });
  readonly store = inject(SessionStore);
  readonly stepper = viewChild(AulaStepper);
  private positioned = false;

  readonly s = this.store.session;
  readonly maxIndex = computed(() => {
    const s = this.s();
    if (!s) return 0;
    if (s.skipped_reinforcement) return 2;
    return Math.min(s.state.max_step, 6) - 1;
  });
  readonly meta = computed<StepMeta[]>(() => {
    const s = this.s();
    const step = s?.state.step ?? 1;
    const ap = s?.state.approvals ?? {};
    const om = !!s?.skipped_reinforcement;
    return NOMBRES.map((title, i) => {
      const k = i + 1;
      const ok = k < step;
      const a = APR[k];
      if (om && k >= 4) return { title, tag: 'Omitido', tagWarn: false, mark: '–', done: false };
      const tag = a ? (ap[a[1]] ? 'Aprobada' : a[0]) : ok ? 'Listo' : ' ';
      return { title, tag, tagWarn: !!a && !ap[a[1]], mark: ok ? '✓' : String(k), done: ok };
    });
  });

  constructor() {
    effect(() => {
      const id = this.id();
      untracked(() => {
        this.positioned = false;
        this.store.load(id);
      });
    });
    effect(() => {
      const s = this.s();
      const st = this.stepper();
      if (s && st && !this.positioned) {
        this.positioned = true;
        queueMicrotask(() => (st.selectedIndex = Math.min(s.state.step, 6) - 1));
      }
    });
  }

  get idx() {
    return this.stepper()?.selectedIndex ?? 0;
  }

  bloqueado(): string | null {
    const s = this.s();
    if (!s) return null;
    const k = this.idx + 1;
    if (k < 6 && k >= this.maxIndex() + 1 && s.state.blocked_reason) return s.state.blocked_reason;
    if (k === 1 && !s.state.counts.sheets) return 'Sube los exámenes para seguir.';
    return null;
  }

  sigueTxt() {
    return SIGUE[this.idx + 1] ?? '';
  }

  siguiente() {
    const st = this.stepper();
    if (!st || this.bloqueado()) return;
    st.go(st.selectedIndex + 1);
  }

  atras() {
    const st = this.stepper();
    if (st && st.selectedIndex > 0) st.selectedIndex = st.selectedIndex - 1;
  }
}
