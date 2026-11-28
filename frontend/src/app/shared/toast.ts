import { Component, inject } from '@angular/core';
import { MAT_SNACK_BAR_DATA, MatSnackBarRef } from '@angular/material/snack-bar';
import { download } from './format';

export interface ToastData {
  message: string;
  undo?: () => unknown;
  download?: string;
}

/** Aviso emergente con «Descargar» y «Deshacer». */
@Component({
  selector: 'app-toast',
  template: `
    <div class="t" role="status">
      <span>{{ data.message }}</span>
      @if (data.download) { <button class="tb" (click)="dl()">Descargar</button> }
      @if (data.undo) { <button class="tb" (click)="undo()">Deshacer</button> }
    </div>
  `,
  styles: `.t { display: flex; align-items: center; gap: 12px; color: #fff; font-family: 'Figtree', sans-serif; font-size: 15px; }
    .tb { font: inherit; font-weight: 700; color: #9FE3D4; background: transparent; border: 0; cursor: pointer; min-height: 36px; padding: 0 6px; }`,
})
export class Toast {
  readonly data = inject<ToastData>(MAT_SNACK_BAR_DATA);
  private ref = inject(MatSnackBarRef<Toast>);
  undo() {
    this.data.undo?.();
    this.ref.dismiss();
  }
  dl() {
    if (this.data.download) download(this.data.download);
  }
}
