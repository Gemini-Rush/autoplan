import { Component, HostListener, signal } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';

@Component({
  selector: 'app-root',
  imports: [RouterOutlet, RouterLink, RouterLinkActive],
  templateUrl: './app.html',
  styleUrl: './app.scss',
})
export class App {
  protected readonly menuOpen = signal(false);
  protected readonly nav = [
    { path: '/', label: 'Mis aulas', exact: true },
    { path: '/examenes', label: 'Exámenes', exact: false },
    { path: '/resumen', label: 'Resumen', exact: false },
  ];

  @HostListener('document:keydown.escape')
  close() {
    this.menuOpen.set(false);
  }
}
