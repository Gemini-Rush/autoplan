import { CdkStepper } from '@angular/cdk/stepper';
import { NgTemplateOutlet } from '@angular/common';
import { Component, input } from '@angular/core';

export interface StepMeta {
  title: string;
  tag: string;
  tagWarn: boolean;
  mark: string;
  done: boolean;
}

/**
 * Stepper de 6 pasos con la apariencia del diseño, construido sobre CdkStepper
 * (la misma base de mat-stepper). Los pasos más allá de `maxIndex` quedan bloqueados.
 */
@Component({
  selector: 'app-aula-stepper',
  imports: [NgTemplateOutlet],
  providers: [{ provide: CdkStepper, useExisting: AulaStepper }],
  template: `
    <ol class="steps" aria-label="Pasos de la sesión">
      @for (step of steps; track $index; let i = $index) {
        <li>
          <button type="button" class="step" (click)="go(i)" [class.cur]="selectedIndex === i" [class.locked]="i > maxIndex()"
                  [attr.aria-current]="selectedIndex === i ? 'step' : null" [attr.aria-disabled]="i > maxIndex()">
            <span class="sdot" [class.on]="meta()[i]?.done || selectedIndex === i">{{ meta()[i]?.mark }}</span>
            <span class="stxt">
              <span class="st">{{ meta()[i]?.title }}</span>
              <span class="stag" [class.warn]="meta()[i]?.tagWarn">{{ meta()[i]?.tag }}</span>
            </span>
          </button>
        </li>
      }
    </ol>
    <section class="card body">
      @if (selected) { <ng-container [ngTemplateOutlet]="selected.content" /> }
    </section>
  `,
  styles: `
    .steps { list-style: none; margin: 26px 0 0; padding: 0; display: flex; flex-wrap: wrap; gap: 10px; }
    .steps li { flex: 1 1 170px; min-width: 0; }
    .step { width: 100%; font: inherit; cursor: pointer; display: flex; align-items: center; gap: 10px; padding: 10px 12px; min-height: 56px; border-radius: 14px; box-sizing: border-box; color: var(--ink); background: #fff; border: 1px solid var(--border-2); }
    .step.cur { background: var(--mint); border: 2px solid var(--primary); }
    .step.locked { opacity: 0.5; cursor: not-allowed; }
    .sdot { flex: none; width: 30px; height: 30px; border-radius: 50%; display: flex; align-items: center; justify-content: center; font-size: 14px; font-weight: 700; background: var(--sand-2); color: var(--muted); }
    .sdot.on { background: var(--primary); color: #fff; }
    .stxt { display: flex; flex-direction: column; align-items: flex-start; text-align: left; gap: 2px; }
    .st { font-size: 15px; font-weight: 700; }
    .stag { font-size: 12px; font-weight: 600; color: var(--muted); min-height: 14px; }
    .stag.warn { color: var(--amber-fg); }
    .body { margin-top: 20px; }
  `,
})
export class AulaStepper extends CdkStepper {
  readonly maxIndex = input(0);
  readonly meta = input<StepMeta[]>([]);

  go(i: number) {
    if (i <= this.maxIndex()) this.selectedIndex = i;
  }
}
