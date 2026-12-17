import { Injectable, computed, effect, signal } from '@angular/core';

import {
  ChartTheme,
  DARK_CHART_THEME,
  DARK_PALETTE,
  LIGHT_CHART_THEME,
  LIGHT_PALETTE,
  ThemeMode,
  ThemePalette,
} from '../constants/theme';
import { MacroPosition } from '../models/api.models';
import { PositionStyle, buildPositionMeta } from '../utils/formatters';

const STORAGE_KEY = 'tm-theme';

function detectInitialTheme(): ThemeMode {
  if (typeof window === 'undefined') {
    return 'light';
  }
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (saved === 'dark' || saved === 'light') {
      return saved;
    }
    if (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {
      return 'dark';
    }
  } catch {
    // Ignora falhas de acesso ao localStorage em modos restritos do navegador
  }
  return 'light';
}

@Injectable({ providedIn: 'root' })
export class ThemeService {
  readonly mode = signal<ThemeMode>(detectInitialTheme());

  readonly isDark = computed<boolean>(() => this.mode() === 'dark');
  readonly palette = computed<ThemePalette>(() =>
    this.isDark() ? DARK_PALETTE : LIGHT_PALETTE,
  );
  readonly chartTheme = computed<ChartTheme>(() =>
    this.isDark() ? DARK_CHART_THEME : LIGHT_CHART_THEME,
  );
  readonly positionMeta = computed<Record<MacroPosition, PositionStyle>>(() =>
    buildPositionMeta(this.palette()),
  );

  constructor() {
    effect(() => {
      const current = this.mode();
      if (typeof document !== 'undefined') {
        const root = document.documentElement;
        root.classList.toggle('dark', current === 'dark');
        root.style.colorScheme = current;
      }
    });
  }

  toggle(): void {
    const next: ThemeMode = this.mode() === 'dark' ? 'light' : 'dark';
    this.setMode(next);
  }

  setMode(mode: ThemeMode): void {
    this.mode.set(mode);
    if (typeof window !== 'undefined') {
      try {
        window.localStorage.setItem(STORAGE_KEY, mode);
      } catch {
        // Sem persistência disponível
      }
    }
  }
}
