import { describe, expect, it } from 'vitest';

import { buildTmMarketValueUrl, buildTmSeasonStatsUrl } from './tm-links';

describe('tm-links', () => {
  const sampleProfile = 'https://www.transfermarkt.co.uk/lionel-messi/profil/spieler/28003';

  it('gera link direto para curva de valor de mercado', () => {
    expect(buildTmMarketValueUrl(sampleProfile)).toBe(
      'https://www.transfermarkt.co.uk/lionel-messi/marktwertverlauf/spieler/28003',
    );
    expect(buildTmMarketValueUrl(null)).toBeNull();
    expect(buildTmMarketValueUrl('   ')).toBeNull();
  });

  it('gera link direto para estatisticas da temporada especifica', () => {
    expect(buildTmSeasonStatsUrl(sampleProfile, 2018)).toBe(
      'https://www.transfermarkt.co.uk/lionel-messi/leistungsdaten/spieler/28003/saison/2018',
    );
    expect(buildTmSeasonStatsUrl(sampleProfile, null)).toBe(
      'https://www.transfermarkt.co.uk/lionel-messi/leistungsdaten/spieler/28003',
    );
  });
});
