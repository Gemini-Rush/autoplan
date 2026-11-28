const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'set', 'oct', 'nov', 'dic'];

/** «24 nov» a partir de una fecha ISO; «Hoy» si es hoy. */
export function shortDate(iso: string | null | undefined, todayLabel = true): string {
  if (!iso) return 'Pendiente';
  const [y, m, d] = iso.slice(0, 10).split('-').map(Number);
  const t = new Date();
  if (todayLabel && t.getFullYear() === y && t.getMonth() + 1 === m && t.getDate() === d) return 'Hoy';
  return `${d} ${MESES[m - 1]}`;
}

export function signed(n: number | null | undefined): string {
  if (n == null) return '—';
  return n > 0 ? `+${n}` : n === 0 ? '=' : String(n);
}

export function dash(n: number | null | undefined): string {
  return n == null ? '—' : String(n);
}

export function categoryOf(n: number | null | undefined): 'entendio' | 'en_proceso' | 'en_deficit' | 'sin_datos' {
  if (n == null) return 'sin_datos';
  return n >= 14 ? 'entendio' : n >= 11 ? 'en_proceso' : 'en_deficit';
}

export function download(url: string): void {
  const a = document.createElement('a');
  a.href = url;
  a.rel = 'noopener';
  document.body.appendChild(a);
  a.click();
  a.remove();
}
