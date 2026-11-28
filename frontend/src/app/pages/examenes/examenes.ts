import { Component, computed, effect, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ApiService, apiError } from '../../core/api.service';
import { Classroom, Exam, ExamLog, MaterialContent } from '../../core/models';
import { download } from '../../shared/format';

@Component({
  selector: 'app-examenes',
  imports: [FormsModule],
  templateUrl: './examenes.html',
  styleUrl: '../acciones/pasos/pasos.scss',
})
export class Examenes {
  private api = inject(ApiService);
  readonly aulas = signal<Classroom[]>([]);
  readonly cid = signal<number | null>(null);
  readonly docs = signal<{ filename: string; pages: number }[]>([]);
  readonly creados = signal<Exam[]>([]);
  readonly filtro = signal<number | 'todos'>('todos');
  readonly current = signal<Exam | null>(null);
  readonly log = signal<ExamLog[]>([]);
  readonly busy = signal(false);
  readonly clave = signal(false);
  readonly mode = signal<'view' | 'cambios' | 'editar'>('view');
  readonly error = signal<string | null>(null);
  readonly tipos = [['diagnostico', 'Diagnóstico'], ['seguimiento', 'Seguimiento'], ['rezagados', 'Rezagados']] as const;
  form = { topic: '', kind: 'diagnostico', n_questions: 4, difficulty: 'Mixta', audience: 'Aula completa', session_id: null as number | null };
  cambios = '';
  editText = '';

  readonly aula = computed(() => this.aulas().find((a) => a.id === this.cid()) ?? null);
  readonly lista = computed(() => this.creados().filter((e) => this.filtro() === 'todos' || e.classroom_id === this.filtro()));

  constructor() {
    this.api.classrooms().then((a) => {
      this.aulas.set(a);
      if (a[0]) this.setAula(a[0].id);
    }).catch((e) => this.error.set(apiError(e).message));
    this.loadCreados();
    effect(() => {
      const id = this.cid();
      if (id) this.api.documents(id).then((d) => this.docs.set(d)).catch(() => this.docs.set([]));
    });
  }

  async loadCreados() {
    try {
      this.creados.set(await this.api.exams());
    } catch (e) {
      this.error.set(apiError(e).message);
    }
  }

  setAula(id: number) {
    this.cid.set(id);
    const s = this.aulas().find((a) => a.id === id)?.sessions[0];
    this.form.topic = s?.topic ?? '';
    this.form.session_id = s?.id ?? null;
  }

  setTema(sid: string) {
    const s = this.aula()?.sessions.find((x) => x.id === Number(sid));
    if (s) {
      this.form.topic = s.topic;
      this.form.session_id = s.id;
    }
  }

  async generar(changeRequest?: string) {
    if (this.busy() || !this.cid()) return;
    this.busy.set(true);
    this.log.set([{ title: 'Preparando el pedido', detail: 'En proceso…', status: 'running' }]);
    try {
      const r = await this.api.generateExam({ ...this.form, classroom_id: this.cid(), change_request: changeRequest ?? null });
      this.log.set(r.log);
      if (r.exam) {
        this.current.set(r.exam);
        this.mode.set('view');
        await this.loadCreados();
      }
    } catch (e) {
      this.log.set([{ title: 'Error', detail: apiError(e).message, status: 'error' }]);
    } finally {
      this.busy.set(false);
    }
  }

  abrirEditar() {
    const c = this.current();
    if (!c) return;
    this.editText = c.content.items.map((i) => i.text + (i.answer ? ' || ' + i.answer : '')).join('\n');
    this.mode.set('editar');
  }

  async guardar() {
    const c = this.current();
    if (!c) return;
    const items = this.editText.split('\n').map((l) => l.trim()).filter(Boolean).map((l, i) => {
      const [text, answer] = l.split('||').map((x) => x.trim());
      const p = c.content.items[i];
      return { text, answer: answer ?? null, source_chunk_id: p?.source_chunk_id ?? null, page: p?.page ?? null, document: p?.document ?? null, verified: null };
    });
    const content: MaterialContent = { ...c.content, items };
    try {
      this.current.set(await this.api.editExam(c.id, content));
      this.mode.set('view');
      await this.loadCreados();
    } catch (e) {
      this.error.set(apiError(e).message);
    }
  }

  async aprobar(on: boolean) {
    const c = this.current();
    if (!c) return;
    try {
      this.current.set(on ? await this.api.approveExam(c.id) : await this.api.unapproveExam(c.id));
      await this.loadCreados();
    } catch (e) {
      this.error.set(apiError(e).message);
    }
  }

  async duplicar(e: Exam) {
    this.current.set(await this.api.duplicateExam(e.id));
    await this.loadCreados();
  }

  bajar(format: string) {
    const c = this.current();
    if (c && c.status !== 'Borrador') download(this.api.examDownloadUrl(c.id, format));
  }
}
