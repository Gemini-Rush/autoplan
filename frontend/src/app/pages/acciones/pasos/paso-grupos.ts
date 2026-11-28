import { CdkDrag, CdkDragDrop, CdkDropList, CdkDropListGroup } from '@angular/cdk/drag-drop';
import { Component, computed, effect, inject, signal } from '@angular/core';
import { MatDialog } from '@angular/material/dialog';
import { RouterLink } from '@angular/router';
import { GROUP_COLORS, Group, GroupsResponse, Member } from '../../../core/models';
import { ResultadosDialog } from '../../../shared/resultados-dialog';
import { SessionStore } from '../session.store';

const SIN = -1;

@Component({
  selector: 'app-paso-grupos',
  imports: [CdkDropListGroup, CdkDropList, CdkDrag, RouterLink],
  templateUrl: './paso-grupos.html',
  styleUrl: './pasos.scss',
})
export class PasoGrupos {
  readonly store = inject(SessionStore);
  private dialog = inject(MatDialog);
  readonly s = this.store.session;
  readonly data = signal<GroupsResponse | null>(null);
  readonly sel = signal<string | null>(null);
  readonly err = signal<string | null>(null);
  readonly sim = signal(false);
  readonly colors = GROUP_COLORS;
  readonly SIN = SIN;

  readonly approved = computed(() => !!this.s()?.state.approvals['groups']);
  readonly todosAprob = computed(() => {
    const d = this.data();
    return this.sim() || (!!d && d.evaluated > 0 && d.passed === d.evaluated);
  });
  readonly selFrom = computed(() => {
    const c = this.sel();
    const d = this.data();
    if (!c || !d) return null;
    const g = d.groups.find((x) => x.members.some((m) => m.code === c));
    return g ? g.id : SIN;
  });

  constructor() {
    effect(() => {
      this.store.version();
      const s = this.s();
      if (s?.state.approvals['reading']) this.load();
      else this.data.set(null);
    });
  }

  async load() {
    try {
      this.data.set(await this.store.api.groups(this.store.id()));
      this.err.set(null);
    } catch (e) {
      this.err.set(this.store.fail(e).message);
    }
  }

  private async save(groups: Group[]) {
    try {
      this.data.set(await this.store.api.saveGroups(this.store.id(), groups.map((g) => ({ id: g.id, name: g.name, members: g.members.map((m) => m.code) }))));
      await this.store.refresh();
    } catch (e) {
      this.store.fail(e);
      await this.load();
    }
  }

  /** Mueve un alumno a un grupo (o fuera, a «Sin nota»). Cambiar grupos invalida el plan. */
  move(code: string, target: number) {
    const d = this.data();
    if (!d || this.approved()) return;
    const all: Member[] = [...d.groups.flatMap((g) => g.members), ...d.no_group];
    const m = all.find((x) => x.code === code);
    if (!m) return;
    if (target !== SIN && m.score == null) {
      this.store.toast('Sin nota no puede entrar a un grupo: primero sube o corrige su hoja.');
      return;
    }
    const groups = d.groups.map((g) => ({ ...g, members: g.members.filter((x) => x.code !== code) }));
    const tg = groups.find((g) => g.id === target);
    if (tg) tg.members = [...tg.members, m];
    this.sel.set(null);
    this.save(groups);
  }

  drop(ev: CdkDragDrop<number>) {
    if (ev.previousContainer === ev.container) return;
    this.move(ev.item.data as string, ev.container.data);
  }

  rename(g: Group, name: string) {
    const d = this.data();
    if (!d || !name.trim() || name === g.name) return;
    this.save(d.groups.map((x) => (x.id === g.id ? { ...x, name } : x)));
  }

  pick(code: string) {
    if (this.approved()) return;
    this.sel.set(this.sel() === code ? null : code);
  }

  async setMotivo(sheetId: number | null, reason: string) {
    if (!sheetId || !reason) return;
    try {
      await this.store.api.patchSheet(sheetId, { missing_reason: reason });
      await this.load();
    } catch (e) {
      this.store.fail(e);
    }
  }

  async repropose() {
    try {
      this.data.set(await this.store.api.repropose(this.store.id()));
      this.store.toast('Grupos propuestos de nuevo por las reglas.');
      await this.store.refresh();
    } catch (e) {
      this.store.fail(e);
    }
  }

  async aprobar() {
    try {
      await this.store.api.approve(this.store.id(), 'groups');
      this.store.toast('Grupos aprobados.', { undo: () => this.store.undo('groups') });
      await this.store.bump();
    } catch (e) {
      this.store.fail(e);
    }
  }

  async omitir() {
    if (!this.todosAprob() || this.sim()) {
      if (this.sim()) this.store.toast('Es una vista de ejemplo: en esta aula no todos aprobaron.');
      return;
    }
    try {
      await this.store.api.skip(this.store.id());
      this.store.toast('Ciclo cerrado sin refuerzo.', { undo: () => this.deshacerOmitir() });
      await this.store.bump();
    } catch (e) {
      this.store.fail(e);
    }
  }

  async deshacerOmitir() {
    await this.store.api.unskip(this.store.id());
    await this.store.bump();
  }

  verResultados(g?: Group) {
    this.dialog.open(ResultadosDialog, {
      data: { sessionId: this.store.id(), groupId: g?.id ?? null, title: g ? g.name : 'Todo el aula' },
      width: '1040px', maxWidth: '96vw', ariaModal: true,
    });
  }
}
