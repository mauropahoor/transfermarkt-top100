import { describe, expect, it } from 'vitest';

import { MacroPosition } from '../models/api.models';
import { buildPositionMeta } from '../utils/formatters';
import {
  DARK_CHART_THEME,
  DARK_PALETTE,
  LIGHT_CHART_THEME,
  LIGHT_PALETTE,
} from './theme';

const ALL_POSITIONS: MacroPosition[] = ['FWD', 'MID', 'DEF', 'GK'];

describe('theme palettes and chart themes', () => {
  it('defines distinct light and dark editorial surfaces and ink tokens', () => {
    expect(LIGHT_PALETTE.paper).not.toBe(DARK_PALETTE.paper);
    expect(LIGHT_PALETTE.surface).not.toBe(DARK_PALETTE.surface);
    expect(LIGHT_PALETTE.ink).not.toBe(DARK_PALETTE.ink);
    expect(LIGHT_PALETTE.rule).not.toBe(DARK_PALETTE.rule);
  });

  it('provides four distinct neutral positional colors in both light and dark modes', () => {
    const lightColors = new Set(ALL_POSITIONS.map((p) => LIGHT_PALETTE.positions[p].color));
    const darkColors = new Set(ALL_POSITIONS.map((p) => DARK_PALETTE.positions[p].color));

    expect(lightColors.size).toBe(4);
    expect(darkColors.size).toBe(4);
  });

  it('builds consistent chart themes and position metadata for both modes', () => {
    expect(LIGHT_CHART_THEME.pieBorder).toBe(LIGHT_PALETTE.surface);
    expect(DARK_CHART_THEME.pieBorder).toBe(DARK_PALETTE.surface);
    expect(DARK_CHART_THEME.tooltipBg).toBe(DARK_PALETTE.subtle);
    expect(DARK_CHART_THEME.tooltipText).toBe(DARK_PALETTE.ink);

    const darkMeta = buildPositionMeta(DARK_PALETTE);
    for (const pos of ALL_POSITIONS) {
      expect(darkMeta[pos].code).toBe(pos);
      expect(darkMeta[pos].color).toBe(DARK_PALETTE.positions[pos].color);
      expect(darkMeta[pos].tintBg).toBe(DARK_PALETTE.positions[pos].tintBg);
    }
  });
});
