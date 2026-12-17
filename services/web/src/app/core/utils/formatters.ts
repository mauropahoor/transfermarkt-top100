import { PALETTE, ThemePalette } from '../constants/theme';
import { MacroPosition } from '../models/api.models';

export interface PositionStyle {
  code: MacroPosition;
  label: string;
  shortLabel: string;
  color: string;
  tintBg: string;
}

export function buildPositionMeta(palette: ThemePalette): Record<MacroPosition, PositionStyle> {
  return {
    FWD: {
      code: 'FWD',
      label: 'Atacante',
      shortLabel: 'FWD',
      color: palette.positions.FWD.color,
      tintBg: palette.positions.FWD.tintBg,
    },
    MID: {
      code: 'MID',
      label: 'Meio-campista',
      shortLabel: 'MID',
      color: palette.positions.MID.color,
      tintBg: palette.positions.MID.tintBg,
    },
    DEF: {
      code: 'DEF',
      label: 'Defensor',
      shortLabel: 'DEF',
      color: palette.positions.DEF.color,
      tintBg: palette.positions.DEF.tintBg,
    },
    GK: {
      code: 'GK',
      label: 'Goleiro',
      shortLabel: 'GK',
      color: palette.positions.GK.color,
      tintBg: palette.positions.GK.tintBg,
    },
  };
}

export const POSITION_META: Record<MacroPosition, PositionStyle> = buildPositionMeta(PALETTE);

export function formatEur(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return '—';
  }
  if (value >= 1_000_000_000) {
    return `€ ${(value / 1_000_000_000).toFixed(2).replace('.', ',')} bi`;
  }
  const millions = value / 1_000_000;
  return `€ ${millions.toFixed(1).replace('.', ',')} M`;
}

export function formatScore(value: number | null | undefined, digits = 3): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return '—';
  }
  return value.toFixed(digits);
}

export function formatDecimal(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return '—';
  }
  return value.toFixed(digits).replace('.', ',');
}

export function formatDateShort(isoDate: string | null | undefined): string {
  if (!isoDate) {
    return '—';
  }
  const parts = isoDate.slice(0, 10).split('-');
  if (parts.length !== 3) {
    return isoDate;
  }
  return `${parts[2]}/${parts[1]}/${parts[0]}`;
}

export function seasonToSlug(season: string): string {
  return season.trim().replace('/', '-');
}

export function slugToSeason(slug: string): string {
  return slug.trim().replace('-', '/');
}

export function getPositionMeta(pos: MacroPosition | null | undefined): PositionStyle | null {
  if (!pos) {
    return null;
  }
  return POSITION_META[pos] ?? null;
}
