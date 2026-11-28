import { Component, computed, effect, inject, signal } from '@angular/core';
import { Sheet } from '../../../core/models';
import { SessionStore } from '../session.store';

@Component({
  selector: 'app-paso-lectura',
  templateUrl: './paso-lectura.html',
  styleUrl: './pasos.scss',
})
export class PasoLectura {
  readonly store = inject(SessionStore);
  readonly s = this.store.session;
  readonly sheets = signal<Sheet[]>([]);
  readonly errorTypes = signal<Record<string, string>>({});
  readonly selId = signal<number | null>(null);
  readonly edits = signal<Record<number, { answer?: string; procedure_type?: string }>>({});
  readonly blockers = signal<string[]>([]);
  readonly showAll = signal(false);
  readonly busy = signal(false);

  readonly real = computed(() => this.sheets().filter((x) => x.source !== 'placeholder'));
  readonly dudosas = computed(() => this.real().filter((x) => x.confidence !== 'Alta'));
  readonly lista = computed(() => (this.showAll() ? this.real() : this.real().slice(0, Math.max(6, this.dudosas().length))));
  readonly restantes = computed(() => this.real().length - this.lista().length);
  readonly sel = computed(() => this.real().find((x) => x.id === this.selId()) ?? this.real()[0] ?? null);
  readonly approved = computed(() => !!this.s()?.state.approvals['reading']);
  readonly prompts = computed(() => Object.fromEntries((this.s()?.questions ?? []).map((q) => [q.number, q.prompt])));
  readonly errorKeys = computed(() => Object.keys(this.errorTypes()));

  constructor() {
    effect(() => {
      this.store.version();
      if (this.s()) this.load();
    });
  }

  async load() {
    try {
      const r = await this.store.api.sheets(this.store.id());
      this.sheets.set(r.sheets);
      this.errorTypes.set(r.error_types);
    } catch (e) {
      this.store.fail(e);
    }
  }

  pick(id: number) {
    this.selId.set(id);
    this.edits.set({});
  }

  edit(q: number, field: 'answer' | 'procedure_type', v: string) {
    this.edits.update((e) => ({ ...e, [q]: { ...e[q], [field]: v } }));
  }

  async guardar() {
    const sh = this.sel();
    const ed = this.edits();
    if (!sh || !Object.keys(ed).length) return;
    try {
      await this.store.api.editResponses(sh.id, Object.entries(ed).map(([q, v]) => ({ question_number: Number(q), ...v })));
      this.edits.set({});
      this.store.toast('Corrección guardada. Cuenta como corrección docente.');
      await this.store.bump();
    } catch (e) {
      this.store.fail(e);
    }
  }

  async sinDatos(sh: Sheet, value: boolean) {
    try {
      await this.store.api.patchSheet(sh.id, { sin_datos: value });
      this.store.toast(value ? `${sh.student_code ?? 'Hoja'} queda «Sin datos»: no recibe nota.` : 'Hoja restaurada.', {
        undo: value ? () => this.sinDatos(sh, false) : undefined,
      });
      await this.store.bump();
    } catch (e) {
      this.store.fail(e);
    }
  }

  async aprobar() {
    this.busy.set(true);
    try {
      await this.store.api.approve(this.store.id(), 'reading');
      this.blockers.set([]);
      this.store.toast('Lectura aprobada. Las notas y el diagnóstico se calcularon con código.', { undo: () => this.store.undo('reading') });
      await this.store.bump();
    } catch (e) {
      this.blockers.set(this.store.fail(e).blockers);
    } finally {
      this.busy.set(false);
    }
  }

  async leer() {
    this.busy.set(true);
    try {
      const r = await this.store.api.read(this.store.id());
      this.store.toast(`Gemini leyó ${r.read} hojas.`);
      await this.store.bump();
    } catch (e) {
      this.store.fail(e);
      await this.store.refresh();
    } finally {
      this.busy.set(false);
    }
  }

  img(sh: Sheet) {
    return this.store.api.sheetImageUrl(sh.id);
  }
}
