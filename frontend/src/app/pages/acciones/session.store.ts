import { Injectable, inject, signal } from '@angular/core';
import { MatSnackBar } from '@angular/material/snack-bar';
import { ApiService, apiError } from '../../core/api.service';
import { AgentEvent, SessionDetail } from '../../core/models';
import { Toast, ToastData } from '../../shared/toast';

/** Estado de la sesión abierta en Acciones (signals). Se provee a nivel de la pantalla. */
@Injectable()
export class SessionStore {
  readonly api = inject(ApiService);
  private snack = inject(MatSnackBar);
  readonly id = signal<number>(0);
  readonly session = signal<SessionDetail | null>(null);
  readonly events = signal<AgentEvent[]>([]);
  readonly error = signal<string | null>(null);
  /** Se incrementa cuando cambia algo que invalida datos derivados; los pasos recargan. */
  readonly version = signal(0);

  async load(id: number) {
    this.id.set(id);
    await this.refresh();
  }

  async refresh() {
    try {
      const [s, ev] = await Promise.all([this.api.session(this.id()), this.api.events(this.id())]);
      this.session.set(s);
      this.events.set(ev);
      this.error.set(null);
    } catch (e) {
      this.error.set(apiError(e).message);
    }
  }

  bump() {
    this.version.update((v) => v + 1);
    return this.refresh();
  }

  toast(message: string, opts: Omit<ToastData, 'message'> = {}) {
    this.snack.openFromComponent(Toast, { data: { message, ...opts }, duration: opts.undo ? 8000 : 4000 });
  }

  fail(e: unknown) {
    const { message, blockers } = apiError(e);
    this.toast(blockers.length ? `${message} ${blockers.slice(0, 3).join(' ')}${blockers.length > 3 ? ' …' : ''}` : message);
    return { message, blockers };
  }

  /** Deshace una aprobación con su cascada (lectura → grupos → plan → material → seguimiento). */
  async undo(kind: string) {
    try {
      const r = await this.api.undo(this.id(), kind);
      this.toast('Se deshizo: ' + r.undone.join(', ').replace('reading', 'lectura').replace('groups', 'grupos').replace('material', 'material'));
      await this.bump();
    } catch (e) {
      this.fail(e);
    }
  }
}
