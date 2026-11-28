import { Component, computed, input } from '@angular/core';
import { MatExpansionModule } from '@angular/material/expansion';
import { AgentEvent } from '../core/models';

const LABEL: Record<string, string> = {
  ok: 'Listo', error: 'Error', infeasible: 'Inviable', waiting: 'En espera', pending_approval: 'Pendiente de aprobación',
  optimal: 'Óptimo', feasible: 'Factible',
};

/** Panel «Actividad del agente»: solo eventos reales. Si una herramienta no corrió, no aparece. */
@Component({
  selector: 'app-agent-activity',
  imports: [MatExpansionModule],
  template: `
    <mat-expansion-panel class="act">
      <mat-expansion-panel-header>
        <mat-panel-title><span class="bold">Actividad del agente</span></mat-panel-title>
        <mat-panel-description>{{ events().length }} eventos registrados{{ fc() ? ' · ' + fc() + ' por function calling' : '' }}</mat-panel-description>
      </mat-expansion-panel-header>
      @if (!events().length) {
        <p class="muted small">Todavía no corrió ninguna herramienta en esta sesión.</p>
      } @else {
        <div class="scroll-x">
          <table class="tbl">
            <thead><tr><th>Hora</th><th>Herramienta</th><th>Estado</th><th>Detalle</th><th>Latencia</th></tr></thead>
            <tbody>
              @for (e of events(); track $index) {
                <tr>
                  <td class="small">{{ e.at.slice(11, 19) }}<br /><span class="xs muted">{{ e.at.slice(0, 10) }}</span></td>
                  <td><code>{{ e.tool }}</code>@if (e.via === 'function_calling') { <span class="chip blue" style="margin-left: 6px">function calling</span> }</td>
                  <td><span class="chip" [class.ok]="['ok', 'optimal', 'feasible'].includes(e.status)" [class.bad]="['error', 'infeasible'].includes(e.status)" [class.warn]="['waiting', 'pending_approval'].includes(e.status)">{{ label(e.status) }}</span></td>
                  <td class="small">{{ e.detail }}@if (e.sources.length) { <br /><span class="xs muted">Fuentes: {{ e.sources.join('; ') }}</span> }</td>
                  <td class="small">{{ e.latency_ms != null ? e.latency_ms + ' ms' : '—' }}</td>
                </tr>
              }
            </tbody>
          </table>
        </div>
      }
    </mat-expansion-panel>
  `,
  styles: `.act { border-radius: 20px !important; border: 1px solid var(--border); box-shadow: none !important; }`,
})
export class AgentActivity {
  readonly events = input<AgentEvent[]>([]);
  readonly fc = computed(() => this.events().filter((e) => e.via === 'function_calling').length);
  label(s: string) {
    return LABEL[s] ?? s;
  }
}
