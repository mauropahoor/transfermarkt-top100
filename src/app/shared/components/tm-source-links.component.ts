import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

import { buildTmMarketValueUrl, buildTmSeasonStatsUrl } from '../../core/utils/tm-links';

@Component({
  selector: 'tm-source-links',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <span class="inline-flex items-center gap-3 font-mono-data text-xs whitespace-nowrap sm:text-[11px]">
      @if (valueUrl(); as vUrl) {
        <a
          [href]="vUrl"
          target="_blank"
          rel="noopener noreferrer"
          class="inline-flex min-h-9 items-center text-ink underline decoration-rule underline-offset-2 transition-colors hover:text-accent hover:decoration-accent sm:min-h-0"
        >
          Valor &#8599;
        </a>
      }
      @if (statsUrl(); as sUrl) {
        <a
          [href]="sUrl"
          target="_blank"
          rel="noopener noreferrer"
          class="inline-flex min-h-9 items-center text-ink-secondary underline decoration-rule underline-offset-2 transition-colors hover:text-ink sm:min-h-0"
        >
          Stats &#8599;
        </a>
      }
    </span>
  `,
})
export class TmSourceLinksComponent {
  readonly sourceUrl = input<string | null | undefined>(null);
  readonly seasonStartYear = input<number | null | undefined>(null);

  readonly valueUrl = computed(() => buildTmMarketValueUrl(this.sourceUrl()));
  readonly statsUrl = computed(() =>
    buildTmSeasonStatsUrl(this.sourceUrl(), this.seasonStartYear()),
  );
}
