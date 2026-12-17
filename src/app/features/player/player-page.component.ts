import { DecimalPipe } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  computed,
  inject,
  input,
  signal,
} from '@angular/core';
import { takeUntilDestroyed, toObservable } from '@angular/core/rxjs-interop';
import { FormControl, ReactiveFormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import type { EChartsOption } from 'echarts';
import {
  Subject,
  catchError,
  debounceTime,
  distinctUntilChanged,
  map,
  of,
  switchMap,
  tap,
  timer,
} from 'rxjs';

import {
  PlayerHistoryResponse,
  PlayerSearchItem,
  Top100Player,
} from '../../core/models/api.models';
import { ThemeService } from '../../core/services/theme.service';
import { TmApiService } from '../../core/services/tm-api.service';
import { ViewportService } from '../../core/services/viewport.service';
import { formatEur } from '../../core/utils/formatters';
import { EchartBoxComponent } from '../../shared/components/echart-box.component';
import { PositionTagComponent } from '../../shared/components/position-tag.component';
import { ScoreBarComponent } from '../../shared/components/score-bar.component';
import { TmSourceLinksComponent } from '../../shared/components/tm-source-links.component';
import {
  DateBrPipe,
  DecimalBrPipe,
  EurPipe,
  ScorePipe,
  SeasonSlugPipe,
  TmValueUrlPipe,
} from '../../shared/pipes/format.pipes';

interface PlayerShortcut {
  id: number;
  name: string;
}

const DEFAULT_PLAYER_ID = 28003; // Lionel Messi

const QUICK_SHORTCUTS: readonly PlayerShortcut[] = [
  { id: 28003, name: 'Lionel Messi' },
  { id: 8198, name: 'Cristiano Ronaldo' },
  { id: 342229, name: 'Kylian Mbappé' },
  { id: 371998, name: 'Vinicius Junior' },
  { id: 937958, name: 'Lamine Yamal' },
  { id: 139208, name: 'Virgil van Dijk' },
  { id: 105470, name: 'Alisson' },
];

@Component({
  selector: 'tm-player-page',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    DecimalPipe,
    ReactiveFormsModule,
    RouterLink,
    EchartBoxComponent,
    PositionTagComponent,
    ScoreBarComponent,
    TmSourceLinksComponent,
    EurPipe,
    ScorePipe,
    DecimalBrPipe,
    DateBrPipe,
    SeasonSlugPipe,
    TmValueUrlPipe,
  ],
  templateUrl: './player-page.component.html',
})
export class PlayerPageComponent {
  private readonly api = inject(TmApiService);
  private readonly theme = inject(ThemeService);
  private readonly viewport = inject(ViewportService);
  private readonly router = inject(Router);
  private readonly destroyRef = inject(DestroyRef);

  readonly isCompact = this.viewport.isCompact;

  // Parâmetro de rota injetado diretamente via withComponentInputBinding()
  readonly playerId = input<string | undefined>(undefined);

  readonly searchControl = new FormControl<string>('', { nonNullable: true });
  readonly searchResults = signal<PlayerSearchItem[]>([]);
  readonly searching = signal<boolean>(false);
  readonly showResults = signal<boolean>(false);
  readonly searchNoMatch = signal<boolean>(false);

  readonly history = signal<PlayerHistoryResponse | null>(null);
  readonly loadingHistory = signal<boolean>(true);
  readonly historyError = signal<string | null>(null);
  readonly copiedLink = signal<boolean>(false);

  readonly quickShortcuts: readonly PlayerShortcut[] = QUICK_SHORTCUTS;

  private readonly copyResetTrigger$ = new Subject<void>();

  readonly latestSeason = computed<Top100Player | null>(() => {
    const list = this.history()?.seasons ?? [];
    return list.length > 0 ? list[list.length - 1] : null;
  });

  readonly bestRank = computed<number>(() => {
    const list = this.history()?.seasons ?? [];
    return list.length > 0 ? Math.min(...list.map((s) => s.rank)) : 0;
  });

  readonly bestScore = computed<number | null>(() => {
    const scores = (this.history()?.seasons ?? [])
      .map((s) => s.performance_score)
      .filter((v): v is number => v !== null);
    return scores.length > 0 ? Math.max(...scores) : null;
  });

  readonly trajectoryChartOption = computed<EChartsOption>(() => {
    const chartTheme = this.theme.chartTheme();
    const compact = this.isCompact();
    const seasons = this.history()?.seasons ?? [];
    const labels = seasons.map((s) => s.season);
    const values = seasons.map((s) => Number((s.market_value_eur / 1_000_000).toFixed(1)));
    const scores = seasons.map((s) =>
      s.performance_score !== null ? Number(s.performance_score.toFixed(4)) : null,
    );
    const hasAnyScore = scores.some((s) => s !== null);

    return {
      backgroundColor: 'transparent',
      grid: {
        left: compact ? 8 : 12,
        right: compact ? 8 : hasAnyScore ? 14 : 20,
        top: 28,
        bottom: compact ? 44 : 40,
        containLabel: true,
      },
      tooltip: {
        trigger: 'axis',
        confine: true,
        backgroundColor: chartTheme.tooltipBg,
        borderColor: chartTheme.tooltipBorder,
        textStyle: {
          color: chartTheme.tooltipText,
          fontSize: 12,
          fontFamily: chartTheme.fontSans,
        },
        formatter: (params: unknown) => {
          const arr = Array.isArray(params) ? params : [params];
          const first = arr[0] as { dataIndex?: number } | undefined;
          const row = seasons[first?.dataIndex ?? -1];
          if (!row) {
            return '';
          }
          const scoreLine =
            row.performance_score !== null
              ? `<br/>Desempenho: <b>${row.performance_score.toFixed(3)}</b> (${row.goals ?? 0}G / ${row.assists ?? 0}A)`
              : '<br/>Desempenho: sem índice (pré-2017/18)';
          return (
            `<b>${row.season}</b> · #${row.rank} Top 100<br/>` +
            `${row.club_name ?? '—'} · ${row.age_in_season ?? '—'} anos<br/>` +
            `Valor: <b>${formatEur(row.market_value_eur)}</b>` +
            scoreLine
          );
        },
      },
      xAxis: {
        type: 'category',
        data: labels,
        axisLine: { lineStyle: { color: chartTheme.axisLine } },
        axisLabel: {
          color: chartTheme.axisSecondaryLabel,
          fontFamily: chartTheme.fontMono,
          fontSize: compact ? 9 : 10,
          rotate: compact ? 45 : labels.length > 8 ? 30 : 0,
          hideOverlap: true,
        },
      },
      yAxis: [
        {
          type: 'value',
          name: '€ M',
          splitNumber: compact ? 4 : 5,
          nameTextStyle: {
            color: chartTheme.axisLabel,
            fontFamily: chartTheme.fontMono,
            fontSize: compact ? 9 : 10,
          },
          splitLine: { lineStyle: { color: chartTheme.splitLine } },
          axisLabel: {
            color: chartTheme.axisLabel,
            fontFamily: chartTheme.fontMono,
            fontSize: compact ? 10 : 11,
            formatter: (v: number) => `€${v}M`,
          },
        },
        {
          type: 'value',
          min: 0,
          max: 1,
          show: hasAnyScore,
          name: 'Score',
          splitNumber: compact ? 4 : 5,
          nameTextStyle: {
            color: chartTheme.seriesWarn,
            fontFamily: chartTheme.fontMono,
            fontSize: compact ? 9 : 10,
          },
          splitLine: { show: false },
          axisLabel: {
            color: chartTheme.seriesWarn,
            fontFamily: chartTheme.fontMono,
            fontSize: compact ? 10 : 11,
            formatter: (v: number) => v.toFixed(1),
          },
        },
      ],
      series: [
        {
          name: 'Valor (€ M)',
          type: 'bar',
          yAxisIndex: 0,
          barMaxWidth: compact ? 22 : 34,
          data: values,
          itemStyle: { color: chartTheme.seriesInfo },
        },
        {
          name: 'Desempenho (0–1)',
          type: 'line',
          yAxisIndex: 1,
          data: scores,
          connectNulls: false,
          symbolSize: compact ? 6 : 8,
          lineStyle: { color: chartTheme.seriesWarn, width: 2.5 },
          itemStyle: { color: chartTheme.seriesWarn },
        },
      ],
    };
  });

  constructor() {
    this.searchControl.valueChanges
      .pipe(
        map((val) => val.trim()),
        debounceTime(280),
        distinctUntilChanged(),
        switchMap((term) => {
          if (term.length < 2) {
            this.showResults.set(false);
            this.searchNoMatch.set(false);
            this.searching.set(false);
            return of<PlayerSearchItem[]>([]);
          }
          this.searching.set(true);
          return this.api.searchPlayers(term, 20).pipe(
            tap((items) => {
              this.showResults.set(true);
              this.searchNoMatch.set(items.length === 0);
              this.searching.set(false);
            }),
            catchError(() => {
              this.searching.set(false);
              return of<PlayerSearchItem[]>([]);
            }),
          );
        }),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe((items) => {
        this.searchResults.set(items);
      });

    // Histórico reativo guiado pelo input de rota playerId (com limpeza em transição/erro)
    toObservable(this.playerId)
      .pipe(
        map((rawId) => {
          const parsed = rawId ? Number(rawId) : DEFAULT_PLAYER_ID;
          return !Number.isNaN(parsed) && parsed > 0 ? parsed : DEFAULT_PLAYER_ID;
        }),
        distinctUntilChanged(),
        tap(() => {
          this.loadingHistory.set(true);
          this.historyError.set(null);
          this.history.set(null);
        }),
        switchMap((id) =>
          this.api.getPlayerHistory(id).pipe(
            catchError(() => {
              this.historyError.set(`Atleta player_id=${id} não encontrado no Top 100 histórico.`);
              return of(null);
            }),
          ),
        ),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe((data) => {
        this.history.set(data);
        this.loadingHistory.set(false);
      });

    // Reset de feedback de cópia via RxJS timer (sem setTimeout solto e sem leaks)
    this.copyResetTrigger$
      .pipe(
        switchMap(() => timer(2000)),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe(() => {
        this.copiedLink.set(false);
      });
  }

  selectPlayer(id: number, label?: string): void {
    this.showResults.set(false);
    if (label) {
      this.searchControl.setValue(label, { emitEvent: false });
    }
    void this.router.navigate(['/jogadores', id]);
  }

  copyCurrentLink(): void {
    const id = this.history()?.player_id;
    if (!id || typeof navigator === 'undefined' || !navigator.clipboard) {
      return;
    }
    const url = window.location.href;
    void navigator.clipboard.writeText(url).then(() => {
      this.copiedLink.set(true);
      this.copyResetTrigger$.next();
    });
  }
}
