import { Component, computed, effect, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Sheet } from '../../../core/models';
import { SessionStore } from '../session.store';

@Component({
  selector: 'app-paso-subir',
  imports: [FormsModule],
  templateUrl: './paso-subir.html',
  styleUrl: './pasos.scss',
})
export class PasoSubir {
  readonly store = inject(SessionStore);
  readonly s = this.store.session;
  readonly sheets = signal<Sheet[]>([]);
  readonly students = signal<{ code: string; name: string }[]>([]);
  readonly editing = signal<number | null>(null);
  readonly busy = signal<string | null>(null);
  readonly showAll = signal(false);
  readonly keyText = signal('');
  readonly keyOpen = signal(false);

  readonly uploads = computed(() => this.s()?.uploads ?? []);
  readonly exams = computed(() => this.uploads().filter((u) => u.kind === 'exam'));
  readonly keys = computed(() => this.uploads().filter((u) => u.kind === 'key'));
  readonly pdfs = computed(() => this.uploads().filter((u) => u.kind === 'session_pdf'));
  readonly realSheets = computed(() => this.sheets().filter((x) => x.source !== 'placeholder'));
  readonly unassigned = computed(() => this.realSheets().filter((x) => !x.student_code));
  readonly visible = computed(() => {
    const list = [...this.unassigned(), ...this.realSheets().filter((x) => x.student_code)];
    return this.showAll() ? list : list.slice(0, 6);
  });
  readonly pending = computed(() => this.realSheets().filter((x) => x.status === 'pending').length);
  readonly locked = computed(() => !!this.s()?.state.approvals['reading']);

  constructor() {
    effect(() => {
      this.store.version();
      const s = this.s();
      if (s) this.loadSheets(s.id, s.classroom.id);
    });
  }

  private loaded = 0;
  async loadSheets(id: number, cid: number) {
    try {
      this.sheets.set((await this.store.api.sheets(id)).sheets);
      if (this.loaded !== cid) {
        this.students.set(await this.store.api.students(cid));
        this.loaded = cid;
      }
    } catch (e) {
      this.store.fail(e);
    }
  }

  examMeta(fn: string, pages: number) {
    const ss = this.realSheets().filter((x) => x.upload === fn);
    const qr = ss.filter((x) => x.assigned_by === 'qr' && x.student_code).length;
    const bad = ss.filter((x) => x.status === 'rejected').length;
    const sin = ss.filter((x) => !x.student_code).length;
    return { meta: `${pages} páginas · ${qr} asignadas por QR${sin ? ' · ' + sin + ' sin alumno' : ''}${bad ? ' · ' + bad + ' rechazadas por calidad' : ''}`, warn: sin + bad > 0 };
  }

  async patch(topic: string, date: string) {
    const s = this.s();
    if (!s) return;
    try {
      await this.store.api.patchSession(s.id, { topic, exam_date: date || undefined });
      await this.store.refresh();
    } catch (e) {
      this.store.fail(e);
    }
  }

  async subir(kind: string, ev: Event | DragEvent) {
    const files = ev instanceof DragEvent ? ev.dataTransfer?.files : (ev.target as HTMLInputElement).files;
    if (ev instanceof DragEvent) ev.preventDefault();
    if (!files?.length) return;
    this.busy.set(kind);
    try {
      const r = await this.store.api.upload(this.store.id(), kind, Array.from(files));
      const info = r.uploads.map((u) => `${u['filename']}${u['sheets'] != null ? ': ' + u['sheets'] + ' hojas' : u['chunks'] != null ? ': ' + u['chunks'] + ' fragmentos' : ''}`).join(' · ');
      this.store.toast('Subido. ' + info);
      await this.store.bump();
    } catch (e) {
      this.store.fail(e);
    } finally {
      this.busy.set(null);
      if (!(ev instanceof DragEvent)) (ev.target as HTMLInputElement).value = '';
    }
  }

  async asignar(sh: Sheet, code: string) {
    if (!code) return;
    try {
      await this.store.api.patchSheet(sh.id, { student_code: code });
      this.editing.set(null);
      await this.store.bump();
    } catch (e) {
      this.store.fail(e);
    }
  }

  async leer() {
    this.busy.set('read');
    try {
      const r = await this.store.api.read(this.store.id());
      this.store.toast(`Gemini leyó ${r.read} hojas${r.errors.length ? ' · ' + r.errors.length + ' con error' : ''}.`);
      await this.store.bump();
    } catch (e) {
      this.store.fail(e);
      await this.store.refresh();
    } finally {
      this.busy.set(null);
    }
  }

  abrirClave() {
    const qs = this.s()?.questions ?? [];
    this.keyText.set(qs.map((q) => `${q.number}, ${q.answer}, ${q.skill_code}${q.prompt ? ', ' + q.prompt : ''}`).join('\n'));
    this.keyOpen.set(true);
  }

  async guardarClave() {
    const questions = this.keyText().split('\n').map((l) => l.split(',').map((x) => x.trim())).filter((p) => p.length >= 3 && p[0])
      .map((p) => ({ number: Number(p[0]), answer: p[1], skill_code: p[2].toUpperCase(), prompt: p.slice(3).join(', ') }));
    try {
      await this.store.api.putKey(this.store.id(), questions);
    } catch (e) {
      this.store.fail(e);
      return;
    }
    this.keyOpen.set(false);
    this.store.toast(`Clave guardada: ${questions.length} preguntas.`);
    await this.store.bump();
  }
}
