import { Component, computed, effect, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { MatMenuModule } from '@angular/material/menu';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { Group, Material, MaterialContent } from '../../../core/models';
import { download } from '../../../shared/format';
import { SessionStore } from '../session.store';

const PRINCIPALES = [['examen', 'Examen'], ['ejercicios', 'Ejercicios'], ['infografia', 'Infografía'], ['audio', 'Audio']] as const;
const MAS = [['ejemplos', 'Ejemplos resueltos'], ['actividad', 'Actividad grupal'], ['seguimiento', 'Examen de seguimiento']] as const;

@Component({
  selector: 'app-paso-material',
  imports: [FormsModule, MatMenuModule, MatProgressBarModule],
  templateUrl: './paso-material.html',
  styleUrl: './pasos.scss',
})
export class PasoMaterial {
  readonly store = inject(SessionStore);
  readonly s = this.store.session;
  readonly principales = PRINCIPALES;
  readonly mas = MAS;
  readonly groups = signal<Group[]>([]);
  readonly library = signal<Material[]>([]);
  readonly kind = signal<string>('ejercicios');
  readonly groupId = signal<number | null>(null);
  readonly accessible = signal(false);
  readonly mode = signal<'view' | 'cambios' | 'editar' | 'comparar'>('view');
  readonly generating = signal(false);
  readonly error = signal<string | null>(null);
  readonly viewId = signal<number | null>(null);
  cambios = '';
  editText = '';
  voz = 'Normal';
  private pending: { unsubscribe(): void } | null = null;

  readonly pdfs = computed(() => (this.s()?.uploads ?? []).filter((u) => u.kind === 'session_pdf'));
  readonly matching = computed(() => this.library().filter((m) => m.kind === this.kind() && m.group_id === this.groupId()));
  readonly current = computed(() => this.library().find((m) => m.id === this.viewId()) ?? this.matching()[0] ?? null);
  readonly previous = computed(() => {
    const c = this.current();
    return c?.parent_id ? this.library().find((m) => m.id === c.parent_id) ?? null : null;
  });
  readonly kindLabel = computed(() => [...PRINCIPALES, ...MAS].find((k) => k[0] === this.kind())?.[1] ?? '');
  readonly enMas = computed(() => MAS.some((k) => k[0] === this.kind()));
  readonly audience = computed(() => this.groups().find((g) => g.id === this.groupId())?.name ?? 'Aula completa');
  readonly approvedAny = computed(() => !!this.s()?.state.approvals['material']);

  constructor() {
    effect(() => {
      this.store.version();
      if (this.s()?.state.approvals['groups']) this.load();
    });
  }

  async load() {
    try {
      const [g, lib] = await Promise.all([this.store.api.groups(this.store.id()), this.store.api.materials(this.store.id())]);
      this.groups.set(g.groups);
      this.library.set(lib);
    } catch (e) {
      this.store.fail(e);
    }
  }

  pickKind(k: string) {
    this.kind.set(k);
    this.viewId.set(null);
    this.mode.set('view');
  }

  setGroup(v: string) {
    this.groupId.set(v ? Number(v) : null);
    this.viewId.set(null);
  }

  generar(changeRequest?: string, parent?: Material) {
    if (this.generating()) return;
    this.generating.set(true);
    this.error.set(null);
    const body = { kind: this.kind(), group_id: this.groupId(), accessible: this.accessible(), change_request: changeRequest ?? null, parent_id: parent?.id ?? null };
    // «Cancelar» deja de esperar en el navegador; el servidor puede terminar y el resultado queda en «Lo creado».
    const p = this.store.api.generateMaterial(this.store.id(), body);
    let cancelled = false;
    this.pending = { unsubscribe: () => (cancelled = true) };
    p.then(async (m) => {
      if (cancelled) return;
      this.viewId.set(m.id);
      this.mode.set('view');
      this.store.toast(`${m.label} v${m.version} lista para tu revisión.`);
      await this.load();
      await this.store.refresh();
    }).catch(async (e) => {
      if (cancelled) return;
      this.error.set(this.store.fail(e).message);
      await this.store.refresh();
    }).finally(() => {
      this.generating.set(false);
      this.pending = null;
    });
  }

  cancelar() {
    this.pending?.unsubscribe();
    this.generating.set(false);
    this.store.toast('Dejaste de esperar la generación. Si terminó en el servidor, aparecerá en «Lo creado».');
  }

  abrirEditar() {
    const c = this.current();
    if (!c) return;
    this.editText = [
      ...(c.content.key_ideas ?? []).map((k) => '* ' + k),
      ...c.content.items.map((i) => i.text + (i.answer ? ' || ' + i.answer : '')),
      ...(c.content.audio_script ? ['> ' + c.content.audio_script] : []),
    ].join('\n');
    this.mode.set('editar');
  }

  async guardarEdicion() {
    const c = this.current();
    if (!c) return;
    const lines = this.editText.split('\n').map((l) => l.trim()).filter(Boolean);
    const items = lines.filter((l) => !l.startsWith('* ') && !l.startsWith('> '));
    const content: MaterialContent = {
      ...c.content,
      key_ideas: lines.filter((l) => l.startsWith('* ')).map((l) => l.slice(2)),
      audio_script: lines.filter((l) => l.startsWith('> ')).map((l) => l.slice(2)).join(' ') || c.content.audio_script,
      items: items.map((l, i) => {
        const [text, answer] = l.split('||').map((x) => x.trim());
        const prev = c.content.items[i];
        // Conserva la fuente del ítem en la misma posición: el docente edita el texto, no la cita.
        return { text, answer: answer ?? null, source_chunk_id: prev?.source_chunk_id ?? null, page: prev?.page ?? null, document: prev?.document ?? null, verified: null };
      }),
    };
    try {
      const m = await this.store.api.editMaterial(c.id, content);
      this.viewId.set(m.id);
      this.mode.set('view');
      this.store.toast(`Guardado como versión ${m.version}.`);
      await this.load();
    } catch (e) {
      this.store.fail(e);
    }
  }

  async aprobar() {
    const c = this.current();
    if (!c) return;
    try {
      const m = await this.store.api.approveMaterial(c.id);
      this.store.toast(`${m.label} aprobado. Ya puedes descargarlo.`, {
        download: this.store.api.materialDownloadUrl(m.id, m.downloads[0].format),
        undo: () => this.desaprobar(m),
      });
      await this.load();
      await this.store.bump();
    } catch (e) {
      this.store.fail(e);
    }
  }

  async desaprobar(m: Material) {
    try {
      await this.store.api.unapproveMaterial(m.id);
      await this.load();
      await this.store.bump();
    } catch (e) {
      this.store.fail(e);
    }
  }

  bajar(m: Material, format: string) {
    if (m.status !== 'approved') return;
    download(this.store.api.materialDownloadUrl(m.id, format));
  }

  ver(m: Material) {
    this.kind.set(m.kind);
    this.groupId.set(m.group_id);
    this.viewId.set(m.id);
    this.mode.set('view');
  }

  fuente(i: { page: number | null; document: string | null }) {
    return i.page ? `Fuente: ${i.document} · p. ${i.page}` : 'Sin fuente en tus PDF';
  }

  sources(m: Material) {
    return [...new Set(m.content.items.filter((i) => i.page).map((i) => `${i.document} · p. ${i.page}`))].join('; ');
  }
}
