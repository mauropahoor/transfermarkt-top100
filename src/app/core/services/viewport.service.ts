import { DestroyRef, Injectable, inject, signal } from '@angular/core';

const COMPACT_MEDIA_QUERY = '(max-width: 639px)';

function detectCompact(): boolean {
  if (typeof window === 'undefined' || !window.matchMedia) {
    return false;
  }
  return window.matchMedia(COMPACT_MEDIA_QUERY).matches;
}

/**
 * Serviço leve de breakpoint reativo (mobile < 640px) via `matchMedia`.
 * Usado por componentes ECharts para adaptar margens, fontes e altura sem hacks de CSS.
 */
@Injectable({ providedIn: 'root' })
export class ViewportService {
  private readonly destroyRef = inject(DestroyRef);

  readonly isCompact = signal<boolean>(detectCompact());

  constructor() {
    if (typeof window === 'undefined' || !window.matchMedia) {
      return;
    }

    const mediaQuery = window.matchMedia(COMPACT_MEDIA_QUERY);
    const onChange = (event: MediaQueryListEvent): void => {
      this.isCompact.set(event.matches);
    };

    mediaQuery.addEventListener('change', onChange);
    this.destroyRef.onDestroy(() => {
      mediaQuery.removeEventListener('change', onChange);
    });
  }
}
