export function buildTmMarketValueUrl(sourceUrl: string | null | undefined): string | null {
  if (!sourceUrl) {
    return null;
  }
  const cleaned = sourceUrl.trim();
  if (!cleaned) {
    return null;
  }
  if (cleaned.includes('/profil/')) {
    return cleaned.replace('/profil/', '/marktwertverlauf/');
  }
  return cleaned;
}

export function buildTmSeasonStatsUrl(
  sourceUrl: string | null | undefined,
  seasonStartYear: number | null | undefined,
): string | null {
  if (!sourceUrl) {
    return null;
  }
  const cleaned = sourceUrl.trim().replace(/\/+$/, '');
  if (!cleaned) {
    return null;
  }
  const base = cleaned.includes('/profil/')
    ? cleaned.replace('/profil/', '/leistungsdaten/')
    : cleaned;

  if (seasonStartYear !== null && seasonStartYear !== undefined) {
    return `${base}/saison/${Math.trunc(seasonStartYear)}`;
  }
  return base;
}
