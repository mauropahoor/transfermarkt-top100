import { describe, expect, it } from 'vitest';

import {
  formatDateShort,
  formatDecimal,
  formatEur,
  formatScore,
  getPositionMeta,
  seasonToSlug,
  slugToSeason,
} from './formatters';

describe('formatters', () => {
  it('formata valores em euros para milhoes e bilhoes', () => {
    expect(formatEur(200_000_000)).toBe('€ 200,0 M');
    expect(formatEur(45_500_000)).toBe('€ 45,5 M');
    expect(formatEur(8_420_000_000)).toBe('€ 8,42 bi');
    expect(formatEur(null)).toBe('—');
  });

  it('formata datas ISO para DD/MM/YYYY e notas tabulares', () => {
    expect(formatDateShort('2026-06-05')).toBe('05/06/2026');
    expect(formatDateShort(null)).toBe('—');
    expect(formatScore(0.9343)).toBe('0.934');
    expect(formatScore(null)).toBe('—');
    expect(formatDecimal(24.38, 2)).toBe('24,38');
  });

  it('converte temporada e slug de forma reversivel', () => {
    expect(seasonToSlug('2025/26')).toBe('2025-26');
    expect(slugToSeason('2025-26')).toBe('2025/26');
  });

  it('retorna metadados editoriais por macro-posicao', () => {
    expect(getPositionMeta('FWD')?.label).toBe('Atacante');
    expect(getPositionMeta('GK')?.code).toBe('GK');
    expect(getPositionMeta(null)).toBeNull();
  });
});
