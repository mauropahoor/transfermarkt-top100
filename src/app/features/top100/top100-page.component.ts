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
import { takeUntilDestroyed, toObservable, toSignal } from '@angular/core/rxjs-interop';
import { FormControl, ReactiveFormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import type { EChartsOption } from 'echarts';
import { catchError, debounceTime, distinctUntilChanged, of, switchMap, tap } from 'rxjs';

import {
  MacroPosition,
  SeasonTop100Response,
  Top100Player,
} from '../../core/models/api.models';
import { ThemeService } from '../../core/services/theme.service';
import { TmApiService } from '../../core/services/tm-api.service';
import { ViewportService } from '../../core/services/viewport.service';
import { PositionStyle, formatEur, seasonToSlug } from '../../core/utils/formatters';
import { EchartBoxComponent } from '../../shared/components/echart-box.component';
import { PositionTagComponent } from '../../shared/components/position-tag.component';
import { ScoreBarComponent } from '../../shared/components/score-bar.component';
import { TmSourceLinksComponent } from '../../shared/components/tm-source-links.component';
import {
  DateBrPipe,
  DecimalBrPipe,
  EurPipe,
  ScorePipe,
  TmStatsUrlPipe,
  TmValueUrlPipe,
} from '../../shared/pipes/format.pipes';

interface SortOption {
  id: string;
  label: string;
  sortBy: string;
  sortOrder: 'asc' | 'desc';
}

interface SeasonChoice {
  season: string;
  slug: string;
}

interface ActiveFiltersState {
  seasonSlug: string;
  position: MacroPosition | '';
  nationality: string;
  club: string;
  minAge: number | null;
  maxAge: number | null;
  sortId: string;
}

const SORT_OPTIONS: readonly SortOption[] = [
  { id: 'rank_asc', label: 'Ranking de valor (Top 100)', sortBy: 'rank', sortOrder: 'asc' },
  {
    id: 'value_desc',
    label: 'Maior valor de mercado',
    sortBy: 'market_value_eur',
    sortOrder: 'desc',
  },
  {
    id: 'score_desc',
    label: 'Maior nota de desempenho',
    sortBy: 'performance_score',
    sortOrder: 'desc',
  },
  { id: 'goals_desc', label: 'Mais gols na temporada', sortBy: 'goals', sortOrder: 'desc' },
  { id: 'assists_desc', label: 'Mais assistências', sortBy: 'assists', sortOrder: 'desc' },
  { id: 'age_asc', label: 'Mais jovens em 30/06', sortBy: 'age_in_season', sortOrder: 'asc' },
];

const DEFAULT_SEASON_SLUG = '2025-26';

function parseAgeParam(raw: string | undefined): number | null {
  if (!raw) {
    return null;
  }
  const parsed = Number(raw);
  return !Number.isNaN(parsed) && parsed >= 14 && parsed <= 50 ? Math.trunc(parsed) : null;
}

@Component({
  selector: 'tm-top100-page',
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
    TmValueUrlPipe,
    TmStatsUrlPipe,
  ],
  templateUrl: './top100-page.component.html',
})
export class Top100PageComponent {
  private readonly api = inject(TmApiService);
  private readonly theme = inject(ThemeService);
  private readonly viewport = inject(ViewportService);
  private readonly router = inject(Router);
  private readonly destroyRef = inject(DestroyRef);

  readonly isCompact = this.viewport.isCompact;

  // Parâmetros de rota e query params injetados diretamente via withComponentInputBinding()
  readonly seasonSlug = input<string | undefined>(undefined);
  readonly pos = input<string | undefined>(undefined);
  readonly nat = input<string | undefined>(undefined);
  readonly club = input<string | undefined>(undefined);
  readonly minAgeParam = input<string | undefined>(undefined, { alias: 'minAge' });
  readonly maxAgeParam = input<string | undefined>(undefined, { alias: 'maxAge' });
  readonly sort = input<string | undefined>(undefined);

  readonly filters = toSignal(this.api.getFilters().pipe(catchError(() => of(null))), {
    initialValue: null,
  });

  readonly response = signal<SeasonTop100Response | null>(null);
  readonly loading = signal<boolean>(true);
  readonly error = signal<string | null>(null);

  readonly clubControl = new FormControl<string>('', { nonNullable: true });

  readonly sortOptions: readonly SortOption[] = SORT_OPTIONS;
  readonly positionLegend = computed<PositionStyle[]>(() =>
    Object.values(this.theme.positionMeta()),
  );
  readonly positionOptions: readonly { value: MacroPosition | ''; label: string }[] = [
    { value: '', label: 'Todas' },
    { value: 'FWD', label: 'FWD' },
    { value: 'MID', label: 'MID' },
    { value: 'DEF', label: 'DEF' },
    { value: 'GK', label: 'GK' },
  ];

  // Estado normalizado derivado diretamente dos inputs de rota/URL
  readonly selectedSeasonSlug = computed<string>(() => this.seasonSlug() ?? DEFAULT_SEASON_SLUG);
  readonly selectedPosition = computed<MacroPosition | ''>(() => {
    const p = this.pos();
    return p === 'GK' || p === 'DEF' || p === 'MID' || p === 'FWD' ? p : '';
  });
  readonly selectedNationality = computed<string>(() => this.nat() ?? '');
  readonly clubQuery = computed<string>(() => this.club() ?? '');
  readonly minAge = computed<number | null>(() => parseAgeParam(this.minAgeParam()));
  readonly maxAge = computed<number | null>(() => parseAgeParam(this.maxAgeParam()));
  readonly selectedSortId = computed<string>(() => {
    const s = this.sort();
    return SORT_OPTIONS.some((opt) => opt.id === s) ? (s as string) : 'rank_asc';
  });

  private readonly activeFiltersState = computed<ActiveFiltersState>(() => ({
    seasonSlug: this.selectedSeasonSlug(),
    position: this.selectedPosition(),
    nationality: this.selectedNationality(),
    club: this.clubQuery(),
    minAge: this.minAge(),
    maxAge: this.maxAge(),
    sortId: this.selectedSortId(),
  }));

  readonly seasonChoices = computed<SeasonChoice[]>(() => {
    const f = this.filters();
    if (!f) {
      return [{ season: '2025/26', slug: DEFAULT_SEASON_SLUG }];
    }
    return f.seasons
      .map((season, idx) => ({ season, slug: f.season_slugs[idx] ?? seasonToSlug(season) }))
      .reverse();
  });

  readonly nationalities = computed<string[]>(() => this.filters()?.nationalities ?? []);
  readonly players = computed<Top100Player[]>(() => this.response()?.players ?? []);
  readonly isFullPerformance = computed<boolean>(
    () => this.response()?.dataset_tier === 'full_performance',
  );
  readonly activeSeasonLabel = computed<string>(
    () => this.response()?.season ?? this.selectedSeasonSlug().replace('-', '/'),
  );
  readonly leader = computed<Top100Player | null>(() => this.players()[0] ?? null);

  readonly totalMarketValue = computed<number>(() =>
    this.players().reduce((acc, p) => acc + p.market_value_eur, 0),
  );

  readonly avgMarketValue = computed<number | null>(() => {
    const list = this.players();
    return list.length > 0 ? this.totalMarketValue() / list.length : null;
  });

  readonly avgAge = computed<number | null>(() => {
    const ages = this.players()
      .map((p) => p.age_in_season)
      .filter((a): a is number => a !== null);
    if (ages.length === 0) {
      return null;
    }
    return ages.reduce((acc, v) => acc + v, 0) / ages.length;
  });

  readonly avgScore = computed<number | null>(() => {
    const scores = this.players()
      .map((p) => p.performance_score)
      .filter((s): s is number => s !== null);
    if (scores.length === 0) {
      return null;
    }
    return scores.reduce((acc, v) => acc + v, 0) / scores.length;
  });

  readonly hasActiveFilters = computed<boolean>(
    () =>
      this.selectedPosition() !== '' ||
      this.selectedNationality() !== '' ||
      this.clubQuery().trim() !== '' ||
      this.minAge() !== null ||
      this.maxAge() !== null ||
      this.selectedSortId() !== 'rank_asc',
  );

  readonly chartByScore = computed<boolean>(
    () =>
      this.selectedSortId() === 'score_desc' &&
      this.isFullPerformance() &&
      this.players().some((p) => p.performance_score !== null),
  );

  readonly chartHeadline = computed<string>(() =>
    this.chartByScore()
      ? 'Os 15 maiores por nota de desempenho'
      : 'Os 15 maiores por valor de mercado',
  );

  readonly top15ChartOption = computed<EChartsOption>(() => {
    const chartTheme = this.theme.chartTheme();
    const posMeta = this.theme.positionMeta();
    const compact = this.isCompact();
    const byScore = this.chartByScore();
    const subset = this.players()
      .filter((p) => (byScore ? p.performance_score !== null : true))
      .slice(0, 15)
      .reverse();

    const names = subset.map((p) => p.player_name);
    const dataPoints = subset.map((p) => {
      const value = byScore
        ? Number((p.performance_score ?? 0).toFixed(4))
        : Number((p.market_value_eur / 1_000_000).toFixed(1));
      const color = p.macro_position
        ? posMeta[p.macro_position].color
        : chartTheme.axisSecondaryLabel;
      return { value, itemStyle: { color } };
    });

    return {
      backgroundColor: 'transparent',
      grid: {
        left: compact ? 8 : 12,
        right: compact ? 48 : 64,
        top: 12,
        bottom: 26,
        containLabel: true,
      },
      tooltip: {
        trigger: 'axis',
        confine: true,
        axisPointer: { type: 'shadow' },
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
          const player = subset[first?.dataIndex ?? -1];
          if (!player) {
            return '';
          }
          const scoreLine =
            player.performance_score !== null
              ? `<br/>Desempenho: <b>${player.performance_score.toFixed(3)}</b>`
              : '';
          return (
            `<b>${player.player_name}</b> (${player.macro_position ?? '—'})<br/>` +
            `${player.club_name ?? '—'} · ${player.nationality ?? '—'} · ${player.age_in_season ?? '—'} anos<br/>` +
            `Valor: <b>${formatEur(player.market_value_eur)}</b>` +
            scoreLine
          );
        },
      },
      xAxis: {
        type: 'value',
        max: byScore ? 1 : undefined,
        splitNumber: compact ? 3 : 5,
        splitLine: { lineStyle: { color: chartTheme.splitLine } },
        axisLabel: {
          color: chartTheme.axisLabel,
          fontFamily: chartTheme.fontMono,
          fontSize: compact ? 10 : 11,
          hideOverlap: true,
          formatter: (v: number) => (byScore ? v.toFixed(1) : `€${v}M`),
        },
      },
      yAxis: {
        type: 'category',
        data: names,
        axisLine: { lineStyle: { color: chartTheme.axisLine } },
        axisTick: { show: false },
        axisLabel: {
          color: chartTheme.axisCategoryLabel,
          fontFamily: chartTheme.fontSans,
          fontSize: compact ? 11 : 12,
          width: compact ? 96 : 148,
          overflow: 'truncate',
        },
      },
      series: [
        {
          type: 'bar',
          barWidth: compact ? 13 : 16,
          data: dataPoints,
          label: {
            show: true,
            position: 'right',
            color: chartTheme.axisSecondaryLabel,
            fontFamily: chartTheme.fontMono,
            fontSize: compact ? 10 : 11,
            formatter: (p: unknown) => {
              const item = p as { value?: number };
              const val = item.value ?? 0;
              return byScore ? val.toFixed(3) : `€${val.toFixed(0)}M`;
            },
          },
        },
      ],
    };
  });

  constructor() {
    // Mantém o FormControl sincronizado caso o query param `club` mude via histórico do navegador
    effect(() => {
      const fromUrl = this.clubQuery();
      if (this.clubControl.value !== fromUrl) {
        this.clubControl.setValue(fromUrl, { emitEvent: false });
      }
    });

    this.clubControl.valueChanges
      .pipe(debounceTime(260), distinctUntilChanged(), takeUntilDestroyed(this.destroyRef))
      .subscribe((clubValue) => {
        this.navigateWithOverrides({ club: clubValue.trim() });
      });

    toObservable(this.activeFiltersState)
      .pipe(
        tap(() => {
          this.loading.set(true);
          this.error.set(null);
        }),
        switchMap((state) => {
          const sortCfg = SORT_OPTIONS.find((s) => s.id === state.sortId) ?? SORT_OPTIONS[0];
          return this.api
            .getSeasonTop100(state.seasonSlug, {
              macro_position: state.position || null,
              nationality: state.nationality || null,
              club: state.club.trim() || null,
              min_age: state.minAge,
              max_age: state.maxAge,
              sort_by: sortCfg.sortBy,
              sort_order: sortCfg.sortOrder,
            })
            .pipe(
              catchError(() => {
                this.error.set(
                  'Não foi possível carregar o recorte desta temporada. Verifique a API.',
                );
                return of(null);
              }),
            );
        }),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe((data) => {
        this.response.set(data);
        this.loading.set(false);
      });
  }

  onSeasonSelect(event: Event): void {
    const slug = (event.target as HTMLSelectElement).value;
    this.navigateWithOverrides({ seasonSlug: slug });
  }

  onPositionChange(position: MacroPosition | ''): void {
    this.navigateWithOverrides({ position });
  }

  onNationalitySelect(event: Event): void {
    const nationality = (event.target as HTMLSelectElement).value;
    this.navigateWithOverrides({ nationality });
  }

  onSortSelect(event: Event): void {
    const sortId = (event.target as HTMLSelectElement).value;
    this.navigateWithOverrides({ sortId });
  }

  onAgeInput(bound: 'min' | 'max', event: Event): void {
    const raw = (event.target as HTMLInputElement).value.trim();
    const valid = parseAgeParam(raw);
    if (bound === 'min') {
      this.navigateWithOverrides({ minAge: valid });
    } else {
      this.navigateWithOverrides({ maxAge: valid });
    }
  }

  resetFilters(): void {
    this.clubControl.setValue('', { emitEvent: false });
    this.navigateWithOverrides({
      position: '',
      nationality: '',
      club: '',
      minAge: null,
      maxAge: null,
      sortId: 'rank_asc',
    });
  }

  private navigateWithOverrides(overrides: Partial<ActiveFiltersState>): void {
    const next: ActiveFiltersState = {
      ...this.activeFiltersState(),
      ...overrides,
    };

    const queryParams: Record<string, string | number | null> = {
      pos: next.position || null,
      nat: next.nationality || null,
      club: next.club.trim() || null,
      minAge: next.minAge,
      maxAge: next.maxAge,
      sort: next.sortId !== 'rank_asc' ? next.sortId : null,
    };

    void this.router.navigate(['/top100', next.seasonSlug], {
      queryParams,
      replaceUrl: true,
    });
  }
}
