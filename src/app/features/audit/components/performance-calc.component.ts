import { DecimalPipe } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  computed,
  effect,
  inject,
  input,
  signal,
} from '@angular/core';
import { takeUntilDestroyed, toObservable } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';
import type { EChartsOption } from 'echarts';
import { catchError, filter, of, switchMap, tap } from 'rxjs';

import { SeasonSummary, Top100Player } from '../../../core/models/api.models';
import { ThemeService } from '../../../core/services/theme.service';
import { TmApiService } from '../../../core/services/tm-api.service';
import { ViewportService } from '../../../core/services/viewport.service';
import { ScoreBreakdownResult, computeScoreBreakdown } from '../../../core/utils/score-breakdown';
import { EchartBoxComponent } from '../../../shared/components/echart-box.component';
import { PositionTagComponent } from '../../../shared/components/position-tag.component';
import { ScoreBarComponent } from '../../../shared/components/score-bar.component';
import {
  DateBrPipe,
  DecimalBrPipe,
  EurPipe,
  ScorePipe,
  TmStatsUrlPipe,
  TmValueUrlPipe,
} from '../../../shared/pipes/format.pipes';

@Component({
  selector: 'tm-performance-calc',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    DecimalPipe,
    RouterLink,
    EchartBoxComponent,
    PositionTagComponent,
    ScoreBarComponent,
    EurPipe,
    ScorePipe,
    DecimalBrPipe,
    DateBrPipe,
    TmValueUrlPipe,
    TmStatsUrlPipe,
  ],
  templateUrl: './performance-calc.component.html',
})
export class PerformanceCalcComponent {
  private readonly api = inject(TmApiService);
  private readonly theme = inject(ThemeService);
  private readonly viewport = inject(ViewportService);
  private readonly destroyRef = inject(DestroyRef);

  readonly isCompact = this.viewport.isCompact;

  readonly seasons = input<SeasonSummary[]>([]);
  readonly positionWeights = input<Record<string, Record<string, number>>>({});
  readonly minReferenceMinutes = input<number>(900);

  readonly selectedSeasonSlug = signal<string>('');
  readonly players = signal<Top100Player[]>([]);
  readonly selectedPlayerId = signal<number | null>(null);
  readonly loading = signal<boolean>(false);
  readonly error = signal<string | null>(null);

  readonly selectedPlayer = computed<Top100Player | null>(() => {
    const id = this.selectedPlayerId();
    const list = this.players();
    if (list.length === 0) {
      return null;
    }
    return list.find((p) => p.player_id === id) ?? list[0];
  });

  readonly breakdown = computed<ScoreBreakdownResult | null>(() => {
    const player = this.selectedPlayer();
    const weightsMap = this.positionWeights();
    if (!player || !player.macro_position) {
      return null;
    }
    const posWeights = weightsMap[player.macro_position];
    if (!posWeights) {
      return null;
    }
    return computeScoreBreakdown(player, posWeights);
  });

  readonly breakdownChartOption = computed<EChartsOption>(() => {
    const chartTheme = this.theme.chartTheme();
    const posMeta = this.theme.positionMeta();
    const compact = this.isCompact();
    const b = this.breakdown();
    const player = this.selectedPlayer();
    const rows = [...(b?.rows ?? [])].reverse();
    const color = player?.macro_position
      ? posMeta[player.macro_position].color
      : chartTheme.seriesAccent;

    return {
      backgroundColor: 'transparent',
      grid: {
        left: compact ? 8 : 10,
        right: compact ? 44 : 54,
        top: 8,
        bottom: 24,
        containLabel: true,
      },
      tooltip: {
        trigger: 'axis',
        confine: true,
        axisPointer: { type: 'shadow' },
        backgroundColor: chartTheme.tooltipBg,
        borderColor: chartTheme.tooltipBorder,
        textStyle: { color: chartTheme.tooltipText, fontSize: 12 },
        formatter: (params: unknown) => {
          const arr = Array.isArray(params) ? params : [params];
          const first = arr[0] as { dataIndex?: number } | undefined;
          const item = rows[first?.dataIndex ?? -1];
          if (!item) {
            return '';
          }
          return (
            `<b>${item.label}</b><br/>` +
            `Peso: ${item.weightPercent.toFixed(0)}% · Sub-score: ${item.subscore.toFixed(4)}<br/>` +
            `Contribuição: <b>${item.contribution.toFixed(4)}</b>`
          );
        },
      },
      xAxis: {
        type: 'value',
        splitNumber: compact ? 3 : 5,
        splitLine: { lineStyle: { color: chartTheme.splitLineStrong } },
        axisLabel: {
          color: chartTheme.axisLabel,
          fontFamily: chartTheme.fontMono,
          fontSize: 10,
          hideOverlap: true,
        },
      },
      yAxis: {
        type: 'category',
        data: rows.map((r) => r.label.split(' (')[0]),
        axisLine: { lineStyle: { color: chartTheme.axisLine } },
        axisTick: { show: false },
        axisLabel: {
          color: chartTheme.axisCategoryLabel,
          fontFamily: chartTheme.fontSans,
          fontSize: compact ? 10 : 11,
          width: compact ? 92 : 140,
          overflow: 'truncate',
        },
      },
      series: [
        {
          type: 'bar',
          barWidth: compact ? 14 : 16,
          data: rows.map((r) => Number(r.contribution.toFixed(4))),
          itemStyle: { color },
          label: {
            show: true,
            position: 'right',
            color: chartTheme.axisSecondaryLabel,
            fontFamily: chartTheme.fontMono,
            fontSize: compact ? 10 : 11,
            formatter: (p: unknown) => {
              const item = p as { value?: number };
              return (item.value ?? 0).toFixed(3);
            },
          },
        },
      ],
    };
  });

  constructor() {
    effect(() => {
      const list = this.seasons();
      if (list.length > 0 && !this.selectedSeasonSlug()) {
        this.selectedSeasonSlug.set(list[0].season_slug);
      }
    });

    toObservable(this.selectedSeasonSlug)
      .pipe(
        filter((slug) => slug.length > 0),
        tap(() => {
          this.loading.set(true);
          this.error.set(null);
          this.players.set([]);
          this.selectedPlayerId.set(null);
        }),
        switchMap((slug) =>
          this.api
            .getSeasonTop100(slug, { sort_by: 'performance_score', sort_order: 'desc' })
            .pipe(
              catchError(() => {
                this.error.set('Não foi possível carregar os atletas desta temporada.');
                return of(null);
              }),
            ),
        ),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe((resp) => {
        const list = resp?.players ?? [];
        this.players.set(list);
        this.selectedPlayerId.set(list[0]?.player_id ?? null);
        this.loading.set(false);
      });
  }

  onSeasonSelect(event: Event): void {
    const slug = (event.target as HTMLSelectElement).value;
    this.selectedSeasonSlug.set(slug);
  }

  onPlayerSelect(event: Event): void {
    const raw = (event.target as HTMLSelectElement).value;
    const parsed = Number(raw);
    if (!Number.isNaN(parsed)) {
      this.selectedPlayerId.set(parsed);
    }
  }
}
