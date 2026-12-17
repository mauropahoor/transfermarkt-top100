import { Pipe, PipeTransform } from '@angular/core';

import {
  formatDateShort,
  formatDecimal,
  formatEur,
  formatScore,
  seasonToSlug,
} from '../../core/utils/formatters';
import { buildTmMarketValueUrl, buildTmSeasonStatsUrl } from '../../core/utils/tm-links';

@Pipe({ name: 'eur', standalone: true, pure: true })
export class EurPipe implements PipeTransform {
  transform(value: number | null | undefined): string {
    return formatEur(value);
  }
}

@Pipe({ name: 'score', standalone: true, pure: true })
export class ScorePipe implements PipeTransform {
  transform(value: number | null | undefined, digits = 3): string {
    return formatScore(value, digits);
  }
}

@Pipe({ name: 'decimalBr', standalone: true, pure: true })
export class DecimalBrPipe implements PipeTransform {
  transform(value: number | null | undefined, digits = 2): string {
    return formatDecimal(value, digits);
  }
}

@Pipe({ name: 'dateBr', standalone: true, pure: true })
export class DateBrPipe implements PipeTransform {
  transform(value: string | null | undefined): string {
    return formatDateShort(value);
  }
}

@Pipe({ name: 'seasonSlug', standalone: true, pure: true })
export class SeasonSlugPipe implements PipeTransform {
  transform(value: string): string {
    return seasonToSlug(value);
  }
}

@Pipe({ name: 'tmValueUrl', standalone: true, pure: true })
export class TmValueUrlPipe implements PipeTransform {
  transform(sourceUrl: string | null | undefined): string | null {
    return buildTmMarketValueUrl(sourceUrl);
  }
}

@Pipe({ name: 'tmStatsUrl', standalone: true, pure: true })
export class TmStatsUrlPipe implements PipeTransform {
  transform(
    sourceUrl: string | null | undefined,
    seasonStartYear: number | null | undefined,
  ): string | null {
    return buildTmSeasonStatsUrl(sourceUrl, seasonStartYear);
  }
}
