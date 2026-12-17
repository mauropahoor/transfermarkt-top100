import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

import { buildTmMarketValueUrl, buildTmSeasonStatsUrl } from '../../core/utils/tm-links';

@Component({
  selector: 'tm-source-links',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <span class="font-mono-data text-[11px] whitespace-nowrap">
      @if (valueUrl(); as vUrl) {
        <a
          [href]="vUrl"
          target="_blank"
          rel="noopener noreferrer"
          class="text-ink underline decoration-rule underline-offset-2 transition-colors hover:text-accent hover:decoration-accent"
        >
          Valor &#8599;
        </a>
      }
      @if (statsUrl(); as sUrl) {
        <a
          [href]="sUrl"
          target="_blank"
          rel="noopener noreferrer"
          class="ml-2.5 text-ink-secondary underline decoration-rule underline-offset-2 transition-colors hover:text-ink"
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
