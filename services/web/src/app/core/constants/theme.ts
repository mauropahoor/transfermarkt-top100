import { MacroPosition } from '../models/api.models';

export type ThemeMode = 'light' | 'dark';

export interface PositionColorPair {
  color: string;
  tintBg: string;
}

export interface ThemePalette {
  paper: string;
  surface: string;
  subtle: string;
  track: string;
  ink: string;
  inkSecondary: string;
  muted: string;
  rule: string;
  accent: string;
  accentTint: string;
  danger: string;
  dangerTint: string;
  warn: string;
  warnTint: string;
  info: string;
  infoTint: string;
  infoArea: string;
  positions: Record<MacroPosition, PositionColorPair>;
}

export interface ChartTheme {
  fontSans: string;
  fontMono: string;
  tooltipBg: string;
  tooltipBorder: string;
  tooltipText: string;
  axisLine: string;
  splitLine: string;
  splitLineStrong: string;
  axisLabel: string;
  axisCategoryLabel: string;
  axisSecondaryLabel: string;
  seriesPrimary: string;
  seriesAccent: string;
  seriesDanger: string;
  seriesInfo: string;
  seriesInfoArea: string;
  seriesWarn: string;
  seriesTeal: string;
  pieBorder: string;
}

/**
 * Paleta centralizada (clara e escura) para bibliotecas Canvas/SVG (Apache ECharts).
 * Sincronizada com `@theme` e `html.dark` em `src/styles.css`.
 */
export const LIGHT_PALETTE: ThemePalette = {
  paper: '#F7F5F0',
  surface: '#FFFFFF',
  subtle: '#EFECE4',
  track: '#E5E0D6',
  ink: '#161614',
  inkSecondary: '#57534E',
  muted: '#78716C',
  rule: '#DDD8CE',
  accent: '#14532D',
  accentTint: '#EDF5EF',
  danger: '#9A3412',
  dangerTint: '#F9ECE6',
  warn: '#8A6220',
  warnTint: '#F7F1E5',
  info: '#1D4E89',
  infoTint: '#EAF0F8',
  infoArea: 'rgba(29, 78, 137, 0.08)',
  positions: {
    FWD: { color: '#1D4E89', tintBg: '#EAF0F8' },
    MID: { color: '#6B3A5E', tintBg: '#F4EDF2' },
    DEF: { color: '#2F6F7E', tintBg: '#EBF3F5' },
    GK: { color: '#8A6220', tintBg: '#F7F1E5' },
  },
};

export const DARK_PALETTE: ThemePalette = {
  paper: '#141413',
  surface: '#1C1B19',
  subtle: '#252420',
  track: '#33312C',
  ink: '#EEECE6',
  inkSecondary: '#B5B0A6',
  muted: '#8E887E',
  rule: '#2E2C27',
  accent: '#52A675',
  accentTint: '#172B20',
  danger: '#E07A52',
  dangerTint: '#2E1D17',
  warn: '#D6A85A',
  warnTint: '#2B2316',
  info: '#6FA3DE',
  infoTint: '#172333',
  infoArea: 'rgba(111, 163, 222, 0.14)',
  positions: {
    FWD: { color: '#6FA3DE', tintBg: '#172333' },
    MID: { color: '#C084B0', tintBg: '#2B1D28' },
    DEF: { color: '#5EB3C4', tintBg: '#162A2E' },
    GK: { color: '#D6A85A', tintBg: '#2B2316' },
  },
};

export const PALETTE = LIGHT_PALETTE;

export function buildChartTheme(palette: ThemePalette, mode: ThemeMode): ChartTheme {
  return {
    fontSans: 'IBM Plex Sans, sans-serif',
    fontMono: 'IBM Plex Mono, monospace',
    tooltipBg: mode === 'dark' ? palette.subtle : palette.ink,
    tooltipBorder: mode === 'dark' ? palette.rule : palette.ink,
    tooltipText: mode === 'dark' ? palette.ink : palette.paper,
    axisLine: palette.rule,
    splitLine: palette.subtle,
    splitLineStrong: palette.rule,
    axisLabel: palette.muted,
    axisCategoryLabel: palette.ink,
    axisSecondaryLabel: palette.inkSecondary,
    seriesPrimary: palette.ink,
    seriesAccent: palette.accent,
    seriesDanger: palette.danger,
    seriesInfo: palette.info,
    seriesInfoArea: palette.infoArea,
    seriesWarn: palette.warn,
    seriesTeal: palette.positions.DEF.color,
    pieBorder: palette.surface,
  };
}

export const LIGHT_CHART_THEME: ChartTheme = buildChartTheme(LIGHT_PALETTE, 'light');
export const DARK_CHART_THEME: ChartTheme = buildChartTheme(DARK_PALETTE, 'dark');
export const CHART_THEME: ChartTheme = LIGHT_CHART_THEME;
